// =============================================================================
// Mnemosyneum -- iPhone app: the dashboard's own pages
// -----------------------------------------------------------------------------
// The pages have a menu bar of their own at the bottom. Safari's in-app view
// (InAppBrowser) lays its round buttons over it, so own pages are shown in a
// WKWebView that reaches the bottom edge; close, back and reload sit on top.
// The page leaves room for the home indicator itself (viewport-fit=cover).
//
// WKWebView brings nothing along that Safari has: dialogs, downloads, microphone,
// links to a new tab and the private CA are handled here. Choosing files and
// taking a photo come from iOS. Signing in: DashboardSitzung.swift (ADR-0222).
// Other addresses open in Safari's view on top.
// =============================================================================
import SwiftUI
import WebKit

struct DashboardSeite: View {
    @Environment(\.dismiss) private var schliessen
    @StateObject private var m: SeitenModell

    init(url: URL) { _m = StateObject(wrappedValue: SeitenModell(url)) }

    var body: some View {
        ZStack(alignment: .top) {
            M.bg.ignoresSafeArea()
            SeitenWebView(web: m.web).ignoresSafeArea(edges: .bottom)
            if let f = m.fehler {
                VStack(spacing: 10) {
                    Text(mnemoT("Seite nicht erreichbar", "Page not reachable")).font(.headline).foregroundStyle(M.fg)
                    Text(f).font(.footnote).foregroundStyle(M.muted).multilineTextAlignment(.center)
                    Button(mnemoT("Erneut laden", "Load again")) { m.neuLaden() }.foregroundStyle(M.cyan)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity).padding(20)
                .background(M.bg.ignoresSafeArea())
            } else if m.laedt {
                ProgressView().tint(M.cyan).padding(.top, 40)
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) { leiste }
        .fullScreenCover(item: $m.fremd) { InAppBrowser(url: $0).ignoresSafeArea() }
        .task { await m.starten() }
    }

    private var leiste: some View {
        HStack(spacing: 4) {
            knopf("xmark", mnemoT("Schließen", "Close")) { schliessen() }
            knopf("chevron.left", mnemoT("Zurück", "Back")) { m.web.goBack() }
                .disabled(!m.zurueck).opacity(m.zurueck ? 1 : 0.3)
            Text(m.titel).font(.system(size: 14, weight: .semibold)).foregroundStyle(M.fg)
                .lineLimit(1).frame(maxWidth: .infinity)
            Color.clear.frame(width: 44, height: 44)          // keeps the title centred
            knopf("arrow.clockwise", mnemoT("Neu laden", "Reload")) { m.neuLaden() }
        }
        .padding(.horizontal, 6)
        .background(M.bg.ignoresSafeArea(edges: .top))
        .overlay(alignment: .bottom) { M.line2.frame(height: 1) }
    }

    private func knopf(_ bild: String, _ name: String, _ tun: @escaping () -> Void) -> some View {
        Button(action: tun) {
            Image(systemName: bild).font(.system(size: 17, weight: .semibold)).foregroundStyle(M.cyan)
                .frame(width: 44, height: 44).contentShape(Rectangle())
        }
        .buttonStyle(.plain).accessibilityLabel(name)
    }
}

private struct SeitenWebView: UIViewRepresentable {
    let web: WKWebView
    func makeUIView(context: Context) -> WKWebView { web }
    func updateUIView(_ w: WKWebView, context: Context) {}
}

@MainActor
final class SeitenModell: NSObject, ObservableObject {
    @Published var laedt = true
    @Published var zurueck = false
    @Published var titel = ""
    @Published var fehler: String?
    @Published var fremd: URL?

    let web: WKWebView
    private let start: URL
    private var gestartet = false
    private var versucht = false                            // signed in again, no page seen since
    private var beobachter: [NSKeyValueObservation] = []
    private var ablage: [ObjectIdentifier: URL] = [:]       // running downloads and their files

    init(_ url: URL) {
        start = url
        let k = WKWebViewConfiguration()
        // The normal store: session, language and local projects survive closing the page.
        k.websiteDataStore = .default()
        k.allowsInlineMediaPlayback = true
        k.applicationNameForUserAgent = "MnemoWeb/1"        // not "MnemoApp/": that hides the menu bar
        web = WKWebView(frame: .zero, configuration: k)
        super.init()
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.backgroundColor = .clear
        web.scrollView.contentInsetAdjustmentBehavior = .never
        beobachter = [
            web.observe(\.canGoBack) { [weak self] w, _ in MainActor.assumeIsolated { self?.zurueck = w.canGoBack } },
            web.observe(\.title) { [weak self] w, _ in MainActor.assumeIsolated { self?.titel = (w.title ?? "").replacingOccurrences(of: " · Mnemosyneum", with: "") } },
        ]
    }

    func starten() async {
        guard !gestartet else { return }
        gestartet = true
        await anmelden()
        web.load(URLRequest(url: start))
    }

    func neuLaden() {
        fehler = nil; laedt = true
        // After a failed first load there is no page yet that could reload.
        if web.url == nil { web.load(URLRequest(url: start)) } else { web.reload() }
    }

    @discardableResult
    private func anmelden(neu: Bool = false) async -> Bool {
        let geraet = UIDevice.current.userInterfaceIdiom == .pad ? "iPad" : "iPhone"
        guard await DashboardSitzung.anmelden(web.configuration.websiteDataStore.httpCookieStore,
                                              schluessel: Wissenskarte.schluessel, geraet: geraet, neu: neu) else { return false }
        angemeldet()
        return true
    }

    private func angemeldet() {
        let c = web.configuration.userContentController
        c.removeAllUserScripts()
        c.addUserScript(DashboardSitzung.skript)
    }

    /// Without the administrator key: the password kept behind Face ID, or typed once now.
    private func mitPasswort() async -> Bool {
        let speicher = web.configuration.websiteDataStore.httpCookieStore
        let geraet = UIDevice.current.userInterfaceIdiom == .pad ? "iPad" : "iPhone"
        var hinweis = mnemoT("Gib dein Dashboard-Passwort einmal ein. Danach genügt Face ID.", "Enter your dashboard password once. After that Face ID is enough.")
        if DashboardPasswort.vorhanden, let p = await DashboardPasswort.lesen(AppSperre.shared.kontext) {
            guard let f = await DashboardSitzung.anmelden(speicher, passwort: p, geraet: geraet) else { angemeldet(); return true }
            if f.falsch { DashboardPasswort.vergessen() }                 // it was changed
            hinweis = f.text
        }
        while let p = await passwortFragen(hinweis) {
            guard let f = await DashboardSitzung.anmelden(speicher, passwort: p, geraet: geraet) else {
                DashboardPasswort.merken(p); angemeldet(); return true
            }
            hinweis = f.text
        }
        return false
    }

    private func passwortFragen(_ text: String) async -> String? {
        guard let vc = oberster else { return nil }
        return await withCheckedContinuation { weiter in
            let a = UIAlertController(title: mnemoT("Am Dashboard anmelden", "Sign in to the dashboard"), message: text, preferredStyle: .alert)
            a.addTextField { $0.isSecureTextEntry = true; $0.textContentType = .password }
            a.addAction(UIAlertAction(title: mnemoT("Abbrechen", "Cancel"), style: .cancel) { _ in weiter.resume(returning: nil) })
            a.addAction(UIAlertAction(title: mnemoT("Anmelden", "Sign in"), style: .default) { [weak a] _ in weiter.resume(returning: a?.textFields?.first?.text ?? "") })
            vc.present(a, animated: true)
        }
    }

    /// The server did not accept the session after all (ended on the privacy page, new password):
    /// sign in again and go where the page wanted to. Once only: if it leads back here or
    /// signing in fails, the password form is shown.
    private func erneutAnmelden(_ seite: URL) {
        versucht = true; laedt = true
        Task {
            var drin = !Wissenskarte.schluessel.isEmpty
            if drin { drin = await anmelden(neu: true) }
            if !drin { drin = await mitPasswort() }
            web.load(URLRequest(url: drin ? DashboardSitzung.ziel(seite) ?? start : seite))
        }
    }

    private func melden(_ e: Error) {
        let n = e as NSError
        // Cancelled by a newer load, or turned into a download or into Safari's view.
        if n.code == NSURLErrorCancelled || (n.domain == "WebKitErrorDomain" && n.code == 102) { laedt = false; return }
        laedt = false; fehler = e.localizedDescription
    }

    private var oberster: UIViewController? {
        var vc = web.window?.rootViewController
        while let n = vc?.presentedViewController, !n.isBeingDismissed { vc = n }
        return vc
    }
}

// --- Navigation ----------------------------------------------------------------
extension SeitenModell: WKNavigationDelegate {
    func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge,
                 completionHandler: @escaping @MainActor (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        MnemoTrust.pruefen(challenge, completionHandler)
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if action.shouldPerformDownload {
            return decisionHandler(DashboardSitzung.eigene(action.sourceFrame.request.url) ? .download : .cancel)
        }
        // A new tab goes through createWebViewWith; frames inside a page are its own business.
        guard let ziel = action.targetFrame, ziel.isMainFrame else { return decisionHandler(.allow) }
        if DashboardSitzung.istAnmeldeseite(url), !versucht {
            decisionHandler(.cancel)
            return erneutAnmelden(url)
        }
        if DashboardSitzung.eigene(url) || ["about", "blob", "data"].contains(url.scheme ?? "") { return decisionHandler(.allow) }
        decisionHandler(.cancel)
        nachDraussen(url, action.navigationType == .linkActivated)
    }

    private func nachDraussen(_ url: URL, _ getippt: Bool) {
        laedt = false
        if ["http", "https"].contains(url.scheme?.lowercased() ?? "") { fremd = url }
        else if getippt { UIApplication.shared.open(url) }      // mail, phone, maps: only after a tap
    }

    func webView(_ webView: WKWebView, decidePolicyFor antwort: WKNavigationResponse,
                 decisionHandler: @escaping @MainActor (WKNavigationResponsePolicy) -> Void) {
        let kopf = (antwort.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        decisionHandler(!antwort.canShowMIMEType || kopf.lowercased().hasPrefix("attachment") ? .download : .allow)
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) { laedt = true; fehler = nil }
    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        laedt = false
        if !DashboardSitzung.istAnmeldeseite(webView.url) { versucht = false }
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { laedt = false }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { melden(error) }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { melden(error) }
    /// iOS ends the page's process when memory is short; without this the view stays white.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { neuLaden() }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }
}

// --- Dialogs, new tabs, microphone ----------------------------------------------
extension SeitenModell: WKUIDelegate {
    /// target="_blank": own pages stay in this view (swipe back returns), others open in Safari's.
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let u = action.request.url {
            if DashboardSitzung.eigene(u) { webView.load(URLRequest(url: u)) } else { nachDraussen(u, true) }
        }
        return nil
    }

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo,
                 type: WKMediaCaptureType, decisionHandler: @escaping @MainActor (WKPermissionDecision) -> Void) {
        // iOS asks for the app once; asking again on every page helps nobody.
        let eigene = frame.isMainFrame && DashboardSitzung.eigene(frame.request.url)
        decisionHandler(!eigene ? .deny : type == .microphone ? .grant : .prompt)
    }

    // Without these, confirm() is always "no" and prompt() always empty.
    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor () -> Void) {
        fragen(message, abbrechen: false) { _ in completionHandler() }
    }
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor (Bool) -> Void) {
        fragen(message) { completionHandler($0 != nil) }
    }
    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping @MainActor (String?) -> Void) {
        fragen(prompt, eingabe: defaultText ?? "", completionHandler)
    }

    /// nil = cancelled. WebKit insists on an answer, also when nothing can be shown.
    private func fragen(_ text: String, abbrechen: Bool = true, eingabe: String? = nil, _ fertig: @escaping @MainActor (String?) -> Void) {
        guard let vc = oberster else { return fertig(nil) }
        let a = UIAlertController(title: nil, message: text, preferredStyle: .alert)
        if let eingabe { a.addTextField { $0.text = eingabe } }
        if abbrechen { a.addAction(UIAlertAction(title: mnemoT("Abbrechen", "Cancel"), style: .cancel) { _ in fertig(nil) }) }
        a.addAction(UIAlertAction(title: "OK", style: .default) { [weak a] _ in fertig(a?.textFields?.first?.text ?? "") })
        vc.present(a, animated: true)
    }
}

// --- Downloads: into a temporary folder, then the share sheet ("In Dateien sichern") ---
extension SeitenModell: WKDownloadDelegate {
    func download(_ download: WKDownload, didReceive challenge: URLAuthenticationChallenge,
                  completionHandler: @escaping @MainActor (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        MnemoTrust.pruefen(challenge, completionHandler)
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping @MainActor (URL?) -> Void) {
        laedt = false
        if let h = response as? HTTPURLResponse, !(200...299).contains(h.statusCode) {
            completionHandler(nil)
            return fragen(mnemoT("Download fehlgeschlagen (\(h.statusCode)).", "Download failed (\(h.statusCode))."), abbrechen: false) { _ in }
        }
        let ordner = FileManager.default.temporaryDirectory.appendingPathComponent("mnemo-seite-" + UUID().uuidString, isDirectory: true)
        let name = (suggestedFilename as NSString).lastPathComponent
        guard (try? FileManager.default.createDirectory(at: ordner, withIntermediateDirectories: true)) != nil else { return completionHandler(nil) }
        let datei = ordner.appendingPathComponent(name.isEmpty || name.hasPrefix(".") ? "download" : name)
        ablage[ObjectIdentifier(download)] = datei
        completionHandler(datei)
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let datei = ablage.removeValue(forKey: ObjectIdentifier(download)) else { return }
        let weg = { _ = try? FileManager.default.removeItem(at: datei.deletingLastPathComponent()) }
        guard let vc = oberster else { return weg() }
        let teilen = UIActivityViewController(activityItems: [datei], applicationActivities: nil)
        teilen.completionWithItemsHandler = { art, fertig, _, _ in if fertig || art == nil { weg() } }
        teilen.popoverPresentationController?.sourceView = web       // iPad
        teilen.popoverPresentationController?.sourceRect = CGRect(x: web.bounds.midX, y: web.bounds.midY, width: 1, height: 1)
        vc.present(teilen, animated: true)
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        guard let datei = ablage.removeValue(forKey: ObjectIdentifier(download)) else { return }
        try? FileManager.default.removeItem(at: datei.deletingLastPathComponent())
        fragen(mnemoT("Download fehlgeschlagen: ", "Download failed: ") + error.localizedDescription, abbrechen: false) { _ in }
    }
}
