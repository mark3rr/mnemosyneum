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
    var status: String?
    var ergebnis: String?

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
    /// What a request came to: lists up to date, possibly outdated, or the session has ended.
    enum Stand { case aktuell, unklar, abgelaufen }

    @Published private(set) var offen: [Vorschlag] = []
    @Published private(set) var verlauf: [Vorschlag] = []
    @Published private(set) var meldung: String?          // outcome of the last answer
    @Published private(set) var fehlgeschlagen = false
    @Published private(set) var ladefehler: String?       // why the lists may be outdated
    @Published private(set) var arbeitet = false
    private var geholt: [String: Date] = [:]              // list -> last successful request

    /// False until the server has answered once: an unknown list is not an empty one.
    var geladen: Bool { geholt["offen"] != nil }

    /// Drops the content when the tab is locked.
    func leeren() { offen = []; verlauf = []; geholt = [:]; meldung = nil; fehlgeschlagen = false; ladefehler = nil }

    /// Fetches the open proposals and, with `mitVerlauf`, the last answered ones. Tab and view
    /// share a result for half a minute unless `neu` is set: the server counts every request,
    /// and loading twice helped to use up the allowance before the first "Ja" (2026-12-26).
    func laden(_ token: String, mitVerlauf: Bool = false, neu: Bool = false) async -> Stand {
        do {
            if let v = try await holen("offen", token, neu: neu) { offen = v }
            if mitVerlauf, let v = try await holen("verlauf", token, neu: neu) { verlauf = Array(v.prefix(5)) }
            ladefehler = nil
            return .aktuell
        } catch NachrichtenFehler.abgelaufen {
            return .abgelaufen
        } catch {
            // A view that goes away cancels its request; that is no failure.
            if !Task.isCancelled {
                ladefehler = mnemoT("Vorschläge nicht geladen. ", "Proposals not loaded. ")
                    + (error as? NachrichtenFehler == .gebremst ? NachrichtenFehler.zuVieleAnfragen
                       : mnemoT("Zum Wiederholen nach unten ziehen.", "Pull down to try again."))
            }
            return .unklar
        }
    }

    /// nil: the last result is still fresh.
    private func holen(_ liste: String, _ token: String, neu: Bool) async throws -> [Vorschlag]? {
        if !neu, let zeit = geholt[liste], Date().timeIntervalSince(zeit) < 30 { return nil }
        let daten = try await NachrichtenClient.anfrage("GET", "/v1/vorschlaege/\(liste)", token: token)
        guard let v = try JSONDecoder().decode([String: [Vorschlag]].self, from: daten)[liste] else { throw NachrichtenFehler.server }
        geholt[liste] = Date()
        return v
    }

    /// Sends one answer. A second tap while the first is on its way does nothing.
    func beantworten(_ v: Vorschlag, ja: Bool, token: String) async -> Stand {
        guard !arbeitet else { return .aktuell }
        arbeitet = true; defer { arbeitet = false }
        meldung = nil
        struct Antwort: Decodable { let status: String; let ergebnis: String? }
        var koerper: [String: Any] = ["ok": ja]
        if !ja { koerper["grund"] = "abgelehnt" }
        do {
            let daten = try await NachrichtenClient.anfrage("POST", "/v1/vorschlaege/ergebnis/\(v.id)", token: token, koerper: koerper)
            let a = try JSONDecoder().decode(Antwort.self, from: daten)
            switch a.status {
            case "ja": melden(mnemoT("Eingereiht. Der Mac führt es aus, sobald er wach ist.", "Queued. The Mac carries it out as soon as it is awake."))
            case "nein": melden(mnemoT("Abgelehnt. Es passiert nichts.", "Refused. Nothing happens."))
            case "fehler": melden(mnemoT("Nicht ausgeführt: ", "Not carried out: ") + (a.ergebnis ?? "–"), fehler: true)
            default: throw NachrichtenFehler.server
            }
            // The reply already says what came of it, so the lists need no new request.
            var fertig = v
            fertig.status = a.status; fertig.ergebnis = a.ergebnis
            offen.removeAll { $0.id == v.id }
            verlauf = Array(([fertig] + verlauf).prefix(5))
            return .aktuell
        } catch NachrichtenFehler.abgelaufen {
            return .abgelaufen                             // not answered: the proposal is still open
        } catch NachrichtenFehler.gebremst {
            melden(mnemoT("Nicht angenommen. ", "Not accepted. ") + NachrichtenFehler.zuVieleAnfragen, fehler: true)
            return .aktuell                                // still open as well, no need to look
        } catch NachrichtenFehler.nichtGefunden {
            offen.removeAll { $0.id == v.id }
            melden(mnemoT("Schon beantwortet.", "Already answered."))
            return await laden(token, mitVerlauf: true, neu: true)
        } catch {
            // The answer may have arrived although the confirmation got lost: look it up, never guess.
            let stand = await laden(token, mitVerlauf: true, neu: true)
            if stand == .unklar {
                melden(mnemoT("Ob deine Antwort angekommen ist, steht noch nicht fest.", "It is not yet certain whether your answer arrived."), fehler: true)
            } else if stand == .aktuell {
                melden(offen.contains { $0.id == v.id }
                    ? mnemoT("Nicht angekommen. Bitte noch einmal antworten.", "Not received. Please answer again.")
                    : mnemoT("Keine Bestätigung vom Server. Unter „Zuletzt beantwortet“ steht, was gilt.",
                             "No confirmation from the server. See “Recently answered” for what applies."), fehler: true)
            }
            return stand
        }
    }

    private func melden(_ text: String, fehler: Bool = false) { meldung = text; fehlgeschlagen = fehler }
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
                // Dark text: white on the light green was hard to read.
                Button { antwort(true) } label: { Text(jaText).foregroundStyle(M.bg) }.buttonStyle(.borderedProminent).tint(M.ok)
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
            if modell.meldung != nil || modell.ladefehler != nil {
                Section {
                    if let m = modell.meldung { Text(m).font(.footnote).foregroundStyle(modell.fehlgeschlagen ? M.crit : M.ok) }
                    if let f = modell.ladefehler { Text(f).font(.footnote).foregroundStyle(M.crit) }
                }
                .listRowBackground(M.panel)
            }
            Section {
                ForEach(modell.offen) { v in
                    VorschlagKarte(vorschlag: v, gesperrt: modell.arbeitet) { antworten(v, ja: $0) }.listRowBackground(M.panel)
                }
                if modell.offen.isEmpty && modell.geladen {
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
        .refreshable { await laden(neu: true) }
    }

    private func zustand(_ v: Vorschlag) -> String {
        switch v.status {
        case "ja": return mnemoT("Ja – an den Mac übergeben", "Yes – handed to the Mac")
        case "nein": return mnemoT("Nein", "No")
        default: return v.ergebnis ?? mnemoT("Fehler", "Error")
        }
    }

    private func laden(neu: Bool = false) async {
        guard let token = nachrichten.token else { return }
        if await modell.laden(token, mitVerlauf: true, neu: neu) == .abgelaufen { nachrichten.abgelaufen(token) }
    }

    private func antworten(_ v: Vorschlag, ja: Bool) {
        Task {
            guard let token = nachrichten.token else { return }
            if await modell.beantworten(v, ja: ja, token: token) == .abgelaufen { nachrichten.abgelaufen(token) }
        }
    }
}
