// =============================================================================
// Erinnerungen.swift -- shared reminder lists on the iPhone (ADR-0173)
// -----------------------------------------------------------------------------
// iCloud-shared reminder lists do not reach Home Assistant, so the phone is the
// bridge. Inside the unlocked "Nachrichten" tab the owner
//   1. chooses which reminder lists the server may see (stored on the phone),
//   2. sends the current state of those lists to the server, and
//   3. answers each change the server proposes with Ja or Nein.
// A change is written to the shared list ONLY after "Ja" on this phone, and only
// to a list the owner chose; then the result goes back to the server.
// Routes (Job API, session token from NachrichtenModell):
//   POST /v1/erinnerungen/listen          {name, eintraege: [{titel, erledigt}]}
//   GET  /v1/erinnerungen/offen           proposals waiting for an answer
//   POST /v1/erinnerungen/ergebnis/<id>   {ok, grund?}  grund: "abgelehnt" | "schreiben fehlgeschlagen"
// Shared lists also hold the entries of the other people in them; only the
// lists chosen here leave the phone.
// Upload (step 2) also runs on its own, without Face ID and without a session,
// with the app's administrator key: when the app comes to the foreground, when
// the reminders change (EKEventStoreChanged) and in a background app refresh.
// A list is only sent again when its content changed. Reading proposals and
// answering them stays behind Face ID.
// Used by: Nachrichten.swift (section "Erinnerungen").
// =============================================================================
import SwiftUI
import EventKit
import CryptoKit
import BackgroundTasks

// --- Model ---------------------------------------------------------------------------
struct ErinnerungVorschlag: Decodable, Identifiable, Equatable {
    let id: String
    let liste: String
    let titel: String
    let aktion: String          // "hinzufuegen" | "abhaken"
}

/// Which reminder lists the owner shares with the server (calendar identifiers).
enum ErinnerungAuswahl {
    private static let schluessel = "erinnerungen_listen"
    static var ids: Set<String> {
        get { Set(UserDefaults.standard.stringArray(forKey: schluessel) ?? []) }
        set { UserDefaults.standard.set(Array(newValue), forKey: schluessel) }
    }
}

// --- Automatic upload ------------------------------------------------------------------
/// Sends the chosen lists to the server without the unlocked session (admin key only).
@MainActor
final class ErinnerungHochladen {
    static let shared = ErinnerungHochladen()
    static let aufgabe = "de.mnemosyneum.Mnemo.erinnerungen"
    private let store = EKEventStore()
    private var beobachter: NSObjectProtocol?
    private var verzoegert: Task<Void, Never>?
    private var laeuft = false
    private static let stempelSchluessel = "erinnerungen_stand"     // calendar id -> hash of the last upload

    /// Starts watching the reminders; call once at launch.
    func starten() {
        guard beobachter == nil else { return }
        beobachter = NotificationCenter.default.addObserver(forName: .EKEventStoreChanged, object: nil, queue: .main) { _ in
            // The notification comes in bursts (also after our own writes): wait a little.
            Task { @MainActor in ErinnerungHochladen.shared.spaeter() }
        }
    }

    private func spaeter() {
        verzoegert?.cancel()
        verzoegert = Task {
            try? await Task.sleep(nanoseconds: 5_000_000_000)
            guard !Task.isCancelled else { return }
            _ = try? await hochladen()
        }
    }

    /// Uploads every chosen list whose content changed (or all with `alle`).
    /// Returns the number of chosen lists. Throws if the server refused.
    @discardableResult
    func hochladen(alle: Bool = false, token: String? = nil) async throws -> Int {
        guard EKEventStore.authorizationStatus(for: .reminder) == .fullAccess else { return 0 }
        let ids = ErinnerungAuswahl.ids
        guard !ids.isEmpty, !laeuft else { return 0 }
        laeuft = true; defer { laeuft = false }
        store.refreshSourcesIfNecessary()
        let listen = store.calendars(for: .reminder).filter { ids.contains($0.calendarIdentifier) }
        var stand = UserDefaults.standard.dictionary(forKey: Self.stempelSchluessel) as? [String: String] ?? [:]
        for liste in listen {
            let eintraege = await Self.erinnerungen(in: liste, store: store)
                // Open items first; the server keeps at most 300 per list.
                .sorted { !$0.isCompleted && $1.isCompleted }
                .prefix(300)
                .map { ["titel": $0.title ?? "", "erledigt": $0.isCompleted] as [String: Any] }
            let koerper: [String: Any] = ["name": liste.title, "eintraege": Array(eintraege)]
            let json = try JSONSerialization.data(withJSONObject: koerper, options: [.sortedKeys])
            let hash = SHA256.hash(data: json).map { String(format: "%02x", $0) }.joined()
            if !alle && stand[liste.calendarIdentifier] == hash { continue }
            _ = try await NachrichtenClient.anfrage("POST", "/v1/erinnerungen/listen", token: token, koerper: koerper)
            stand[liste.calendarIdentifier] = hash
            UserDefaults.standard.set(stand, forKey: Self.stempelSchluessel)
        }
        return listen.count
    }

    /// Asks iOS for the next background refresh (it decides when; roughly hourly at best).
    static func planen() {
        let anfrage = BGAppRefreshTaskRequest(identifier: aufgabe)
        anfrage.earliestBeginDate = Date(timeIntervalSinceNow: 30 * 60)
        try? BGTaskScheduler.shared.submit(anfrage)
    }

    static func erinnerungen(in liste: EKCalendar, store: EKEventStore) async -> [EKReminder] {
        await withCheckedContinuation { weiter in
            store.fetchReminders(matching: store.predicateForReminders(in: [liste])) { weiter.resume(returning: $0 ?? []) }
        }
    }
}

// --- EventKit + server -----------------------------------------------------------------
@MainActor
final class ErinnerungenModell: ObservableObject {
    @Published var zugriff = false
    @Published var listen: [EKCalendar] = []
    @Published var auswahl: Set<String> = ErinnerungAuswahl.ids
    @Published var vorschlaege: [ErinnerungVorschlag] = []
    @Published var meldung: String?
    @Published var arbeitet = false
    private let store = EKEventStore()

    /// Asks for full access to reminders once; afterwards only lists the lists.
    func vorbereiten() async {
        let status = EKEventStore.authorizationStatus(for: .reminder)
        if status == .notDetermined {
            zugriff = (try? await store.requestFullAccessToReminders()) ?? false
        } else {
            zugriff = status == .fullAccess
        }
        if zugriff {
            listen = store.calendars(for: .reminder).sorted { $0.title.localizedCompare($1.title) == .orderedAscending }
        }
    }

    func umschalten(_ liste: EKCalendar) {
        let neu = !auswahl.contains(liste.calendarIdentifier)
        if neu { auswahl.insert(liste.calendarIdentifier) } else { auswahl.remove(liste.calendarIdentifier) }
        ErinnerungAuswahl.ids = auswahl
        if neu { Task { _ = try? await ErinnerungHochladen.shared.hochladen() } }   // a newly chosen list goes up at once
    }

    private var gewaehlt: [EKCalendar] { listen.filter { auswahl.contains($0.calendarIdentifier) } }

    /// Sends the chosen lists to the server, then fetches the open proposals.
    func abgleichen(_ token: String) async -> Bool {
        arbeitet = true; defer { arbeitet = false }
        meldung = nil
        do {
            // "Jetzt abgleichen": send every chosen list, changed or not.
            let anzahl = try await ErinnerungHochladen.shared.hochladen(alle: true, token: token)
            try await vorschlaegeLaden(token)
            meldung = mnemoT("\(anzahl) Listen an den Server geschickt.", "\(anzahl) lists sent to the server.")
            return true
        } catch NachrichtenFehler.abgelaufen {
            return false
        } catch {
            meldung = mnemoT("Abgleich fehlgeschlagen.", "Sync failed.")
            return true
        }
    }

    func vorschlaegeLaden(_ token: String) async throws {
        struct Antwort: Decodable { let offen: [ErinnerungVorschlag] }
        let daten = try await NachrichtenClient.anfrage("GET", "/v1/erinnerungen/offen", token: token)
        vorschlaege = try JSONDecoder().decode(Antwort.self, from: daten).offen
    }

    /// The owner's answer to one proposal. "Ja" writes to the shared list first and
    /// reports ok only if that worked; "Nein" (or a list not chosen here) reports no.
    func beantworten(_ v: ErinnerungVorschlag, ja: Bool, token: String) async -> Bool {
        var ok = false
        // Why it was not done, so the server can tell "the owner said no" from "writing failed".
        var grund = ja ? "" : "abgelehnt"
        if ja {
            do {
                try await anwenden(v)
                ok = true
            } catch {
                grund = "schreiben fehlgeschlagen"
                meldung = mnemoT("Nicht geschrieben: \(error.localizedDescription)", "Not written: \(error.localizedDescription)")
            }
        }
        var koerper: [String: Any] = ["ok": ok]
        if !grund.isEmpty { koerper["grund"] = grund }
        do {
            _ = try await NachrichtenClient.anfrage("POST", "/v1/erinnerungen/ergebnis/\(v.id)", token: token, koerper: koerper)
        } catch NachrichtenFehler.abgelaufen {
            return false
        } catch {
            meldung = mnemoT("Antwort nicht an den Server gemeldet.", "Answer not reported to the server.")
        }
        vorschlaege.removeAll { $0.id == v.id }
        return true
    }

    /// Writes one confirmed change. Only lists chosen by the owner are touched.
    private func anwenden(_ v: ErinnerungVorschlag) async throws {
        guard let liste = gewaehlt.first(where: { $0.title == v.liste }) else {
            throw Fehler(text: mnemoT("Liste „\(v.liste)“ ist nicht freigegeben", "list “\(v.liste)” is not shared"))
        }
        switch v.aktion {
        case "hinzufuegen":
            let neu = EKReminder(eventStore: store)
            neu.title = v.titel
            neu.calendar = liste
            try store.save(neu, commit: true)
        case "abhaken":
            let offen = await erinnerungen(in: liste).filter { !$0.isCompleted }
            guard let r = offen.first(where: { ($0.title ?? "").caseInsensitiveCompare(v.titel) == .orderedSame }) else {
                throw Fehler(text: mnemoT("„\(v.titel)“ ist nicht offen in der Liste", "“\(v.titel)” is not open in the list"))
            }
            r.isCompleted = true
            try store.save(r, commit: true)
        default:
            throw Fehler(text: mnemoT("unbekannte Aktion", "unknown action"))
        }
    }

    private func erinnerungen(in liste: EKCalendar) async -> [EKReminder] {
        await ErinnerungHochladen.erinnerungen(in: liste, store: store)
    }

    struct Fehler: LocalizedError { let text: String; var errorDescription: String? { text } }
}

// --- View --------------------------------------------------------------------------------
struct ErinnerungenView: View {
    @ObservedObject var nachrichten: NachrichtenModell
    @StateObject private var modell = ErinnerungenModell()

    var body: some View {
        List {
            if !modell.zugriff {
                Section {
                    Text(mnemoT("Kein Zugriff auf Erinnerungen. Unter Einstellungen → Mnemo → Erinnerungen erlauben.",
                                "No access to reminders. Allow it in Settings → Mnemo → Reminders."))
                        .font(.footnote).foregroundStyle(M.warn)
                }.listRowBackground(M.panel)
            }
            Section {
                ForEach(modell.vorschlaege) { v in
                    VStack(alignment: .leading, spacing: 8) {
                        Text((v.aktion == "abhaken" ? mnemoT("Abhaken", "Check off") : mnemoT("Hinzufügen", "Add")) + ": " + v.titel)
                            .foregroundStyle(M.fg)
                        Text(mnemoT("Liste", "List") + ": " + v.liste).font(.caption).foregroundStyle(M.muted)
                        HStack {
                            Button(mnemoT("Ja", "Yes")) { antworten(v, ja: true) }.buttonStyle(.borderedProminent).tint(M.ok)
                            Button(mnemoT("Nein", "No")) { antworten(v, ja: false) }.buttonStyle(.bordered).tint(M.crit)
                        }
                        .disabled(modell.arbeitet)
                    }
                    .listRowBackground(M.panel)
                }
                if modell.vorschlaege.isEmpty {
                    Text(mnemoT("Keine offenen Vorschläge.", "No open proposals.")).foregroundStyle(M.muted).listRowBackground(M.panel)
                }
            } header: { Text(mnemoT("Vorschläge vom Server", "Proposals from the server")) }

            Section {
                ForEach(modell.listen, id: \.calendarIdentifier) { liste in
                    Button { modell.umschalten(liste) } label: {
                        HStack {
                            Circle().fill(Color(cgColor: liste.cgColor)).frame(width: 10, height: 10)
                            Text(liste.title).foregroundStyle(M.fg)
                            Spacer()
                            if modell.auswahl.contains(liste.calendarIdentifier) {
                                Image(systemName: "checkmark").foregroundStyle(M.cyan)
                            }
                        }
                    }
                    .listRowBackground(M.panel)
                }
            } header: {
                Text(mnemoT("Listen, die der Server sehen darf", "Lists the server may see"))
            } footer: {
                Text(mnemoT("Geteilte Listen enthalten auch Einträge anderer Personen. Gewählte Listen gehen bei Änderungen automatisch an den Server (auch im Hintergrund) und werden nur nach deinem Ja geändert.",
                            "Shared lists also contain other people's items. Chosen lists are sent automatically when they change (also in the background) and changed only after your yes."))
            }

            Section {
                Button {
                    Task {
                        guard let token = nachrichten.token else { return }
                        if !(await modell.abgleichen(token)) { nachrichten.sperren() }
                    }
                } label: {
                    Label(mnemoT("Jetzt abgleichen", "Sync now"), systemImage: "arrow.triangle.2.circlepath")
                }
                .disabled(modell.arbeitet || modell.auswahl.isEmpty || !modell.zugriff)
                if let m = modell.meldung { Text(m).font(.footnote).foregroundStyle(M.muted) }
            }
            .listRowBackground(M.panel)
        }
        .scrollContentBackground(.hidden)
        .background(M.bg.ignoresSafeArea())
        .navigationTitle(mnemoT("Erinnerungen", "Reminders"))
        .task {
            await modell.vorbereiten()
            if let token = nachrichten.token { try? await modell.vorschlaegeLaden(token) }
        }
        .refreshable {
            if let token = nachrichten.token { try? await modell.vorschlaegeLaden(token) }
        }
    }

    private func antworten(_ v: ErinnerungVorschlag, ja: Bool) {
        Task {
            guard let token = nachrichten.token else { return }
            if !(await modell.beantworten(v, ja: ja, token: token)) { nachrichten.sperren() }
        }
    }
}
