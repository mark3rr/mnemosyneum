// =============================================================================
// Nachrichten.swift -- message module on the iPhone (ADR-0173)
// -----------------------------------------------------------------------------
// Tab "Nachrichten": the owner unlocks with Face ID / Touch ID (device passcode
// as fallback), the app then opens a session on the server with the
// administrator key it already keeps (Wissenskarte.schluessel) and shows one
// conversation per address (mac, watch, sprachmodell, coder, claude).
// Routes (Job API, docs/architecture/NACHRICHTEN.md):
//   GET    /v1/nachrichten/adressen            mailboxes and idle limit (no key)
//   POST   /v1/nachrichten/sitzung             open a session (administrator key), {adresse: "iphone"}
//   DELETE /v1/nachrichten/sitzung             close it
//   POST   /v1/nachrichten/senden              {von, an, text}
//   GET    /v1/nachrichten/postfach/<adresse>  messages to or from one mailbox
// The session token lives only in memory. It is dropped when the app goes to the
// background or the server answers 401 (30 minutes idle); then the view locks
// again. Messages never start anything on the phone -- they are only shown.
// Notifications: NachrichtenHinweis asks GET /v1/nachrichten/hinweis/<adresse> (key only,
// no text) for "iphone" and "watch" and shows a local notification "Neue Nachricht –
// von X"; the watch mirrors it while the phone is locked. Asked when the app becomes
// active, every 30 s while it is open, and in the background refresh (MnemoApp.swift).
// Also announces open proposals, count only: reminders (GET /v1/erinnerungen/hinweis) and
// tools that wait for a yes (GET /v1/vorschlaege/hinweis, Vorschlaege.swift).
// Used by: ContentView.swift (tab), MnemoApp.swift (notifications).
// =============================================================================
import SwiftUI
import LocalAuthentication
import Combine
import UserNotifications

// --- Model ---------------------------------------------------------------------------
struct NachrichtEintrag: Decodable, Identifiable, Equatable {
    let id: String
    let von: String
    let an: String
    let text: String
    let zeit: Double
}

enum NachrichtenFehler: Error {
    case keinSchluessel, abgelaufen, nichtGefunden, server
    /// 429: refused before the server looked at the request, so nothing has happened.
    case gebremst

    static var zuVieleAnfragen: String {
        mnemoT("Der Server lässt gerade keine weiteren Anfragen zu. Bitte in einer Minute noch einmal versuchen.",
               "The server accepts no more requests right now. Please try again in a minute.")
    }
}

// --- Client --------------------------------------------------------------------------
enum NachrichtenClient {
    /// This device's own mailbox.
    static let eigeneAdresse = "iphone"

    static func adressen() async throws -> [String: String] {
        struct Antwort: Decodable { let adressen: [String: String] }
        let daten = try await anfrage("GET", "/v1/nachrichten/adressen", token: nil)
        return try JSONDecoder().decode(Antwort.self, from: daten).adressen
    }

    /// Opens a session with the administrator key; returns the session token. The
    /// server binds the session to this device's address: it may only send as "iphone".
    static func sitzungOeffnen() async throws -> String {
        struct Antwort: Decodable { let token: String }
        let daten = try await anfrage("POST", "/v1/nachrichten/sitzung", token: nil, mitSchluessel: true,
                                      koerper: ["adresse": eigeneAdresse])
        return try JSONDecoder().decode(Antwort.self, from: daten).token
    }

    static func sitzungBeenden(_ token: String) async {
        _ = try? await anfrage("DELETE", "/v1/nachrichten/sitzung", token: token)
    }

    static func postfach(_ token: String) async throws -> [NachrichtEintrag] {
        struct Antwort: Decodable { let nachrichten: [NachrichtEintrag] }
        let daten = try await anfrage("GET", "/v1/nachrichten/postfach/\(eigeneAdresse)", token: token)
        return try JSONDecoder().decode(Antwort.self, from: daten).nachrichten
    }

    static func senden(_ token: String, an: String, text: String) async throws {
        _ = try await anfrage("POST", "/v1/nachrichten/senden", token: token,
                              koerper: ["von": eigeneAdresse, "an": an, "text": text])
    }

    /// One request to the Job API. The administrator key is sent only to open a
    /// session (and with every request, because the Job API authenticates each
    /// client by its key); the session token in X-Nachrichten-Sitzung proves the unlock.
    /// Also used by Erinnerungen.swift and Vorschlaege.swift (same key, same session token).
    static func anfrage(_ methode: String, _ pfad: String, token: String?,
                        mitSchluessel: Bool = true, koerper: [String: Any]? = nil) async throws -> Data {
        let schluessel = Wissenskarte.schluessel
        guard !schluessel.isEmpty, let basis = DiensteClient.konfigURL,
              let url = URL(string: pfad, relativeTo: basis)?.absoluteURL else { throw NachrichtenFehler.keinSchluessel }
        var r = URLRequest(url: url)
        r.httpMethod = methode
        r.timeoutInterval = 10
        if mitSchluessel { r.setValue(schluessel, forHTTPHeaderField: "X-Mnemo-Api-Key") }
        if let token { r.setValue(token, forHTTPHeaderField: "X-Nachrichten-Sitzung") }
        if let koerper {
            r.setValue("application/json", forHTTPHeaderField: "Content-Type")
            r.httpBody = try JSONSerialization.data(withJSONObject: koerper)
        }
        let (daten, antwort) = try await MnemoTrust.session.data(for: r)
        let code = (antwort as? HTTPURLResponse)?.statusCode ?? 0
        if code == 401 { throw NachrichtenFehler.abgelaufen }
        if code == 404 { throw NachrichtenFehler.nichtGefunden }
        if code == 429 { throw NachrichtenFehler.gebremst }
        guard (200...299).contains(code) else { throw NachrichtenFehler.server }
        return daten
    }
}

// --- Notifications for new messages ------------------------------------------------------
@MainActor
final class NachrichtenHinweis: NSObject, UNUserNotificationCenterDelegate {
    static let shared = NachrichtenHinweis()
    /// Posted when the owner taps a notification; ContentView switches to the tab.
    static let geoeffnet = Notification.Name("mnemo.nachrichten.geoeffnet")
    /// Mailboxes announced on this phone: its own and the watch's (the watch has no key).
    private static let adressen = ["iphone", "watch"]
    /// Seconds between two questions while the app is open.
    private static let takt: UInt64 = 30

    private var laeuft = false
    private var laufend: Task<Void, Never>?
    private var zuletzt = Date.distantPast

    func starten() {
        guard !laeuft else { return }
        laeuft = true
        let zentrale = UNUserNotificationCenter.current()
        zentrale.delegate = self
        zentrale.requestAuthorization(options: [.alert, .sound, .badge]) { _, _ in }
        // Only runs while iOS lets the app run; in the background the refresh task takes over.
        Task { [weak self] in
            while let self {
                await self.pruefen()
                try? await Task.sleep(nanoseconds: Self.takt * 1_000_000_000)
            }
        }
    }

    /// Asks for news, at most once in 20 s: the start, the return to the app and the end of
    /// every Face ID sheet all call this, and the server counts each request. A call during a
    /// running check waits for it, so a background refresh does not end before the answer.
    func pruefen() async {
        if let laufend { return await laufend.value }
        guard Date().timeIntervalSince(zuletzt) > 20 else { return }
        zuletzt = Date()
        let lauf = Task { await fragen() }
        laufend = lauf
        await lauf.value
        laufend = nil
    }

    /// One question per mailbox; a notification only when its newest message changed.
    private func fragen() async {
        struct Antwort: Decodable {
            struct Neueste: Decodable { let id: String; let name: String }
            let neueste: Neueste?
        }
        for adresse in Self.adressen {
            guard let daten = try? await NachrichtenClient.anfrage("GET", "/v1/nachrichten/hinweis/\(adresse)", token: nil),
                  let neueste = (try? JSONDecoder().decode(Antwort.self, from: daten))?.neueste else { continue }
            let schluessel = "mitteilung_letzte_nachricht_\(adresse)"
            let bekannt = UserDefaults.standard.string(forKey: schluessel)
            guard bekannt != neueste.id else { continue }
            UserDefaults.standard.set(neueste.id, forKey: schluessel)
            // First run: remember the current state instead of announcing old messages.
            guard bekannt != nil else { continue }
            anzeigen(von: neueste.name, an: adresse)
        }
        await vorschlaegePruefen("erinnerungen", gemerkt: "mitteilung_letzter_vorschlag",
                                 titel: mnemoT("Erinnerungen bestätigen", "Confirm reminders"))
        await vorschlaegePruefen("vorschlaege", gemerkt: "mitteilung_letzter_werkzeugvorschlag",
                                 titel: mnemoT("Vorschläge bestätigen", "Confirm proposals"))
    }

    /// Open proposals of one queue (GET /v1/<bereich>/hinweis, key only: a count and the
    /// newest id, no titles). One notification per newest id; also on the first run, so
    /// a proposal already waiting is announced once.
    private func vorschlaegePruefen(_ bereich: String, gemerkt schluessel: String, titel: String) async {
        struct Antwort: Decodable { let offen: Int; let neueste: String? }
        guard let daten = try? await NachrichtenClient.anfrage("GET", "/v1/\(bereich)/hinweis", token: nil),
              let antwort = try? JSONDecoder().decode(Antwort.self, from: daten),
              let neueste = antwort.neueste, antwort.offen > 0 else { return }
        guard UserDefaults.standard.string(forKey: schluessel) != neueste else { return }
        UserDefaults.standard.set(neueste, forKey: schluessel)
        let inhalt = UNMutableNotificationContent()
        inhalt.title = titel
        // Only the count: the content stays behind Face ID.
        inhalt.body = antwort.offen == 1
            ? mnemoT("1 Vorschlag wartet auf dein Ja oder Nein", "1 proposal waits for your yes or no")
            : mnemoT("\(antwort.offen) Vorschläge warten auf dein Ja oder Nein", "\(antwort.offen) proposals wait for your yes or no")
        inhalt.sound = .default
        inhalt.threadIdentifier = bereich
        try? await UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: bereich + "-" + neueste, content: inhalt, trigger: nil))
    }

    private func anzeigen(von name: String, an adresse: String) {
        let inhalt = UNMutableNotificationContent()
        inhalt.title = adresse == "watch" ? mnemoT("Neue Nachricht an die Uhr", "New message to the watch")
                                          : mnemoT("Neue Nachricht", "New message")
        // Only the sender: the text stays behind Face ID, it would show on the lock screen.
        inhalt.body = mnemoT("von \(name)", "from \(name)")
        inhalt.sound = .default
        inhalt.threadIdentifier = "nachrichten"
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: inhalt, trigger: nil))
    }

    // Show the banner also while the app is open (iOS would swallow it otherwise).
    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                            withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .sound])
    }

    // A tap opens the messages tab; Face ID is asked there as usual.
    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                            withCompletionHandler completionHandler: @escaping () -> Void) {
        Task { @MainActor in NotificationCenter.default.post(name: Self.geoeffnet, object: nil) }
        completionHandler()
    }
}

// --- State -----------------------------------------------------------------------------
@MainActor
final class NachrichtenModell: ObservableObject {
    @Published var token: String?
    @Published var adressen: [(id: String, name: String)] = []
    @Published var nachrichten: [NachrichtEintrag] = []
    @Published var fehler: String?

    /// True if Face ID was accepted for the whole app already (AppSperre.swift).
    static var schonBestaetigt: @MainActor () -> Bool = { false }

    /// Face ID / Touch ID with the device passcode as fallback, then a server session.
    func entsperren() async {
        fehler = nil
        if !Self.schonBestaetigt() { guard await bestaetigen() else { return } }
        do {
            token = try await NachrichtenClient.sitzungOeffnen()
            await laden()
        } catch NachrichtenFehler.gebremst {
            fehler = NachrichtenFehler.zuVieleAnfragen
        } catch NachrichtenFehler.keinSchluessel {
            fehler = mnemoT("Kein Verwalter-Schlüssel – unter Einstellungen → Verbindungen eintragen.",
                            "No administrator key – add it under Settings → Connections.")
        } catch {
            fehler = mnemoT("Server nicht erreichbar.", "Server unreachable.")
        }
    }

    private func bestaetigen() async -> Bool {
        let kontext = LAContext()
        var grund: NSError?
        guard kontext.canEvaluatePolicy(.deviceOwnerAuthentication, error: &grund) else {
            fehler = mnemoT("Keine Gerätesperre eingerichtet – Nachrichten bleiben gesperrt.",
                            "No device lock set up – messages stay locked."); return false
        }
        do {
            let ok = try await kontext.evaluatePolicy(.deviceOwnerAuthentication,
                                                      localizedReason: mnemoT("Nachrichten öffnen", "Open messages"))
            return ok
        } catch let e as LAError where [.userCancel, .systemCancel, .appCancel].contains(e.code) {
            return false                                        // cancelled: stay locked
        } catch {
            // iOS gave up, for example when its Face ID window did not open within 5 seconds.
            fehler = mnemoT("Nicht entsperrt. Bitte noch einmal versuchen.", "Not unlocked. Please try again."); return false
        }
    }

    func laden() async {
        guard let token else { return }
        do {
            // The address book does not change while the app runs: asked once, not per unlock.
            if adressen.isEmpty {
                // Own mailbox is not a conversation partner; "claude" first, then by name.
                adressen = try await NachrichtenClient.adressen().filter { $0.key != NachrichtenClient.eigeneAdresse }
                    .map { (id: $0.key, name: $0.value) }
                    .sorted { ($0.id == "claude" ? 0 : 1, $0.name) < ($1.id == "claude" ? 0 : 1, $1.name) }
            }
            nachrichten = try await NachrichtenClient.postfach(token)
            fehler = nil
        }
        catch NachrichtenFehler.abgelaufen { abgelaufen(token) }
        catch NachrichtenFehler.gebremst { fehler = NachrichtenFehler.zuVieleAnfragen }
        catch { if !Task.isCancelled { fehler = mnemoT("Nachrichten nicht geladen.", "Messages not loaded.") } }
    }

    /// The server no longer knows this session. A newer one, unlocked meanwhile, stays open.
    func abgelaufen(_ alt: String) { if token == alt { sperren() } }

    func senden(an: String, text: String) async -> Bool {
        guard let token else { return false }
        do {
            try await NachrichtenClient.senden(token, an: an, text: text)
            await laden()
            return true
        } catch NachrichtenFehler.abgelaufen { sperren(); return false }
        catch { fehler = mnemoT("Nicht gesendet.", "Not sent."); return false }
    }

    /// Locks the view and ends the session on the server.
    func sperren() {
        if let alt = token { Task { await NachrichtenClient.sitzungBeenden(alt) } }
        token = nil
        nachrichten = []
    }
}

// --- Views -------------------------------------------------------------------------------
struct NachrichtenView: View {
    @StateObject private var modell = NachrichtenModell()
    @StateObject private var vorschlaege = VorschlaegeModell()
    @Environment(\.scenePhase) private var phase

    var body: some View {
        NavigationStack {
            Group {
                if modell.token == nil {
                    gesperrt
                } else {
                    List {
                        if let f = modell.fehler {
                            Text(f).font(.footnote).foregroundStyle(M.crit).listRowBackground(M.panel)
                        }
                        // Proposals and shared reminder lists, behind the same unlock.
                        Section {
                            NavigationLink {
                                VorschlaegeView(nachrichten: modell, modell: vorschlaege)
                            } label: {
                                HStack {
                                    Label(mnemoT("Vorschläge", "Proposals"), systemImage: "checkmark.shield").foregroundStyle(M.fg)
                                    Spacer()
                                    if !vorschlaege.offen.isEmpty { Text("\(vorschlaege.offen.count)").foregroundStyle(M.warn) }
                                }
                            }
                            .listRowBackground(M.panel)
                            NavigationLink {
                                ErinnerungenView(nachrichten: modell)
                            } label: {
                                Label(mnemoT("Erinnerungen", "Reminders"), systemImage: "checklist").foregroundStyle(M.fg)
                            }
                            .listRowBackground(M.panel)
                        }
                        Section(mnemoT("Unterhaltungen", "Conversations")) {
                            ForEach(modell.adressen, id: \.id) { a in
                                NavigationLink {
                                    UnterhaltungView(modell: modell, partner: a.id, name: a.name)
                                } label: {
                                    HStack {
                                        Text(a.name).foregroundStyle(M.fg)
                                        Spacer()
                                        if let letzte = letzte(a.id) {
                                            Text(letzte.text).lineLimit(1).font(.footnote).foregroundStyle(M.muted)
                                        }
                                    }
                                }
                                .listRowBackground(M.panel)
                            }
                        }
                    }
                    .scrollContentBackground(.hidden)
                    .refreshable { await modell.laden(); await vorschlaegeLaden(neu: true) }
                    .task { await vorschlaegeLaden() }
                    .toolbar {
                        Button { modell.sperren() } label: { Image(systemName: "lock") }
                    }
                }
            }
            .background(M.bg.ignoresSafeArea())
            .navigationTitle(mnemoT("Nachrichten", "Messages"))
        }
        // Locking builds the stack anew. Otherwise an opened sub-view stayed on top: it hid the
        // unlock button, and the reminders kept showing their content (2026-12-26).
        .id(modell.token == nil)
        // Leaving the app locks the messages again.
        .onChange(of: phase) { _, neu in if neu == .background { modell.sperren() } }
        .onChange(of: modell.token) { _, neu in if neu == nil { vorschlaege.leeren() } }
    }

    private func vorschlaegeLaden(neu: Bool = false) async {
        guard let token = modell.token else { return }
        if await vorschlaege.laden(token, neu: neu) == .abgelaufen { modell.abgelaufen(token) }
    }

    private var gesperrt: some View {
        VStack(spacing: 18) {
            Image(systemName: "lock.shield").font(.system(size: 44)).foregroundStyle(M.cyan)
            Text(mnemoT("Nachrichten sind gesperrt", "Messages are locked")).foregroundStyle(M.fg)
            Button(mnemoT("Mit Face ID öffnen", "Open with Face ID")) { Task { await modell.entsperren() } }
                .buttonStyle(.borderedProminent).tint(M.cyan)
            if let f = modell.fehler { Text(f).font(.footnote).foregroundStyle(M.crit).multilineTextAlignment(.center) }
        }
        .padding(30)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private func letzte(_ partner: String) -> NachrichtEintrag? {
        modell.nachrichten.last { $0.von == partner || $0.an == partner }
    }
}

/// One conversation: messages between this iPhone and one address, oldest first.
struct UnterhaltungView: View {
    @ObservedObject var modell: NachrichtenModell
    let partner: String
    let name: String
    @State private var entwurf = ""
    @State private var sendet = false
    // Refresh while the conversation is open; the server keeps the session alive with each call.
    private let takt = Timer.publish(every: 10, on: .main, in: .common).autoconnect()

    private var verlauf: [NachrichtEintrag] {
        let ich = NachrichtenClient.eigeneAdresse
        return modell.nachrichten.filter { ($0.von == partner && $0.an == ich) || ($0.von == ich && $0.an == partner) }
    }

    var body: some View {
        VStack(spacing: 0) {
            ScrollViewReader { leser in
                ScrollView {
                    LazyVStack(alignment: .leading, spacing: 10) {
                        ForEach(verlauf) { n in blase(n).id(n.id) }
                    }
                    .padding(14)
                }
                .onChange(of: verlauf) { _, neu in if let l = neu.last { leser.scrollTo(l.id, anchor: .bottom) } }
                .onAppear { if let l = verlauf.last { leser.scrollTo(l.id, anchor: .bottom) } }
            }
            HStack(spacing: 8) {
                TextField(mnemoT("Nachricht an \(name)", "Message to \(name)"), text: $entwurf, axis: .vertical)
                    .lineLimit(1...4)
                    .padding(10)
                    .background(M.panel, in: RoundedRectangle(cornerRadius: 12))
                    .overlay(RoundedRectangle(cornerRadius: 12).stroke(M.line2, lineWidth: 1))
                Button {
                    let text = entwurf.trimmingCharacters(in: .whitespacesAndNewlines)
                    guard !text.isEmpty else { return }
                    sendet = true
                    Task {
                        if await modell.senden(an: partner, text: text) { entwurf = "" }
                        sendet = false
                    }
                } label: { Image(systemName: "paperplane.fill") }
                .disabled(sendet || entwurf.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                .tint(M.cyan)
            }
            .padding(12)
            .background(M.bg2)
        }
        .background(M.bg.ignoresSafeArea())
        .navigationTitle(name)
        .navigationBarTitleDisplayMode(.inline)
        .onReceive(takt) { _ in Task { await modell.laden() } }
    }

    private func blase(_ n: NachrichtEintrag) -> some View {
        let eigen = n.von == NachrichtenClient.eigeneAdresse
        return HStack {
            if eigen { Spacer(minLength: 40) }
            VStack(alignment: eigen ? .trailing : .leading, spacing: 4) {
                Text(n.text).foregroundStyle(M.fg).textSelection(.enabled)
                Text(Date(timeIntervalSince1970: n.zeit), style: .time).font(.caption2).foregroundStyle(M.muted)
            }
            .padding(10)
            .background(eigen ? M.cyan.opacity(0.18) : M.panel, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(M.line, lineWidth: 1))
            if !eigen { Spacer(minLength: 40) }
        }
    }
}
