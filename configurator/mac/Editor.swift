import WebKit

/// The editor page, connected to the layout file and the helper. What the page expects is in
/// ../README.md ("The connection to the Mac").
@MainActor
final class Editor: NSObject {
    /// What the page can be told to do, by the names that it has for it.
    enum Command: String, CaseIterable {
        case preferences, install, undo, reset
    }

    /// What the page can ask for, by the names that `bridge` has for it. Not `show`, which gets no
    /// answer.
    enum Call: String, CaseIterable {
        case get, startHelper, updateFirmware, installFirmware, openLoginItems, save, saveImage,
            image, connectSpotify,
            disconnectSpotify, open
    }

    /// What the page wants to have shown around it.
    struct Shown: Equatable {
        var status = ""
        var commands: Set<Command> = []  // the ones that are possible right now
    }

    /// What `poll()` compares, to tell the page about any changes. Without defaults, so that
    /// `current()` can't forget one.
    private struct Seen: Equatable {
        let version: [Int]
        let choices: NSDictionary
        let connection: Connection?
        let spotify: Spotify.Account?
    }

    let view: WKWebView
    private(set) var shown = Shown()
    var onShow: ((Shown) -> Void)?  // only called when something is different
    /// What the page draws its part of the window with.
    var look = Look() {
        didSet { if look != oldValue { passOnLook() } }
    }

    var helper = Helper.stopped {
        didSet { if helper != oldValue { changed() } }
    }
    var startHelper: (() async -> Void)?
    var updateFirmware: (() async -> Void)?
    var installFirmware: ((String) async -> Void)?
    var openLoginItems: (() -> Void)?
    let firmware: Firmware?
    var connection: Connection? { Connection.read(connectedLock) }
    var progress: String? {
        didSet { if progress != oldValue { changed() } }
    }

    var setup = Setup() {
        didSet { if setup != oldValue { changed() } }
    }

    private var firmwareForPage: Any {
        guard let firmware else { return NSNull() }  // Sidebox Dev
        if let progress { return ["progress": progress] }
        var shown: [String: Any] = ["app": firmware.hash]
        // Without it, the helper doesn't know yet
        if let available = firmware.available(seen.connection) { shown["available"] = available }
        if let board = seen.connection?.hash { shown["board"] = board }
        return shown
    }

    private static let pollSeconds = 0.5

    // Layouts go as text: WebKit would turn their numbers into floats, and forget the order of
    // their fields
    private static let bridge = """
        window.sidebox = {
          get: async () => {
            const { file, ...others } = await webkit.messageHandlers.get.postMessage(null);
            return { ...JSON.parse(file), ...others };
          },
          startHelper: () => webkit.messageHandlers.startHelper.postMessage(null),
          updateFirmware: () => webkit.messageHandlers.updateFirmware.postMessage(null),
          installFirmware: (port) => webkit.messageHandlers.installFirmware.postMessage(port),
          openLoginItems: () => webkit.messageHandlers.openLoginItems.postMessage(null),
          save: (layout) => webkit.messageHandlers.save.postMessage(JSON.stringify(layout)),
          saveImage: (png) => webkit.messageHandlers.saveImage.postMessage(png),
          image: (name) => webkit.messageHandlers.image.postMessage(name),
          connectSpotify: (clientId) => webkit.messageHandlers.connectSpotify.postMessage(clientId),
          disconnectSpotify: () => webkit.messageHandlers.disconnectSpotify.postMessage(null),
          open: (url) => webkit.messageHandlers.open.postMessage(url),
          show: (state) => webkit.messageHandlers.show.postMessage(state),
        };
        """

    private let page: URL
    private let root: URL
    private let file: LayoutFile
    private let images: Images
    private let connectedLock: URL
    private let choices: URL
    let spotify: Spotify
    private var seen = Seen(version: [], choices: [:], connection: nil, spotify: nil)

    /// `root` has the same folders as the repo: configurator/, design/, widgets/ and host/. The
    /// images and the accounts are next to the layout file. `connectedLock` and `choices` are the
    /// helper's: see connected.py and choices.py in host/sidebox_host/.
    init(root: URL, layout: URL, connectedLock: URL, choices: URL, forDevelopment: Bool) {
        self.root = root
        // Absolute, to compare it with the URLs from WebKit. A bundle gives relative ones
        page = root.appending(path: "configurator/index.html").absoluteURL
        file = LayoutFile(layout, root: root, forDevelopment: forDevelopment)
        images = Images(folder: layout.deletingLastPathComponent().appending(path: "images"))
        spotify = Spotify(file: layout.deletingLastPathComponent().appending(path: "spotify.json"))
        self.connectedLock = connectedLock
        firmware = forDevelopment ? nil : Firmware(root: root)
        self.choices = choices

        let configuration = WKWebViewConfiguration()
        // "Inspect Element" in the context menu. There is no official setting for it
        configuration.preferences.setValue(forDevelopment, forKey: "developerExtrasEnabled")
        view = PageView(hasMenu: forDevelopment, configuration: configuration)
        super.init()
        seen = current()

        for call in Call.allCases {
            configuration.userContentController.addScriptMessageHandler(
                self, contentWorld: .page, name: call.rawValue)
        }
        configuration.userContentController.add(self, name: "show")
        view.navigationDelegate = self
        view.uiDelegate = self
        passOnLook()
        load()
        // Polling, since it catches everything: a file can be replaced, deleted, or in a folder that
        // doesn't exist yet. It costs next to nothing: the layout file is only read if its date is
        // new, and the choices and the account are small (~100KB).
        let timer = Timer(timeInterval: Self.pollSeconds, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.poll() }
        }
        timer.tolerance = Self.pollSeconds / 5
        RunLoop.main.add(timer, forMode: .common)  // also while a menu is open
    }

    func load() {
        view.alphaValue = 0  // until it's drawn. WebKit shows a white page first, also in dark mode
        view.loadFileURL(page, allowingReadAccessTo: root)
    }

    func run(_ command: Command) {
        view.evaluateJavaScript("window.sidebox?.oncommand?.('\(command.rawValue)')")
    }

    /// To the page as it is now, and to the next one: it's there before that one is drawn.
    private func passOnLook() {
        let json = String(decoding: try! JSONEncoder().encode(look), as: UTF8.self)
        let scripts = view.configuration.userContentController
        scripts.removeAllUserScripts()
        scripts.addUserScript(
            WKUserScript(
                source: "\(Self.bridge)\nwindow.sidebox.look = \(json);",
                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        view.evaluateJavaScript(
            "if (window.sidebox) { sidebox.look = \(json); sidebox.onlook?.(); }")
    }

    /// Wait for saves that are still on their way.
    func finish() {
        file.finish()
    }

    private func current() -> Seen {
        // There is none until the helper has run
        let content = (try? Data(contentsOf: choices)) ?? Data()
        let offered = try? JSONSerialization.jsonObject(with: content) as? NSDictionary
        return Seen(
            version: file.version, choices: offered ?? [:], connection: connection,
            spotify: spotify.account)
    }

    private func poll() {
        let now = current()
        if now != seen {
            seen = now
            changed()
        }
        guard firmware != nil else { return }  // Sidebox Dev can't set one up
        setup.devices = .current()
        if now.connection?.firmware != nil { setup.finish() }
    }

    private func changed() {
        view.evaluateJavaScript("window.sidebox?.onchange?.()")
    }
}

extension Editor: WKScriptMessageHandlerWithReply {
    func userContentController(
        _: WKUserContentController, didReceive message: WKScriptMessage
    ) async -> (Any?, String?) {
        guard let call = Call(rawValue: message.name) else {
            return (nil, "The app has no “\(message.name)”")
        }
        do {
            return (try await answer(call, message.body as? String ?? ""), nil)
        } catch {
            return (nil, error.localizedDescription)
        }
    }

    private func answer(_ call: Call, _ body: String) async throws -> Any {
        switch call {
        case .startHelper:
            await startHelper?()
            return true
        case .updateFirmware:
            await updateFirmware?()
            return true
        case .installFirmware:
            await installFirmware?(body)
            return true
        case .openLoginItems:
            openLoginItems?()
            return true
        case .save:
            try await file.save(body)
            return true
        case .saveImage:
            guard let png = Data(base64Encoded: body) else {
                throw CocoaError(.fileReadCorruptFile)
            }
            return try images.save(png)
        case .image:
            return images.read(body)?.base64EncodedString() ?? NSNull()
        case .connectSpotify:
            try await spotify.connect(clientId: body, in: view.window)
            poll()  // or get() would still have the old account
            return true
        case .disconnectSpotify:
            try spotify.disconnect()
            poll()
            return true
        case .open:
            // Only web pages: a file could be an app
            guard let url = URL(string: body), url.scheme == "https" else {
                throw URLError(.unsupportedURL)
            }
            NSWorkspace.shared.open(url)
            return true
        case .get:
            let content = try await file.read()
            // Not what's true right now: if that's newer than the last poll, and changes back before
            // the next one, the page would never hear about it
            return [
                "file": content, "choices": seen.choices, "connected": seen.connection != nil,
                "helper": helper.forPage, "firmware": firmwareForPage,
                "setup": firmware == nil ? NSNull() : setup.forPage,
                "accounts": seen.spotify.map { ["spotify": $0.forPage] } ?? [:],
            ]
        }
    }
}

extension Editor: WKUIDelegate {
    /// A web view has no dialog of its own to choose a file.
    func webView(
        _: WKWebView, runOpenPanelWith _: WKOpenPanelParameters, initiatedByFrame _: WKFrameInfo
    ) async -> [URL]? {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image]
        return await panel.begin() == .OK ? panel.urls : nil
    }
}

extension Editor: WKScriptMessageHandler {
    func userContentController(
        _: WKUserContentController, didReceive message: WKScriptMessage
    ) {
        guard let state = message.body as? [String: Any],
            let status = state["status"] as? String, let commands = state["commands"] as? [String]
        else { return }
        let new = Shown(status: status, commands: Set(commands.compactMap(Command.init)))
        guard new != shown else { return }
        shown = new
        onShow?(new)
    }
}

extension Editor: WKNavigationDelegate {
    /// Only the page itself, e.g. not a file that was dropped onto it.
    func webView(
        _: WKWebView, decidePolicyFor action: WKNavigationAction
    ) async -> WKNavigationActionPolicy {
        action.request.url == page ? .allow : .cancel
    }

    /// Show the page once it's drawn: the second frame only starts when the first one is done.
    func webView(_: WKWebView, didFinish _: WKNavigation!) {
        let frame = "await new Promise((done) => requestAnimationFrame(done));"
        Task {
            _ = try? await view.callAsyncJavaScript(frame + frame, contentWorld: .page)
            view.alphaValue = 1
        }
    }

    func webView(
        _: WKWebView, didFailProvisionalNavigation _: WKNavigation!, withError error: Error
    ) {
        let alert = NSAlert()
        alert.messageText = "The editor can’t be opened"
        alert.informativeText =
            "\(error.localizedDescription)\n\n\(page.path)\n\nBuild the app again if the repo moved."
        alert.runModal()
    }

    func webViewWebContentProcessDidTerminate(_: WKWebView) {
        load()
    }
}

private final class PageView: WKWebView {
    private let hasMenu: Bool

    init(hasMenu: Bool, configuration: WKWebViewConfiguration) {
        self.hasMenu = hasMenu
        super.init(frame: .zero, configuration: configuration)
    }

    required init?(coder _: NSCoder) { fatalError("not in a nib") }

    /// Except for "Inspect Element", it's only good for "Reload".
    override func willOpenMenu(_ menu: NSMenu, with _: NSEvent) {
        if !hasMenu { menu.removeAllItems() }
    }

    /// Also tells the page itself: WebKit doesn't say when the fingers are lifted. That can't be a call
    /// next to WebKit's own events, since it could overtake them.
    override func scrollWheel(with event: NSEvent) {
        super.scrollWheel(with: event)
        guard event.momentumPhase.isEmpty, let phase = Self.name(of: event.phase) else { return }
        let point = convert(event.locationInWindow, from: nil)
        let scale = event.hasPreciseScrollingDeltas ? 1 : Self.pixelsPerLine
        evaluateJavaScript(
            """
            window.sidebox?.onscroll?.({
              phase: '\(phase)', x: \(point.x), y: \(point.y), time: \(event.timestamp * 1000),
              dx: \(-event.scrollingDeltaX * scale), dy: \(-event.scrollingDeltaY * scale),
            })
            """)
    }

    private static let pixelsPerLine = 40.0  // of a mouse wheel, as in WebKit

    /// Nothing for fingers that only rest on the trackpad.
    private static func name(of phase: NSEvent.Phase) -> String? {
        switch phase {
        case []: "wheel"
        case .began: "start"
        case .changed: "move"
        case .ended: "end"
        case .cancelled: "cancel"
        default: nil
        }
    }
}
