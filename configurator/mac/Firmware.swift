import Foundation

/// The firmware packed by build.sh. Only the updater takes over the USB port from the helper.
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

    /// One line per phase or percentage, then the reason if it failed. Wait for the process even
    /// after the last line: it may still be starting the helper again.
    func update(progress: @MainActor @Sendable (String) -> Void) async throws -> String? {
        let python = Process()
        python.executableURL = root.appending(path: "python/bin/python3")
        python.arguments = ["-I", "-B", "-u", "-m", "sidebox_host.update", "--json"]
        let output = Pipe()
        python.standardOutput = output
        try python.run()
        var failure: String?
        do {
            defer { python.waitUntilExit() }
            for try await line in output.fileHandleForReading.bytes.lines {
                let event = try JSONDecoder().decode(Event.self, from: Data(line.utf8))
                if let error = event.error { failure = error }
                if let text = event.progress { await progress(text) }
            }
        }
        return python.terminationStatus == 0 ? nil : failure ?? "The updater stopped unexpectedly."
    }

    private struct Event: Decodable {
        let phase: String?
        let percent: Int?
        let error: String?

        var progress: String? {
            switch phase {
            case "sending": "Sending firmware (\(percent ?? 0)%)"
            case "restarting": "Restarting the sidebox…"
            case "checking": "Checking firmware…"
            default: nil
            }
        }
    }
}
