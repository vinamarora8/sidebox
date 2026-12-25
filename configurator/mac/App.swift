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
    private var triedHelper = false
    private static let installed = "installedFirmware"  // on a board that hasn't connected yet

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
        let lock = Self.support.appending(path: "connected.lock")
        editor = Editor(
            root: login.root,
            layout: layout,
            connectedLock: lock,
            choices: Self.support.appending(path: "choices.json"),
            forDevelopment: repo != nil)
        if editor.firmware != nil {
            // To try it with a sidebox that this Mac knows: `open -a Sidebox --args -firstLaunch YES`
            editor.setup.isFirst =
                UserDefaults.standard.bool(forKey: "firstLaunch") || !Connection.wasThere(lock)
            editor.setup.isInstalled =
                editor.setup.isFirst && UserDefaults.standard.bool(forKey: Self.installed)
        }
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
        editor.installFirmware = { [weak self] in await self?.manage(.install($0)) }
        editor.openLoginItems = { SMAppService.openSystemSettingsLoginItems() }
        Task {
            // A new user first gets to set up the board
            if editor.setup.isFirst { await refreshHelper() } else { await manage(.launch) }
            while true {
                await offerUpdate()
                try? await Task.sleep(for: .seconds(1))
                await refreshHelper()
                await setUpHelper()
            }
        }
    }

    private func refreshHelper() async {
        editor.helper = await login.current
    }

    /// While setting up a board, or after reinstalling. Once it has our firmware, it needs the helper.
    private func setUpHelper() async {
        guard !busy, !quitting else { return }
        guard editor.setup.isFirst || editor.setup.isInstalled else {
            UserDefaults.standard.removeObject(forKey: Self.installed)
            return
        }
        let isOff = await login.isOff
        if editor.setup.helperOff, !isOff { triedHelper = false }  // it's allowed now
        editor.setup.helperOff = isOff
        guard !triedHelper, editor.setup.devices.sidebox || editor.setup.isInstalled else { return }
        triedHelper = true
        await manage(.setUp)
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

    private enum Operation: Equatable {
        case launch, setUp, start, uninstall, update
        case install(String)  // the port
    }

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
            case .setUp: try await login.setUp()
            case .update: try await updateFirmware()
            case .install(let port): await installFirmware(port)
            case .start: try await login.start()
            case .uninstall: try await login.uninstall()
            }
            switch operation {
            case .update, .install: break
            default: defaults.removeObject(forKey: warned)
            }
            if operation == .uninstall { quitting = true }
        } catch HelperError.approval {
            if operation == .setUp {
                editor.setup.helperOff = true  // the page says what to do
            } else if operation != .launch || !defaults.bool(forKey: warned) {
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

    private func installFirmware(_ port: String) async {
        guard let firmware = editor.firmware else { return }
        remember(installed: false)
        triedHelper = false
        editor.setup.failure = nil
        editor.setup.installing = .init()
        defer { editor.setup.installing = nil }
        do {
            let failure = try await firmware.install(port: port) {
                self.editor.setup.installing = .init(percent: $0)
            }
            if let failure {
                editor.setup.failure = .init(port: port, event: failure)
            } else {
                remember(installed: true)
            }
        } catch {
            editor.setup.failure = .init(
                port: port, event: .init(error: error.localizedDescription))
        }
    }

    /// Also when Sidebox is opened again, in case the user leaves before the board connects.
    private func remember(installed: Bool) {
        editor.setup.isInstalled = installed
        UserDefaults.standard.set(installed, forKey: Self.installed)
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
            app.addItem(self.window.commands.installItem)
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
