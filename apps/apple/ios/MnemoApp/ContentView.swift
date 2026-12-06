// =============================================================================
// Mnemosyneum -- iPhone-App: Oberflaeche + Home-Assistant-Client
// -----------------------------------------------------------------------------
// Datei : ContentView.swift
// Aufbau: 1. Einstellungen (HA-Adresse + Token, lokal) 2. HA-Client
//         3. Datenmodell 4. Ansichten (TabView: Start (dashboard), Fragen,
//         Aktionen, Status, Logo, Einstellungen). The tab "Logo" (LogoView.swift + shared/
//         LogoClient.swift) talks to the Mnemosyneum Job API instead of HA.
//         Generisch: Aktionen kommen aus euren HA-Szenen/
//         Skripten, nichts hart verdrahtet. Alles bleibt im Haus (nur HA-API).
// =============================================================================
import SwiftUI

// --- 1. Einstellungen --------------------------------------------------------
enum Einstellungen {
    static var basis: String { get { UserDefaults.standard.string(forKey: "ha_basis") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "ha_basis") } }
    static var token: String { get { UserDefaults.standard.string(forKey: "ha_token") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "ha_token") } }
    static var agent: String { get { UserDefaults.standard.string(forKey: "ha_agent") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "ha_agent") } }
    static var eingerichtet: Bool { !basis.isEmpty && !token.isEmpty }
}

struct Aktion: Identifiable { let id: String; let name: String }
struct Wert: Identifiable { let id: String; let name: String; let zustand: String; let einheit: String }

// --- 2. Home-Assistant-Client ------------------------------------------------
enum HAFehler: Error, LocalizedError {
    case nichtEingerichtet, ungueltigeAdresse, http(Int), leer
    var errorDescription: String? {
        switch self {
        case .nichtEingerichtet: return "Bitte erst in Einstellungen HA-Adresse + Token eintragen."
        case .ungueltigeAdresse: return "HA-Adresse ist ungültig."
        case .http(let c): return "HA antwortete mit Fehler \(c)."
        case .leer: return "Keine Antwort erhalten."
        }
    }
}

struct HAClient {
    private func request(_ pfad: String, methode: String = "GET", koerper: Data? = nil) async throws -> Data {
        guard Einstellungen.eingerichtet else { throw HAFehler.nichtEingerichtet }
        let b = Einstellungen.basis.hasSuffix("/") ? String(Einstellungen.basis.dropLast()) : Einstellungen.basis
        guard let url = URL(string: b + pfad) else { throw HAFehler.ungueltigeAdresse }
        var r = URLRequest(url: url); r.httpMethod = methode
        r.setValue("Bearer \(Einstellungen.token)", forHTTPHeaderField: "Authorization")
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        r.httpBody = koerper; r.timeoutInterval = 20
        let (daten, antwort) = try await URLSession.shared.data(for: r)
        if let h = antwort as? HTTPURLResponse, !(200...299).contains(h.statusCode) { throw HAFehler.http(h.statusCode) }
        return daten
    }

    func aktionen() async throws -> [Aktion] {
        let daten = try await request("/api/states")
        guard let liste = try JSONSerialization.jsonObject(with: daten) as? [[String: Any]] else { throw HAFehler.leer }
        var out: [Aktion] = []
        for s in liste {
            guard let eid = s["entity_id"] as? String, eid.hasPrefix("scene.") || eid.hasPrefix("script.") else { continue }
            let name = ((s["attributes"] as? [String: Any])?["friendly_name"] as? String) ?? eid
            out.append(Aktion(id: eid, name: name))
        }
        return out.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
    }

    func ausloesen(_ a: Aktion) async throws {
        let k = try JSONSerialization.data(withJSONObject: ["entity_id": a.id])
        _ = try await request("/api/services/homeassistant/turn_on", methode: "POST", koerper: k)
    }

    // Ein paar sprechende Live-Werte (Sensoren) fuer den Status-Tab.
    func werte() async throws -> [Wert] {
        let daten = try await request("/api/states")
        guard let liste = try JSONSerialization.jsonObject(with: daten) as? [[String: Any]] else { throw HAFehler.leer }
        var out: [Wert] = []
        for s in liste {
            guard let eid = s["entity_id"] as? String, eid.hasPrefix("sensor.") else { continue }
            let attr = s["attributes"] as? [String: Any]
            let name = (attr?["friendly_name"] as? String) ?? eid
            let einheit = (attr?["unit_of_measurement"] as? String) ?? ""
            let z = (s["state"] as? String) ?? ""
            if z.isEmpty || z == "unknown" || z == "unavailable" { continue }
            out.append(Wert(id: eid, name: name, zustand: z, einheit: einheit))
        }
        return out.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
    }

    func fragen(_ text: String) async throws -> String {
        // ADR-0161: chosen answer language (shared/Antwortsprache.swift) instead of a fixed "de"
        var obj: [String: Any] = ["text": text, "language": Antwortsprache.code]
        if !Einstellungen.agent.isEmpty { obj["agent_id"] = Einstellungen.agent }
        let daten = try await request("/api/conversation/process", methode: "POST",
                                      koerper: try JSONSerialization.data(withJSONObject: obj))
        if let j = try JSONSerialization.jsonObject(with: daten) as? [String: Any],
           let resp = j["response"] as? [String: Any], let sp = resp["speech"] as? [String: Any],
           let pl = sp["plain"] as? [String: Any], let s = pl["speech"] as? String { return s }
        return "(keine Textantwort)"
    }
}

// --- 3. Datenmodell ----------------------------------------------------------
@MainActor final class Modell: ObservableObject {
    @Published var aktionen: [Aktion] = []
    @Published var werte: [Wert] = []
    @Published var laedt = false
    @Published var fehler: String?
    private let ha = HAClient()
    private func msg(_ e: Error) -> String { (e as? LocalizedError)?.errorDescription ?? e.localizedDescription }

    func aktionenLaden() async { laedt = true; fehler = nil
        do { aktionen = try await ha.aktionen() } catch { fehler = msg(error) }; laedt = false }
    func werteLaden() async { do { werte = try await ha.werte() } catch { fehler = msg(error) } }
    func ausloesen(_ a: Aktion) async { do { try await ha.ausloesen(a) } catch { fehler = msg(error) } }
    func fragen(_ t: String) async -> String { do { return try await ha.fragen(t) } catch { return msg(error) } }
}

// --- 4. Ansichten ------------------------------------------------------------
struct ContentView: View {
    @StateObject private var modell = Modell()
    var body: some View {
        TabView {
            // ADR-0162: the dashboard with all tiles and groups (DashboardView.swift)
            DashboardView().tabItem { Label("Start", systemImage: "house.fill") }
            FragenView(modell: modell).tabItem { Label("Fragen", systemImage: "mic.fill") }
            AktionenView(modell: modell).tabItem { Label("Aktionen", systemImage: "square.grid.2x2.fill") }
            StatusView(modell: modell).tabItem { Label("Status", systemImage: "chart.bar.fill") }
            // ADR-0153/0154: logo & SVG (LogoView.swift, talks to the Job API, not to HA)
            LogoView().tabItem { Label("Logo", systemImage: "paintbrush.pointed.fill") }
            EinstellungenView().tabItem { Label("Einstellungen", systemImage: "gearshape.fill") }
        }
    }
}

struct FragenView: View {
    @ObservedObject var modell: Modell
    @State private var eingabe = ""; @State private var antwort = ""; @State private var laeuft = false
    var body: some View {
        NavigationStack {
            Form {
                Section("Mnemo fragen") {
                    TextField("Frage eingeben …", text: $eingabe, axis: .vertical).lineLimit(1...4)
                    Button {
                        laeuft = true
                        Task { antwort = await modell.fragen(eingabe); laeuft = false }
                    } label: { Label("Fragen", systemImage: "paperplane.fill") }
                    .disabled(eingabe.isEmpty || laeuft)
                }
                if laeuft { ProgressView() }
                if !antwort.isEmpty { Section("Antwort") { Text(antwort) } }
            }.navigationTitle("Fragen")
        }
    }
}

struct AktionenView: View {
    @ObservedObject var modell: Modell
    var body: some View {
        NavigationStack {
            List {
                if let f = modell.fehler { Text(f).foregroundStyle(.red).font(.footnote) }
                ForEach(modell.aktionen) { a in
                    Button { Task { await modell.ausloesen(a) } } label: {
                        Label(a.name, systemImage: a.id.hasPrefix("scene.") ? "theatermasks.fill" : "play.circle.fill")
                    }
                }
                if modell.aktionen.isEmpty && !modell.laedt {
                    Text(Einstellungen.eingerichtet ? "Keine Szenen/Skripte gefunden." : "Erst in Einstellungen einrichten.")
                        .foregroundStyle(.secondary).font(.footnote)
                }
            }
            .overlay { if modell.laedt { ProgressView() } }
            .navigationTitle("Aktionen")
            .task { await modell.aktionenLaden() }
            .refreshable { await modell.aktionenLaden() }
        }
    }
}

struct StatusView: View {
    @ObservedObject var modell: Modell
    @State private var suche = ""
    var gefiltert: [Wert] { suche.isEmpty ? modell.werte
        : modell.werte.filter { $0.name.localizedCaseInsensitiveContains(suche) } }
    var body: some View {
        NavigationStack {
            List(gefiltert) { w in
                HStack { Text(w.name); Spacer()
                    Text("\(w.zustand)\(w.einheit.isEmpty ? "" : " " + w.einheit)")
                        .foregroundStyle(.secondary).monospacedDigit() }
            }
            .searchable(text: $suche, prompt: "Sensor suchen")
            .navigationTitle("Status")
            .task { await modell.werteLaden() }
            .refreshable { await modell.werteLaden() }
        }
    }
}

struct EinstellungenView: View {
    @State private var basis = Einstellungen.basis
    @State private var token = Einstellungen.token
    @State private var agent = Einstellungen.agent
    @State private var sprache = Antwortsprache.gewaehlt
    @State private var ok = false
    var body: some View {
        NavigationStack {
            Form {
                Section("Home Assistant") {
                    TextField("Adresse  http://…:8123", text: $basis).textInputAutocapitalization(.never).autocorrectionDisabled()
                    SecureField("Langzeit-Token", text: $token)
                    TextField("Agent-ID (optional)", text: $agent).textInputAutocapitalization(.never).autocorrectionDisabled()
                }
                // ADR-0161: language of the answers -- takes effect immediately, no "Speichern" needed
                Section {
                    Picker("Sprache der Antworten", selection: $sprache) {
                        ForEach(Antwortsprache.auswahl, id: \.code) { Text($0.name).tag($0.code) }
                    }
                    .onChange(of: sprache) { neu in Antwortsprache.gewaehlt = neu }
                } footer: {
                    Text("Mnemosyneum antwortet in dieser Sprache. Für die Stimme in Home Assistant: Sprachpaket in der Kachel „Sprachen“ installieren.")
                }
                Button("Speichern") {
                    Einstellungen.basis = basis.trimmingCharacters(in: .whitespaces)
                    Einstellungen.token = token.trimmingCharacters(in: .whitespaces)
                    Einstellungen.agent = agent.trimmingCharacters(in: .whitespaces)
                    ok = true
                }
                if ok { Label("Gespeichert", systemImage: "checkmark.circle.fill").foregroundStyle(.green) }
                LogoKopplungView()   // ADR-0154: pairing code -> own key for the logo tab
            }.navigationTitle("Einstellungen")
        }
    }
}
