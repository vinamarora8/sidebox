import AppKit

/// Moves the window, like a title bar does. It's over the part of the page that's under the title bar:
/// around the window's buttons, the page would get the clicks otherwise.
class DragArea: NSView {
    // With true, macOS wants to do it by itself. But it doesn't, in a window that only moves by its
    // title bar
    override var mouseDownCanMoveWindow: Bool { false }

    /// Also with another window in front, like a title bar.
    override func acceptsFirstMouse(for _: NSEvent?) -> Bool { true }

    override func mouseDown(with event: NSEvent) {
        guard event.clickCount == 2 else {
            window?.performDrag(with: event)
            return
        }
        // "Double-click a window's title bar to" in System Settings
        switch UserDefaults.standard.string(forKey: "AppleActionOnDoubleClick") {
        case "Minimize": window?.performMiniaturize(nil)
        case "None": break
        default: window?.performZoom(nil)
        }
    }
}

/// Empty room in the title bar from the window's buttons up to `end`, where the page's left sidebar ends.
///
/// Where it starts is up to macOS: right after the buttons, or almost at the edge of the window if they
/// aren't there (fullscreen). So its width depends on that.
final class RoomAfterButtons: DragArea {
    private let end: Double

    init(end: Double) {
        self.end = end
        super.init(frame: NSRect(x: 0, y: 0, width: end, height: 0))
    }

    required init?(coder _: NSCoder) { nil }

    /// The title bar wraps it in a view of its own, and moves that one.
    override func viewDidMoveToSuperview() {
        NotificationCenter.default.removeObserver(self)
        guard let superview else { return }
        superview.postsFrameChangedNotifications = true
        NotificationCenter.default.addObserver(
            self, selector: #selector(fit), name: NSView.frameDidChangeNotification,
            object: superview)
        fit()
    }

    @objc private func fit() {
        guard let superview else { return }
        let width = max(0, end - superview.convert(superview.bounds, to: nil).minX)
        if width != frame.width { setFrameSize(NSSize(width: width, height: frame.height)) }
    }
}
