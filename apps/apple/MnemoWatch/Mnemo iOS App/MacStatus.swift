// =============================================================================
// MacStatus.swift -- the Mac agent as seen from the iPhone (ADR-0172)
// -----------------------------------------------------------------------------
// Talks to the administrator routes of the Mac agent with the administrator key
// the iPhone already keeps in the Keychain (Wissenskarte.schluessel, set in
// Einstellungen -> Verbindungen). Without that key nothing is shown or sent.
//   GET  /v1/mac            status, last messages, photo setting (MacPanel.swift)
//   POST /v1/mac/nachricht  message to the app (admin key = to the app)
//   POST /v1/mac/selbst     "run now" for a tool, same as the menu of the Mac app
// Only the fields the panel needs are decoded; the rest of the answer is ignored.
// Used by: DashboardView (ContentView.swift) and MacPanel.swift.
// =============================================================================
import Foundation

/// The parts of GET /v1/mac the phone shows.
struct MacStatus: Decodable {
    struct Mac: Decodable {
        let rechner: String?
        let version: String?
        let zuletzt: Double?
    }
    struct Fotos: Decodable { let aktiv: Bool }
    /// A message in either direction: richtung "server" = to the app, "mac" = from the app.
    struct Nachricht: Decodable, Identifiable {
        let id: String
        let richtung: String
        let text: String
        let zeit: Double
    }
    let online: Bool
    let mac: Mac?
    let fotos: Fotos?
    let nachrichten: [Nachricht]?
}

/// Tools the phone may start, as the Mac app offers them in its menu.
enum MacWerkzeug {
    static let icloud = "icloud_sync"
    static let fotos = "fotos_sync"
}

enum MacClient {
    /// nil when there is no key, the server is unreachable, or the answer is not as expected.
    static func laden() async -> MacStatus? {
        guard let daten = try? await anfrage("GET", "/v1/mac", koerper: nil) else { return nil }
        return try? JSONDecoder().decode(MacStatus.self, from: daten)
    }

    /// Sends a message to the Mac app; returns false when it was not accepted.
    static func senden(_ text: String) async -> Bool {
        let bereinigt = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !bereinigt.isEmpty else { return false }
        return (try? await anfrage("POST", "/v1/mac/nachricht", koerper: ["text": bereinigt])) != nil
    }

    /// "Run now" for one tool; the Mac app fetches it within its next report.
    static func jetzt(_ werkzeug: String) async -> Bool {
        (try? await anfrage("POST", "/v1/mac/selbst", koerper: ["werkzeug": werkzeug])) != nil
    }

    /// One request to the Job API with the administrator key. Throws on any failure.
    private static func anfrage(_ methode: String, _ pfad: String, koerper: [String: String]?) async throws -> Data {
        let schluessel = Wissenskarte.schluessel
        guard !schluessel.isEmpty, let basis = DiensteClient.konfigURL,
              let url = URL(string: pfad, relativeTo: basis)?.absoluteURL else { throw HAFehler.ungueltigeAdresse }
        var r = URLRequest(url: url)
        r.httpMethod = methode
        r.timeoutInterval = 8
        r.setValue(schluessel, forHTTPHeaderField: "X-Mnemo-Api-Key")
        if let koerper {
            r.setValue("application/json", forHTTPHeaderField: "Content-Type")
            r.httpBody = try JSONSerialization.data(withJSONObject: koerper)
        }
        let (daten, antwort) = try await MnemoTrust.session.data(for: r)
        guard let code = (antwort as? HTTPURLResponse)?.statusCode, (200...299).contains(code) else {
            throw HAFehler.ungueltigeAdresse
        }
        return daten
    }
}
