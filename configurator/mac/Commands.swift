import AppKit

/// The page's commands, in the toolbar and in the Edit menu. The page does them, and says which ones
/// are possible right now.
@MainActor
final class Commands: NSObject {
    let toolbar = NSToolbar(identifier: "editor")
    let menu = NSMenu(title: "Edit")

    private static let rotate = NSToolbarItem.Identifier("rotate")
    private static let undo = NSToolbarItem.Identifier("undo")
    private static let reset = NSToolbarItem.Identifier("reset")
    private static let items = [.flexibleSpace, rotate, .space, undo, reset]

    private let targets: [Editor.Command: Target]

    init(of editor: Editor) {
        targets = Dictionary(
            uniqueKeysWithValues: Editor.Command.allCases.map { ($0, Target($0, editor)) })
        super.init()
        toolbar.delegate = self
        toolbar.displayMode = .iconOnly
        toolbar.allowsDisplayModeCustomization = false
        fillMenu()
    }

    private func fillMenu() {
        add(.undo, key: "z")
        menu.addItem(.separator())
        // No shortcuts: the sidebox restarts for these, so they shouldn't happen by accident
        add(.rotateCounterclockwise)
        add(.rotateClockwise)
        menu.addItem(.separator())
        add(.reset)
    }

    private func add(_ command: Editor.Command, key: String = "") {
        let item = menu.addItem(
            withTitle: command.title, action: #selector(Target.run), keyEquivalent: key)
        item.target = targets[command]
    }

    private func makeButton(_ command: Editor.Command, symbol: String? = nil) -> NSToolbarItem {
        let button = NSToolbarItem(itemIdentifier: .init(command.rawValue))
        button.label = command.title
        button.toolTip = command.title
        button.isBordered = true
        button.target = targets[command]
        button.action = #selector(Target.run)
        if let symbol {
            button.image = NSImage(
                systemSymbolName: symbol, accessibilityDescription: command.title)
        }
        return button
    }
}

extension Commands: NSToolbarDelegate {
    func toolbarAllowedItemIdentifiers(_: NSToolbar) -> [NSToolbarItem.Identifier] { Self.items }
    func toolbarDefaultItemIdentifiers(_: NSToolbar) -> [NSToolbarItem.Identifier] { Self.items }

    func toolbar(
        _: NSToolbar, itemForItemIdentifier id: NSToolbarItem.Identifier,
        willBeInsertedIntoToolbar _: Bool
    ) -> NSToolbarItem? {
        switch id {
        case Self.rotate:
            let group = NSToolbarItemGroup(itemIdentifier: id)
            group.label = "Rotate"
            group.subitems = [
                makeButton(.rotateCounterclockwise, symbol: "rotate.left"),
                makeButton(.rotateClockwise, symbol: "rotate.right"),
            ]
            return group
        case Self.undo: return makeButton(.undo, symbol: "arrow.uturn.backward")
        case Self.reset:
            // A word, since every symbol for this looks like undo or rotate
            let button = makeButton(.reset)
            button.title = "Reset"
            return button
        default: return nil
        }
    }
}

extension Editor.Command {
    fileprivate var title: String {
        switch self {
        case .rotateCounterclockwise: "Rotate Counterclockwise"
        case .rotateClockwise: "Rotate Clockwise"
        case .undo: "Undo"
        case .reset: "Reset to Default Layout"
        }
    }
}

/// What a button and a menu item do when they're clicked, and if they can be.
@MainActor
private final class Target: NSObject, NSMenuItemValidation, NSToolbarItemValidation {
    private let command: Editor.Command
    private let editor: Editor

    init(_ command: Editor.Command, _ editor: Editor) {
        self.command = command
        self.editor = editor
    }

    @objc func run() {
        editor.run(command)
    }

    private var isPossible: Bool { editor.shown.commands.contains(command) }

    /// Not with the panel to choose an image in front: Cmd-Z isn't about the layout there.
    func validateMenuItem(_: NSMenuItem) -> Bool {
        isPossible && !(NSApp.keyWindow is NSOpenPanel)
    }

    func validateToolbarItem(_: NSToolbarItem) -> Bool { isPossible }
}
