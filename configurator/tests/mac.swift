// The Mac app's side of the page: its window, Editor and what's behind it, with the real page. The
// window never shows up on the screen. Everything is in a temporary folder, not where the helper looks.
//
// tools/check.sh compiles this together with configurator/mac/, and runs it with a built Sidebox.app
// as its argument. The page and the helper's code come from in there.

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

    static func main() async throws {
        NSApplication.shared.setActivationPolicy(.prohibited)  // not in the Dock
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        editor = Editor(
            root: app.resourceURL!, layout: layout, connectedLock: lock, choices: choices,
            forDevelopment: false)
        window = EditorWindow(editor, title: "Sidebox")
        NSApp.mainMenu = NSMenu()
        NSApp.mainMenu!.addItem(withTitle: "Edit", action: nil, keyEquivalent: "").submenu =
            window.commands.menu

        try await withoutAFile()
        try await savesWhatMoved()
        try await changesFromOutside()
        try await mistakeInTheFile()
        try await fileThatCantBeWritten()
        try await choicesFromTheHelper()
        try await images()
        try await commandsFollowThePage()
        try await undoWithTheKeyboard()
        try await connection()
        print("mac: all passed")
    }

    static func withoutAFile() async throws {
        await expect("the default layout", "document.querySelectorAll('.place').length === 9")
        await expect("no connection", { window.subtitle }, "Not connected")
        check("opening it writes nothing", !FileManager.default.fileExists(atPath: layout.path))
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
        await expect("deleted", "document.querySelectorAll('.place').length === 9")
    }

    static func mistakeInTheFile() async throws {
        let message = "document.getElementById('message').textContent"
        try write(only(clock(x: 600)))
        await expect(
            "mistake", message,
            "The layout can’t be read: clock isn't completely on the screen."
                + " Fix the file, or press Reset to start over.")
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
    static func commandsFollowThePage() async throws {
        let rotate = ["Rotate Counterclockwise", "Rotate Clockwise"]
        try write(only(clock(x: 24)))
        await expectPossible("nothing to undo", rotate + ["Reset"])
        button("Rotate Clockwise").performClick(nil)
        await expect("rotated", rotation, "90")
        await expectPossible("something to undo", rotate + ["Undo", "Reset"])
        button("Rotate Counterclockwise").performClick(nil)
        await expect("rotated back", rotation, "0")
        button("Undo").performClick(nil)
        await expect("undone", rotation, "90")
        button("Undo").performClick(nil)
        await expect("undone again", rotation, "none")
        await expectPossible("nothing left to undo", rotate + ["Reset"])

        try write("not JSON")
        await expectPossible("a mistake in the file", ["Reset"])
        button("Reset").performClick(nil)
        await expect("reset", "document.querySelectorAll('.place').length === 9")
        await expectPossible("nothing to reset", rotate + ["Undo"])
    }

    static func undoWithTheKeyboard() async throws {
        try await run("window.heard = 0; addEventListener('keydown', () => { heard += 1; });")
        try write(only(clock(x: 24)))
        for isOnPage in [true, false] {
            let focus = isOnPage ? "the focus on the page" : "the focus somewhere else"
            for wanted in ["90", "180"] {
                button("Rotate Clockwise").performClick(nil)
                await expect("rotated by \(wanted)", rotation, wanted)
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

    static func connection() async throws {
        let helper = Process()
        helper.executableURL = URL(filePath: "/usr/bin/python3")
        helper.arguments = [
            "-B", "-c",
            """
            import pathlib, sys, time
            from sidebox_host.connected import ConnectedLock
            lock = ConnectedLock(pathlib.Path(sys.argv[1]))
            lock.update(True)
            time.sleep(60)
            """, lock.path,
        ]
        helper.currentDirectoryURL = URL(filePath: #filePath).appending(path: "../../../host")
        try helper.run()
        defer { helper.terminate() }
        await expect("connected", { window.subtitle }, "Connected")
        kill(helper.processIdentifier, SIGKILL)
        await expect("not anymore, after the helper crashed", { window.subtitle }, "Not connected")
    }

    // What to do with the window

    /// A button in the toolbar, by its word or by what its symbol is for.
    static func button(_ name: String) -> NSButton {
        func buttons(in view: NSView) -> [NSButton] {
            [view as? NSButton].compactMap { $0 } + view.subviews.flatMap(buttons)
        }
        let all = buttons(in: window.contentView!.superview!)
        return all.first { $0.title == name || $0.image?.accessibilityDescription == name }!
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

    static func rotation() -> String {
        let content = try? JSONSerialization.jsonObject(with: Data(contentsOf: layout))
        return (content as? [String: Any])?["rotation"].map { "\($0)" } ?? "none"
    }

    // What to do with the page and the file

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

    // Checks

    /// Wait until an expression on the page has this value.
    static func expect(_ name: String, _ expression: String, _ wanted: String = "true") async {
        let value = {
            try? await editor.view.callAsyncJavaScript(
                "return String(\(expression))", contentWorld: .page) as? String
        }
        await expect(name, { await value() ?? "nothing" }, wanted)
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

    /// Wait until the toolbar and the Edit menu offer these commands, and no others.
    static func expectPossible(_ name: String, _ wanted: [String]) async {
        let all = ["Rotate Counterclockwise", "Rotate Clockwise", "Undo", "Reset"]
        let wanted = wanted.joined(separator: ", ")
        await expect(
            "\(name), in the toolbar",
            { all.filter { button($0).isEnabled }.joined(separator: ", ") }, wanted)
        let menu = window.commands.menu
        menu.update()  // like when it's opened
        let offered = all.filter { name in
            menu.items.contains { $0.title.hasPrefix(name) && $0.isEnabled }
        }.joined(separator: ", ")
        check("\(name), in the menu", offered == wanted, offered)
    }

    static func check(_ name: String, _ passed: Bool, _ got: String = "") {
        guard !passed else { return print("  ok: \(name)") }
        print("FAIL: \(name)\(got.isEmpty ? "" : ", got: \(got)")")
        try? FileManager.default.removeItem(at: folder)
        exit(1)
    }
}
