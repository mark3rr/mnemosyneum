// =============================================================================
// Vorschlaege.swift -- confirm or refuse what the assistant wants to do (ADR-0213)
// -----------------------------------------------------------------------------
// Chat, voice and terminal may only PROPOSE tools that change or send something
// (today: create a note, send an iMessage). The owner answers here with Ja or Nein,
// inside the unlocked "Nachrichten" tab.
// Unlike Erinnerungen.swift the app carries nothing out itself: on "Ja" the server
// queues the job for the Mac. Status "ja" therefore means queued, not sent.
// A language model wrote the content, so everything is shown in full before the
// answer: known fields first, then every other parameter, never a shortened title only.
// Routes (Job API, session token from NachrichtenModell):
//   GET  /v1/vorschlaege/offen            proposals waiting, oldest first
//   POST /v1/vorschlaege/ergebnis/<id>    {ok, grund?} -> {id, status: ja|nein|fehler, ergebnis}
//   GET  /v1/vorschlaege/verlauf          answered ones, newest first
// Used by: Nachrichten.swift (section "Vorschläge" and the notification).
// =============================================================================
import SwiftUI

// --- Model ---------------------------------------------------------------------------
/// Any JSON value as readable text: the server passes tool parameters on unchanged.
struct VorschlagWert: Decodable, Equatable {
    let text: String
    init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if c.decodeNil() { text = "–" }
        else if let v = try? c.decode(String.self) { text = v }
        else if let v = try? c.decode(Bool.self) { text = v ? mnemoT("ja", "yes") : mnemoT("nein", "no") }
        else if let v = try? c.decode(Int.self) { text = String(v) }
        else if let v = try? c.decode(Double.self) { text = String(v) }
        else if let v = try? c.decode([VorschlagWert].self) { text = v.map(\.text).joined(separator: ", ") }
        else { text = try c.decode([String: VorschlagWert].self).map { "\($0.key): \($0.value.text)" }.sorted().joined(separator: ", ") }
    }
}

struct Vorschlag: Decodable, Identifiable, Equatable {
    let id: String
    let werkzeug: String
    let titel: String
    let parameter: [String: VorschlagWert]?
    let von: String?
    let zeit: Double?
    let status: String?
    let ergebnis: String?

    struct Feld: Identifiable, Equatable { let id: String; let name: String; let text: String }

    /// All parameters: the known ones in reading order, then the rest by name.
    var felder: [Feld] {
        let namen: [(String, String)]
        switch werkzeug {
        case "notiz_anlegen": namen = [("ordner", mnemoT("Ordner", "Folder")), ("titel", mnemoT("Titel", "Title")), ("text", "Text")]
        case "nachricht_senden": namen = [("ziel", mnemoT("Empfänger", "Recipient")), ("text", "Text")]
        default: namen = []
        }
        let p = parameter ?? [:]
        let bekannt = namen.compactMap { n in p[n.0].map { Feld(id: n.0, name: n.1, text: $0.text) } }
        let rest = p.keys.filter { k in !namen.contains { $0.0 == k } }.sorted().map { Feld(id: $0, name: $0, text: p[$0]!.text) }
        return bekannt + rest
    }

    var art: String {
        switch werkzeug {
        case "notiz_anlegen": return mnemoT("Notiz anlegen", "Create note")
        case "nachricht_senden": return mnemoT("iMessage senden", "Send iMessage")
        default: return titel
        }
    }

    var symbol: String {
        switch werkzeug {
        case "notiz_anlegen": return "note.text"
        case "nachricht_senden": return "message"
        default: return "wrench.and.screwdriver"
        }
    }
}

@MainActor
final class VorschlaegeModell: ObservableObject {
    @Published var offen: [Vorschlag] = []
    @Published var verlauf: [Vorschlag] = []
    @Published var meldung: String?
    @Published var fehlgeschlagen = false
    @Published private(set) var arbeitet = false

    /// Nothing of the content stays in memory once the tab is locked.
    func leeren() { offen = []; verlauf = []; meldung = nil; fehlgeschlagen = false }

    /// false: the session has ended, the tab must be unlocked again.
    func laden(_ token: String) async -> Bool {
        struct Offen: Decodable { let offen: [Vorschlag] }
        struct Verlauf: Decodable { let verlauf: [Vorschlag] }
        do {
            let daten = try await NachrichtenClient.anfrage("GET", "/v1/vorschlaege/offen", token: token)
            offen = try JSONDecoder().decode(Offen.self, from: daten).offen
        } catch NachrichtenFehler.abgelaufen { return false }
        catch { melden(mnemoT("Vorschläge nicht geladen.", "Proposals not loaded."), fehler: true); return true }
        // The history is extra: without it the open ones still work.
        if let daten = try? await NachrichtenClient.anfrage("GET", "/v1/vorschlaege/verlauf", token: token),
           let v = try? JSONDecoder().decode(Verlauf.self, from: daten) { verlauf = Array(v.verlauf.prefix(5)) }
        return true
    }

    /// Sends one answer. A second tap while the first is on its way does nothing.
    func beantworten(_ v: Vorschlag, ja: Bool, token: String) async -> Bool {
        guard !arbeitet else { return true }
        arbeitet = true; defer { arbeitet = false }
        meldung = nil
        struct Antwort: Decodable { let status: String; let ergebnis: String? }
        var koerper: [String: Any] = ["ok": ja]
        if !ja { koerper["grund"] = "abgelehnt" }
        do {
            let daten = try await NachrichtenClient.anfrage("POST", "/v1/vorschlaege/ergebnis/\(v.id)", token: token, koerper: koerper)
            offen.removeAll { $0.id == v.id }
            let a = try? JSONDecoder().decode(Antwort.self, from: daten)
            switch a?.status {
            case "ja": melden(mnemoT("Eingereiht. Der Mac führt es aus, sobald er wach ist.", "Queued. The Mac carries it out as soon as it is awake."))
            case "nein": melden(mnemoT("Abgelehnt. Es passiert nichts.", "Refused. Nothing happens."))
            default: melden(mnemoT("Nicht ausgeführt: ", "Not carried out: ") + (a?.ergebnis ?? mnemoT("unbekannte Antwort", "unknown answer")), fehler: true)
            }
        } catch NachrichtenFehler.abgelaufen {
            return false                                   // not answered: the proposal is still open
        } catch NachrichtenFehler.nichtGefunden {
            melden(mnemoT("Schon beantwortet.", "Already answered."))
        } catch {
            // The answer may have arrived although the confirmation got lost. Never claim either.
            let geladen = await laden(token)
            melden(offen.contains { $0.id == v.id }
                ? mnemoT("Nicht angekommen. Bitte noch einmal antworten.", "Not received. Please answer again.")
                : mnemoT("Keine Bestätigung vom Server. Unter „Zuletzt beantwortet“ steht, was gilt.",
                         "No confirmation from the server. See “Recently answered” for what applies."), fehler: true)
            return geladen
        }
        // The outcome of the answer matters more than a list that could not be refreshed.
        let text = meldung ?? "", rot = fehlgeschlagen
        let geladen = await laden(token)
        melden(text, fehler: rot)
        return geladen
    }

    private func melden(_ text: String, fehler: Bool = false) { meldung = text.isEmpty ? nil : text; fehlgeschlagen = fehler }
}

// --- Views -------------------------------------------------------------------------------
/// One open proposal with its full content and the two answers.
struct VorschlagKarte: View {
    let vorschlag: Vorschlag
    let gesperrt: Bool
    let antwort: (Bool) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            Label(vorschlag.art, systemImage: vorschlag.symbol).font(.headline).foregroundStyle(M.fg)
            ForEach(vorschlag.felder) { f in
                VStack(alignment: .leading, spacing: 2) {
                    Text(f.name).font(.caption).foregroundStyle(M.muted)
                    Text(f.text.isEmpty ? "–" : f.text).foregroundStyle(M.fg)
                        .fixedSize(horizontal: false, vertical: true).textSelection(.enabled)
                }
            }
            if vorschlag.felder.isEmpty && vorschlag.art != vorschlag.titel { Text(vorschlag.titel).foregroundStyle(M.fg) }
            Text(herkunft).font(.caption).foregroundStyle(M.muted)
            HStack {
                Button(jaText) { antwort(true) }.buttonStyle(.borderedProminent).tint(M.ok)
                Button(mnemoT("Nein", "No")) { antwort(false) }.buttonStyle(.bordered).tint(M.crit)
            }
            .disabled(gesperrt)
        }
        .padding(.vertical, 4)
    }

    private var jaText: String {
        switch vorschlag.werkzeug {
        case "notiz_anlegen": return mnemoT("Ja, anlegen", "Yes, create")
        case "nachricht_senden": return mnemoT("Ja, senden", "Yes, send")
        default: return mnemoT("Ja", "Yes")
        }
    }

    private var herkunft: String {
        let zeit = vorschlag.zeit.map { Date(timeIntervalSince1970: $0).formatted(date: .abbreviated, time: .shortened) }
        let von = vorschlag.von.flatMap { $0.isEmpty ? nil : mnemoT("Vorgeschlagen von", "Proposed by") + ": " + $0 }
        return [von, zeit].compactMap { $0 }.joined(separator: " · ")
    }
}

struct VorschlaegeView: View {
    @ObservedObject var nachrichten: NachrichtenModell
    @ObservedObject var modell: VorschlaegeModell

    var body: some View {
        List {
            if let m = modell.meldung {
                Section { Text(m).font(.footnote).foregroundStyle(modell.fehlgeschlagen ? M.crit : M.ok) }.listRowBackground(M.panel)
            }
            Section {
                ForEach(modell.offen) { v in
                    VorschlagKarte(vorschlag: v, gesperrt: modell.arbeitet) { antworten(v, ja: $0) }.listRowBackground(M.panel)
                }
                if modell.offen.isEmpty {
                    Text(mnemoT("Keine offenen Vorschläge.", "No open proposals.")).foregroundStyle(M.muted).listRowBackground(M.panel)
                }
            } header: { Text(mnemoT("Wartet auf deine Antwort", "Waiting for your answer")) } footer: {
                Text(mnemoT("Ein Sprachmodell hat den Inhalt formuliert. Bitte Empfänger und Text prüfen. Ohne dein Ja passiert nichts.",
                            "A language model wrote the content. Please check recipient and text. Nothing happens without your yes."))
            }
            if !modell.verlauf.isEmpty {
                Section(mnemoT("Zuletzt beantwortet", "Recently answered")) {
                    ForEach(modell.verlauf) { v in
                        VStack(alignment: .leading, spacing: 2) {
                            Text(v.titel).foregroundStyle(M.fg)
                            Text(zustand(v)).font(.caption).foregroundStyle(v.status == "fehler" ? M.crit : M.muted)
                        }
                        .listRowBackground(M.panel)
                    }
                }
            }
        }
        .scrollContentBackground(.hidden)
        .background(M.bg.ignoresSafeArea())
        .navigationTitle(mnemoT("Vorschläge", "Proposals"))
        .task { await laden() }
        .refreshable { await laden() }
    }

    private func zustand(_ v: Vorschlag) -> String {
        switch v.status {
        case "ja": return mnemoT("Ja – an den Mac übergeben", "Yes – handed to the Mac")
        case "nein": return mnemoT("Nein", "No")
        default: return v.ergebnis ?? mnemoT("Fehler", "Error")
        }
    }

    private func laden() async {
        guard let token = nachrichten.token else { return }
        if !(await modell.laden(token)) { nachrichten.sperren() }
    }

    private func antworten(_ v: Vorschlag, ja: Bool) {
        Task {
            guard let token = nachrichten.token else { return }
            if !(await modell.beantworten(v, ja: ja, token: token)) { nachrichten.sperren() }
        }
    }
}
