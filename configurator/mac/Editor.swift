import WebKit

/// The editor page, connected to the layout file and the helper. What the page expects is in
/// ../README.md ("The connection to the Mac").
@MainActor
final class Editor: NSObject {
    let view: WKWebView

    private static let pollSeconds = 0.5

    // Layouts go as text: WebKit would turn their numbers into floats, and forget the order of
    // their fields
    private static let bridge = """
        window.sidebox = {
          get: async () => {
            const { file, choices, connected } = await webkit.messageHandlers.get.postMessage(null);
            return { ...JSON.parse(file), choices: JSON.parse(choices), connected };
          },
          save: (layout) => webkit.messageHandlers.save.postMessage(JSON.stringify(layout)),
        };
        """

    private let page: URL
    private let root: URL
    private let file: LayoutFile
    private let connection: Connection
    private let choices: URL
    private var seen: Seen

    /// What the page has to hear about when it changes.
    private struct Seen: Equatable {
        let layout: [Int]
        let choices: [Int]
        let connected: Bool
    }

    /// `root` has the same folders as the repo: configurator/, design/ and host/. `connectedLock` and
    /// `choices` are from the helper: see connected.py and choices.py in host/sidebox_host/.
    init(root: URL, layout: URL, connectedLock: URL, choices: URL, forDevelopment: Bool) {
        self.root = root
        // Absolute, to compare it with the URLs from WebKit. A bundle gives relative ones
        page = root.appending(path: "configurator/index.html").absoluteURL
        file = LayoutFile(layout, root: root)
        connection = Connection(lockFile: connectedLock)
        self.choices = choices
        seen = Self.look(file, choices, connection)

        let configuration = WKWebViewConfiguration()
        configuration.userContentController.addUserScript(
            WKUserScript(
                source: Self.bridge, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        if forDevelopment {
            // "Inspect Element" in the context menu. There is no official setting for it
            configuration.preferences.setValue(true, forKey: "developerExtrasEnabled")
            view = WKWebView(frame: .zero, configuration: configuration)
        } else {
            view = PlainWebView(frame: .zero, configuration: configuration)
        }
        super.init()

        for name in ["get", "save"] {
            configuration.userContentController.addScriptMessageHandler(
                self, contentWorld: .page, name: name)
        }
        view.navigationDelegate = self
        load()
        // Polling, since it catches everything: the file can be replaced, deleted, or in a folder
        // that doesn't exist yet. It only looks at the file's date, so it costs next to nothing.
        let timer = Timer(timeInterval: Self.pollSeconds, repeats: true) { [weak self] _ in
            MainActor.assumeIsolated { self?.poll() }
        }
        timer.tolerance = Self.pollSeconds / 5
        RunLoop.main.add(timer, forMode: .common)  // also while a menu is open
    }

    func load() {
        view.loadFileURL(page, allowingReadAccessTo: root)
    }

    /// Wait for saves that are still on their way.
    func finish() {
        file.finish()
    }

    private static func look(_ file: LayoutFile, _ choices: URL, _ connection: Connection) -> Seen {
        Seen(
            layout: file.url.fileVersion, choices: choices.fileVersion, connected: connection.isUp)
    }

    private func poll() {
        let now = Self.look(file, choices, connection)
        guard now != seen else { return }
        seen = now
        view.evaluateJavaScript("window.sidebox?.onchange?.()")
    }
}

extension Editor: WKScriptMessageHandlerWithReply {
    func userContentController(
        _: WKUserContentController, didReceive message: WKScriptMessage
    ) async -> (Any?, String?) {
        do {
            if message.name == "save", let layout = message.body as? String {
                try await file.save(layout)
                return (true, nil)
            }
            let content = try await file.read()
            // Not what's true right now: if that's newer than the last poll, and changes back before
            // the next one, the page would never hear about it
            let connected = seen.connected
            // There is none until the helper has run
            let choices = (try? String(contentsOf: choices, encoding: .utf8)) ?? "{}"
            return (["file": content, "choices": choices, "connected": connected], nil)
        } catch {
            return (nil, error.localizedDescription)
        }
    }
}

extension Editor: WKNavigationDelegate {
    /// Only the page itself, e.g. not a file that was dropped onto it.
    func webView(
        _: WKWebView, decidePolicyFor action: WKNavigationAction
    ) async -> WKNavigationActionPolicy {
        action.request.url == page ? .allow : .cancel
    }

    func webView(
        _: WKWebView, didFailProvisionalNavigation _: WKNavigation!, withError error: Error
    ) {
        let alert = NSAlert()
        alert.messageText = "The editor can’t be opened"
        alert.informativeText =
            "\(error.localizedDescription)\n\n\(page.path)\n\nBuild the app again if the repo moved."
        alert.runModal()
    }

    func webViewWebContentProcessDidTerminate(_: WKWebView) {
        load()
    }
}

/// Without the context menu, which is only good for "Reload".
private final class PlainWebView: WKWebView {
    override func willOpenMenu(_ menu: NSMenu, with _: NSEvent) {
        menu.removeAllItems()
    }
}
