// =============================================================================
// Mnemosyneum -- dashboard services on iPhone and Apple Watch (ADR-0156/0163).
// The two SwiftUI dashboards share the service loader, local search and icons.
// MnemoKern supplies the session, theme and language. MnemoSync opens a service
// selected on the watch on the paired iPhone.
// =============================================================================
import SwiftUI

// --- 1. Read core and optional custom tiles from the web dashboard -------------
// Prefer "app" (a path on the dashboard server: there the pages have their menu
// bar), then "port" (a full URL), then "url" with the telemetry host for {host}.
struct Dienst: Identifiable {
    var id: String { name }
    let name: String
    let beschreibung: String
    let icon: String
    let url: URL
    /// The German name is the key for both icon rules and group assignments.
    let iconName: String
    let searchText: String

    static func normalized(_ text: String) -> String {
        text.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: nil)
    }

    /// nil restores the original grouped view. An empty array means no match.
    static func matches(in services: [Dienst], query: String) -> [Dienst]? {
        let terms = normalized(query).split(whereSeparator: \.isWhitespace)
        guard !terms.isEmpty else { return nil }
        return services.filter { service in
            terms.allSatisfy { service.searchText.contains($0) }
        }
    }
}

enum DiensteClient {
    static var konfigURL: URL? {
        guard var c = URLComponents(string: Einstellungen.stats) else { return nil }
        c.path = "/dashboard-config.js"; c.query = nil
        return c.url
    }
    private static var customURL: URL? { konfigURL.flatMap { URL(string: "/dashboard-custom.js", relativeTo: $0)?.absoluteURL } }
    // Tiles of enabled dashboard-tile skills (ADR-0189). Same push format as the
    // custom tiles; absent when no skill is enabled, so a 404 is ignored.
    private static var skillsURL: URL? { konfigURL.flatMap { URL(string: "/dashboard-skills.js", relativeTo: $0)?.absoluteURL } }

    static func laden() async throws -> [Dienst] {
        guard let url = konfigURL else { throw HAFehler.ungueltigeAdresse }
        let kern = try await holen(url)
        // Eigene Kacheln und Skill-Kacheln: beide optional -- Fehler oder 404 ignorieren.
        var eigene: String?
        if let c = customURL { eigene = try? await holen(c) }
        var skills: String?
        if let s = skillsURL { skills = try? await holen(s) }
        var liste = parse(kern)
        if let eigene { liste += parse(eigene) }
        if let skills { liste += parse(skills) }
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
        if let pfad = feld("app", block), let basis = konfigURL {
            url = URL(string: pfad, relativeTo: basis)?.absoluteURL
        } else if let s = feld("port", block) ?? feld("url", block)?.replacingOccurrences(of: "{host}", with: konfigURL?.host ?? "") {
            url = URL(string: s)
        }
        guard let url else { return nil }
        // Index both languages once, independent of the current display language.
        // Addresses and credentials are never part of the index.
        let description = feld("description", block) ?? ""
        let englishName = feld("name_en", block)
        let englishDescription = feld("description_en", block)
        let labels = [name, englishName, description, englishDescription].compactMap { $0 }
        return Dienst(name: mnemoT(name, englishName), beschreibung: mnemoT(description, englishDescription),
                      icon: feld("icon", block) ?? "", url: url, iconName: name,
                      searchText: Dienst.normalized(labels.joined(separator: " ")))
    }
}

// Both platforms search only the loaded list, including dashboard-custom.js.
// Keep the field mounted while the results change so typing retains focus.
struct ServiceSearchField: View {
    @Binding var query: String
    let resultCount: Int?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
                #if os(iOS)
                Image(systemName: "magnifyingglass").foregroundStyle(M.muted).accessibilityHidden(true)
                TextField(mnemoT("Dienste durchsuchen", "Search services"), text: $query)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .submitLabel(.search)
                #else
                TextField(mnemoT("Suchen", "Search"), text: $query)
                    .accessibilityLabel(mnemoT("Dienste durchsuchen", "Search services"))
                #endif
                if !query.isEmpty {
                    Button { query = "" } label: {
                        Image(systemName: "xmark.circle.fill")
                            .foregroundStyle(M.cyan)
                            .frame(width: 44, height: 44)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel(mnemoT("Suche löschen", "Clear search"))
                }
            }
            #if os(iOS)
            .padding(.leading, 12)
            .frame(minHeight: 46)
            .background(M.bg2, in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(M.line2, lineWidth: 1))
            #endif
            if let count = resultCount {
                Text(count == 0 ? mnemoT("Keine Treffer", "No matches") :
                     mnemoT("\(count) Treffer", count == 1 ? "1 match" : "\(count) matches"))
                    .font(.footnote).foregroundStyle(M.muted)
            }
        }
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
        ("esphome|fritzing|elektronik|platine", "chip"),
        ("logo|svg|vektor", "pen"),
        ("^kreativstudio$|^creative studio$", "studio"),
        ("^forma cad$", "forma"),
        ("^slicer$", "slicer"),
        ("\\bcsr\\b|zertifikat|certificate", "cert"),
        ("werkstatt|workshop", "tools"),
        ("netzwerk-scan|netzscan|network scan", "radar"),
        ("^karte$|^map$|landkarte", "karte"),
        ("^erinnerungen$|^reminders$", "clock"),
        ("mnemo-terminal", "terminal"),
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
        ("navidrome|musik|music assistant|tidalcycles|strudel", "music"),
        ("jellyfin|video", "video"),
        ("vault|passw", "vault"),
        ("n8n|automat|workflow", "flow"),
        ("rezept|kochen|recipe|gericht", "recipe"),
        ("stimme|voice|mikrofon", "stimme"),
        ("sprint|task|job", "rocket"),
        ("wissenskarte|karte|wissen visual", "map"),
        ("wissen|knowledge", "brain"),
        ("backup", "backup"),
        ("icloud", "cloud"),
        ("gesundheit|health", "health"),
        ("nachtschicht", "moon"),
        ("coding|coder", "code"),
        ("webprojekt|website", "globe"),
        ("pi-hole|pihole|dns|sicherheit|datenschutz|privacy", "shield"),
        ("octoprint|octopi|3d-druck|drucker", "printer"),
        ("home assistant|homeassistant", "home"),
        ("kamera|camera|webcam", "camera"),
        ("openmediavault|\\bomv\\b|nas", "nas"),
        ("alarm|wecker|benachrichtig|mitteilung|notification|morgenbrief|briefing", "bell"),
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
    }
}

