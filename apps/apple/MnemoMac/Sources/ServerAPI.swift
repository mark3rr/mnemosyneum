// =============================================================================
// ServerAPI.swift -- talking to the Mnemosyneum (Job API /v1/mac, ADR-0172)
// -----------------------------------------------------------------------------
// Only outgoing HTTPS: the Mac never opens a port. Routes and fields are the
// contract in docs/architecture/MAC-AGENT.md:
//   POST /v1/mac/melden          report + fetch jobs (every ~30 s)
//   POST /v1/mac/ergebnis/<id>   result of one job
//   POST /v1/mac/ssh             public SSH key (approved on the page /mac)
//   POST /v1/mac/selbst          "run now" from the menu
//   POST /v1/mac/nachricht       message to the administrators; server messages come in melden
//   POST /v1/mac/rezepte         recipes read from Apple Notes (tool rezepte_lesen)
//   POST /v1/mac/musik/...       purchased songs (tool musik_kaeufe)
// TLS: the installation's own CA (mnemo-root.cer in the bundle) is added as an
// anchor -- the same trust as MnemoTrust in the iPhone app. System CAs stay
// valid too, so an Immich behind a public certificate also works.
// =============================================================================
import Foundation
import Security

// --- Answers from the server -------------------------------------------------
struct Auftrag: Decodable, Identifiable {
    let id: String
    let werkzeug: String
    let parameter: [String: String]?
}

/// A message from the administrators (ADR-0172, Nachrichtenkanal). Delivered once.
struct Nachricht: Decodable, Identifiable {
    let id: String
    let text: String
    let zeit: Double
}

struct MeldeAntwort: Decodable {
    struct Uebertragung: Decodable { let bereit: Bool; let benutzer: String; let ssh_gemeldet: Bool }
    struct Fotos: Decodable { let aktiv: Bool; let immich_url: String; let album: String }
    struct ICloud: Decodable { let ausschliessen: [String] }
    // ADR-0178: reminder lists the Mac manages + the changes it should apply now.
    struct Erinnerungen: Decodable {
        struct Aenderung: Decodable { let id: String; let liste: String; let titel: String; let aktion: String }
        let aktiv: Bool
        let listen: [String]?
        let offen: [Aenderung]?
    }
    let auftraege: [Auftrag]
    let intervall: Int
    let uebertragung: Uebertragung?
    let fotos: Fotos?
    let icloud: ICloud?
    let erinnerungen: Erinnerungen?
    let nachrichten: [Nachricht]?
}

struct ServerFehler: LocalizedError {
    let text: String
    var code = 0                      // HTTP status, 0 = no answer from the server
    var errorDescription: String? { text }
}

// --- Trust: the installation's own CA ------------------------------------------
final class MnemoVertrauen: NSObject, URLSessionDelegate {
    static let shared = MnemoVertrauen()
    lazy var session = URLSession(configuration: .default, delegate: self, delegateQueue: nil)

    private static let wurzel: SecCertificate? = {
        guard let url = Bundle.main.url(forResource: "mnemo-root", withExtension: "cer"),
              let daten = try? Data(contentsOf: url) else { return nil }
        return SecCertificateCreateWithData(nil, daten as CFData)
    }()

    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        Self.pruefen(challenge, completionHandler)
    }

    /// Server-Trust gegen die eigene CA prüfen (System-CAs bleiben gültig). Auch
    /// für WKWebView nutzbar (Dashboard.swift), nicht nur für URLSession.
    static func pruefen(_ challenge: URLAuthenticationChallenge,
                        _ completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              let trust = challenge.protectionSpace.serverTrust else {
            return completionHandler(.performDefaultHandling, nil)
        }
        if let wurzel {
            SecTrustSetAnchorCertificates(trust, [wurzel] as CFArray)
            SecTrustSetAnchorCertificatesOnly(trust, false)     // own CA AND the system's CAs
        }
        var fehler: CFError?
        if SecTrustEvaluateWithError(trust, &fehler) {
            completionHandler(.useCredential, URLCredential(trust: trust))
        } else {
            completionHandler(.cancelAuthenticationChallenge, nil)
        }
    }
}

// --- Client --------------------------------------------------------------------
enum ServerAPI {
    private static func anfrage(_ pfad: String, json: [String: Any], timeout: TimeInterval = 30) async throws -> Data {
        guard let url = URL(string: Einstellungen.server + "/v1" + pfad), url.scheme == "https" else {
            // ATS is relaxed in project.yml, so plain http is refused here instead.
            throw ServerFehler(text: "Server-Adresse ungültig (nur https://)")
        }
        var r = URLRequest(url: url, timeoutInterval: timeout)
        r.httpMethod = "POST"
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        r.setValue(Einstellungen.appSchluessel, forHTTPHeaderField: "X-Mnemo-Api-Key")
        r.httpBody = try JSONSerialization.data(withJSONObject: json)
        let (daten, antwort) = try await MnemoVertrauen.shared.session.data(for: r)
        return try pruefen(daten, antwort)
    }

    private static func pruefen(_ daten: Data, _ antwort: URLResponse) throws -> Data {
        let code = (antwort as? HTTPURLResponse)?.statusCode ?? 0
        guard (200...299).contains(code) else {
            // The Job API answers {"error": {"message": "..."}}
            let text = ((try? JSONSerialization.jsonObject(with: daten)) as? [String: Any])
                .flatMap { $0["error"] as? [String: Any] }?["message"] as? String
            throw ServerFehler(text: text ?? "Server antwortete mit \(code)", code: code)
        }
        return daten
    }

    static func melden(werkzeuge: [String], zustand: [String: String]) async throws -> MeldeAntwort {
        let daten = try await anfrage("/mac/melden", json: [
            "version": Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "?",
            "rechner": Host.current().localizedName ?? "Mac",
            "werkzeuge": werkzeuge,
            "zustand": zustand,
        ])
        return try JSONDecoder().decode(MeldeAntwort.self, from: daten)
    }

    static func ergebnis(_ id: String, ok: Bool, ausgabe: String) async throws {
        _ = try await anfrage("/mac/ergebnis/\(id)", json: ["ok": ok, "ausgabe": String(ausgabe.prefix(20_000))])
    }

    static func sshMelden(_ oeffentlich: String) async throws {
        _ = try await anfrage("/mac/ssh", json: ["schluessel": oeffentlich])
    }

    /// ADR-0192: text -> speech in the voice chosen on the server (the same
    /// voice as Assist; so no voice is sent along). Returns the audio bytes (the Job API proxies to the local
    /// TTS bridge). `anfrage` returns the raw response body, which here is audio.
    static func tts(_ text: String) async throws -> Data {
        // The server voice needs about a third of the speaking time, more when it is
        // busy. An unreachable server fails at once and does not wait for this limit.
        try await anfrage("/tts", json: ["text": text], timeout: 90)
    }

    static func selbst(_ werkzeug: String) async throws {
        _ = try await anfrage("/mac/selbst", json: ["werkzeug": werkzeug])
    }

    /// A message from the app to the administrators (the server stores it as direction "mac").
    static func nachrichtSenden(_ text: String) async throws {
        _ = try await anfrage("/mac/nachricht", json: ["text": text])
    }

    /// ADR-0178: report the reminder sync -- current content of each managed list
    /// (snapshots), the result of every applied change, and the names of ALL
    /// available reminder lists (so the page can offer them as one-click checkboxes).
    static func erinnerungenMelden(listen: [[String: Any]], ergebnisse: [[String: Any]],
                                   verfuegbar: [String]) async throws {
        _ = try await anfrage("/mac/erinnerungen", json: ["listen": listen, "ergebnisse": ergebnisse,
                                                          "verfuegbar": verfuegbar])
    }

    /// ADR-0206: the recipes read from Apple Notes. Always the complete folder, so the
    /// server replaces its copy and deleted notes disappear there, too.
    static func rezepteMelden(ordner: String, notizen: [[String: Any]]) async throws {
        _ = try await anfrage("/mac/rezepte", json: ["ordner": ordner, "notizen": notizen], timeout: 60)
    }

    /// ADR-0224: all purchases; the answer names the songs the server wants now.
    static func musikListe(_ lieder: [[String: Any]]) async throws -> [String] {
        struct Antwort: Decodable { let laden: [String] }
        return try JSONDecoder().decode(Antwort.self, from: try await anfrage("/mac/musik/liste", json: ["lieder": lieder],
                                                                              timeout: 120)).laden
    }

    /// One song, streamed from the file. Returns what the server did with it.
    static func musikDatei(_ id: String, _ datei: URL) async throws -> String {
        guard let url = URL(string: Einstellungen.server + "/v1/mac/musik/datei"), url.scheme == "https" else {
            throw ServerFehler(text: "Server-Adresse ungültig (nur https://)")
        }
        var r = URLRequest(url: url, timeoutInterval: 300)
        r.httpMethod = "POST"
        r.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
        r.setValue(Einstellungen.appSchluessel, forHTTPHeaderField: "X-Mnemo-Api-Key")
        r.setValue(id, forHTTPHeaderField: "X-Musik-Id")
        let (daten, antwort) = try await MnemoVertrauen.shared.session.upload(for: r, fromFile: datei)
        struct Antwort: Decodable { let status: String }
        return try JSONDecoder().decode(Antwort.self, from: try pruefen(daten, antwort)).status
    }

    static func musikFehler(_ id: String, grund: String) async throws {
        _ = try await anfrage("/mac/musik/fehler", json: ["id": id, "grund": grund])
    }
}
