// The Mac app's side of the page: its window, Editor and what's behind it, with the real page. The
// window is open, since it gets no clicks otherwise, but can't be seen. Everything is in a temporary
// folder, not where the helper looks.
//
// mac.sh compiles this together with configurator/mac/, and runs it with a built Sidebox.app as its
// argument. The page and the helper's code come from in there.

import WebKit

@main
@MainActor
enum Test {
    static let folder = URL.temporaryDirectory.appending(path: "sidebox-\(UUID().uuidString)")
    static let layout = folder.appending(path: "new folder/layout.json")
    static let lock = folder.appending(path: "connected.lock")
    static let choices = folder.appending(path: "choices.json")
    static let app = Bundle(path: CommandLine.arguments[1])!
    static var editor: Editor!
    static var window: EditorWindow!

    /// With AppKit's event loop, like the app. An async main() has one that ends, and the process with
    /// it, when macOS sends the window an event. That isn't even an error: the exit code is 0.
    static func main() {
        NSApplication.shared.setActivationPolicy(.prohibited)  // not in the Dock
        Task {
            do { try await testAll() } catch { check("no error", false, "\(error)") }
            exit(0)
        }
        NSApp.run()
    }

    static func testAll() async throws {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        editor = Editor(
            root: app.resourceURL!, layout: layout, connectedLock: lock, choices: choices,
            forDevelopment: false)
        helperDecisions()
        try await firmwareDecisions()
        editor.helper = .sidebox("current")
        window = EditorWindow(editor, title: "Sidebox")
        window.alphaValue = 0
        window.ignoresMouseEvents = true  // the user's: those from here don't come from the screen
        window.orderBack(nil)
        let appMenu = NSMenu()
        appMenu.addItem(window.commands.preferencesItem)
        appMenu.addItem(window.commands.installItem)
        NSApp.mainMenu = NSMenu()
        NSApp.mainMenu!.addItem(withTitle: "Sidebox", action: nil, keyEquivalent: "").submenu =
            appMenu
        NSApp.mainMenu!.addItem(withTitle: "Edit", action: nil, keyEquivalent: "").submenu =
            window.commands.menu

        try await withoutAFile()
        await bridgeHasEveryCall()
        try await designOfEachWidget()
        try await savesWhatMoved()
        try await changesFromOutside()
        try await mistakeInTheFile()
        try await fileThatCantBeWritten()
        try await choicesFromTheHelper()
        try await images()
        try await spotifyAccount()
        try await commandsFollowThePage()
        try await undoWithTheKeyboard()
        try await keysInATextField()
        try await setupOfANewBoard()
        try await connection()
        editor.helper = .stopped
        await expect("stopped", { window.subtitle }, "Helper stopped (start from settings)")
        editor.startHelper = { editor.helper = .sidebox("current") }
        try await run("await sidebox.startHelper()")
        await expect("started", { window.subtitle }, "Not connected")
        try await titleBarStaysOffTheSidebars()
        try await clicksInTheTitleBarMoveTheWindow()
        try await swipesOnTheTrackpad()
        try await lookFollowsTheWindow()
        try await lookFollowsTheSystem()
        print("mac: all passed")
    }

    static func helperDecisions() {
        let stopped = Helper.stopped
        for (name, helper, status, action) in [
            ("first launch", stopped, SMAppService.Status.notFound, Helper.Action.install),
            ("after uninstall", stopped, .notRegistered, .install),
            ("turned off", stopped, .requiresApproval, .askForApproval),
            ("stopped", stopped, .enabled, .leave),
            ("before installation", .dev("/code"), .notFound, .leave),
            ("a checkout", .dev("/code"), .enabled, .leave),
            ("nothing new", .sidebox("current"), .enabled, .leave),
            ("new build", .sidebox("old"), .enabled, .replace),
        ] {
            check(name, helper.onLaunch(status: status, build: "current") == action)
        }
    }

    static func firmwareDecisions() async throws {
        let firmware = editor.firmware!
        let helper = Helper.sidebox("current", pid: 123)
        let other = Connection(pid: 123, firmware: "another")
        check("no image", Firmware(root: folder) == nil)
        for (name, connection, job, asked, expected) in [
            ("not plugged in", nil as Connection?, helper, false, false),
            ("no reply", Connection(pid: 123, firmware: nil), helper, false, false),
            ("up to date", Connection(pid: 123, firmware: firmware.hash), helper, false, false),
            ("before hashes", Connection(pid: 123, firmware: "-"), helper, false, true),
            ("different", other, helper, false, true),
            ("already asked", other, helper, true, false),
            ("a checkout", other, .dev("/code"), false, false),
            ("a terminal", other, .stopped, false, false),
            ("someone else has the port", other, .sidebox("current", pid: 456), false, false),
        ] {
            check(name, firmware.shouldAsk(connection, helper: job, asked: asked) == expected)
        }

        // A stand-in for the packed Python. Never run the updater against the user's board.
        let python = folder.appending(path: "python/bin/python3")
        let hash = folder.appending(path: "firmware/hash")
        for file in [python, hash] {
            try FileManager.default.createDirectory(
                at: file.deletingLastPathComponent(), withIntermediateDirectories: true)
        }
        try firmware.hash.write(to: hash, atomically: true, encoding: .utf8)
        let script = """
            #!/bin/sh
            if test "$*" = "-I -B -u -m sidebox_host.flash --json --port /dev/cu.board"; then
                echo '{"phase":"checking"}'
                echo '{"phase":"installing","percent":42}'
                test -e "$(dirname "$0")/works" && exit 0
                echo '{"error":"Lost it.","reason":"lost","found":null,"details":"The log"}'
                exit 1
            fi
            test "$*" = "-I -B -u -m sidebox_host.update --json" || exit 2
            echo '{"phase":"sending","percent":42}'
            echo '{"phase":"restarting"}'
            echo '{"phase":"checking"}'
            echo '{"error":"The board went back."}'
            exit 1
            """
        try script.write(to: python, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: python.path)
        var progress: [String] = []
        let failure = try await Firmware(root: folder)!.update { progress.append($0) }
        check(
            "progress",
            progress == [
                "Sending firmware (42%)", "Restarting the sidebox…", "Checking firmware…",
            ])
        check("why it failed", failure == "The board went back.")

        var percents: [Int?] = []
        func install(_ port: String) async throws -> Firmware.Event? {
            percents = []
            return try await Firmware(root: folder)!.install(port: port) { percents.append($0) }
        }
        let lost = try await install("/dev/cu.board")
        check("installing", percents == [nil, 42])
        check("why that failed", lost?.reason == "lost" && lost?.details == "The log")
        let silent = try await install("/dev/cu.another")
        check("without a word", silent?.error != nil && silent?.reason == nil)
        let works = python.deletingLastPathComponent().appending(path: "works")
        try Data().write(to: works)
        let worked = try await install("/dev/cu.board")
        check("installed", worked == nil && percents == [nil, 42])
    }

    static func withoutAFile() async throws {
        await expect("the default layout", isDefault)
        await expect("no connection", { window.subtitle }, "Not connected")
        check("opening it writes nothing", !FileManager.default.fileExists(atPath: layout.path))
    }

    /// The compiler can't see the names in there. `sidebox` also has functions of the page, for the
    /// app to call.
    static func bridgeHasEveryCall() async {
        await expect(
            "every call is in the bridge",
            #"""
            Object.values(sidebox).map((call) => /messageHandlers\.(\w+)/.exec(call)?.[1])
              .filter((name) => name && name !== "show").sort().join()
            """#,
            Editor.Call.allCases.map(\.rawValue).sorted().joined(separator: ","))
    }

    /// build.sh packs these one by one. Without them, the page would still open.
    static func designOfEachWidget() async throws {
        let widgets = app.resourceURL!.appending(path: "widgets").path
        let packed = try FileManager.default.subpathsOfDirectory(atPath: widgets)
            .filter { $0.hasSuffix("/design.css") || $0.hasSuffix("/design.js") }.sorted().joined(
                separator: ",")
        await expect(
            "two files per widget in the list",
            "WIDGET_FOLDERS.flatMap((name) => [`${name}/design.css`, `${name}/design.js`]).sort()",
            packed)
        await expect(
            "the page has the stylesheets",
            "[...document.querySelectorAll('link')].every((link) => link.sheet)")
        await expect("and the scripts", "!document.querySelector('.widget.unknown')")
    }

    static func savesWhatMoved() async throws {
        try write(#"{"theme": "é", "widgets": [\#(clock(x: 24))]}"#)
        await expect("one widget", "document.querySelectorAll('.place').length === 1")
        try await press("ArrowDown")
        await expect("saved", "!store.updating && !store.saveError")
        // Whole numbers, the fields in their order, and nothing lost. One widget per line
        let saved = """
            {
              "theme": "é",
              "widgets": [
                {"type": "clock", "x": 24, "y": 94, "w": 252, "h": 182}
              ]
            }

            """
        let content = try String(contentsOf: layout, encoding: .utf8)
        check("the file has the new position", content == saved, content)
    }

    static func changesFromOutside() async throws {
        let place = "document.querySelector('.place').style.transform"
        // Written into the file, and then another file in its place, like many editors do
        try write(only(clock(x: 164)), atomically: false)
        await expect("edited", place, "translate(164px, 24px)")
        try write(only(clock(x: 304)), atomically: true)
        await expect("replaced", place, "translate(304px, 24px)")
        try FileManager.default.removeItem(at: layout)
        await expect("deleted", isDefault)
    }

    static func mistakeInTheFile() async throws {
        let message = "document.getElementById('message').textContent"
        try write(only(clock(x: 600)))
        await expect(
            "mistake", message,
            "Fix the layout file, or choose Edit → Reset to Default Layout."
                + " Problem: clock isn't completely on the screen.")
        try write(only(clock(x: 24)))
        await expect(
            "fixed", "document.querySelectorAll('.place').length === 1 && !store.fileError")
    }

    static func fileThatCantBeWritten() async throws {
        let parent = layout.deletingLastPathComponent().path
        try FileManager.default.setAttributes([.posixPermissions: 0o500], ofItemAtPath: parent)
        try await press("ArrowDown")
        await expect("not saved", "store.saveError", "can't write the file (Permission denied)")
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: parent)
        try await run("document.getElementById('retry').click()")
        await expect("saved after all", "!store.updating && !store.saveError")
    }

    static func choicesFromTheHelper() async throws {
        let labels = "store.choices.slack?.workspace.map(({ label }) => label)"
        await expect("no choices yet", "JSON.stringify(store.choices)", "{}")
        for names in [["Robot Club"], ["Night Bäckerei", "Robot Club"]] {
            let workspaces = names.map { ["value": "T0123ABCD", "label": $0] }
            try JSONSerialization.data(withJSONObject: ["slack": ["workspace": workspaces]])
                .write(to: choices, options: .atomic)
            await expect("choices: \(names.count)", labels, names.joined(separator: ","))
        }
        try Data("[".utf8).write(to: choices)
        await expect("choices that can't be read", "JSON.stringify(store.choices)", "{}")
        await expect("the layout is still there", "!store.fileError")
    }

    static func images() async throws {
        let images = layout.deletingLastPathComponent().appending(path: "images")
        let png = Data("a picture".utf8)
        try await run("window.name1 = await sidebox.saveImage('\(png.base64EncodedString())')")
        try await run("window.name2 = await sidebox.saveImage('\(png.base64EncodedString())')")
        await expect("the same image twice has one name", "name1 === name2")
        await expect("its name is for a file", "/^[0-9a-f]{16}\\.png$/.test(name1)")
        let files = try FileManager.default.contentsOfDirectory(
            at: images, includingPropertiesForKeys: nil)
        check("one file", files.count == 1)
        check("with the image", try Data(contentsOf: files[0]) == png)
        await expect("shown again", "await sidebox.image(name1)", png.base64EncodedString())
        await expect("not there", "await sidebox.image('other.png')", "null")
    }

    /// With clicks on the buttons that are really in the toolbar.
    /// Everything but the login itself, which needs a Spotify app and the network.
    static func spotifyAccount() async throws {
        // RFC 7636, appendix B
        let verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
        check("PKCE", Spotify.challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
        let login = URLComponents(
            url: Spotify.authorizeURL("abc", verifier, "s"), resolvingAgainstBaseURL: false)!
        let asked = Dictionary(uniqueKeysWithValues: login.queryItems!.map { ($0.name, $0.value!) })
        check("only the Liked Songs", asked["scope"] == "user-library-read user-library-modify")
        check("with PKCE", asked["code_challenge"] == Spotify.challenge(verifier))
        check("back to the app", asked["redirect_uri"] == "sidebox://spotify")
        let callback = { (query: String) in
            Result {
                try Spotify.code(from: URL(string: "sidebox://spotify?\(query)")!, state: "s")
            }
        }
        check("the code", try callback("code=xyz&state=s").get() == "xyz")
        check("from another login", (try? callback("code=xyz&state=t").get()) == nil)
        var canceled = false
        do { _ = try callback("error=access_denied&state=s").get() } catch SpotifyError.canceled {
            canceled = true
        }
        check("Cancel on Spotify's page", canceled)

        let spotify = editor.spotify
        check(
            "next to the layout",
            spotify.file.deletingLastPathComponent() == layout.deletingLastPathComponent())
        await expect("no account", "JSON.stringify(store.accounts)", "{}")
        try Data().write(to: spotify.file.appendingPathExtension("new"))  // from a crash
        try spotify.keep(clientId: "abc", refreshToken: "token", name: "Alex")
        let mode = try FileManager.default.attributesOfItem(atPath: spotify.file.path)[
            .posixPermissions]
        check("only the user can read it", mode as? Int == 0o600)
        let fields =
            try JSONSerialization.jsonObject(with: Data(contentsOf: spotify.file)) as! [String: Any]
        check(
            "for the helper",
            fields["client_id"] as? String == "abc" && fields["refresh_token"] as? String == "token"
                && fields["expired"] as? Bool == false
                && fields["connected_at"] as? Int ?? 0 > 1_766_000_000)
        let shown =
            "['name', 'clientId', 'expired'].map((field) => store.accounts.spotify?.[field])"
        await expect("connected", shown, "Alex,abc,false")

        // What the helper does once Spotify doesn't take the token anymore
        let expired =
            ["client_id": "abc", "name": "Alex", "connected_at": 1, "expired": true]
            as [String: Any]
        try JSONSerialization.data(withJSONObject: expired).write(
            to: spotify.file, options: .atomic)
        await expect("expired", shown, "Alex,abc,true")

        // Also once 180 days have passed, before the helper notices
        let old = Int(Date.now.timeIntervalSince1970 - Spotify.lifetime) - 60
        let outlived =
            ["client_id": "abc", "name": "Alex", "connected_at": old, "expired": false]
            as [String: Any]
        try JSONSerialization.data(withJSONObject: outlived).write(
            to: spotify.file, options: .atomic)
        await expect("outlived", shown, "Alex,abc,true")

        try await run("await sidebox.disconnectSpotify()")
        check("forgotten", !FileManager.default.fileExists(atPath: spotify.file.path))
        await expect("not connected", "JSON.stringify(store.accounts)", "{}")
        try await run("await sidebox.disconnectSpotify()")  // nothing to forget

        let opened: Void? = try? await run(
            "await sidebox.open('file:///System/Applications/Calculator.app')")
        check("only opens web pages", opened == nil)
        await expect(
            "can copy", "isSecureContext && typeof navigator.clipboard.writeText === 'function'")
    }

    static func commandsFollowThePage() async throws {
        try write(only(clock(x: 24)))
        await expectPossible("nothing to undo", ["Settings…", "Reset"])
        button("Settings…").performClick(nil)
        await expect("the settings are open", "preferences.open")
        await expectPossible("they can't be opened twice", ["Reset"])
        try await rotate(90)
        await expect("rotated", rotation, "90")
        try await run("preferences.querySelector('[name=show_fps]').click()")
        await expect("with the fps counter", { inFile("show_fps") }, "1")
        await expectPossible("something to undo", ["Undo", "Reset"])
        try await run("preferences.querySelector('.done').click()")
        await expectPossible("the settings are closed", ["Settings…", "Undo", "Reset"])
        button("Undo").performClick(nil)
        await expect("undone", { inFile("show_fps") }, "none")
        button("Undo").performClick(nil)
        await expect("undone again", rotation, "none")
        await expectPossible("nothing left to undo", ["Settings…", "Reset"])

        try write("not JSON")
        await expectPossible("a mistake in the file", ["Reset"])
        let reset = window.commands.menu.items.first { $0.title == "Reset to Default Layout" }!
        NSApp.sendAction(reset.action!, to: reset.target, from: reset)
        await expect("reset", isDefault)
        await expectPossible("nothing to reset", ["Settings…", "Undo"])
    }

    static func undoWithTheKeyboard() async throws {
        try await run("window.heard = 0; addEventListener('keydown', () => { heard += 1; });")
        try write(only(clock(x: 24)))
        await expectPossible("the page has read the file", ["Settings…", "Reset"])
        for isOnPage in [true, false] {
            let focus = isOnPage ? "the focus on the page" : "the focus somewhere else"
            for wanted in [90, 180] {
                try await rotate(wanted)
                await expect("rotated by \(wanted)", rotation, "\(wanted)")
            }
            window.makeFirstResponder(isOnPage ? editor.view : nil)
            pressCommandZ()
            await expect("Cmd-Z with \(focus)", rotation, "90")
            try await Task.sleep(for: .milliseconds(300))
            check("only once", rotation() == "90", rotation())
            pressCommandZ()
            await expect("Cmd-Z again", rotation, "none")
            // So it was the page's turn first, and that changes nothing
            await expect("keys that the page got", "heard", "2")
        }
    }

    /// Cmd-V goes the same way as Cmd-A, through the Edit menu. That one leaves the clipboard alone.
    static func keysInATextField() async throws {
        try await run(
            """
            const field = document.querySelector('#spotify [name=client_id]');
            field.value = 'abc';
            document.getElementById('spotify').showModal();
            field.focus();
            field.setSelectionRange(3, 3);
            """)
        window.makeFirstResponder(editor.view)
        // What AppKit does with Cmd-A in the key window. This one never is: it stays out of sight.
        let item = window.commands.menu.items.first { $0.keyEquivalent == "a" }
        check(
            "Select All in the menu, for the focus",
            item?.title == "Select All" && item?.target == nil)
        NSApp.sendAction(item!.action!, to: window.firstResponder, from: item)
        let selected =
            "(({ selectionStart: from, selectionEnd: to }) => `${from}-${to}`)"
            + "(document.querySelector('#spotify [name=client_id]'))"
        await expect("Cmd-A in the Client ID", selected, "0-3")
        try await run("document.getElementById('spotify').close()")
    }

    static func setupOfANewBoard() async throws {
        check("never had one", !Connection.wasThere(lock))
        await expect("not for this Mac", "store.setup.first", "false")
        var port = ""
        editor.installFirmware = {
            port = $0
            editor.setup.failure = nil
            editor.setup.installing = .init(percent: nil)
        }
        editor.setup.isFirst = true
        await expect("the sheet opens", "setupSheet.open")
        await expectPossible("no Settings behind it", ["Reset"])
        check("nor another one", !canInstall())
        try await run("await sidebox.installFirmware('/dev/cu.board')")
        check("for that port", port == "/dev/cu.board")
        await expect("checking the board", "setupStep", "installing")
        await expect("no percentage yet", "store.setup.installing.percent === null")
        editor.setup.installing = .init(percent: 42)
        await expect("a percentage", "store.setup.installing.percent", "42")
        editor.setup.installing = nil
        editor.setup.failure = .init(
            port: port, event: .init(error: "No luck.", reason: "failed", details: "The log"))
        await expect("the log", "store.setup.failure?.details", "The log")
        editor.setup.failure = nil
        editor.setup.isInstalled = true
        var opened = false
        editor.openLoginItems = { opened = true }
        try await run("await sidebox.openLoginItems()")
        check("login items", opened)
        try await run("setupSheet.close()")

        await expect("it can be opened again", { "\(canInstall())" }, "true")
        let item = window.commands.installItem
        NSApp.sendAction(item.action!, to: item.target, from: item)
        await expect("from the menu", "setupSheet.open && isReinstall")
        try await run("setupSheet.close()")
    }

    /// If the menu offers it. The toolbar never does.
    static func canInstall() -> Bool {
        let item = window.commands.installItem
        item.menu!.update()  // like when it's opened
        return item.isEnabled
    }

    static func connection() async throws {
        let helper = Process()
        helper.executableURL = URL(filePath: "/usr/bin/python3")
        helper.arguments = [
            "-B", "-c",
            """
            import pathlib, sys
            from sidebox_host.connected import ConnectedLock
            lock = ConnectedLock(pathlib.Path(sys.argv[1]))
            lock.update(True)
            for line in sys.stdin:
                lock.firmware(line.strip() or None)
            """, lock.path,
        ]
        helper.currentDirectoryURL = URL(filePath: #filePath).appending(path: "../../../host")
        let input = Pipe()
        helper.standardInput = input
        try helper.run()
        defer { helper.terminate() }
        await expect("connected", { window.subtitle }, "Connected")
        await expect("no answer", "store.firmware?.available === undefined")
        check("not set up yet", editor.setup.isFirst)
        try input.fileHandleForWriting.write(contentsOf: Data("\n".utf8))
        await expect("old firmware", { window.subtitle }, "Connected · Firmware update available")
        await expect("set up", "!store.setup.first && !store.setup.installed")
        await expect("no hash from it", "store.firmware.board === undefined")
        await expect("the app's", "Boolean(store.firmware.app)")
        check("the agent has the port", editor.connection?.pid == helper.processIdentifier)
        editor.updateFirmware = { editor.progress = "Checking firmware…" }
        try await run("await sidebox.updateFirmware()")
        await expect("checking", { window.subtitle }, "Checking firmware…")
        try input.fileHandleForWriting.write(contentsOf: Data("\(editor.firmware!.hash)\n".utf8))
        editor.progress = nil
        await expect("up to date", "store.firmware?.available === false")
        await expect("its hash", "store.firmware.board === store.firmware.app")
        kill(helper.processIdentifier, SIGKILL)
        await expect("not anymore, after the helper crashed", { window.subtitle }, "Not connected")
        await expect("the hash is stale", "store.firmware?.available === undefined")
        check("but there was one", Connection.wasThere(lock))
    }

    /// The title and the buttons are over the middle of the page, whatever else is in the title bar.
    static func titleBarStaysOffTheSidebars() async throws {
        let big = window.frame.size
        let title = find(NSTextField.self) { $0.stringValue == "Sidebox" }
        let windowButtons = [.closeButton, .miniaturizeButton, .zoomButton].map {
            window.standardWindowButton($0)!
        }
        for (name, size, isHidden) in [
            ("a big window", big, false), ("the smallest window", window.contentMinSize, false),
            // Like in fullscreen, where the title bar starts further left
            ("without the window's buttons", window.contentMinSize, true),
            ("a big window without them", big, true), ("with them again", big, false),
        ] {
            for button in windowButtons { button.isHidden = isHidden }
            window.setContentSize(size)
            // Also under the title bar: WebKit would like to start below it
            await expect(
                "\(name): the page is as big", "`${innerWidth}x${innerHeight}`",
                "\(Int(size.width))x\(Int(size.height))")
            let left = Double(
                await page("document.querySelector('.library').getBoundingClientRect().right"))!
            let right = Double(
                await page("document.querySelector('.settings').getBoundingClientRect().left"))!
            await expect(
                "\(name): the title is next to the left sidebar",
                { String((16...24).contains(inWindow(title).minX - left)) }, "true")
            let buttons = ["Settings…", "Undo"].map { inWindow(button($0)) }
            check("\(name): all buttons are there", window.toolbar!.visibleItems?.count == 4)
            check(
                "\(name): they are between the title and the right sidebar",
                buttons.allSatisfy { $0.minX > inWindow(title).maxX && $0.maxX < right },
                "\(inWindow(title)) \(buttons) \(right)")
        }
    }

    /// Where the page is under the title bar, the clicks aren't for the page.
    static func clicksInTheTitleBarMoveTheWindow() async throws {
        try await run(
            "window.pressed = 0; addEventListener('pointerdown', () => { pressed += 1; }, true);")
        // As if the window was in front, which it never is here. The page doesn't take the first click on
        // a window behind another one, and AppKit moves the window with that one
        replace(
            WKWebView.self, #selector(NSView.acceptsFirstMouse), #selector(NSView.yes(to:)))
        let done = Recorder()
        defer { done.stop() }
        let (right, top) = (window.frame.width, window.frame.height)
        // Not right at the edges of the window, which resize it
        for (name, x, y) in [
            ("above the window's buttons", 50.0, 12.0), ("below them", 50, 46),
            ("next to them", 150, 26),
            ("over the right sidebar", right - 100, 26),
        ] {
            press(x, top - y)
            check("\(name): moves the window", done.take() == ["drag"])
        }
        for (setting, wanted) in [
            (nil, ["drag", "zoom"]), ("Minimize", ["drag", "minimize"]), ("None", ["drag"]),
        ] {
            let settings = setting.map { ["AppleActionOnDoubleClick": $0] } ?? [:]
            UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
            press(150, top - 26)
            press(150, top - 26, clicks: 2)
            let got = done.take()
            check("double-click, set to \(setting ?? "nothing")", got == wanted, "\(got)")
        }
        press(150, top - 54)
        press(right - 100, top - 54)
        // Once these are there, the others would be too
        await expect("only the clicks below are for the page", "pressed", "2")
        check("and they don't move the window", done.take() == [])
    }

    /// Everything in order and nothing twice, also if the page has no time for a while. What the Mac adds
    /// after the fingers are lifted isn't for the page.
    static func swipesOnTheTrackpad() async throws {
        try write(
            #"{"widgets": [\#(clock(x: 24)), \#(clock(x: 24).dropLast()), "name": "clock-2", "page": 1}]}"#
        )
        await expect("two pages", "document.querySelectorAll('.page:not(.add)').length", "2")
        try await run(
            """
            window.phases = [];
            const { onscroll } = sidebox;
            sidebox.onscroll = (event) => { phases.push(event.phase); onscroll(event); };
            """)
        let middle = await page(
            "(({ x, y, width, height }) => [x + width / 2, y + height / 2])(board.getBoundingClientRect())"
        ).split(separator: ",").map { Double($0)! }
        let point = NSPoint(x: middle[0], y: window.frame.height - middle[1])
        editor.view.evaluateJavaScript(
            "{ const end = performance.now() + 100; while (performance.now() < end); }",
            completionHandler: nil)  // without waiting for it
        scroll(0, .mayBegin, at: point)
        scroll(4, .began, at: point)
        for dx in [20, 100, 110] { scroll(dx, .changed, at: point) }
        scroll(0, .ended, at: point)
        for dx in [70, 50] { scroll(dx, momentum: .continuous, at: point) }
        await expect("a swipe on a busy page", "page", "1")
        scroll(1, at: point)
        await expect("what it was told", "phases.join()", "start,move,move,move,end,wheel")
        try FileManager.default.removeItem(at: layout)
        await expect("back to the default", isDefault)
    }

    static func scroll(
        _ dx: Int, _ phase: CGScrollPhase? = nil, momentum: CGMomentumScrollPhase = .none,
        at point: NSPoint
    ) {
        let event = CGEvent(
            scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2, wheel1: 0,
            wheel2: Int32(-dx), wheel3: 0)!
        event.setIntegerValueField(
            .scrollWheelEventScrollPhase, value: Int64(phase?.rawValue ?? 0))
        event.setIntegerValueField(
            .scrollWheelEventMomentumPhase, value: Int64(momentum.rawValue))
        event.timestamp = clock_gettime_nsec_np(CLOCK_UPTIME_RAW)
        // It has no window, so AppKit takes this for a point in ours. It counts from the top there
        event.location = CGPoint(x: point.x, y: NSScreen.screens[0].frame.height - point.y)
        editor.view.scrollWheel(with: NSEvent(cgEvent: event)!)
    }

    static func lookFollowsTheWindow() async throws {
        let isDimmed = "document.documentElement.classList.contains('inactive')"
        await expect("not in front", isDimmed)
        window.becomeMain()
        await expect("in front", isDimmed, "false")
        let bar = Int(window.frame.height - window.contentLayoutRect.height)
        check("there is a title bar", bar > 20)
        await expect("how high it is", style("--title-bar"), "\(bar)px")
        window.toolbar!.isVisible = false
        await expect("the title bar got smaller", "parseFloat(\(style("--title-bar"))) < \(bar)")
        window.toolbar!.isVisible = true
        await expect("and bigger", style("--title-bar"), "\(bar)px")

        try await run("window.isOld = true")
        editor.load()
        check("not shown while it's loading", editor.view.alphaValue == 0)
        await expect("loaded again", "window.isOld === undefined && !!store.layout")
        await expect("shown again", { "\(editor.view.alphaValue)" }, "1.0")
        await expect("still in front", isDimmed, "false")
        await expect("still as high", style("--title-bar"), "\(bar)px")
        window.resignMain()
        await expect("another window is in front", isDimmed)
    }

    /// Without changing the user's settings: as if macOS gave other answers.
    static func lookFollowsTheSystem() async throws {
        for (name, wanted) in [(NSAppearance.Name.darkAqua, "30"), (.aqua, "255")] {
            window.appearance = NSAppearance(named: name)
            await expect(
                "\(name.rawValue): the background",
                "getComputedStyle(document.body).backgroundColor.match(/\\d+/)[0]", wanted)
        }

        replace(
            NSColor.self, #selector(getter: NSColor.controlAccentColor), #selector(NSColor.other))
        NotificationCenter.default.post(
            name: NSColor.systemColorsDidChangeNotification, object: nil)
        await expect(
            "another accent color", style("--accent"),
            "light-dark(rgb(255 0 0 / 1.0), rgb(255 0 0 / 1.0))")

        let line = await page(style("--separator"))
        replace(
            NSWorkspace.self,
            #selector(getter: NSWorkspace.accessibilityDisplayShouldIncreaseContrast),
            #selector(NSWorkspace.yes))
        NSWorkspace.shared.notificationCenter.post(
            name: NSWorkspace.accessibilityDisplayOptionsDidChangeNotification, object: nil)
        await expect("stronger lines with more contrast", "\(style("--separator")) !== '\(line)'")
    }

    // What to do with the window

    /// Press the mouse button, with (0, 0) at the bottom left of the window. Only this process hears it.
    static func press(_ x: Double, _ y: Double, clicks: Int = 1) {
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            NSApp.sendEvent(
                NSEvent.mouseEvent(
                    with: type, location: NSPoint(x: x, y: y), modifierFlags: [],
                    timestamp: ProcessInfo.processInfo.systemUptime,
                    windowNumber: window.windowNumber, context: nil, eventNumber: 0,
                    clickCount: clicks, pressure: 1)!)
        }
    }

    /// Something that macOS put into the window.
    static func find<T: NSView>(_: T.Type, where isIt: (T) -> Bool) -> T {
        func all(in view: NSView) -> [T] {
            [view as? T].compactMap { $0 } + view.subviews.flatMap(all)
        }
        return all(in: window.contentView!.superview!).first(where: isIt)!
    }

    static func inWindow(_ view: NSView) -> NSRect { view.convert(view.bounds, to: nil) }

    /// A button in the toolbar, by what its symbol is for.
    static func button(_ name: String) -> NSButton {
        find(NSButton.self) { $0.image?.accessibilityDescription == name }
    }

    /// The way it goes in the app: first to the window, if it has the focus, and then to the menu.
    static func pressCommandZ() {
        let key = NSEvent.keyEvent(
            with: .keyDown, location: .zero, modifierFlags: .command,
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
            context: nil, characters: "z", charactersIgnoringModifiers: "z", isARepeat: false,
            keyCode: 6)!
        if !window.performKeyEquivalent(with: key) {
            NSApp.mainMenu!.performKeyEquivalent(with: key)
        }
    }

    /// A field of the layout file. `true` is 1.
    static func inFile(_ field: String) -> String {
        let content = try? JSONSerialization.jsonObject(with: Data(contentsOf: layout))
        return (content as? [String: Any])?[field].map { "\($0)" } ?? "none"
    }

    static func rotation() -> String { inFile("rotation") }

    static func rotate(_ degrees: Int) async throws {
        try await run("preferences.querySelector('[value=\"\(degrees)\"]').click()")
    }

    // What to do with the page and the file

    /// The page shows as many widgets as the default layout has.
    static let isDefault: String = {
        let file = app.resourceURL!.appending(path: "host/sidebox_host/default_layout.json")
        let content = try! JSONSerialization.jsonObject(with: Data(contentsOf: file))
        let widgets = (content as! [String: Any])["widgets"] as! [Any]
        return "document.querySelectorAll('.place').length === \(widgets.count)"
    }()

    static func clock(x: Int) -> String {
        #"{"type": "clock", "x": \#(x), "y": 24, "w": 252, "h": 182}"#
    }

    static func only(_ widget: String) -> String {
        #"{"widgets": [\#(widget)]}"#
    }

    static func write(_ content: String, atomically: Bool = true) throws {
        try FileManager.default.createDirectory(
            at: layout.deletingLastPathComponent(), withIntermediateDirectories: true)
        try content.write(to: layout, atomically: atomically, encoding: .utf8)
    }

    static func press(_ key: String) async throws {
        try await run(
            """
            document.querySelector('.place').focus();
            document.activeElement.dispatchEvent(
              new KeyboardEvent('keydown', { key: '\(key)', bubbles: true, cancelable: true }));
            """)
    }

    static func run(_ script: String) async throws {
        _ = try await editor.view.callAsyncJavaScript(script, contentWorld: .page)
    }

    static func page(_ expression: String) async -> String {
        let value = try? await editor.view.callAsyncJavaScript(
            "return String(\(expression))", contentWorld: .page)
        return value as? String ?? "nothing"
    }

    static func style(_ variable: String) -> String {
        "document.documentElement.style.getPropertyValue('\(variable)')"
    }

    // Checks

    /// Wait until an expression on the page has this value.
    static func expect(_ name: String, _ expression: String, _ wanted: String = "true") async {
        await expect(name, { await page(expression) }, wanted)
    }

    /// The same for something in the app, or in the file.
    static func expect(
        _ name: String, _ value: @MainActor () async -> String, _ wanted: String
    ) async {
        var got = ""
        for _ in 0..<250 {
            got = await value()
            if got == wanted { return check(name, true) }
            try? await Task.sleep(for: .milliseconds(20))
        }
        check(name, false, got)
    }

    /// Wait until the toolbar and the menus offer these commands, and no others.
    /// Reset is only in a menu.
    static func expectPossible(_ name: String, _ wanted: [String]) async {
        let all = ["Settings…", "Undo", "Reset"]
        await expect(
            "\(name), in the toolbar",
            {
                all.filter { $0 != "Reset" && button($0).isEnabled }.joined(separator: ", ")
            },
            wanted.filter { $0 != "Reset" }.joined(separator: ", "))
        let menus = NSApp.mainMenu!.items.map { $0.submenu! }
        for menu in menus { menu.update() }  // like when it's opened
        let offered = all.filter { name in
            menus.flatMap(\.items).contains { $0.title.hasPrefix(name) && $0.isEnabled }
        }
        check("\(name), in the menus", offered == wanted, offered.joined(separator: ", "))
    }

    static func check(_ name: String, _ passed: Bool, _ got: String = "") {
        guard !passed else { return print("  ok: \(name)") }
        print("FAIL: \(name)\(got.isEmpty ? "" : ", got: \(got)")")
        try? FileManager.default.removeItem(at: folder)
        exit(1)
    }
}

/// What the window was told to do. It doesn't do it: there's no mouse that could move it.
@MainActor
private final class Recorder {
    fileprivate static var told: [String] = []
    private static let methods = [
        (#selector(NSWindow.performDrag), #selector(NSWindow.noteDrag)),
        (#selector(NSWindow.performZoom), #selector(NSWindow.noteZoom)),
        (#selector(NSWindow.performMiniaturize), #selector(NSWindow.noteMinimize)),
    ]

    init() { Self.exchange() }

    func stop() { Self.exchange() }

    func take() -> [String] {
        defer { Self.told = [] }
        return Self.told
    }

    private static func exchange() {
        for (real, fake) in methods {
            method_exchangeImplementations(
                class_getInstanceMethod(NSWindow.self, real)!,
                class_getInstanceMethod(NSWindow.self, fake)!)
        }
    }
}

extension NSWindow {
    @objc fileprivate func noteDrag(_: NSEvent) { Recorder.told.append("drag") }
    @objc fileprivate func noteZoom(_: Any?) { Recorder.told.append("zoom") }
    @objc fileprivate func noteMinimize(_: Any?) { Recorder.told.append("minimize") }
}

extension NSColor {
    @objc fileprivate class func other() -> NSColor {
        NSColor(srgbRed: 1, green: 0, blue: 0, alpha: 1)
    }
}

extension NSView {
    @objc fileprivate func yes(to _: NSEvent?) -> Bool { true }
}

extension NSWorkspace {
    @objc fileprivate func yes() -> Bool { true }
}

/// Make a method of macOS give another answer, from now on.
private func replace(_ owner: AnyClass, _ real: Selector, _ fake: Selector) {
    let find = { class_getInstanceMethod(owner, $0) ?? class_getClassMethod(owner, $0)! }
    method_setImplementation(find(real), method_getImplementation(find(fake)))
}
