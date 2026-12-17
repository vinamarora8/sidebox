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
            const { file, ...others } = await webkit.messageHandlers.get.postMessage(null);
            return { ...JSON.parse(file), ...others };
          },
          save: (layout) => webkit.messageHandlers.save.postMessage(JSON.stringify(layout)),
          saveImage: (png) => webkit.messageHandlers.saveImage.postMessage(png),
          image: (name) => webkit.messageHandlers.image.postMessage(name),
        };
        """

    private let page: URL
    private let root: URL
    private let file: LayoutFile
    private let images: Images
    private let connection: Connection
    private let choices: URL
    private var seen: (version: [Int], choices: NSDictionary, connected: Bool) = ([], [:], false)

    /// `root` has the same folders as the repo: configurator/, design/ and host/. The images are next
    /// to the layout file. `connectedLock` and `choices` are the helper's: see connected.py and
    /// choices.py in host/sidebox_host/.
    init(root: URL, layout: URL, connectedLock: URL, choices: URL, forDevelopment: Bool) {
        self.root = root
        // Absolute, to compare it with the URLs from WebKit. A bundle gives relative ones
        page = root.appending(path: "configurator/index.html").absoluteURL
        file = LayoutFile(layout, root: root)
        images = Images(folder: layout.deletingLastPathComponent().appending(path: "images"))
        connection = Connection(lockFile: connectedLock)
        self.choices = choices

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
        seen = look()

        for name in ["get", "save", "saveImage", "image"] {
            configuration.userContentController.addScriptMessageHandler(
                self, contentWorld: .page, name: name)
        }
        view.navigationDelegate = self
        view.uiDelegate = self
        load()
        // Polling, since it catches everything: a file can be replaced, deleted, or in a folder that
        // doesn't exist yet. It costs next to nothing: the layout file is only read if its date is
        // new, and the choices are small (~100KB).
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

    private func look() -> (version: [Int], choices: NSDictionary, connected: Bool) {
        // There is none until the helper has run
        let content = (try? Data(contentsOf: choices)) ?? Data()
        let offered = try? JSONSerialization.jsonObject(with: content) as? NSDictionary
        return (file.version, offered ?? [:], connection.isUp)
    }

    private func poll() {
        let now = look()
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
            return (try await answer(message.name, message.body as? String ?? ""), nil)
        } catch {
            return (nil, error.localizedDescription)
        }
    }

    private func answer(_ name: String, _ body: String) async throws -> Any {
        switch name {
        case "save":
            try await file.save(body)
            return true
        case "saveImage":
            guard let png = Data(base64Encoded: body) else {
                throw CocoaError(.fileReadCorruptFile)
            }
            return try images.save(png)
        case "image":
            return images.read(body)?.base64EncodedString() ?? NSNull()
        default:
            let content = try await file.read()
            // Not what's true right now: if that's newer than the last poll, and changes back before
            // the next one, the page would never hear about it
            return ["file": content, "choices": seen.choices, "connected": seen.connected]
        }
    }
}

extension Editor: WKUIDelegate {
    /// A web view has no dialog of its own to choose a file.
    func webView(
        _: WKWebView, runOpenPanelWith _: WKOpenPanelParameters, initiatedByFrame _: WKFrameInfo
    ) async -> [URL]? {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.image]
        return await panel.begin() == .OK ? panel.urls : nil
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
