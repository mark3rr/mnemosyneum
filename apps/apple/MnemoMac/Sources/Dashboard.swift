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
import SwiftUI
import WebKit
import AppKit   // NSOpenPanel für den Datei-Dialog der WKWebView (Upload, ADR-0184)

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
        init(_ e: DashboardWebView) { eltern = e }

        // Private Caddy-CA: gleiche Prüfung wie bei URLSession (ServerAPI.swift).
        func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge,
                     completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            MnemoVertrauen.pruefen(challenge, completionHandler)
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

        // ADR-0184: Ohne diese Methode öffnet eine macOS-WKWebView KEINEN Datei-
        // Dialog für ein <input type="file"> -- der Hochladen-Knopf im Studio bliebe
        // wirkungslos. Der Nutzer wählt im Finder-Dialog aus Dateien (und über die
        // Seitenleiste „Medien“ auch aus der Fotos-Mediathek).
        func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                     initiatedByFrame frame: WKFrameInfo,
                     completionHandler: @escaping ([URL]?) -> Void) {
            let panel = NSOpenPanel()
            panel.canChooseFiles = true
            panel.canChooseDirectories = false
            panel.allowsMultipleSelection = parameters.allowsMultipleSelection
            let fertig: (NSApplication.ModalResponse) -> Void = { antwort in
                completionHandler(antwort == .OK ? panel.urls : nil)
            }
            if let window = webView.window {
                panel.beginSheetModal(for: window, completionHandler: fertig)
            } else {
                panel.begin(completionHandler: fertig)
            }
        }
    }
}
