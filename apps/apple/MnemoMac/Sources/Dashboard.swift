// =============================================================================
// Dashboard.swift -- das Mnemosyneum-Dashboard als Fenster in der Mac-App
// -----------------------------------------------------------------------------
// Zeigt das Web-Dashboard (und darüber alle Dienst-Seiten, u. a. /mac mit dem
// Erinnerungs-Schalter) in einer WKWebView IN der App. Grund: der Safari/Browser
// am Mac lädt die Seite oft nicht (die private Caddy-CA ist dort nicht als
// vertrauenswürdig hinterlegt, teils auch ein DNS-Problem). Die App kennt die CA
// (MnemoVertrauen) und erreicht denselben Host wie der Agent -- so lädt es hier
// zuverlässig. Bewusst die echte Web-Seite statt eines nativen Nachbaus: neue
// Kacheln und Funktionen erscheinen sofort (gleiche Entscheidung wie in der
// iPhone-App, ADR-0162).
//
// Adresse: Einstellungen.dashboard (Standard: Proxy-Port 1443 am Server-Host).
// Geöffnet über: MenueMenue ("Dashboard öffnen", Oberflaeche.swift) und die
// Fenster-Szene in MnemoMacApp.swift.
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
        // Standard-Datenspeicher (persistent): ein auf /mac eingegebener
        // Verwalter-Schlüssel bleibt so über Neustarts hinweg erhalten.
        let w = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
        w.navigationDelegate = context.coordinator
        w.uiDelegate = context.coordinator
        w.load(URLRequest(url: url))
        return w
    }

    func updateNSView(_ w: WKWebView, context: Context) {}

    final class Koordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        let eltern: DashboardWebView
        private weak var activePanel: NSOpenPanel?
        init(_ e: DashboardWebView) { eltern = e }

        // Private Caddy-CA: gleiche Prüfung wie bei URLSession (ServerAPI.swift).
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

        // Links mit target="_blank" im selben Fenster laden -- der externe Browser
        // des Nutzers funktioniert ja gerade nicht.
        func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                     for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let u = action.request.url { webView.load(URLRequest(url: u)) }
            return nil
        }

        // ADR-0184: only dashboard pages with their own file inputs get a picker.
        // Match the actual security origin as well as the visible document URL.
        private static func allowsPicker(_ page: URL, dashboard: URL) -> Bool {
            guard dashboard.scheme?.lowercased() == "https", let host = dashboard.host, !host.isEmpty,
                  page.scheme?.lowercased() == "https", page.host?.lowercased() == host.lowercased(),
                  (page.port ?? 443) == (dashboard.port ?? 443), page.user == nil, page.password == nil else {
                return false
            }
            return ["/studio.html", "/3d", "/backup", "/gesundheit", "/import", "/karte", "/logo", "/webflyer"]
                .contains(page.path(percentEncoded: true))
        }

        func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                     initiatedByFrame frame: WKFrameInfo,
                     completionHandler: @escaping @MainActor ([URL]?) -> Void) {
            let origin = frame.securityOrigin
            guard frame.isMainFrame, !parameters.allowsDirectories, !webView.isLoading,
                  let window = webView.window, window.isVisible, window.attachedSheet == nil,
                  let page = webView.url, let source = frame.request.url,
                  Self.allowsPicker(page, dashboard: eltern.url),
                  Self.allowsPicker(source, dashboard: eltern.url), source.path == page.path,
                  origin.protocol == "https", origin.host.lowercased() == page.host?.lowercased(),
                  (origin.port == 0 ? 443 : origin.port) == (page.port ?? 443) else {
                return completionHandler(nil)
            }

            let studio = page.path == "/studio.html"
            let formats = ["mp4", "mov", "mkv", "webm"]
            let panel = NSOpenPanel()
            panel.canChooseFiles = true
            panel.canChooseDirectories = false
            panel.allowsMultipleSelection = !studio && parameters.allowsMultipleSelection
            panel.resolvesAliases = false
            if studio {
                let german = Locale.preferredLanguages.first?.hasPrefix("de") ?? true
                panel.message = german
                    ? "Eigenes Video für das Kreativstudio auswählen (MP4, MOV, MKV oder WebM)"
                    : "Choose your own video for Creative studio (MP4, MOV, MKV or WebM)"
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
                    guard file.isFileURL, !studio || formats.contains(file.pathExtension.lowercased()),
                          let info = try? file.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .isAliasFileKey]),
                          info.isRegularFile == true, info.isSymbolicLink != true, info.isAliasFile != true else {
                        return completionHandler(nil)
                    }
                }
                completionHandler(panel.urls)
            }
        }
    }
}
