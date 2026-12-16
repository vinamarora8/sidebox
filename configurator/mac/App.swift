import AppKit

/// The Mac app: the editor page in a window.
///
/// build.sh makes two apps out of this. "Sidebox" has the page inside. "Sidebox Dev" has the path of
/// the repo in its Info.plist instead, and reads the page from there.
@main
@MainActor
final class App: NSObject, NSApplicationDelegate {
    private static let support = URL.applicationSupportDirectory.appending(path: "sidebox")

    private let name = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String ?? ""
    private let repo = Bundle.main.object(forInfoDictionaryKey: "SideboxRepo") as? String
    private var editor: Editor!
    private var window: NSWindow!

    static func main() {
        let app = App()
        NSApplication.shared.delegate = app
        NSApplication.shared.run()
    }

    func applicationDidFinishLaunching(_: Notification) {
        // Set it with `open -a "Sidebox Dev" --args -layout FILE`
        let layout =
            UserDefaults.standard.string(forKey: "layout").map { URL(filePath: $0) }
            ?? Self.support.appending(path: repo == nil ? "layout.json" : "layout-dev.json")
        editor = Editor(
            root: repo.map { URL(filePath: $0) } ?? Bundle.main.resourceURL!,
            layout: layout,
            connectedLock: Self.support.appending(path: "connected.lock"),
            choices: Self.support.appending(path: "choices.json"),
            forDevelopment: repo != nil)
        NSApp.mainMenu = makeMenu()
        window = makeWindow()
        if repo != nil {
            window.subtitle = (layout.path as NSString).abbreviatingWithTildeInPath
        }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_: NSApplication) -> Bool { true }

    func applicationWillTerminate(_: Notification) {
        editor.finish()
    }

    private func makeWindow() -> NSWindow {
        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1250, height: 872),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.title = name
        window.contentView = editor.view
        window.initialFirstResponder = editor.view
        window.contentMinSize = NSSize(width: 852, height: 460)
        window.center()
        window.setFrameAutosaveName("editor")
        return window
    }

    // No Edit menu: undo is the page's own, and it handles Cmd-Z itself
    private func makeMenu() -> NSMenu {
        let app = NSMenu()
        app.addItem(
            withTitle: "About \(name)",
            action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(
            withTitle: "Hide \(name)", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h"
        )
        app.addItem(
            withTitle: "Quit \(name)", action: #selector(NSApplication.terminate(_:)),
            keyEquivalent: "q")

        let view = NSMenu(title: "View")
        view.addItem(withTitle: "Reload", action: #selector(reload), keyEquivalent: "r")

        let window = NSMenu(title: "Window")
        window.addItem(
            withTitle: "Minimize", action: #selector(NSWindow.performMiniaturize(_:)),
            keyEquivalent: "m")
        window.addItem(
            withTitle: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")

        let bar = NSMenu()
        for menu in repo == nil ? [app, window] : [app, view, window] {
            bar.addItem(withTitle: menu.title, action: nil, keyEquivalent: "").submenu = menu
        }
        return bar
    }

    @objc private func reload() {
        editor.load()
    }
}
