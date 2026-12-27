import Foundation

/// Only a held lock tells us anything, also after a crash. See host/sidebox_host/connected.py.
struct Connection: Equatable {
    let pid: pid_t
    let firmware: String?  // nil until the board answers, "-" for firmware from before hashes

    var hash: String? { firmware == "-" ? nil : firmware }

    /// The helper leaves the last board's hash in there.
    static func wasThere(_ lockFile: URL) -> Bool {
        (try? Data(contentsOf: lockFile))?.isEmpty == false
    }

    static func read(_ lockFile: URL) -> Connection? {
        guard let file = try? FileHandle(forReadingFrom: lockFile) else { return nil }
        defer { try? file.close() }
        // Only ask who would be in the way of a lock, without taking one
        var lock = flock()
        lock.l_type = Int16(F_WRLCK)
        lock.l_whence = Int16(SEEK_SET)
        guard fcntl(file.fileDescriptor, F_GETLK, &lock) == 0, lock.l_type != Int16(F_UNLCK)
        else { return nil }
        let data = (try? file.readToEnd()) ?? Data()
        return Connection(
            pid: lock.l_pid, firmware: data.isEmpty ? nil : String(data: data, encoding: .utf8))
    }
}
