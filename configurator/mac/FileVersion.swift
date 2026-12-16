import Foundation

extension URL {
    /// Different after every change to the file. Also if another file took its place, which is how
    /// many editors save. Empty without a file.
    var fileVersion: [Int] {
        var info = stat()
        guard stat(path, &info) == 0 else { return [] }
        return [Int(info.st_ino), info.st_ctimespec.tv_sec, info.st_ctimespec.tv_nsec]
    }
}
