import Foundation

/// The firmware packed by build.sh, and the bundled programs that put it on the board. Only those open
/// its ports.
struct Firmware {
    private let root: URL
    let hash: String

    init?(root: URL) {
        guard
            let text = try? String(
                contentsOf: root.appending(path: "firmware/hash"), encoding: .utf8)
        else { return nil }
        self.root = root
        hash = text.trimmingCharacters(in: .newlines)
    }

    func available(_ connection: Connection?) -> Bool? {
        connection?.firmware.map { $0 != hash }
    }

    func shouldAsk(_ connection: Connection?, helper: Helper, asked: Bool) -> Bool {
        guard !asked, case .sidebox(_, let pid) = helper, let connection else { return false }
        return pid == connection.pid && available(connection) == true
    }

    /// Over USB OTG, from the firmware that's on the board. Returns the reason if it failed.
    func update(progress: @MainActor @Sendable (String) -> Void) async throws -> String? {
        try await run(["sidebox_host.update", "--json"]) { event in
            if let text = event.updating { progress(text) }
        }?.error
    }

    /// Over USB TO UART, onto any board. The percentage is nil until the board was checked. Returns
    /// what went wrong if it failed.
    func install(
        port: String, progress: @MainActor @Sendable (Int?) -> Void
    ) async throws -> Event? {
        try await run(["sidebox_host.flash", "--json", "--port", port]) { event in
            if event.phase != nil { progress(event.percent) }
        }
    }

    /// They print one line per phase or percentage, then the reason if it failed, which this returns.
    /// Wait for the process even after the last line: it may still be starting the helper again.
    private func run(
        _ module: [String], each: @MainActor @Sendable (Event) -> Void
    ) async throws -> Event? {
        let python = Process()
        python.executableURL = root.appending(path: "python/bin/python3")
        python.arguments = ["-I", "-B", "-u", "-m"] + module
        let output = Pipe()
        python.standardOutput = output
        try python.run()
        var failure: Event?
        do {
            defer { python.waitUntilExit() }
            for try await line in output.fileHandleForReading.bytes.lines {
                let event = try JSONDecoder().decode(Event.self, from: Data(line.utf8))
                if event.error != nil { failure = event }
                await each(event)
            }
        }
        if python.terminationStatus == 0 { return nil }
        return failure ?? Event(error: "The updater stopped unexpectedly.")
    }

    /// A line from update.py or flash.py. Only flash.py has the last three.
    struct Event: Decodable, Equatable, Sendable {
        var phase: String?
        var percent: Int?
        var error: String?
        var reason: String?
        var found: String?
        var details: String?

        fileprivate var updating: String? {
            switch phase {
            case "sending": "Sending firmware (\(percent ?? 0)%)"
            case "restarting": "Restarting the sidebox…"
            case "checking": "Checking firmware…"
            default: nil
            }
        }
    }
}
