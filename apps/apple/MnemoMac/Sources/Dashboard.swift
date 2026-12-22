// =============================================================================
// Dashboard.swift -- the Mnemosyneum dashboard in a Mac app window
// -----------------------------------------------------------------------------
// The menu in Oberflaeche.swift opens the window scene in MnemoMacApp.swift.
// WebKit uses Einstellungen.dashboard and the same CA as the agent, so new
// tiles appear without a native rebuild (ADR-0162). The native file panels
// are limited to named pages on that dashboard (ADR-0184, ADR-0201).
// =============================================================================
import AppKit
import SwiftUI
import UniformTypeIdentifiers
import WebKit

/// Kennung der Dashboard-Fenster-Szene; das Menü öffnet sie darüber.
enum DashboardFensterID {
    static let wert = "dashboard"
}

struct DashboardFenster: View {
    @State private var laedt = true
    @State private var fehler: String?
    @State private var neuLaden = 0

    private var adresse: URL? { URL(string: Einstellungen.dashboard) }

    var body: some View {
        ZStack(alignment: .top) {
            Farbe.hintergrund.ignoresSafeArea()
            if let url = adresse {
                DashboardWebView(url: url, laedt: $laedt, fehler: $fehler)
                    .id(neuLaden)   // "Erneut laden" erzeugt die WebView neu
            } else {
                Text("Keine Dashboard-Adresse. In den Einstellungen eintragen.")
                    .foregroundStyle(Farbe.gedaempft).padding()
            }
            if laedt { ProgressView().tint(Farbe.cyan).padding(.top, 10) }
            if let f = fehler {
                VStack(spacing: 8) {
                    Text("Dashboard nicht erreichbar").font(.headline).foregroundStyle(Farbe.text)
                    Text(f).font(.caption).foregroundStyle(Farbe.gedaempft).multilineTextAlignment(.center)
                    Button("Erneut laden") { fehler = nil; laedt = true; neuLaden += 1 }
                }
                .padding(20)
            }
        }
        .toolbar {
            ToolbarItem {
                Button { fehler = nil; laedt = true; neuLaden += 1 } label: { Image(systemName: "arrow.clockwise") }
                    .help("Neu laden")
            }
        }
        .frame(minWidth: 480, minHeight: 560)
    }
}

// --- WKWebView (macOS) --------------------------------------------------------
struct DashboardWebView: NSViewRepresentable {
    let url: URL
    @Binding var laedt: Bool
    @Binding var fehler: String?

    func makeCoordinator() -> Koordinator { Koordinator(self) }

    func makeNSView(context: Context) -> WKWebView {
        // The default data store keeps the /mac key and local Forma project.
        let w = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
        w.allowsBackForwardNavigationGestures = true
        w.navigationDelegate = context.coordinator
        w.uiDelegate = context.coordinator
        w.load(URLRequest(url: url))
        return w
    }

    func updateNSView(_ w: WKWebView, context: Context) {}

    final class Koordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
        let eltern: DashboardWebView
        private weak var activePanel: NSSavePanel?
        init(_ e: DashboardWebView) { eltern = e }

        // Use the same CA checks as URLSession (ServerAPI.swift).
        func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge,
                     completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            MnemoVertrauen.pruefen(challenge, completionHandler)
        }

        // Even a reload to the same URL invalidates the previous document's request.
        func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
            activePanel?.cancel(nil)
            activePanel = nil
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { eltern.laedt = false }
        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { melden(error) }
        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { melden(error) }
        private func melden(_ e: Error) { eltern.laedt = false; eltern.fehler = e.localizedDescription }

        // Keep links with target="_blank" in this window and its trusted session.
        func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                     for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let u = action.request.url { webView.load(URLRequest(url: u)) }
            return nil
        }

        // Match both the actual security origin and the exact visible document.
        private static func sameOrigin(_ url: URL, _ dashboard: URL) -> Bool {
            guard dashboard.scheme?.lowercased() == "https", let host = dashboard.host, !host.isEmpty else { return false }
            return url.scheme?.lowercased() == "https" && url.host?.lowercased() == host.lowercased()
                && (url.port ?? 443) == (dashboard.port ?? 443) && url.user == nil && url.password == nil
        }

        private func trustedPage(_ webView: WKWebView, _ frame: WKFrameInfo) -> URL? {
            let origin = frame.securityOrigin
            guard frame.isMainFrame, !webView.isLoading,
                  let page = webView.url, let source = frame.request.url,
                  Self.sameOrigin(page, eltern.url), Self.sameOrigin(source, page),
                  source.path(percentEncoded: true) == page.path(percentEncoded: true),
                  origin.protocol == "https", origin.host.lowercased() == page.host?.lowercased(),
                  (origin.port == 0 ? 443 : origin.port) == (page.port ?? 443) else { return nil }
            return page
        }

        // Nil denies a picker. Unrestricted formats apply only to existing
        // dashboard tools that handle several different file types.
        private static func importFormats(_ path: String) -> [String]? {
            switch path {
            case "/studio.html": return ["mp4", "mov", "mkv", "webm"]
            case "/forma-cad/", "/forma-cad/index.html": return ["forma", "json", "stl", "step", "stp", "3dm", "dwg", "dxf"]
            case "/slicer.html": return ["stl"]
            case "/3d", "/backup", "/gesundheit", "/import", "/karte", "/logo", "/webflyer": return []
            default: return nil
            }
        }

        func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                     initiatedByFrame frame: WKFrameInfo,
                     completionHandler: @escaping @MainActor ([URL]?) -> Void) {
            guard !parameters.allowsDirectories, activePanel == nil,
                  let window = webView.window, window.isVisible, window.attachedSheet == nil,
                  let page = trustedPage(webView, frame),
                  let formats = Self.importFormats(page.path(percentEncoded: true)) else {
                return completionHandler(nil)
            }

            let panel = NSOpenPanel()
            panel.canChooseFiles = true
            panel.canChooseDirectories = false
            panel.allowsMultipleSelection = formats.isEmpty && parameters.allowsMultipleSelection
            panel.resolvesAliases = false
            let german = Locale.preferredLanguages.first?.hasPrefix("de") ?? true
            if page.path == "/studio.html" {
                panel.message = german
                    ? "Eigenes Video für das Kreativstudio auswählen (MP4, MOV, MKV oder WebM)"
                    : "Choose your own video for Creative studio (MP4, MOV, MKV or WebM)"
            } else if page.path == "/slicer.html" {
                panel.message = german ? "Eigene STL-Datei auswählen (bis 16 MiB)" : "Choose your own STL file (up to 16 MiB)"
            } else if !formats.isEmpty {
                panel.message = german ? "Projekt oder Modell in Forma CAD öffnen" : "Open a project or model in Forma CAD"
            }
            if !formats.isEmpty {
                panel.allowedContentTypes = formats.compactMap { UTType(filenameExtension: $0) }
            }
            activePanel = panel
            panel.beginSheetModal(for: window) { [weak self, weak webView] response in
                defer { if self?.activePanel === panel { self?.activePanel = nil } }
                guard response == .OK, self?.activePanel === panel,
                      let webView, !webView.isLoading, webView.url == page,
                      !panel.urls.isEmpty, panel.allowsMultipleSelection || panel.urls.count == 1 else {
                    return completionHandler(nil)
                }
                for file in panel.urls {
                    guard file.isFileURL, formats.isEmpty || formats.contains(file.pathExtension.lowercased()),
                          let info = try? file.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .isAliasFileKey]),
                          info.isRegularFile == true, info.isSymbolicLink != true, info.isAliasFile != true else {
                        return completionHandler(nil)
                    }
                }
                completionHandler(panel.urls)
            }
        }

        // ADR-0201: CAD and G-code exports are browser-generated blobs. Only
        // the packaged offline copy is a direct HTTPS download.
        private static func exportFormats(_ url: URL, from page: URL) -> [String] {
            let path = page.path(percentEncoded: true)
            let cad = path == "/forma-cad/" || path == "/forma-cad/index.html"
            if cad, sameOrigin(url, page), url.path(percentEncoded: true) == "/forma-cad/Forma-Offline.zip",
               url.query == nil, url.fragment == nil { return ["zip"] }
            guard url.scheme == "blob", let origin = URL(string: String(url.absoluteString.dropFirst(5))),
                  sameOrigin(origin, page) else { return [] }
            if cad { return ["forma", "stl", "step", "3dm", "dxf", "svg"] }
            return path == "/slicer.html" ? ["gcode"] : []
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping @MainActor (WKNavigationActionPolicy) -> Void) {
            guard action.shouldPerformDownload, let page = trustedPage(webView, action.sourceFrame),
                  let url = action.request.url, !Self.exportFormats(url, from: page).isEmpty else {
                return decisionHandler(.allow)
            }
            decisionHandler(.download)
        }

        func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
            download.delegate = self
        }

        func download(_ download: WKDownload, didReceive challenge: URLAuthenticationChallenge,
                      completionHandler: @escaping @MainActor (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            MnemoVertrauen.pruefen(challenge, completionHandler)
        }

        func download(_ download: WKDownload, willPerformHTTPRedirection response: HTTPURLResponse,
                      newRequest request: URLRequest, decisionHandler: @escaping @MainActor (WKDownload.RedirectPolicy) -> Void) {
            decisionHandler(.cancel)
        }

        func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                      suggestedFilename: String, completionHandler: @escaping @MainActor (URL?) -> Void) {
            let name = (suggestedFilename as NSString).lastPathComponent
            let ext = (name as NSString).pathExtension.lowercased()
            guard activePanel == nil, let webView = download.webView, !webView.isLoading,
                  let window = webView.window, window.isVisible, window.attachedSheet == nil,
                  let page = webView.url, Self.sameOrigin(page, eltern.url),
                  let request = download.originalRequest?.url,
                  Self.exportFormats(request, from: page).contains(ext),
                  request.scheme == "blob" || (response as? HTTPURLResponse)?.statusCode == 200,
                  let type = UTType(filenameExtension: ext) else { return completionHandler(nil) }

            // WebKit requires a new destination. Never remove an existing file.
            let panel = NSSavePanel()
            panel.nameFieldStringValue = name
            panel.allowedContentTypes = [type]
            panel.isExtensionHidden = false
            panel.message = (Locale.preferredLanguages.first?.hasPrefix("de") ?? true)
                ? "Als neue Datei speichern. Wähle einen freien Namen."
                : "Save as a new file. Choose an unused name."
            activePanel = panel
            panel.beginSheetModal(for: window) { [weak self, weak webView] response in
                defer { if self?.activePanel === panel { self?.activePanel = nil } }
                guard response == .OK, self?.activePanel === panel, let webView, !webView.isLoading,
                      webView.url == page, let file = panel.url, file.isFileURL,
                      file.pathExtension.lowercased() == ext, !FileManager.default.fileExists(atPath: file.path) else {
                    return completionHandler(nil)
                }
                completionHandler(file)
            }
        }
    }
}
