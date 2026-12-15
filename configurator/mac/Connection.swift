import Foundation

/// Whether the helper is connected to the sidebox. It holds a lock on a file for as long as it is:
/// see host/sidebox_host/connected.py.
struct Connection {
    let lockFile: URL

    var isUp: Bool {
        let file = open(lockFile.path, O_RDONLY)
        guard file >= 0 else { return false }
        defer { close(file) }
        // Only ask who would be in the way of a lock, without taking one
        var lock = flock()
        lock.l_type = Int16(F_WRLCK)
        lock.l_whence = Int16(SEEK_SET)
        return fcntl(file, F_GETLK, &lock) == 0 && lock.l_type != Int16(F_UNLCK)
    }
}
