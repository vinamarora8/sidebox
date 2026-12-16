import CryptoKit
import Foundation

/// The user's own images: a folder that the helper reads too (host/sidebox_host/images.py).
///
/// An image is named after its contents, and never changed or deleted. So a name in the layout always
/// means the same image, also after an undo, and in a copy of the widget.
struct Images {
    let folder: URL

    /// Returns its name.
    func save(_ png: Data) throws -> String {
        let hash = SHA256.hash(data: png).prefix(8).map { String(format: "%02x", $0) }.joined()
        let name = "\(hash).png"
        let file = folder.appending(path: name)
        guard !FileManager.default.fileExists(atPath: file.path) else { return name }
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        try png.write(to: file, options: .atomic)
        return name
    }

    /// Nil if there's none with this name. It can be from a layout that was edited by hand, so it
    /// may be anything.
    func read(_ name: String) -> Data? {
        guard !name.contains("/") else { return nil }
        return try? Data(contentsOf: folder.appending(path: name))
    }
}
