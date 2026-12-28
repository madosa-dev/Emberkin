import AppKit
import WebKit

// WebKit's default link menu includes "Copy Link" and "Open in New Window".
// Keep text editing via the Edit menu, and never export the private origin.
private final class Page: WKWebView {
    override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        menu.removeAllItems()
    }
}

@MainActor final class Browser: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    let service: Service
    let view: WKWebView
    let onClose: () -> Void
    let onFailure: () -> Void

    init(_ service: Service, close: @escaping () -> Void, failed: @escaping () -> Void) {
        self.service = service
        self.onClose = close
        self.onFailure = failed
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        // The admin tool normally passes a private URL to a system browser.
        // Keep it in the authenticated view instead. Plain-text selections
        // also avoid WebKit's automatic HTML source URL on the pasteboard.
        let script = """
        document.addEventListener('click', e => {
          if (e.target.closest('[data-tool="admin"]')) {
            e.preventDefault(); e.stopImmediatePropagation(); location.assign('/');
          }
        }, true);
        document.addEventListener('dragstart', e => e.preventDefault(), true);
        document.addEventListener('copy', e => {
          const el = document.activeElement;
          if (el && el.matches('input,textarea')) return;
          e.preventDefault();
          const text = getSelection().toString();
          if (!text.includes(location.origin)) e.clipboardData.setData('text/plain', text);
        }, true);
        """
        config.userContentController.addUserScript(WKUserScript(source: script, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        view = Page(frame: .zero, configuration: config)
        super.init()
        view.navigationDelegate = self
        view.uiDelegate = self
        view.allowsMagnification = true
        let cookie = HTTPCookie(properties: [.name:"emberkin_admin", .value:service.handle.token,
            .domain:"127.0.0.1", .path:"/", HTTPCookiePropertyKey("HttpOnly"):"TRUE",
            .sameSitePolicy:"Strict", .discard:"TRUE"])!
        config.websiteDataStore.httpCookieStore.setCookie(cookie) { [weak self] in self?.home() }
    }

    func home() {
        view.load(URLRequest(url: URL(string: service.handle.origin + "/launcher")!))
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if service.handle.owns(url) {
            if action.shouldPerformDownload { return decisionHandler(.download) }
            if action.targetFrame == nil {
                webView.load(action.request)
                return decisionHandler(.cancel)
            }
            return decisionHandler(.allow)
        }
        if action.navigationType == .linkActivated, service.handle.external(url) {
            NSWorkspace.shared.open(url)
        }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        guard let url = response.response.url, service.handle.owns(url) else { return decisionHandler(.cancel) }
        let http = response.response as? HTTPURLResponse
        let attachment = http?.value(forHTTPHeaderField: "Content-Disposition")?.lowercased().hasPrefix("attachment") == true
        decisionHandler(attachment || !response.canShowMIMEType ? .download : .allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }
    func download(_ download: WKDownload, willPerformHTTPRedirection response: HTTPURLResponse,
                  newRequest request: URLRequest, decisionHandler: @escaping (WKDownload.RedirectPolicy) -> Void) {
        decisionHandler(.cancel)
    }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        guard let url = response.url, service.handle.owns(url), let window = view.window else { return completionHandler(nil) }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = (suggestedFilename as NSString).lastPathComponent
        panel.beginSheetModal(for: window) { answer in completionHandler(answer == .OK ? panel.url : nil) }
    }
    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard let window = view.window else { return completionHandler(nil) }
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.canChooseFiles = !parameters.allowsDirectories
        panel.beginSheetModal(for: window) { answer in completionHandler(answer == .OK ? panel.urls : nil) }
    }
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.runModal()
        completionHandler()
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: tr("Cancel","Abbrechen"))
        completionHandler(alert.runModal() == .alertFirstButtonReturn)
    }
    func webViewDidClose(_ webView: WKWebView) { onClose() }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { onFailure() }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code != NSURLErrorCancelled { onFailure() }
    }
}
