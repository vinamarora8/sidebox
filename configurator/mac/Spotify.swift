import AppKit
import AuthenticationServices
import CryptoKit

/// The Spotify account that the helper likes songs with. The user makes a Spotify app of their own, and
/// we log in to it with PKCE, which needs no secret. The account goes into `file` (spotify.json), which
/// the helper reads and refreshes: see "Accounts" in ../README.md.
@MainActor
final class Spotify: NSObject {
    /// What the page gets: see "The connection to the Mac" in ../README.md.
    struct Account: Equatable {
        let name: String
        let clientId: String
        let expired: Bool

        var forPage: [String: Any] { ["name": name, "clientId": clientId, "expired": expired] }
    }

    static let redirect = "sidebox://spotify"
    /// Spotify ends a login this long after it, and refreshing doesn't make it last longer
    static let lifetime: TimeInterval = 180 * 24 * 60 * 60
    private static let scopes = "user-library-read user-library-modify"

    let file: URL
    private var window: NSWindow?  // what the login shows up in front of
    private var login: ASWebAuthenticationSession?  // it ends if nobody keeps it

    init(file: URL) {
        self.file = file
    }

    /// Nil if there's none, or if it can't be read.
    var account: Account? {
        guard let content = try? Data(contentsOf: file),
            let fields = try? JSONSerialization.jsonObject(with: content) as? [String: Any],
            let clientId = fields["client_id"] as? String
        else { return nil }
        return Account(
            name: fields["name"] as? String ?? "", clientId: clientId,
            expired: fields["expired"] as? Bool ?? false || Self.outlived(fields["connected_at"]))
    }

    /// The helper only finds out that a login ended when it asks Spotify, which it doesn't do while
    /// it's stopped or nothing plays. So count the days here too.
    private static func outlived(_ connectedAt: Any?) -> Bool {
        guard let connectedAt = connectedAt as? Double else { return false }
        return Date.now.timeIntervalSince1970 - connectedAt > lifetime
    }

    /// Opens Spotify's login, and keeps the account once the user agreed. Throws a SpotifyError,
    /// which says what to do about it.
    func connect(clientId: String, in window: NSWindow?) async throws {
        self.window = window
        let verifier = Self.randomText(64)
        let state = Self.randomText(16)
        do {
            let callback = try await logIn(Self.authorizeURL(clientId, verifier, state))
            let code = try Self.code(from: callback, state: state)
            let tokens = try await token(clientId, code, verifier)
            let name = try await displayName(tokens.access)
            try keep(clientId: clientId, refreshToken: tokens.refresh, name: name)
        } catch let error as ASWebAuthenticationSessionError where error.code == .canceledLogin {
            throw SpotifyError.canceled
        } catch let error as URLError where Self.offline.contains(error.code) {
            throw SpotifyError.offline
        } catch let error as SpotifyError {
            throw error
        } catch {
            throw SpotifyError.other
        }
    }

    /// Spotify has no way to take back a login, so this only forgets it.
    func disconnect() throws {
        do {
            try FileManager.default.removeItem(at: file)
        } catch CocoaError.fileNoSuchFile {}
    }

    /// Replaces the file in one go, since the helper reads it. Only the user can read it, from the
    /// start.
    func keep(clientId: String, refreshToken: String, name: String) throws {
        let fields: [String: Any] = [
            "client_id": clientId, "refresh_token": refreshToken, "name": name,
            "connected_at": Int(Date.now.timeIntervalSince1970), "expired": false,
        ]
        let content = try JSONSerialization.data(withJSONObject: fields, options: .sortedKeys)
        let folder = file.deletingLastPathComponent()
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let new = folder.appending(path: "\(file.lastPathComponent).new")
        unlink(new.path)  // left over from a crash, maybe with other permissions
        let descriptor = open(new.path, O_WRONLY | O_CREAT | O_EXCL, 0o600)
        guard descriptor >= 0 else { throw POSIXError(POSIXErrorCode(rawValue: errno)!) }
        let handle = FileHandle(fileDescriptor: descriptor, closeOnDealloc: true)
        try handle.write(contentsOf: content)
        try handle.close()
        guard rename(new.path, file.path) == 0 else {
            throw POSIXError(POSIXErrorCode(rawValue: errno)!)
        }
    }

    // MARK: - Logging in

    static func authorizeURL(_ clientId: String, _ verifier: String, _ state: String) -> URL {
        var url = URLComponents(string: "https://accounts.spotify.com/authorize")!
        url.queryItems = [
            URLQueryItem(name: "client_id", value: clientId),
            URLQueryItem(name: "response_type", value: "code"),
            URLQueryItem(name: "redirect_uri", value: redirect),
            URLQueryItem(name: "scope", value: scopes),
            URLQueryItem(name: "state", value: state),
            URLQueryItem(name: "code_challenge_method", value: "S256"),
            URLQueryItem(name: "code_challenge", value: challenge(verifier)),
        ]
        return url.url!
    }

    /// As in RFC 7636: the verifier's SHA-256, in base64url without padding.
    static func challenge(_ verifier: String) -> String {
        Data(SHA256.hash(data: Data(verifier.utf8))).base64EncodedString()
            .replacing("+", with: "-").replacing("/", with: "_").replacing("=", with: "")
    }

    /// What Spotify sent back to sidebox://spotify. Without a code, the user clicked Cancel there.
    static func code(from callback: URL, state: String) throws -> String {
        let items = URLComponents(url: callback, resolvingAgainstBaseURL: false)?.queryItems ?? []
        let value = { (name: String) in items.first { $0.name == name }?.value }
        guard value("state") == state else { throw SpotifyError.other }
        guard let code = value("code") else {
            throw value("error") == "access_denied" ? SpotifyError.canceled : SpotifyError.other
        }
        return code
    }

    private static func randomText(_ length: Int) -> String {
        let letters = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")
        var generator = SystemRandomNumberGenerator()
        return String((0..<length).map { _ in letters.randomElement(using: &generator)! })
    }

    private static let offline: Set<URLError.Code> = [
        .notConnectedToInternet, .networkConnectionLost, .timedOut, .cannotFindHost,
        .cannotConnectToHost, .dnsLookupFailed,
    ]

    private func logIn(_ url: URL) async throws -> URL {
        defer { login = nil }
        return try await withCheckedThrowingContinuation { done in
            let login = ASWebAuthenticationSession(url: url, callback: .customScheme("sidebox")) {
                @Sendable callback, error in
                if let callback {
                    done.resume(returning: callback)
                } else {
                    done.resume(throwing: error ?? SpotifyError.other)
                }
            }
            login.presentationContextProvider = self
            self.login = login
            _ = login.start()  // only fails without a window, or while another login is open
        }
    }

    private func token(_ clientId: String, _ code: String, _ verifier: String) async throws -> (
        access: String, refresh: String
    ) {
        var request = URLRequest(url: URL(string: "https://accounts.spotify.com/api/token")!)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        var form = URLComponents()
        form.queryItems = [
            URLQueryItem(name: "grant_type", value: "authorization_code"),
            URLQueryItem(name: "code", value: code),
            URLQueryItem(name: "redirect_uri", value: Self.redirect),
            URLQueryItem(name: "client_id", value: clientId),
            URLQueryItem(name: "code_verifier", value: verifier),
        ]
        request.httpBody = Data(form.percentEncodedQuery!.utf8)
        let fields = try await Self.json(request)
        guard let access = fields["access_token"] as? String,
            let refresh = fields["refresh_token"] as? String
        else { throw SpotifyError.other }
        return (access, refresh)
    }

    /// The name that Spotify shows, or the user's id if they have none.
    private func displayName(_ accessToken: String) async throws -> String {
        var request = URLRequest(url: URL(string: "https://api.spotify.com/v1/me")!)
        request.setValue("Bearer \(accessToken)", forHTTPHeaderField: "Authorization")
        let fields = try await Self.json(request)
        return fields["display_name"] as? String ?? fields["id"] as? String ?? ""
    }

    /// Spotify answers 403 when the app's owner has no Premium.
    private static func json(_ request: URLRequest) async throws -> [String: Any] {
        let (content, response) = try await URLSession.shared.data(for: request)
        let status = (response as? HTTPURLResponse)?.statusCode
        if status == 403 { throw SpotifyError.premium }
        guard status == 200,
            let fields = try JSONSerialization.jsonObject(with: content) as? [String: Any]
        else { throw SpotifyError.other }
        return fields
    }
}

extension Spotify: ASWebAuthenticationPresentationContextProviding {
    nonisolated func presentationAnchor(for _: ASWebAuthenticationSession) -> ASPresentationAnchor {
        MainActor.assumeIsolated { window ?? ASPresentationAnchor() }
    }
}

/// What the user can do about it, for the sheet that connects the account.
enum SpotifyError: LocalizedError {
    case canceled, premium, offline, other

    var errorDescription: String? {
        switch self {
        // A wrong Client ID or Redirect URI is an error on Spotify's page, so the user cancels then
        case .canceled:
            "Sign-in canceled. If Spotify showed an error, check your app’s Client ID and Redirect URI, then try again."
        case .premium: "Sign in with a Spotify Premium account."
        case .offline: "Check your internet connection and try again."
        case .other: "Couldn’t connect to Spotify. Try again in a moment."
        }
    }
}
