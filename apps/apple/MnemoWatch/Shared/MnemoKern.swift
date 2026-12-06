// =============================================================================
// Mnemosyneum -- gemeinsamer Kern fuer iPhone- und Watch-App
// -----------------------------------------------------------------------------
// Datei : Shared/MnemoKern.swift
// Inhalt: Design-Tokens (wie Browser-Dashboard), Einstellungen, TLS-Vertrauen
//         fuer die lokale Caddy-CA, HA-Client, Telemetrie-Client, Datenmodell.
// =============================================================================
import SwiftUI
import Security

// --- 1. Design-Tokens (aus dem Dashboard-CSS) --------------------------------
extension Color {
    init(hex: UInt32, _ a: Double = 1) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xff) / 255,
                  green: Double((hex >> 8) & 0xff) / 255,
                  blue: Double(hex & 0xff) / 255, opacity: a)
    }
}
enum M {
    static let bg     = Color(hex: 0x060912)
    static let bg2    = Color(hex: 0x0b1120)
    static let panel  = Color(hex: 0x10182c, 0.62)
    static let line   = Color(hex: 0x78a0ff, 0.14)
    static let line2  = Color(hex: 0x78a0ff, 0.28)
    static let fg     = Color(hex: 0xe6ecff)
    static let muted  = Color(hex: 0x7d8bb0)
    static let dim    = Color(hex: 0x4a5677)
    static let cyan   = Color(hex: 0x48e0ff)
    static let violet = Color(hex: 0x9b7bff)
    static let ok     = Color(hex: 0x4ade80)
    static let warn   = Color(hex: 0xfbbf24)
    static let crit   = Color(hex: 0xfb7185)
    static let neon   = LinearGradient(colors: [cyan, violet], startPoint: .leading, endPoint: .trailing)
    static let title  = LinearGradient(colors: [fg, cyan, violet], startPoint: .leading, endPoint: .trailing)
    static let tile   = LinearGradient(colors: [cyan.opacity(0.18), violet.opacity(0.18)],
                                       startPoint: .topLeading, endPoint: .bottomTrailing)
    // Wie level() im Dashboard: ab 60 % gelb, ab 85 % rot.
    static func level(_ p: Double) -> Color { p >= 85 ? crit : p >= 60 ? warn : cyan }
}

// Sprache wie im Web-Dashboard (mnemoT): Englisch, wenn die Systemsprache
// Englisch ist, sonst Deutsch.
let mnemoEnglisch = Locale.preferredLanguages.first?.hasPrefix("en") ?? false
func mnemoT(_ de: String, _ en: String?) -> String { mnemoEnglisch ? (en ?? de) : de }

// --- 2. Einstellungen --------------------------------------------------------
enum Einstellungen {
    private static func s(_ k: String, _ d: String = "") -> String { UserDefaults.standard.string(forKey: k) ?? d }
    private static func set(_ k: String, _ v: String) { UserDefaults.standard.set(v, forKey: k) }
    static var basis: String { get { s("ha_basis", "http://192.168.178.10:8123") } set { set("ha_basis", newValue) } }
    static var token: String { get { s("ha_token") } set { set("ha_token", newValue) } }
    static var pipeline: String { get { s("ha_pipeline", "conversation.mnemosyneum") } set { set("ha_pipeline", newValue) } }
    // Live-Telemetrie des Dashboards (Caddy -> Job API /v1/stats).
    static var stats: String { get { s("stats_url", "https://mnemosyneum.fritz.box:1443/api/stats") } set { set("stats_url", newValue) } }
    static var eingerichtet: Bool { !basis.isEmpty && !token.isEmpty }

    // Language of the answers for "Fragen" (ADR-0157/0161): "" = device language.
    // Before, a fixed "de" was sent; the Mnemosyneum agent answers in any language.
    static var antwortSprache: String { get { s("antwort_sprache") } set { set("antwort_sprache", newValue) } }
    static var sprachcode: String {
        antwortSprache.isEmpty ? (Locale.current.language.languageCode?.identifier ?? "de") : antwortSprache
    }
    static let sprachauswahl: [(code: String, name: String)] = [
        ("", "Gerätesprache"), ("de", "Deutsch"), ("en", "English"), ("fr", "Français"), ("es", "Español"),
        ("it", "Italiano"), ("nl", "Nederlands"), ("pl", "Polski"), ("pt", "Português"), ("tr", "Türkçe"),
        ("ru", "Русский"), ("uk", "Українська"), ("ar", "العربية"), ("zh", "中文"),
    ]

    // Logo & SVG (ADR-0153/0154): app origin + own key with scope "logo", obtained
    // once with the 6-digit pairing code of the logo page; synced to the watch.
    static var logoBasis: String {
        get { s("logo_basis", stats.replacingOccurrences(of: "/api/stats", with: "")) }
        set { set("logo_basis", newValue) }
    }
    static var logoSchluessel: String { get { s("logo_schluessel") } set { set("logo_schluessel", newValue) } }
}

struct Aktion: Identifiable {
    let id: String
    let name: String
}

// Ein HA-Sensorwert (sensor.*) fuer die Sensorliste.
struct Wert: Identifiable {
    let id: String
    let name: String
    let zustand: String
    let einheit: String
}

// --- 3. Netzwerk -------------------------------------------------------------
// Die Mnemosyneum-Dienste nutzen Zertifikate der lokalen Caddy-CA. Die Uhr
// kennt diese CA nicht, darum liegt das Root-Zertifikat (mnemo-root.cer) in
// der App und wird -- nur fuer diese Verbindungen -- als Vertrauensanker
// verwendet. Alles andere wird normal geprueft.
final class MnemoTrust: NSObject, URLSessionDelegate {
    static let session = URLSession(configuration: .ephemeral, delegate: MnemoTrust(), delegateQueue: nil)
    private static let anker: SecCertificate? = {
        guard let url = Bundle.main.url(forResource: "mnemo-root", withExtension: "cer"),
              let daten = try? Data(contentsOf: url) else { return nil }
        return SecCertificateCreateWithData(nil, daten as CFData)
    }()
    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        Self.pruefen(challenge, completionHandler)
    }
    /// Auch fuer WKWebView (iPhone: Wissenskarte) nutzbar.
    static func pruefen(_ challenge: URLAuthenticationChallenge,
                        _ completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              let trust = challenge.protectionSpace.serverTrust, let anker = anker else {
            completionHandler(.performDefaultHandling, nil); return
        }
        SecTrustSetAnchorCertificates(trust, [anker] as CFArray)
        SecTrustSetAnchorCertificatesOnly(trust, false)   // System-CAs bleiben gueltig
        var fehler: CFError?
        if SecTrustEvaluateWithError(trust, &fehler) {
            completionHandler(.useCredential, URLCredential(trust: trust))
        } else {
            completionHandler(.cancelAuthenticationChallenge, nil)
        }
    }
}

enum HAFehler: Error, LocalizedError {
    case nichtEingerichtet, ungueltigeAdresse, http(Int), leer
    var errorDescription: String? {
        switch self {
        case .nichtEingerichtet: return "Erst unter Einstellungen den HA-Token eintragen."
        case .ungueltigeAdresse: return "Adresse ist ungültig."
        case .http(let c): return "Server antwortete mit Fehler \(c)."
        case .leer: return "Keine Antwort erhalten."
        }
    }
}

struct HAClient {
    private func request(_ pfad: String, methode: String = "GET", koerper: Data? = nil) async throws -> Data {
        guard Einstellungen.eingerichtet else { throw HAFehler.nichtEingerichtet }
        let b = Einstellungen.basis
        let basis = b.hasSuffix("/") ? String(b.dropLast()) : b
        guard let url = URL(string: basis + pfad) else { throw HAFehler.ungueltigeAdresse }
        var r = URLRequest(url: url)
        r.httpMethod = methode
        r.setValue("Bearer \(Einstellungen.token)", forHTTPHeaderField: "Authorization")
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        r.httpBody = koerper
        r.timeoutInterval = 25
        let (daten, antwort) = try await MnemoTrust.session.data(for: r)
        if let h = antwort as? HTTPURLResponse, !(200...299).contains(h.statusCode) { throw HAFehler.http(h.statusCode) }
        return daten
    }

    func aktionen() async throws -> [Aktion] {
        let daten = try await request("/api/states")
        guard let liste = try JSONSerialization.jsonObject(with: daten) as? [[String: Any]] else { throw HAFehler.leer }
        var ergebnis: [Aktion] = []
        for s in liste {
            guard let eid = s["entity_id"] as? String, eid.hasPrefix("scene.") || eid.hasPrefix("script.") else { continue }
            let name = ((s["attributes"] as? [String: Any])?["friendly_name"] as? String) ?? eid
            ergebnis.append(Aktion(id: eid, name: name))
        }
        return ergebnis.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
    }

    func ausloesen(_ aktion: Aktion) async throws {
        let koerper = try JSONSerialization.data(withJSONObject: ["entity_id": aktion.id])
        _ = try await request("/api/services/homeassistant/turn_on", methode: "POST", koerper: koerper)
    }

    func werte() async throws -> [Wert] {
        let daten = try await request("/api/states")
        guard let liste = try JSONSerialization.jsonObject(with: daten) as? [[String: Any]] else { throw HAFehler.leer }
        var out: [Wert] = []
        for s in liste {
            guard let eid = s["entity_id"] as? String, eid.hasPrefix("sensor.") else { continue }
            let attr = s["attributes"] as? [String: Any]
            let z = (s["state"] as? String) ?? ""
            if z.isEmpty || z == "unknown" || z == "unavailable" { continue }
            out.append(Wert(id: eid, name: (attr?["friendly_name"] as? String) ?? eid,
                            zustand: z, einheit: (attr?["unit_of_measurement"] as? String) ?? ""))
        }
        return out.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
    }

    func fragen(_ text: String) async throws -> String {
        // ADR-0161: chosen answer language instead of a fixed "de"
        var obj: [String: Any] = ["text": text, "language": Einstellungen.sprachcode]
        if !Einstellungen.pipeline.isEmpty { obj["agent_id"] = Einstellungen.pipeline }
        let koerper = try JSONSerialization.data(withJSONObject: obj)
        let daten = try await request("/api/conversation/process", methode: "POST", koerper: koerper)
        if let j = try JSONSerialization.jsonObject(with: daten) as? [String: Any],
           let resp = j["response"] as? [String: Any],
           let speech = resp["speech"] as? [String: Any],
           let plain = speech["plain"] as? [String: Any],
           let s = plain["speech"] as? String { return s }
        return "(keine Textantwort)"
    }
}

// Ausschnitt aus GET /api/stats (scripts/jobs/system_stats.py). Alles optional,
// damit fehlende Felder (z. B. keine GPU) nicht die ganze Anzeige kippen.
struct Stats: Decodable {
    struct CPU: Decodable {
        let pct: Double?; let cores: [Double]?
        let load: [Double]?; let threads: Int?; let model: String?
    }
    struct Mem: Decodable { let total: Double?; let used: Double?; let pct: Double? }
    // Alles optional: Server ohne GPU liefern kein "gpu", passiv gekuehlte
    // Karten liefern fan = null (dann ggf. fan_rpm vom Gehaeuseluefter).
    // Jedes Feld einzeln tolerant dekodiert, damit ein unerwarteter Typ nicht
    // die ganze Karte verwirft.
    struct GPU: Decodable {
        let index: Int?
        let util: Double?; let mem_used: Double?; let mem_total: Double?; let temp: Double?
        let name: String?; let power: Double?; let power_limit: Double?
        let fan: Double?; let fan_rpm: Double?; let pstate: String?
        var vorhanden: Bool { name != nil || util != nil || temp != nil || mem_total != nil }
        /// Lüfter-Text wie gpuFan() im Web: "NN%", sonst "NNNN rpm", sonst "–".
        var luefter: String {
            if let fan { return W0.zahl(fan) + "%" }
            if let fan_rpm { return "\(Int(fan_rpm.rounded())) rpm" }
            return "–"
        }
        private enum K: String, CodingKey { case index, util, mem_used, mem_total, temp, name, power, power_limit, fan, fan_rpm, pstate }
        init(from decoder: Decoder) throws {
            let c = try decoder.container(keyedBy: K.self)
            index = try? c.decodeIfPresent(Int.self, forKey: .index)
            util = try? c.decodeIfPresent(Double.self, forKey: .util)
            mem_used = try? c.decodeIfPresent(Double.self, forKey: .mem_used)
            mem_total = try? c.decodeIfPresent(Double.self, forKey: .mem_total)
            temp = try? c.decodeIfPresent(Double.self, forKey: .temp)
            name = try? c.decodeIfPresent(String.self, forKey: .name)
            power = try? c.decodeIfPresent(Double.self, forKey: .power)
            power_limit = try? c.decodeIfPresent(Double.self, forKey: .power_limit)
            fan = try? c.decodeIfPresent(Double.self, forKey: .fan)
            fan_rpm = try? c.decodeIfPresent(Double.self, forKey: .fan_rpm)
            pstate = try? c.decodeIfPresent(String.self, forKey: .pstate)
        }
    }
    /// Zahl wie JavaScript sie ausgibt (fuer iPhone und Watch).
    enum W0 { static func zahl(_ v: Double) -> String { v == v.rounded() ? "\(Int(v))" : "\(v)" } }
    // Mainboard-Luefter mit Rolle (cpu | gpu | case | other); pwm_pct kann null sein.
    struct Fan: Decodable {
        let label: String?; let rpm: Double?; let pwm_pct: Double?; let role: String?
        private enum K: String, CodingKey { case label, rpm, pwm_pct, role }
        init(from decoder: Decoder) throws {
            let c = try decoder.container(keyedBy: K.self)
            label = try? c.decodeIfPresent(String.self, forKey: .label)
            rpm = try? c.decodeIfPresent(Double.self, forKey: .rpm)
            pwm_pct = try? c.decodeIfPresent(Double.self, forKey: .pwm_pct)
            role = try? c.decodeIfPresent(String.self, forKey: .role)
        }
    }
    struct Temps: Decodable { let cpu: Double?; let igpu: Double?; let nvme: Double? }
    struct Disk: Decodable { let name: String; let pct: Double?; let used: Double?; let total: Double? }
    struct Net: Decodable { let rx: Double?; let tx: Double? }
    struct KIModell: Decodable { let name: String; let size: Double?; let vram: Double?; let ctx: Double? }
    struct Job: Decodable { let unit: String; let progress: String? }
    struct ICloud: Decodable { let configured: Bool?; let needs_auth: Bool?; let photos_phase: String?; let reauth_due_days: Double? }
    struct Nachtschicht: Decodable { let status: String?; let grund: String?; let aufgabe: String? }
    struct Containers: Decodable { let total: Int?; let healthy: Int? }
    // ADR-0164: token counter in front of Ollama (live rate, today, week from Monday, total)
    struct Tokens: Decodable {
        struct Summe: Decodable { let ein: Double?; let aus: Double?; let einbettung: Double?; let anfragen: Double? }
        struct Letzte: Decodable { let tok_s: Double?; let modell: String? }
        let live: Double?; let live_modell: String?; let letzte: Letzte?
        let heute: Summe?; let woche: Summe?; let gesamt: Summe?; let seit: String?
    }
    let uptime: Double?
    let hostname: String?
    let cpu: CPU?
    let mem: Mem?
    let gpu: GPU?                // Zusammenfassung (eine Karte = diese Karte)
    let gpus: [GPU]?             // je Karte; fehlt bei aelteren Servern
    let fans: [Fan]?             // fehlt bei aelteren Servern
    let temps: Temps?
    let disks: [Disk]?
    let containers: Containers?
    let net: Net?
    let models: [KIModell]?
    let jobs: [Job]?
    let icloud: ICloud?
    let nachtschicht: Nachtschicht?
    let tokens: Tokens?          // fehlt bei aelteren Servern (ADR-0164)
    // Rollender Verlauf vom Server (wie im Dashboard): je ~90 Punkte / 3 min.
    let history: [String: [Double]]?

    // Fehlertolerant: passt ein Feld nicht (Server-Format geaendert), faellt nur
    // dieses Feld weg -- nicht die ganze Telemetrie (App stuende sonst "offline").
    private enum K: String, CodingKey {
        case uptime, hostname, cpu, mem, gpu, gpus, fans, temps, disks, containers, history, net, models, jobs, icloud, nachtschicht, tokens
    }
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: K.self)
        uptime = try? c.decodeIfPresent(Double.self, forKey: .uptime)
        hostname = try? c.decodeIfPresent(String.self, forKey: .hostname)
        cpu = try? c.decodeIfPresent(CPU.self, forKey: .cpu)
        mem = try? c.decodeIfPresent(Mem.self, forKey: .mem)
        gpu = try? c.decodeIfPresent(GPU.self, forKey: .gpu)
        gpus = try? c.decodeIfPresent([GPU].self, forKey: .gpus)
        fans = try? c.decodeIfPresent([Fan].self, forKey: .fans)
        temps = try? c.decodeIfPresent(Temps.self, forKey: .temps)
        disks = try? c.decodeIfPresent([Disk].self, forKey: .disks)
        containers = try? c.decodeIfPresent(Containers.self, forKey: .containers)
        history = try? c.decodeIfPresent([String: [Double]].self, forKey: .history)
        net = try? c.decodeIfPresent(Net.self, forKey: .net)
        models = try? c.decodeIfPresent([KIModell].self, forKey: .models)
        jobs = try? c.decodeIfPresent([Job].self, forKey: .jobs)
        icloud = try? c.decodeIfPresent(ICloud.self, forKey: .icloud)
        nachtschicht = try? c.decodeIfPresent(Nachtschicht.self, forKey: .nachtschicht)
        tokens = try? c.decodeIfPresent(Tokens.self, forKey: .tokens)
    }

    var vramPct: Double? {
        guard let u = gpu?.mem_used, let t = gpu?.mem_total, t > 0 else { return nil }
        return u / t * 100
    }
}

struct StatsClient {
    func laden() async throws -> Stats {
        guard let url = URL(string: Einstellungen.stats) else { throw HAFehler.ungueltigeAdresse }
        var r = URLRequest(url: url)
        r.timeoutInterval = 6
        let (daten, antwort) = try await MnemoTrust.session.data(for: r)
        if let h = antwort as? HTTPURLResponse, !(200...299).contains(h.statusCode) { throw HAFehler.http(h.statusCode) }
        return try JSONDecoder().decode(Stats.self, from: daten)
    }
}

// --- 4. Datenmodell der Ansicht ---------------------------------------------
@MainActor
final class Modell: ObservableObject {
    @Published var aktionen: [Aktion] = []
    @Published var ladeAktionen = false
    @Published var fehler: String?
    @Published var zuletzt: String?          // id der zuletzt ausgeloesten Aktion
    @Published var werte: [Wert] = []
    @Published var werteFehler: String?
    @Published var stats: Stats?
    @Published var live = false
    private let ha = HAClient()
    private let statsClient = StatsClient()

    private func text(_ e: Error) -> String { (e as? LocalizedError)?.errorDescription ?? e.localizedDescription }

    func aktionenLaden() async {
        ladeAktionen = true; fehler = nil
        do { aktionen = try await ha.aktionen() } catch { fehler = text(error) }
        ladeAktionen = false
    }
    func ausloesen(_ a: Aktion) async {
        do {
            try await ha.ausloesen(a)
            zuletzt = a.id
            try? await Task.sleep(for: .seconds(1.5))
            if zuletzt == a.id { zuletzt = nil }
        } catch { fehler = text(error) }
    }
    func werteLaden() async {
        do { werte = try await ha.werte(); werteFehler = nil } catch { werteFehler = text(error) }
    }
    func fragen(_ t: String) async -> String {
        do { return try await ha.fragen(t) } catch { return text(error) }
    }
    // Alle 2 s wie im Dashboard -- laeuft nur, solange die Status-Seite sichtbar ist.
    func telemetrie() async {
        while !Task.isCancelled {
            do { stats = try await statsClient.laden(); live = true } catch { live = false }
            try? await Task.sleep(for: .seconds(2))
        }
    }
}

// =============================================================================
// Logo & SVG -- client of the Job API (ADR-0153/0154/0155/0158)
// -----------------------------------------------------------------------------
// Used by the iPhone tab "Logo" and the watch page "Logo". Talks to the Job API
// /v1/logo/... on the app origin (Einstellungen.logoBasis) with the app's own key
// (scope "logo"), obtained once with the 6-digit pairing code of the logo page
// (POST /v1/logo/koppeln) and synced to the watch (MnemoSync). Same certificate
// check as everything else here (MnemoTrust: private Mnemosyneum CA).
// Kept in this file on purpose: the Xcode project lists its files (XcodeGen),
// a new file would need "xcodegen generate" on the Mac first.
// =============================================================================
var logoEingerichtet: Bool { !Einstellungen.logoBasis.isEmpty && !Einstellungen.logoSchluessel.isEmpty }

// Data model (fields as logo_manager.py writes them)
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
    // "wartet" | "zeichnet" | "fertig" | "fehler" -- or "waiting" | "drawing" | "done" |
    // "error": the server words it in the request's language, and URLSession sends
    // the device's Accept-Language on its own. So both spellings are checked below.
    let status: String
    let fehler: String?
    let bild_stand: Int?        // changes whenever a new picture is drawn
    let naehe: Int?             // closeness to the sketch, 1-5
    let versionen: [LogoVersion]?   // history (ADR-0158); nil from servers before it
    let aktuell: Int?               // number of the version shown

    var fertig: Bool { status == "fertig" || status == "done" }
    var laeuft: Bool { ["zeichnet", "wartet", "drawing", "waiting"].contains(status) }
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

// Client
struct LogoClient {
    /// Polling interval while a picture is drawn (the server needs ~1 minute).
    static let pollSekunden: UInt64 = 4
    static let maximalSekunden: Double = 480

    private func adresse(_ pfad: String, basis: String = Einstellungen.logoBasis) throws -> URL {
        let b = basis.hasSuffix("/") ? String(basis.dropLast()) : basis
        guard let url = URL(string: b + "/v1" + pfad) else { throw LogoFehler.ungueltigeAdresse }
        return url
    }

    private func senden(_ url: URL, methode: String = "GET", koerper: Data? = nil, typ: String? = nil,
                        mitSchluessel: Bool = true) async throws -> Data {
        if mitSchluessel && !logoEingerichtet { throw LogoFehler.nichtEingerichtet }
        var r = URLRequest(url: url)
        r.httpMethod = methode
        r.httpBody = koerper
        r.timeoutInterval = 90          // vectorizing takes up to ~20 s, pictures are ~2 MB
        if let typ { r.setValue(typ, forHTTPHeaderField: "Content-Type") }
        if mitSchluessel { r.setValue(Einstellungen.logoSchluessel, forHTTPHeaderField: "X-Mnemo-Api-Key") }
        let (daten, antwort) = try await MnemoTrust.session.data(for: r)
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
        Einstellungen.logoBasis = basis
        Einstellungen.logoSchluessel = k.schluessel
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
