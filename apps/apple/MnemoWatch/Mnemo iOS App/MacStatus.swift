// =============================================================================
// MacStatus.swift -- status of the Mac agent on the iPhone dashboard (ADR-0172)
// -----------------------------------------------------------------------------
// Reads GET /v1/mac, the administrator view of the Mac agent (same data as the
// page /mac). That route needs an administrator key, so the iPhone uses the
// administrator key it already keeps in the Keychain (Wissenskarte.schluessel,
// set in Einstellungen -> Verbindungen). Without that key the chip simply does
// not appear -- nothing about the Mac is shown to anyone else.
// Only the few fields the chip needs are decoded; the rest of the answer is ignored.
// Used by: DashboardView (ContentView.swift), chip in LaufzeitPanel.
// =============================================================================
import Foundation

/// The parts of GET /v1/mac the dashboard shows.
struct MacStatus: Decodable {
    struct Mac: Decodable {
        let rechner: String?
        let version: String?
        let zuletzt: Double?
    }
    let online: Bool
    let mac: Mac?
}

enum MacClient {
    /// nil when there is no key, the server is unreachable, or the answer is not as expected.
    static func laden() async -> MacStatus? {
        let schluessel = Wissenskarte.schluessel
        guard !schluessel.isEmpty, let basis = DiensteClient.konfigURL,
              let url = URL(string: "/v1/mac", relativeTo: basis)?.absoluteURL else { return nil }
        var r = URLRequest(url: url)
        r.timeoutInterval = 8
        r.setValue(schluessel, forHTTPHeaderField: "X-Mnemo-Api-Key")
        guard let (daten, antwort) = try? await MnemoTrust.session.data(for: r),
              (antwort as? HTTPURLResponse)?.statusCode == 200 else { return nil }
        return try? JSONDecoder().decode(MacStatus.self, from: daten)
    }
}
