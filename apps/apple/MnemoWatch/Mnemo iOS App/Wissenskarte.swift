// =============================================================================
// Mnemosyneum -- iPhone-App: Semantische Wissenskarte
// -----------------------------------------------------------------------------
// Datei : Wissenskarte.swift
// Zweck : Die fertige Web-Seite wissenskarte.html (Dashboard-Server :1443)
//         in einer WKWebView zeigen -- Zoom, Klick-Panel und die Aktionen
//         "Auffrischen"/"Vergessen" kommen von der Seite selbst.
// Auth  : Daten und Aktionen laufen ueber die job_api und brauchen den
//         Job-API-Schluessel (Header X-Mnemo-Api-Key). Die Seite liest ihn aus
//         localStorage["mnemoJobApiKey"]; die App legt ihn vor dem Laden dort
//         ab (WKUserScript at documentStart). Gespeichert wird er nur im
//         Schluesselbund (Keychain), die WebView nutzt einen fluechtigen
//         Datenspeicher, damit er nicht zusaetzlich auf der Platte landet.
// Zugang: Nur fuer Verwalter (die Karte enthaelt Kurzfassungen privater
//         Objekte) -> der Eintrag im Dashboard erscheint erst, wenn ein
//         Schluessel hinterlegt ist.
// =============================================================================
import SwiftUI
import WebKit
import Security

// --- Schluesselbund ------------------------------------------------------------
enum Schluesselbund {
    private static let dienst = "de.mnemosyneum.Mnemo"

    static func lesen(_ konto: String) -> String {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: dienst,
                                kSecAttrAccount as String: konto,
                                kSecReturnData as String: true,
                                kSecMatchLimit as String: kSecMatchLimitOne]
        var r: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &r) == errSecSuccess,
              let d = r as? Data, let s = String(data: d, encoding: .utf8) else { return "" }
        return s
    }

    static func schreiben(_ konto: String, _ wert: String) {
        let basis: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                    kSecAttrService as String: dienst,
                                    kSecAttrAccount as String: konto]
        SecItemDelete(basis as CFDictionary)
        guard !wert.isEmpty else { return }
        var neu = basis
        neu[kSecValueData as String] = Data(wert.utf8)
        neu[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(neu as CFDictionary, nil)
    }
}

enum Wissenskarte {
    private static let konto = "job_api_key"
    static var schluessel: String {
        get { Schluesselbund.lesen(konto) }
        set { Schluesselbund.schreiben(konto, newValue) }
    }
    /// Gleicher Server wie die Telemetrie (Einstellungen -> Dashboard).
    static var url: URL? {
        guard var c = URLComponents(string: Einstellungen.stats) else { return nil }
        c.path = "/wissenskarte.html"; c.query = nil
        return c.url
    }
}

// --- Ansicht -------------------------------------------------------------------
struct WissenskarteView: View {
    @Environment(\.dismiss) private var schliessen
    @State private var laedt = true
    @State private var fehler: String?
    @State private var neuLaden = 0

    var body: some View {
        ZStack(alignment: .top) {
            M.bg.ignoresSafeArea()
            if let url = Wissenskarte.url {
                KartenWebView(url: url, schluessel: Wissenskarte.schluessel, laedt: $laedt, fehler: $fehler)
                    .id(neuLaden)
                    .ignoresSafeArea(edges: .bottom)
            }
            if laedt { ProgressView().tint(M.cyan).padding(.top, 60) }
            if let f = fehler {
                VStack(spacing: 10) {
                    Text("Wissenskarte nicht erreichbar").font(.headline).foregroundStyle(M.fg)
                    Text(f).font(.footnote).foregroundStyle(M.muted).multilineTextAlignment(.center)
                    Button("Erneut laden") { fehler = nil; laedt = true; neuLaden += 1 }
                        .foregroundStyle(M.cyan)
                }
                .padding(20).padding(.top, 60)
            }
        }
        .safeAreaInset(edge: .top) {
            HStack {
                Text("WISSENSKARTE").font(.system(size: 13, weight: .bold, design: .monospaced))
                    .tracking(2).foregroundStyle(M.title)
                Spacer()
                Button { fehler = nil; laedt = true; neuLaden += 1 } label: { Image(systemName: "arrow.clockwise") }
                    .padding(.trailing, 14)
                Button { schliessen() } label: { Image(systemName: "xmark.circle.fill").font(.title3) }
            }
            .foregroundStyle(M.cyan)
            .padding(.horizontal, 16).padding(.vertical, 10)
            .background(Color(hex: 0x060912, 0.92))
        }
    }
}

struct KartenWebView: UIViewRepresentable {
    let url: URL
    let schluessel: String
    @Binding var laedt: Bool
    @Binding var fehler: String?

    func makeCoordinator() -> Koordinator { Koordinator(self) }

    func makeUIView(context: Context) -> WKWebView {
        let k = WKWebViewConfiguration()
        k.websiteDataStore = .nonPersistent()
        // Schluessel vor dem Seitenskript in localStorage legen. JSON-kodiert,
        // damit Sonderzeichen im Schluessel das Skript nicht brechen.
        if let json = try? JSONSerialization.data(withJSONObject: [schluessel]),
           let arr = String(data: json, encoding: .utf8) {
            let js = "try{localStorage.setItem('mnemoJobApiKey',\(arr)[0]);}catch(e){}"
            k.userContentController.addUserScript(
                WKUserScript(source: js, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        let w = WKWebView(frame: .zero, configuration: k)
        w.navigationDelegate = context.coordinator
        w.uiDelegate = context.coordinator
        w.isOpaque = false
        w.backgroundColor = .clear
        w.scrollView.backgroundColor = .clear
        w.scrollView.contentInsetAdjustmentBehavior = .never
        w.load(URLRequest(url: url))
        return w
    }
    func updateUIView(_ w: WKWebView, context: Context) {}

    final class Koordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        let eltern: KartenWebView
        init(_ e: KartenWebView) { eltern = e }

        // Private Caddy-CA: gleiche Pruefung wie MnemoTrust (Shared/MnemoKern.swift).
        func webView(_ webView: WKWebView, didReceive challenge: URLAuthenticationChallenge,
                     completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
            MnemoTrust.pruefen(challenge, completionHandler)
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { eltern.laedt = false }
        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { melden(error) }
        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { melden(error) }
        private func melden(_ e: Error) {
            eltern.laedt = false
            eltern.fehler = e.localizedDescription
        }

        // Links mit target="_blank" (Original-Quelle im Panel) -> Safari.
        func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                     for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let u = action.request.url { UIApplication.shared.open(u) }
            return nil
        }

        // JavaScript-Dialoge: ohne diese liefert confirm() in WKWebView immer
        // "false" -- dann ginge "Vergessen" (mit Bestaetigung) nie durch.
        func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
            dialog(webView, message, abbrechen: false) { _ in completionHandler() }
        }
        func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
            dialog(webView, message, abbrechen: true, completionHandler)
        }
        private func dialog(_ w: WKWebView, _ text: String, abbrechen: Bool, _ fertig: @escaping (Bool) -> Void) {
            guard let vc = w.window?.rootViewController?.obersterVC else { fertig(false); return }
            let a = UIAlertController(title: nil, message: text, preferredStyle: .alert)
            if abbrechen { a.addAction(UIAlertAction(title: "Abbrechen", style: .cancel) { _ in fertig(false) }) }
            a.addAction(UIAlertAction(title: "OK", style: abbrechen ? .destructive : .default) { _ in fertig(true) })
            vc.present(a, animated: true)
        }
    }
}

private extension UIViewController {
    var obersterVC: UIViewController { presentedViewController?.obersterVC ?? self }
}
