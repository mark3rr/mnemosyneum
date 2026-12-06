// =============================================================================
// Mnemosyneum -- iPhone app: tab "Start" = the dashboard (ADR-0162)
// -----------------------------------------------------------------------------
// File : DashboardView.swift (iOS target; uses LogoEinstellungen from
//        ../../shared/LogoClient.swift for the address)
// What : the real Mnemosyneum dashboard (live values, all tiles, the tile groups
//        of ADR-0156) inside the app. Deliberately the web page and not a native
//        rebuild: tiles, groups and new functions then appear here the moment
//        they exist on the server -- a native copy would lag behind (the owner
//        missed the tile groups in the app, 2026-12-06).
// Links: pages of the same origin (Logo, Jobs, Backup ...) stay in the app;
//        other services (chat, photos, Home Assistant) open in their app/Safari.
// Marker: the web view's user agent ends in "MnemoApp/1"; the web app's tab bar
//        (services/system/mnemo-tools/dashboard/app-nav.js) stays hidden then,
//        so there are not two tab bars on top of each other.
// Certificate: the Mnemosyneum root certificate must be installed and trusted on
//        the iPhone (Wiki "TLS-Zertifikate") -- like for the web app.
// =============================================================================
import SwiftUI
import WebKit
import UIKit

enum DashboardEinstellungen {
    static let standard = "https://mnemosyneum.fritz.box:1443"
    /// The app origin: the address paired for the logo tab, else the default.
    static var adresse: String { LogoEinstellungen.basis.isEmpty ? standard : LogoEinstellungen.basis }
}

struct DashboardView: View {
    @State private var neuLaden = 0      // changes -> the web view reloads
    var body: some View {
        NavigationStack {
            Group {
                if let url = URL(string: DashboardEinstellungen.adresse) {
                    DashboardWeb(url: url, neuLaden: neuLaden).ignoresSafeArea(edges: .bottom)
                } else {
                    Text("Adresse ungültig – unter Einstellungen → Logo prüfen.").padding()
                }
            }
            .navigationTitle("Mnemosyneum")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                Button { neuLaden += 1 } label: { Image(systemName: "arrow.clockwise") }
                    .accessibilityLabel("Neu laden")
            }
        }
    }
}

struct DashboardWeb: UIViewRepresentable {
    let url: URL
    let neuLaden: Int

    func makeCoordinator() -> Koordinator { Koordinator(start: url) }

    func makeUIView(context: Context) -> WKWebView {
        let konfiguration = WKWebViewConfiguration()
        // WebKit's default ending is "Mobile/15E148"; the marker goes after it.
        konfiguration.applicationNameForUserAgent = "Mobile/15E148 MnemoApp/1"
        let w = WKWebView(frame: .zero, configuration: konfiguration)
        w.load(URLRequest(url: url))
        w.navigationDelegate = context.coordinator
        w.uiDelegate = context.coordinator
        w.allowsBackForwardNavigationGestures = true
        let ziehen = UIRefreshControl()                          // pull down = reload
        ziehen.addTarget(context.coordinator, action: #selector(Koordinator.ziehen(_:)), for: .valueChanged)
        w.scrollView.refreshControl = ziehen
        context.coordinator.webView = w
        return w
    }

    func updateUIView(_ w: WKWebView, context: Context) {
        if context.coordinator.letztesNeuLaden != neuLaden {
            context.coordinator.letztesNeuLaden = neuLaden
            w.load(URLRequest(url: url))                         // back to the start page
        }
    }

    final class Koordinator: NSObject, WKNavigationDelegate, WKUIDelegate {
        let start: URL
        weak var webView: WKWebView?
        var letztesNeuLaden = 0
        init(start: URL) { self.start = start }

        @objc func ziehen(_ sender: UIRefreshControl) {
            webView?.reload()
            sender.endRefreshing()
        }

        private func gleicherUrsprung(_ ziel: URL) -> Bool {
            ziel.host == start.host && (ziel.port ?? 443) == (start.port ?? 443)
        }

        // Other services (chat, photos, HA ...) open outside -- like in the web app.
        func webView(_ w: WKWebView, decidePolicyFor aktion: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let ziel = aktion.request.url else { return decisionHandler(.cancel) }
            if ["http", "https"].contains(ziel.scheme ?? "") && !gleicherUrsprung(ziel)
                && aktion.navigationType == .linkActivated {
                UIApplication.shared.open(ziel)
                return decisionHandler(.cancel)
            }
            decisionHandler(.allow)
        }

        // target="_blank" links (tiles of other services) -> outside as well.
        func webView(_ w: WKWebView, createWebViewWith konfiguration: WKWebViewConfiguration,
                     for aktion: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
            if let ziel = aktion.request.url {
                if gleicherUrsprung(ziel) { w.load(URLRequest(url: ziel)) } else { UIApplication.shared.open(ziel) }
            }
            return nil
        }
    }
}
