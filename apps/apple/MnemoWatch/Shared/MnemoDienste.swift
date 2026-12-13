// =============================================================================
// Mnemosyneum -- Dienste aus dashboard-config.js + Dienst-Icons
// -----------------------------------------------------------------------------
// Datei : Shared/MnemoDienste.swift   (iPhone- und Watch-App)
// Zweck : Dienstliste live vom Server laden und jedem Dienst sein Linien-Icon
//         zuordnen. Die Uhr zeigt dieselbe Liste; Antippen oeffnet den Dienst
//         auf dem iPhone (MnemoSync.dienstAufIPhoneOeffnen).
// =============================================================================
import SwiftUI

// --- 1. Dienste aus der Dashboard-Konfiguration ------------------------------
// Laedt dieselben Dateien wie das Browser-Dashboard: dashboard-config.js
// (Kern-Kacheln) und optional dashboard-custom.js (Kacheln dieser Installation,
// haengt per services.push(...) an; fehlt sie, geht es ohne weiter).
// Adresse: bevorzugt "port" (volle Adresse, WLAN und VPN), sonst "url" mit
// {host} -> Host der Telemetrie-Adresse (Einstellungen), sonst "app" (Pfad auf
// dem Dashboard-Server). Bei englischer Systemsprache name_en/description_en.
struct Dienst: Identifiable {
    var id: String { name }
    let name: String
    let beschreibung: String
    let icon: String
    let url: URL
    /// Deutscher Name -- danach richten sich die Icon-Regeln (wie im Dashboard).
    var iconName: String = ""
}

enum DiensteClient {
    static var konfigURL: URL? {
        guard var c = URLComponents(string: Einstellungen.stats) else { return nil }
        c.path = "/dashboard-config.js"; c.query = nil
        return c.url
    }
    private static var customURL: URL? { konfigURL.flatMap { URL(string: "/dashboard-custom.js", relativeTo: $0)?.absoluteURL } }
    private static let englisch = Locale.preferredLanguages.first?.hasPrefix("en") ?? false

    static func laden() async throws -> [Dienst] {
        guard let url = konfigURL else { throw HAFehler.ungueltigeAdresse }
        let kern = try await holen(url)
        // Eigene Kacheln: optional -- Fehler oder 404 ignorieren.
        var eigene: String?
        if let c = customURL { eigene = try? await holen(c) }
        var liste = parse(kern)
        if let eigene { liste += parse(eigene) }
        var gesehen = Set<String>()
        return liste.filter { gesehen.insert($0.id).inserted }
    }

    private static func holen(_ url: URL) async throws -> String {
        var r = URLRequest(url: url); r.timeoutInterval = 8
        let (daten, antwort) = try await MnemoTrust.session.data(for: r)
        if let h = antwort as? HTTPURLResponse, !(200...299).contains(h.statusCode) { throw HAFehler.http(h.statusCode) }
        guard let js = String(data: daten, encoding: .utf8) else { throw HAFehler.leer }
        return js
    }

    static func parse(_ js: String) -> [Dienst] {
        // Kommentare entfernen, damit Beispiel-Eintraege nicht mitgelesen werden.
        let ohne = js.split(separator: "\n", omittingEmptySubsequences: false)
            .map { zeile -> Substring in
                if let r = zeile.range(of: "//"), !zeile[..<r.lowerBound].contains("\"") { return zeile[..<r.lowerBound] }
                return zeile
            }.joined(separator: "\n")
        // Kern-Datei: "services: [ ... ]"; eigene Kacheln: ".services.push( ... )".
        // ".push(" zuerst: die eigene Datei enthaelt vorher noch "{ services: [] }".
        guard let start = ohne.range(of: ".services.push(") ?? ohne.range(of: "services:") else { return [] }
        var ergebnis: [Dienst] = []
        var block = "", tiefe = 0, inString = false
        for ch in ohne[start.upperBound...] {
            if ch == "\"" { inString.toggle() }
            // Klammern in Strings (z. B. "{host}") zaehlen nicht als Block.
            if inString || ch == "\"" { if tiefe >= 1 { block.append(ch) }; continue }
            if ch == "{" { tiefe += 1; if tiefe == 1 { block = ""; continue } }
            if ch == "}" {
                guard tiefe > 0 else { continue }
                tiefe -= 1
                if tiefe == 0, let d = dienst(aus: block) { ergebnis.append(d) }
                continue
            }
            if tiefe >= 1 { block.append(ch) }
        }
        return ergebnis
    }

    private static func feld(_ name: String, _ block: String) -> String? {
        guard let re = try? NSRegularExpression(pattern: "\\b\(name)\\s*:\\s*\"([^\"]*)\"") else { return nil }
        let ns = block as NSString
        guard let m = re.firstMatch(in: block, range: NSRange(location: 0, length: ns.length)) else { return nil }
        return ns.substring(with: m.range(at: 1))
    }

    private static func dienst(aus block: String) -> Dienst? {
        guard let name = feld("name", block) else { return nil }
        var url: URL?
        if let s = feld("port", block) ?? feld("url", block)?.replacingOccurrences(of: "{host}", with: konfigURL?.host ?? "") {
            url = URL(string: s)
        } else if let pfad = feld("app", block), let basis = konfigURL {
            url = URL(string: pfad, relativeTo: basis)?.absoluteURL
        }
        guard let url else { return nil }
        let beschreibung = feld("description", block) ?? ""
        return Dienst(name: englisch ? (feld("name_en", block) ?? name) : name,
                      beschreibung: englisch ? (feld("description_en", block) ?? beschreibung) : beschreibung,
                      icon: feld("icon", block) ?? "", url: url, iconName: name)
    }
}

// --- 1b. Tile groups (ADR-0156/0163) -------------------------------------------
// The groups chosen on "Gruppen bearbeiten" in the web dashboard (stored on the
// server, the same for every device). Tiles are matched by their German name
// (Dienst.iconName), tiles in no group go to "Weitere" -- the same rules as
// dashboard-gruppen.js. Without groups (or an older server) the list stays flat.
struct DienstGruppe: Identifiable {
    var id: String { name }
    let name: String
    let offen: Bool          // server default; the device remembers its own choice
    let dienste: [Dienst]
}

extension DiensteClient {
    private struct GruppenAntwort: Decodable {
        struct G: Decodable { let name: String; let offen: Bool?; let kacheln: [String]? }
        let gruppen: [G]
    }

    /// Groups with their services; [] = no groups set (show the flat list).
    static func gruppieren(_ dienste: [Dienst]) async -> [DienstGruppe] {
        guard let basis = konfigURL, let url = URL(string: "/v1/dashboard/gruppen", relativeTo: basis)?.absoluteURL else { return [] }
        var r = URLRequest(url: url); r.timeoutInterval = 8
        guard let (daten, antwort) = try? await MnemoTrust.session.data(for: r),
              (antwort as? HTTPURLResponse)?.statusCode == 200,
              let g = try? JSONDecoder().decode(GruppenAntwort.self, from: daten), !g.gruppen.isEmpty else { return [] }
        let nachName = Dictionary(dienste.map { ($0.iconName.isEmpty ? $0.name : $0.iconName, $0) }, uniquingKeysWith: { a, _ in a })
        var vergeben = Set<String>()
        var ergebnis: [DienstGruppe] = []
        for gruppe in g.gruppen {
            let drin = (gruppe.kacheln ?? []).compactMap { nachName[$0] }
            guard !drin.isEmpty else { continue }
            drin.forEach { vergeben.insert($0.id) }
            ergebnis.append(DienstGruppe(name: gruppe.name, offen: gruppe.offen ?? true, dienste: drin))
        }
        let rest = dienste.filter { !vergeben.contains($0.id) }
        if !rest.isEmpty { ergebnis.append(DienstGruppe(name: mnemoT("Weitere", "More"), offen: true, dienste: rest)) }
        return ergebnis
    }
}

// Dienst-Icon wie im Browser-Dashboard: dieselben Linien-Icons (kanonische Quelle:
// services/system/mnemo-tools/dashboard/mnemo-icons.js, window.mnemoIconFor;
// als Vektor-Assets "svc-<name>" uebernommen) mit
// denselben Namensregeln. Keine Emojis (Regel des Nutzers): passt keine Regel,
// gibt es das neutrale Globus-Icon. Abgleich: tools/icons-abgleichen.py
enum DienstIcon {
    private static let regeln: [(String, String)] = [
        // ICON-REGELN-ANFANG (von tools/icons-abgleichen.py erzeugt, nicht von Hand aendern)
        ("3d aus|3d-modell", "cube"),
        ("esphome", "chip"),
        ("logo|svg|vektor", "pen"),
        ("\\bcsr\\b|zertifikat|certificate", "cert"),
        ("werkstatt|workshop", "tools"),
        ("netzwerk-scan|netzscan|network scan", "radar"),
        ("^karte$|^map$|landkarte", "karte"),
        ("mac-agent|^mac$", "laptop"),
        ("^sprachen$|^languages$", "lang"),
        ("externes llm|externes modell|\\bllm\\b", "chip"),
        ("weckwort|mikrofon|aufnehmen", "mic"),
        ("steuern|fernbedienung", "sliders"),
        ("container|docker", "stack"),
        ("webui|chat-ober|^chat$", "chat"),
        ("chat-import|import", "import"),
        ("wiki", "wiki"),
        ("immich|foto", "photo"),
        ("navidrome|musik|music assistant", "music"),
        ("jellyfin|video", "video"),
        ("vault|passw", "vault"),
        ("n8n|automat", "flow"),
        ("sprint|task|job", "rocket"),
        ("wissenskarte|karte|wissen visual", "map"),
        ("wissen|knowledge", "brain"),
        ("backup", "backup"),
        ("icloud", "cloud"),
        ("gesundheit|health", "health"),
        ("nachtschicht", "moon"),
        ("coding|coder", "code"),
        ("webprojekt|website", "globe"),
        ("pi-hole|pihole|dns|sicherheit", "shield"),
        ("octoprint|octopi|3d-druck|drucker", "printer"),
        ("home assistant|homeassistant", "home"),
        ("kamera|camera|webcam", "camera"),
        ("openmediavault|\\bomv\\b|nas", "nas"),
        ("alarm|wecker|benachrichtig", "bell"),
        // ICON-REGELN-ENDE
    ]
    static func schluessel(_ name: String) -> String? {
        let n = name.lowercased()
        return regeln.first { n.range(of: $0.0, options: .regularExpression) != nil }?.1
    }
    @ViewBuilder static func view(_ d: Dienst, groesse: CGFloat = 22) -> some View {
        Image("svc-\(schluessel(d.iconName.isEmpty ? d.name : d.iconName) ?? "globe")")
            .resizable().scaledToFit().frame(width: groesse, height: groesse)
            .foregroundStyle(M.cyan)
            .shadow(color: M.cyan.opacity(0.45), radius: 4)
    }
}

