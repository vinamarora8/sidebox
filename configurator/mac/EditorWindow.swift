import AppKit

/// The window: the page, with its commands in the toolbar and its status under the title.
///
/// The page goes up to the top, under the title bar, and draws everything that macOS doesn't: also the
/// two sidebars.
final class EditorWindow: NSWindow {
    let commands: Commands
    private let editor: Editor
    private var titleBarObservation: NSKeyValueObservation?

    init(_ editor: Editor, title: String) {
        self.editor = editor
        commands = Commands(of: editor)
        super.init(
            contentRect: NSRect(x: 0, y: 0, width: 1258, height: 878),
            styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
            backing: .buffered, defer: false)
        isReleasedWhenClosed = false
        self.title = title
        subtitle = " "  // until the page says something, so that the title doesn't jump then
        toolbar = commands.toolbar
        toolbarStyle = .unified
        titlebarAppearsTransparent = true  // or WebKit moves the page down, to below it
        contentView = makeContent()
        keepFree(RoomAfterButtons(end: editor.look.left), at: .leading)
        keepFree(
            DragArea(frame: NSRect(x: 0, y: 0, width: editor.look.right, height: 0)), at: .trailing)
        initialFirstResponder = editor.view
        contentMinSize = NSSize(width: 860, height: 466)
        editor.onShow = { [weak self] in self?.show($0) }
        keepLookUpToDate()
    }

    /// The page, and over its top what moves the window.
    private func makeContent() -> NSView {
        let content = NSView()
        let dragArea = DragArea()
        for view in [editor.view, dragArea] {
            view.translatesAutoresizingMaskIntoConstraints = false
            content.addSubview(view)
            NSLayoutConstraint.activate([
                view.topAnchor.constraint(equalTo: content.topAnchor),
                view.leadingAnchor.constraint(equalTo: content.leadingAnchor),
                view.trailingAnchor.constraint(equalTo: content.trailingAnchor),
            ])
        }
        NSLayoutConstraint.activate([
            editor.view.bottomAnchor.constraint(equalTo: content.bottomAnchor),
            dragArea.bottomAnchor.constraint(equalTo: content.safeAreaLayoutGuide.topAnchor),
        ])
        return content
    }

    /// Room in the title bar, over one of the sidebars. The title and the toolbar only get what's in
    /// between.
    private func keepFree(_ room: DragArea, at side: NSLayoutConstraint.Attribute) {
        let controller = NSTitlebarAccessoryViewController()
        controller.layoutAttribute = side
        controller.view = room
        addTitlebarAccessoryViewController(controller)
    }

    private func keepLookUpToDate() {
        // The title bar can also hide (fullscreen)
        titleBarObservation = observe(\.contentLayoutRect, options: .initial) { window, _ in
            MainActor.assumeIsolated {
                window.editor.look.titleBar = window.frame.height - window.contentLayoutRect.maxY
            }
        }
        NotificationCenter.default.addObserver(
            self, selector: #selector(updateColors),
            name: NSColor.systemColorsDidChangeNotification, object: nil)
        NSWorkspace.shared.notificationCenter.addObserver(
            self, selector: #selector(updateColors),
            name: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil)
    }

    @objc private func updateColors() {
        editor.look.colors = Look.Colors()
    }

    override func becomeMain() {
        super.becomeMain()
        editor.look.active = true
    }

    override func resignMain() {
        super.resignMain()
        editor.look.active = false
    }

    private func show(_ state: Editor.Shown) {
        commands.toolbar.validateVisibleItems()  // by itself, it only does after a click or a key
        guard state.status != subtitle else { return }
        subtitle = state.status
        // Screen readers don't say by themselves that a subtitle is another one now
        NSAccessibility.post(
            element: self, notification: .announcementRequested,
            userInfo: [
                .announcement: state.status,
                .priority: NSAccessibilityPriorityLevel.medium.rawValue,
            ])
    }
}
