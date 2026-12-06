// =============================================================================
// Mnemosyneum -- Logo & SVG: client of the Job API (ADR-0153, ADR-0154)
// -----------------------------------------------------------------------------
// File    : LogoClient.swift -- shared by the iPhone app and the Apple Watch app.
//           Add this ONE file to both Xcode targets (see apps/apple/LIESMICH.md).
// Talks to: Job API /v1/logo/... (scripts/jobs/job_api.py, logo_manager.py),
//           i.e. the same server as the "Logo & SVG" tile in the dashboard.
// Key     : the app's own key with scope "logo". It is obtained once with the
//           6-digit pairing code shown on the logo page (POST /v1/logo/koppeln)
//           -- nobody has to type a 43-character key on a watch. The key can
//           only create and read logos, nothing else on the server.
// Only Foundation: compiles on iOS and watchOS alike.
// =============================================================================
import Foundation

// --- 1. Settings (local on the device) ---------------------------------------
enum LogoEinstellungen {
    /// Address of the Mnemosyneum app origin, e.g. https://mnemosyneum.fritz.box:1443
    static var basis: String {
        get { UserDefaults.standard.string(forKey: "logo_basis") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "logo_basis") }
    }
    static var schluessel: String {
        get { UserDefaults.standard.string(forKey: "logo_schluessel") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "logo_schluessel") }
    }
    static var eingerichtet: Bool { !basis.isEmpty && !schluessel.isEmpty }
}

// --- 2. Data model (fields as logo_manager.py writes them) --------------------
/// One state of the picture (ADR-0158): drawn, from a sketch, changed by text or uploaded.
struct LogoVersion: Decodable, Identifiable, Hashable {
    let nr: Int
    let text: String
    let art: String             // "gezeichnet" | "skizze" | "geaendert" | "hochgeladen"
    var id: Int { nr }
}

struct LogoProjekt: Decodable, Identifiable, Hashable {
    let id: String
    let beschreibung: String
    let art: String
    let quelle: String          // "beschreibung" | "skizze" | "upload" | "aenderung" (changed by text, ADR-0155)
    let status: String          // "wartet" | "zeichnet" | "fertig" | "fehler" (German: no language header sent)
    let fehler: String?
    let bild_stand: Int?        // changes whenever a new picture is drawn
    let naehe: Int?             // closeness to the sketch, 1-5
    let versionen: [LogoVersion]?   // history (ADR-0158); nil from servers before it
    let aktuell: Int?               // number of the version shown

    var fertig: Bool { status == "fertig" }
    var laeuft: Bool { status == "zeichnet" || status == "wartet" }
    var hatSkizze: Bool { quelle == "skizze" }
    /// Sketch or original picture to show above the result.
    var hatVorlage: Bool { quelle == "skizze" || quelle == "aenderung" }
}

private struct ProjektListe: Decodable { let projekte: [LogoProjekt] }
private struct Kopplung: Decodable { let schluessel: String }
private struct APIFehler: Decodable {
    struct Inhalt: Decodable { let message: String }
    let error: Inhalt
}

enum LogoFehler: Error, LocalizedError {
    case nichtEingerichtet, ungueltigeAdresse, zeitueberschreitung, server(String)
    var errorDescription: String? {
        switch self {
        case .nichtEingerichtet: return "Erst unter Einstellungen → Logo koppeln."
        case .ungueltigeAdresse: return "Die Adresse ist ungültig."
        case .zeitueberschreitung: return "Das Zeichnen dauert ungewöhnlich lange – später in der Liste nachsehen."
        case .server(let text): return text
        }
    }
}

// --- 3. Client ---------------------------------------------------------------
struct LogoClient {
    /// Polling interval while a picture is drawn (the server needs ~1 minute).
    static let pollSekunden: UInt64 = 4
    static let maximalSekunden: Double = 480

    private func adresse(_ pfad: String, basis: String = LogoEinstellungen.basis) throws -> URL {
        let b = basis.hasSuffix("/") ? String(basis.dropLast()) : basis
        guard let url = URL(string: b + "/v1" + pfad) else { throw LogoFehler.ungueltigeAdresse }
        return url
    }

    private func senden(_ url: URL, methode: String = "GET", koerper: Data? = nil, typ: String? = nil,
                        mitSchluessel: Bool = true) async throws -> Data {
        if mitSchluessel && !LogoEinstellungen.eingerichtet { throw LogoFehler.nichtEingerichtet }
        var r = URLRequest(url: url)
        r.httpMethod = methode
        r.httpBody = koerper
        r.timeoutInterval = 90          // vectorizing takes up to ~20 s, pictures are ~2 MB
        if let typ { r.setValue(typ, forHTTPHeaderField: "Content-Type") }
        if mitSchluessel { r.setValue(LogoEinstellungen.schluessel, forHTTPHeaderField: "X-Mnemo-Api-Key") }
        let (daten, antwort) = try await URLSession.shared.data(for: r)
        if let h = antwort as? HTTPURLResponse, !(200...299).contains(h.statusCode) {
            let text = (try? JSONDecoder().decode(APIFehler.self, from: daten))?.error.message
            throw LogoFehler.server(text ?? "Server antwortete mit Fehler \(h.statusCode).")
        }
        return daten
    }

    private func json(_ objekt: [String: Any]) throws -> Data { try JSONSerialization.data(withJSONObject: objekt) }

    /// Exchange the pairing code for the app's own key and store both settings.
    func koppeln(basis: String, code: String, geraet: String) async throws {
        let url = try adresse("/logo/koppeln", basis: basis)
        let daten = try await senden(url, methode: "POST", koerper: try json(["code": code, "geraet": geraet]),
                                     typ: "application/json", mitSchluessel: false)
        let k = try JSONDecoder().decode(Kopplung.self, from: daten)
        LogoEinstellungen.basis = basis
        LogoEinstellungen.schluessel = k.schluessel
    }

    func projekte() async throws -> [LogoProjekt] {
        try JSONDecoder().decode(ProjektListe.self, from: try await senden(try adresse("/logo"))).projekte
    }

    func anlegen(beschreibung: String, art: String) async throws -> LogoProjekt {
        let daten = try await senden(try adresse("/logo"), methode: "POST",
                                     koerper: try json(["beschreibung": beschreibung, "art": art]), typ: "application/json")
        return try JSONDecoder().decode(LogoProjekt.self, from: daten)
    }

    /// Sketch (JPEG/PNG) plus what to keep or change; the server reads the sketch with its vision model.
    func ausSkizze(_ bild: Data, typ: String, beschreibung: String, art: String, naehe: Int) async throws -> LogoProjekt {
        var teile = URLComponents(url: try adresse("/logo/skizze"), resolvingAgainstBaseURL: false)
        teile?.queryItems = [URLQueryItem(name: "beschreibung", value: beschreibung),
                             URLQueryItem(name: "art", value: art), URLQueryItem(name: "naehe", value: String(naehe))]
        guard let url = teile?.url else { throw LogoFehler.ungueltigeAdresse }
        let daten = try await senden(url, methode: "POST", koerper: bild, typ: typ)
        return try JSONDecoder().decode(LogoProjekt.self, from: daten)
    }

    func status(_ id: String) async throws -> LogoProjekt {
        try JSONDecoder().decode(LogoProjekt.self, from: try await senden(try adresse("/logo/\(id)")))
    }

    func vorlage(_ id: String) async throws -> Data { try await senden(try adresse("/logo/\(id)/vorlage")) }
    func skizze(_ id: String) async throws -> Data { try await senden(try adresse("/logo/\(id)/skizze")) }

    func svg(_ id: String, farben: Int, detail: Int, transparent: Bool) async throws -> Data {
        try await senden(try adresse("/logo/\(id)/svg?farben=\(farben)&detail=\(detail)&transparent=\(transparent ? 1 : 0)"))
    }

    func neuZeichnen(_ id: String, beschreibung: String, naehe: Int?) async throws {
        var objekt: [String: Any] = ["beschreibung": beschreibung]
        if let naehe { objekt["naehe"] = naehe }
        _ = try await senden(try adresse("/logo/\(id)/neu"), methode: "POST", koerper: try json(objekt), typ: "application/json")
    }

    func versionBild(_ id: String, nr: Int) async throws -> Data {
        try await senden(try adresse("/logo/\(id)/version/\(nr)"))
    }

    /// Go back (or forward) to an earlier version; returns the project with it as current picture.
    func versionSetzen(_ id: String, nr: Int) async throws -> LogoProjekt {
        let daten = try await senden(try adresse("/logo/\(id)/version"), methode: "POST",
                                     koerper: try json(["nr": nr]), typ: "application/json")
        return try JSONDecoder().decode(LogoProjekt.self, from: daten)
    }

    /// Change the current picture by text (ADR-0155): becomes a new version of the
    /// same project (ADR-0158); earlier states stay in the history.
    func aendern(_ id: String, anweisung: String) async throws -> LogoProjekt {
        let daten = try await senden(try adresse("/logo/\(id)/aendern"), methode: "POST",
                                     koerper: try json(["anweisung": anweisung]), typ: "application/json")
        return try JSONDecoder().decode(LogoProjekt.self, from: daten)
    }

    func loeschen(_ id: String) async throws {
        _ = try await senden(try adresse("/logo/\(id)/loeschen"), methode: "POST")
    }

    /// Wait until the picture is drawn (or failed). The server also sends a push
    /// message to the Mnemosyneum web app when it is done.
    func warten(_ id: String) async throws -> LogoProjekt {
        let ende = Date().addingTimeInterval(LogoClient.maximalSekunden)
        var p = try await status(id)
        while p.laeuft {
            if Date() > ende { throw LogoFehler.zeitueberschreitung }
            try await Task.sleep(nanoseconds: LogoClient.pollSekunden * 1_000_000_000)
            p = try await status(id)
        }
        return p
    }
}

/// Short ASCII file name from a description ("Eisdiele am Strand" -> "eisdiele-am-strand").
func logoDateiname(_ text: String) -> String {
    let flach = text.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: .current).lowercased()
    let teile = flach.split(whereSeparator: { !($0.isASCII && ($0.isLetter || $0.isNumber)) })
    let name = teile.joined(separator: "-")
    return name.isEmpty ? "logo" : String(name.prefix(40))
}
