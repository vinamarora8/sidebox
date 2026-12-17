import AppKit
import ServiceManagement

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
    private var window: EditorWindow!

    private lazy var login = LoginItem(
        root: repo.map { URL(filePath: $0) } ?? Bundle.main.resourceURL!,
        forDevelopment: repo != nil)
    private var busy = false
    private var quitting = false
    private var asked = false

    static func main() {
        let app = App()
        if CommandLine.arguments.dropFirst() == ["--start-helper"], app.repo == nil {
            let login = app.login
            Task.detached {
                do {
                    try await login.start()
                    exit(0)
                } catch {
                    FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
                    if case HelperError.approval = error { exit(EX_NOPERM) }
                    exit(1)
                }
            }
            dispatchMain()
        }
        NSApplication.shared.delegate = app
        NSApplication.shared.run()
    }

    func applicationDidFinishLaunching(_: Notification) {
        // Set it with `open -a "Sidebox Dev" --args -layout FILE`
        let layout =
            UserDefaults.standard.string(forKey: "layout").map { URL(filePath: $0) }
            ?? Self.support.appending(path: repo == nil ? "layout.json" : "layout-dev.json")
        editor = Editor(
            root: login.root,
            layout: layout,
            connectedLock: Self.support.appending(path: "connected.lock"),
            choices: Self.support.appending(path: "choices.json"),
            forDevelopment: repo != nil)
        window = EditorWindow(editor, title: name)
        window.center()
        window.setFrameAutosaveName("editor")
        if repo != nil {
            window.representedURL = layout  // Cmd-click the title to see where it is
        }
        NSApp.mainMenu = makeMenu()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate()
        editor.startHelper = { [weak self] in await self?.manage(.start) }
        editor.updateFirmware = { [weak self] in await self?.manage(.update) }
        Task {
            await manage(.launch)
            while true {
                await offerUpdate()
                try? await Task.sleep(for: .seconds(1))
                await refreshHelper()
            }
        }
    }

    private func refreshHelper() async {
        editor.helper = await login.current
    }

    private func offerUpdate() async {
        guard !busy, !quitting, NSApp.modalWindow == nil, window.attachedSheet == nil,
            editor.firmware?.shouldAsk(editor.connection, helper: editor.helper, asked: asked)
                == true
        else { return }
        asked = true
        let alert = NSAlert()
        alert.messageText = "Update the sidebox’s firmware?"
        alert.informativeText =
            "The sidebox will restart. Keep it plugged in until the update is done (about 25 seconds)."
        alert.addButton(withTitle: "Update")
        alert.addButton(withTitle: "Later")
        if alert.runModal() == .alertFirstButtonReturn {
            await manage(.update)
        }
    }

    private enum Operation { case launch, start, uninstall, update }

    private func manage(_ operation: Operation) async {
        guard !busy, !quitting else { return }
        busy = true
        let defaults = UserDefaults.standard
        let warned = "showedHelperApproval"
        do {
            switch operation {
            case .launch:
                await refreshHelper()  // or the page says "stopped" until the launch is done
                try await login.launch()
            case .update: try await updateFirmware()
            case .start: try await login.start()
            case .uninstall: try await login.uninstall()
            }
            if operation != .update { defaults.removeObject(forKey: warned) }
            if operation == .uninstall { quitting = true }
        } catch HelperError.approval {
            if operation != .launch || !defaults.bool(forKey: warned) {
                defaults.set(true, forKey: warned)
                showApproval()
            }
        } catch {
            let alert = NSAlert()
            switch operation {
            case .update: alert.messageText = "Couldn’t update the sidebox’s firmware"
            case .uninstall: alert.messageText = "Couldn’t uninstall the helper"
            default: alert.messageText = "Couldn’t start the helper"
            }
            alert.informativeText = error.localizedDescription
            alert.runModal()
        }
        await refreshHelper()
        editor.progress = nil
        busy = false
        if quitting { NSApp.terminate(nil) }
    }

    private func updateFirmware() async throws {
        guard let firmware = editor.firmware, firmware.available(editor.connection) == true else {
            return
        }
        asked = true  // also after a manual update that failed
        editor.progress = "Preparing firmware update…"
        let reason = try await firmware.update { self.editor.progress = $0 }
        if let reason { throw HelperError.failed(reason) }
    }

    private func showApproval() {
        let alert = NSAlert()
        alert.messageText = "Sidebox’s helper is turned off"
        alert.informativeText = HelperError.approval.localizedDescription
        alert.addButton(withTitle: "Open Login Items")
        alert.addButton(withTitle: "Cancel")
        if alert.runModal() == .alertFirstButtonReturn {
            SMAppService.openSystemSettingsLoginItems()
        }
    }

    @objc private func uninstall() {
        guard !busy else { return }
        let alert = NSAlert()
        alert.messageText = "Uninstall Sidebox’s helper?"
        alert.informativeText =
            "Sidebox will quit. Opening Sidebox again installs the helper again."
        alert.addButton(withTitle: "Uninstall").hasDestructiveAction = true
        alert.addButton(withTitle: "Cancel")
        if alert.runModal() == .alertFirstButtonReturn {
            Task { await manage(.uninstall) }
        }
    }

    func applicationShouldTerminate(_: NSApplication) -> NSApplication.TerminateReply {
        // Don't quit between unregister and register, or while the updater has the helper stopped.
        if !busy { return .terminateNow }
        quitting = true
        return .terminateCancel
    }

    func applicationShouldTerminateAfterLastWindowClosed(_: NSApplication) -> Bool { true }

    func applicationWillTerminate(_: Notification) {
        editor.finish()
    }

    private func makeMenu() -> NSMenu {
        let app = NSMenu()
        app.addItem(
            withTitle: "About \(name)",
            action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(self.window.commands.preferencesItem)
        if repo == nil {
            app.addItem(
                withTitle: "Uninstall Helper…", action: #selector(uninstall), keyEquivalent: ""
            ).target = self
        }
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
        for menu in [app, self.window.commands.menu] + (repo == nil ? [] : [view]) + [window] {
            bar.addItem(withTitle: menu.title, action: nil, keyEquivalent: "").submenu = menu
        }
        return bar
    }

    @objc private func reload() {
        editor.load()
    }
}
