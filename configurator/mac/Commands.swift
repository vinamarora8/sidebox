import AppKit

/// The page's commands, in the toolbar and in the menus. The page does them, and says which ones are
/// possible right now.
@MainActor
final class Commands: NSObject {
    let toolbar = NSToolbar(identifier: "editor")
    let menu = NSMenu(title: "Edit")
    /// For the app's own menu, which is where every Mac app has it.
    private(set) lazy var preferencesItem = makeItem(.preferences, key: ",")
    /// For the same menu. It's rarely needed, but then also when the board is frozen or unplugged.
    private(set) lazy var installItem = makeItem(.install)

    private static let preferences = NSToolbarItem.Identifier("preferences")
    private static let undo = NSToolbarItem.Identifier("undo")
    private static let reset = NSToolbarItem.Identifier("reset")
    private static let items = [.flexibleSpace, preferences, .space, undo, reset]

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
        menu.addItem(makeItem(.undo, key: "z"))
        menu.addItem(.separator())
        // For the page's text fields, e.g. to paste a Client ID: a key like Cmd-V only gets to one
        // through the menu. Without a target, they go to whatever has the focus.
        let text = [
            ("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"),
            ("Paste", #selector(NSText.paste(_:)), "v"),
            ("Select All", #selector(NSText.selectAll(_:)), "a"),
        ]
        for (title, action, key) in text {
            menu.addItem(withTitle: title, action: action, keyEquivalent: key)
        }
        menu.addItem(.separator())
        menu.addItem(makeItem(.reset))  // no shortcut, so that it doesn't happen by accident
    }

    private func makeItem(_ command: Editor.Command, key: String = "") -> NSMenuItem {
        let item = NSMenuItem(
            title: command.title, action: #selector(Target.run), keyEquivalent: key)
        item.target = targets[command]
        return item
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
        case Self.preferences: return makeButton(.preferences, symbol: "gearshape")
        case Self.undo: return makeButton(.undo, symbol: "arrow.uturn.backward")
        case Self.reset:
            // A word, since every symbol for this looks like undo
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
        case .preferences: "Settings…"
        case .install: "Install or Reinstall Firmware…"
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
