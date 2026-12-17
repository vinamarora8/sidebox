import Foundation

/// The layout file. What may be in it is up to the helper's Python code: see
/// host/sidebox_host/layout_file.py.
final class LayoutFile: Sendable {
    private let url: URL
    private let root: URL  // has host/, like the repo
    private let pythonURL: URL
    private let queue = DispatchQueue(label: "layout file")  // one thing at a time, in order

    init(_ url: URL, root: URL, forDevelopment: Bool) {
        self.url = url
        self.root = root
        pythonURL =
            forDevelopment
            ? URL(filePath: "/usr/bin/python3") : root.appending(path: "python/bin/python3")
    }

    /// The layout and the default one as JSON, or what's wrong with the file.
    func read() async throws -> String {
        try await python("read")
    }

    func save(_ layout: String) async throws {
        _ = try await python("save", input: layout)
    }

    /// Wait for saves that are still on their way.
    func finish() {
        queue.sync {}
    }

    /// Different after every change. Also if another file took its place, which is how many editors
    /// save. Empty without a file.
    var version: [Int] {
        var info = stat()
        guard stat(url.path, &info) == 0 else { return [] }
        return [Int(info.st_ino), info.st_ctimespec.tv_sec, info.st_ctimespec.tv_nsec]
    }

    private func python(_ command: String, input: String = "") async throws -> String {
        try await withCheckedThrowingContinuation { done in
            queue.async { done.resume(with: Result { try self.runPython(command, input: input) }) }
        }
    }

    private func runPython(_ command: String, input: String) throws -> String {
        let python = Process()
        // Only our own code, whatever else is installed for it
        // (-E -s -S), and no .pyc files (-B): they would break the app's signature.
        python.executableURL = pythonURL
        python.arguments =
            ["-E", "-s", "-S", "-B", "-m", "sidebox_host.layout_file", command, url.path]
        python.currentDirectoryURL = root.appending(path: "host")
        let (stdin, stdout, stderr) = (Pipe(), Pipe(), Pipe())
        python.standardInput = stdin
        python.standardOutput = stdout
        python.standardError = stderr
        try python.run()

        let writer = stdin.fileHandleForWriting
        // If Python has already failed, writing to it should too, instead of ending the app
        _ = fcntl(writer.fileDescriptor, F_SETNOSIGPIPE, 1)
        try? writer.write(contentsOf: Data(input.utf8))
        try? writer.close()
        let output = try stdout.fileHandleForReading.readToEnd() ?? Data()
        let errors = try stderr.fileHandleForReading.readToEnd() ?? Data()
        python.waitUntilExit()
        guard python.terminationStatus == 0 else {
            let reason = String(decoding: errors, as: UTF8.self).split(separator: "\n").last
            throw LayoutFileError(reason: reason.map(String.init) ?? "Python didn’t run")
        }
        return String(decoding: output, as: UTF8.self)
    }
}

struct LayoutFileError: LocalizedError {
    let reason: String
    var errorDescription: String? { reason }
}
