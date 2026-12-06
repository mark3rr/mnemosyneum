// =============================================================================
// Mnemosyneum -- Apple-Watch-App: Oberflaeche + Home-Assistant-Client
// -----------------------------------------------------------------------------
// Datei : ContentView.swift
// Aufbau (in Leserichtung):
//   1. Einstellungen (HA-Adresse + Token, lokal in UserDefaults)
//   2. HA-Client (Fragen/conversation, Szenen+Skripte laden, ausloesen, Status)
//   3. Datenmodell der Ansicht (ObservableObject)
//   4. Ansichten: Fragen, Aktionen, Logo, Einstellungen (TabView); the page
//      "Logo" (LogoUhrView.swift + shared/LogoClient.swift) talks to the
//      Mnemosyneum Job API instead of HA
// Prinzip: generisch -- die Aktionsknoepfe kommen aus DEINEN HA-Szenen/Skripten,
//   nichts ist fest verdrahtet. Alles bleibt im Haus (nur HA-API).
// =============================================================================
import SwiftUI

// --- 1. Einstellungen --------------------------------------------------------
// HA-Basisadresse (z. B. https://mnemosyneum.fritz.box:8123) und ein
// Langzeit-Token. Lokal gespeichert, verlaesst die Uhr nie ausser Richtung HA.
enum Einstellungen {
    static var basis: String {
        get { UserDefaults.standard.string(forKey: "ha_basis") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "ha_basis") }
    }
    static var token: String {
        get { UserDefaults.standard.string(forKey: "ha_token") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "ha_token") }
    }
    static var pipeline: String {   // optional: Name/ID der Mnemosyneum-Pipeline
        get { UserDefaults.standard.string(forKey: "ha_pipeline") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "ha_pipeline") }
    }
    static var eingerichtet: Bool { !basis.isEmpty && !token.isEmpty }
}

// Eine ausloesbare Aktion (Szene oder Skript aus HA).
struct Aktion: Identifiable {
    let id: String          // entity_id, z. B. "scene.abend" oder "script.luften_bad"
    let name: String        // Anzeigename
}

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
        let basis = Einstellungen.basis.hasSuffix("/") ? String(Einstellungen.basis.dropLast()) : Einstellungen.basis
        guard let url = URL(string: basis + pfad) else { throw HAFehler.ungueltigeAdresse }
        var r = URLRequest(url: url)
        r.httpMethod = methode
        r.setValue("Bearer \(Einstellungen.token)", forHTTPHeaderField: "Authorization")
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        r.httpBody = koerper
        r.timeoutInterval = 20
        let (daten, antwort) = try await URLSession.shared.data(for: r)
        if let h = antwort as? HTTPURLResponse, !(200...299).contains(h.statusCode) {
            throw HAFehler.http(h.statusCode)
        }
        return daten
    }

    // Szenen + Skripte als Aktionsliste (alphabetisch, mit freundlichem Namen).
    func aktionen() async throws -> [Aktion] {
        let daten = try await request("/api/states")
        guard let liste = try JSONSerialization.jsonObject(with: daten) as? [[String: Any]] else { throw HAFehler.leer }
        var ergebnis: [Aktion] = []
        for s in liste {
            guard let eid = s["entity_id"] as? String,
                  eid.hasPrefix("scene.") || eid.hasPrefix("script.") else { continue }
            let attr = s["attributes"] as? [String: Any]
            let name = (attr?["friendly_name"] as? String) ?? eid
            ergebnis.append(Aktion(id: eid, name: name))
        }
        return ergebnis.sorted { $0.name.localizedCaseInsensitiveCompare($1.name) == .orderedAscending }
    }

    // Aktion ausloesen: homeassistant.turn_on startet Szenen UND Skripte.
    func ausloesen(_ aktion: Aktion) async throws {
        let koerper = try JSONSerialization.data(withJSONObject: ["entity_id": aktion.id])
        _ = try await request("/api/services/homeassistant/turn_on", methode: "POST", koerper: koerper)
    }

    // Frage an die Assist-Pipeline (Mnemosyneum: Whisper->Ollama->Piper).
    func fragen(_ text: String) async throws -> String {
        // ADR-0161: chosen answer language (shared/Antwortsprache.swift) instead of a fixed "de"
        var obj: [String: Any] = ["text": text, "language": Antwortsprache.code]
        if !Einstellungen.pipeline.isEmpty { obj["agent_id"] = Einstellungen.pipeline }
        let koerper = try JSONSerialization.data(withJSONObject: obj)
        let daten = try await request("/api/conversation/process", methode: "POST", koerper: koerper)
        // Antwortpfad: response.speech.plain.speech
        if let j = try JSONSerialization.jsonObject(with: daten) as? [String: Any],
           let resp = j["response"] as? [String: Any],
           let speech = resp["speech"] as? [String: Any],
           let plain = speech["plain"] as? [String: Any],
           let s = plain["speech"] as? String { return s }
        return "(keine Textantwort)"
    }
}

// --- 3. Datenmodell der Ansicht ---------------------------------------------
@MainActor
final class Modell: ObservableObject {
    @Published var aktionen: [Aktion] = []
    @Published var ladeAktionen = false
    @Published var fehler: String?
    private let ha = HAClient()

    func aktionenLaden() async {
        ladeAktionen = true; fehler = nil
        do { aktionen = try await ha.aktionen() }
        catch { fehler = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription }
        ladeAktionen = false
    }
    func ausloesen(_ a: Aktion) async {
        do { try await ha.ausloesen(a) }
        catch { fehler = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription }
    }
    func fragen(_ text: String) async -> String {
        do { return try await ha.fragen(text) }
        catch { return (error as? LocalizedError)?.errorDescription ?? error.localizedDescription }
    }
}

// --- 4. Ansichten ------------------------------------------------------------
struct ContentView: View {
    @StateObject private var modell = Modell()
    var body: some View {
        TabView {
            FragenView(modell: modell)
            AktionenView(modell: modell)
            LogoUhrView()          // ADR-0153/0154: dictate a logo idea (LogoUhrView.swift, Job API)
            EinstellungenView()
        }
        .tabViewStyle(.verticalPage)
    }
}

// Fragen: Diktat (Watch-Tastatur/Scribble/Diktat) -> Antwort anzeigen.
struct FragenView: View {
    @ObservedObject var modell: Modell
    @State private var eingabe = ""
    @State private var antwort = ""
    @State private var laeuft = false
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                Text("Mnemo fragen").font(.headline)
                TextField("Frage …", text: $eingabe)
                Button {
                    laeuft = true
                    Task { antwort = await modell.fragen(eingabe); laeuft = false }
                } label: { Label("Fragen", systemImage: "mic.fill").frame(maxWidth: .infinity) }
                .disabled(eingabe.isEmpty || laeuft)
                if laeuft { ProgressView() }
                if !antwort.isEmpty { Text(antwort).font(.footnote).foregroundStyle(.secondary) }
            }.padding(.horizontal, 4)
        }
    }
}

// Aktionen: Szenen/Skripte aus HA als grosse Knoepfe.
struct AktionenView: View {
    @ObservedObject var modell: Modell
    var body: some View {
        List {
            if let f = modell.fehler { Text(f).font(.footnote).foregroundStyle(.red) }
            ForEach(modell.aktionen) { a in
                Button { Task { await modell.ausloesen(a) } } label: {
                    Label(a.name, systemImage: a.id.hasPrefix("scene.") ? "theatermasks.fill" : "play.circle.fill")
                }
            }
            if modell.aktionen.isEmpty && !modell.ladeAktionen {
                Text(Einstellungen.eingerichtet ? "Keine Szenen/Skripte gefunden." : "Erst in Einstellungen einrichten.")
                    .font(.footnote).foregroundStyle(.secondary)
            }
        }
        .overlay { if modell.ladeAktionen { ProgressView() } }
        .navigationTitle("Aktionen")
        .task { await modell.aktionenLaden() }
        .refreshable { await modell.aktionenLaden() }
    }
}

// Einstellungen: HA-Adresse + Token + optionale Pipeline.
struct EinstellungenView: View {
    @State private var basis = Einstellungen.basis
    @State private var token = Einstellungen.token
    @State private var pipeline = Einstellungen.pipeline
    @State private var sprache = Antwortsprache.gewaehlt
    @State private var gespeichert = false
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                Text("Einstellungen").font(.headline)
                Text("HA-Adresse").font(.caption).foregroundStyle(.secondary)
                TextField("https://…:8123", text: $basis)
                Text("Langzeit-Token").font(.caption).foregroundStyle(.secondary)
                TextField("Token", text: $token)
                Text("Agent-ID (optional)").font(.caption).foregroundStyle(.secondary)
                TextField("conversation.mnemosyneum", text: $pipeline)
                // ADR-0161: language of the answers (wheel: fits the small screen)
                Text("Sprache der Antworten").font(.caption).foregroundStyle(.secondary)
                Picker("Sprache", selection: $sprache) {
                    ForEach(Antwortsprache.auswahl, id: \.code) { Text($0.name).tag($0.code) }
                }
                .pickerStyle(.wheel).frame(height: 56)
                .onChange(of: sprache) { neu in Antwortsprache.gewaehlt = neu }
                Button("Speichern") {
                    Einstellungen.basis = basis.trimmingCharacters(in: .whitespaces)
                    Einstellungen.token = token.trimmingCharacters(in: .whitespaces)
                    Einstellungen.pipeline = pipeline.trimmingCharacters(in: .whitespaces)
                    gespeichert = true
                }
                if gespeichert { Text("Gespeichert ✓").font(.footnote).foregroundStyle(.green) }
            }.padding(.horizontal, 4)
        }
    }
}
