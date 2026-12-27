import Foundation
import ServiceManagement

/// Which job is loaded in this login session. launchd keeps its arguments even while restarting it.
enum Helper: Equatable, Sendable {
    case stopped
    case sidebox(String, pid: pid_t? = nil)  // the digest from pack.py and who runs it
    case dev(String)  // the checkout

    static let label = "local.sidebox.host"

    static func current() -> Helper {
        if let job = sideboxJob(label + ".dev") {
            let arguments = job["ProgramArguments"] as? [String] ?? []
            let host = arguments.dropLast().last ?? ""
            return .dev((host as NSString).deletingLastPathComponent)
        }
        guard let job = sideboxJob(label) else { return .stopped }
        return .sidebox(
            (job["ProgramArguments"] as? [String])?.last ?? "", pid: job["PID"] as? pid_t)
    }

    var forPage: [String: String] {
        switch self {
        case .stopped: ["kind": "stopped"]
        case .sidebox: ["kind": "sidebox"]
        case .dev(let path): ["kind": "dev", "checkout": path]
        }
    }

    enum Action { case leave, install, replace, askForApproval }

    func onLaunch(status: SMAppService.Status, build: String) -> Action {
        if case .dev = self { return .leave }
        switch status {
        case .requiresApproval: return .askForApproval
        case .enabled:
            // bootout leaves the service enabled for next login. Don't interrupt a firmware update.
            if case .sidebox(let running, _) = self, running != build { return .replace }
            return .leave
        case .notRegistered, .notFound: return .install
        @unknown default: return .leave
        }
    }
}

enum HelperError: LocalizedError {
    case approval
    case failed(String)

    var errorDescription: String? {
        switch self {
        case .approval:
            "Allow Sidebox to run in the background in System Settings → General → Login Items."
        case .failed(let reason): reason
        }
    }
}

/// Only Sidebox has an agent. Sidebox Dev asks the installed copy to start its own.
actor LoginItem {
    let root: URL
    let forDevelopment: Bool

    init(root: URL, forDevelopment: Bool) {
        self.root = root
        self.forDevelopment = forDevelopment
    }

    var current: Helper { Helper.current() }

    private var plist: String { Helper.label + ".plist" }
    private var agent: SMAppService { .agent(plistName: plist) }

    func launch() async throws {
        guard !forDevelopment else { return }
        let file = root.appending(path: "../Library/LaunchAgents/\(plist)")
        let job =
            try PropertyListSerialization.propertyList(from: Data(contentsOf: file), format: nil)
            as? [String: Any]
        guard let build = (job?["ProgramArguments"] as? [String])?.last else {
            throw HelperError.failed("The helper’s version is missing. Build Sidebox again.")
        }
        let status = agent.status
        switch current.onLaunch(status: status, build: build) {
        case .leave: break
        case .askForApproval: throw HelperError.approval
        case .install: try register()
        case .replace: try await replace()
        }
    }

    /// For a new board, once it can use one. Not before that: macOS tells the user about it.
    func setUp() async throws {
        if case .stopped = current { try await start() } else { try await launch() }
    }

    /// The user has to allow it in System Settings.
    var isOff: Bool { !forDevelopment && agent.status == .requiresApproval }

    func start() async throws {
        if forDevelopment {
            try script("start")
            return
        }
        let status = agent.status
        if status == .requiresApproval { throw HelperError.approval }
        if case .dev = current { try script("stop") }
        if status == .enabled { try await replace() } else { try register() }
    }

    func uninstall() async throws {
        switch agent.status {
        case .notRegistered, .notFound: return
        default: try await agent.unregister()
        }
    }

    // register alone can leave launchd with the old program, even after bootout.
    private func replace() async throws {
        try await agent.unregister()
        try register()
    }

    private func register() throws {
        do {
            try agent.register()
        } catch {
            if agent.status == .requiresApproval { throw HelperError.approval }
            throw error
        }
        switch agent.status {
        case .enabled: break
        case .requiresApproval: throw HelperError.approval
        default:
            throw HelperError.failed("macOS didn’t enable the login item. Build Sidebox again.")
        }
    }

    private func script(_ command: String) throws {
        let process = Process()
        process.executableURL = root.appending(path: "host/login-item.sh")
        process.arguments = [command]
        let errors = Pipe()
        process.standardError = errors
        try process.run()
        let output = try errors.fileHandleForReading.readToEnd() ?? Data()
        process.waitUntilExit()
        if process.terminationStatus == EX_NOPERM { throw HelperError.approval }
        if process.terminationStatus != 0 {
            throw HelperError.failed(String(decoding: output, as: UTF8.self))
        }
    }
}
