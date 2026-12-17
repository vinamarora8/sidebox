import AppKit

/// The window: the page, with its commands in the toolbar and its status under the title.
final class EditorWindow: NSWindow {
    let commands: Commands

    init(_ editor: Editor, title: String) {
        commands = Commands(of: editor)
        super.init(
            contentRect: NSRect(x: 0, y: 0, width: 1250, height: 826),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered, defer: false)
        isReleasedWhenClosed = false
        self.title = title
        subtitle = " "  // until the page says something, so that the title doesn't jump then
        toolbar = commands.toolbar
        toolbarStyle = .unified
        contentView = editor.view
        initialFirstResponder = editor.view
        contentMinSize = NSSize(width: 852, height: 414)
        editor.onShow = { [weak self] in self?.show($0) }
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
