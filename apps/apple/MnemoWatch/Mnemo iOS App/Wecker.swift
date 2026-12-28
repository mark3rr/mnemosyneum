// =============================================================================
// Wecker.swift -- timers and alarms that really ring on the iPhone (ADR-0218)
// -----------------------------------------------------------------------------
// The server keeps the timers ("Timer 8 Minuten", "Weck mich um 7"). This file fetches them
// and hands those that ring to AlarmKit (iOS 26 and later): such an alarm also sounds with
// the phone on silent or in a focus. On older systems, or without the permission, the
// server's notification stays the only sign.
// Routes (Job API, administrator key, no session):
//   GET  /v1/zeit-erinnerungen            {offen: [...], jetzt}
//   POST /v1/zeit-erinnerungen {satz}     the same list and "antwort"
//   POST /v1/zeit-erinnerungen/loeschen {id}
// Fetched when the app opens, every 30 s while the dashboard shows, and in the background
// refresh. LIMIT: a timer set elsewhere (terminal, chat) rings here only if the app fetched it
// before it ran out, and in the background iOS decides when that happens. A timer set in
// this app or with the shortcut is scheduled at once.
// The alarms carry no countdown on the Lock Screen: that needs a widget extension, and
// without one iOS may drop the alarm.
// Rules what to schedule: WeckerPlan.swift.
// Used by: ContentView.swift (dashboard), MnemoApp.swift.
// =============================================================================
import AppIntents
import SwiftUI
#if canImport(AlarmKit)
import AlarmKit
#endif

// --- Model ---------------------------------------------------------------------------
@MainActor
final class WeckerModell: ObservableObject {
    static let shared = WeckerModell()
    enum Erlaubnis { case zuAlt, offen, ja, nein }

    @Published private(set) var liste: [ZeitEintrag] = []
    @Published private(set) var versatz = 0.0               // server time minus phone time
    @Published private(set) var geplant: [String: GeplanterWecker] = [:]
    @Published private(set) var erlaubnis = Erlaubnis.zuAlt
    @Published var meldung = ""
    @Published private(set) var arbeitet = false

    private static let speicher = "wecker_geplant"
    private var abgleich: Task<Void, Never>?

    private init() {
        if let d = UserDefaults.standard.data(forKey: Self.speicher) {
            geplant = (try? JSONDecoder().decode([String: GeplanterWecker].self, from: d)) ?? [:]
        }
        erlaubnisLesen()
    }

    private struct Antwort: Decodable { let offen: [ZeitEintrag]; let jetzt: Double; let antwort: String? }

    /// Fetches the list and adjusts the alarms. A failed request changes nothing.
    func laden() async {
        guard !Wissenskarte.schluessel.isEmpty else { return }
        guard let daten = try? await NachrichtenClient.anfrage("GET", "/v1/zeit-erinnerungen", token: nil) else { return }
        _ = await uebernehmen(daten)
    }

    /// One sentence as spoken to the terminal. Returns the server's answer, nil if it did not arrive.
    @discardableResult
    func senden(_ satz: String) async -> String? {
        arbeitet = true; defer { arbeitet = false }
        await erlauben()                                    // asks only the first time
        do {
            let daten = try await NachrichtenClient.anfrage("POST", "/v1/zeit-erinnerungen", token: nil, koerper: ["satz": satz])
            let text = await uebernehmen(daten) ?? ""
            meldung = text
            return text
        } catch {
            meldung = mnemoT("Nicht angekommen: Der Server ist nicht erreichbar.", "Not delivered: the server cannot be reached.")
            return nil
        }
    }

    func loeschen(_ e: ZeitEintrag) async {
        arbeitet = true; defer { arbeitet = false }
        do {
            let daten = try await NachrichtenClient.anfrage("POST", "/v1/zeit-erinnerungen/loeschen", token: nil, koerper: ["id": e.id])
            if await uebernehmen(daten) == nil { await laden() }
            meldung = ""
        } catch {
            meldung = mnemoT("Nicht gestoppt: Der Server ist nicht erreichbar.", "Not stopped: the server cannot be reached.")
        }
    }

    /// Takes over a list from the server; nil if `daten` holds none.
    private func uebernehmen(_ daten: Data) async -> String? {
        guard let a = try? JSONDecoder().decode(Antwort.self, from: daten) else { return nil }
        liste = a.offen.sorted { $0.zeit < $1.zeit }
        versatz = a.jetzt - Date().timeIntervalSince1970
        // One after the other: two at a time would schedule the same alarm twice.
        let vorher = abgleich
        let t = Task { await vorher?.value; await abgleichen() }
        abgleich = t
        await t.value
        return a.antwort ?? ""
    }

    func rest(_ e: ZeitEintrag, _ jetzt: Date) -> Double { e.zeit - versatz - jetzt.timeIntervalSince1970 }

    // --- AlarmKit --------------------------------------------------------------------
    private func erlaubnisLesen() {
        #if canImport(AlarmKit)
        if #available(iOS 26.0, *) {
            switch AlarmManager.shared.authorizationState {
            case .authorized: erlaubnis = .ja
            case .denied: erlaubnis = .nein
            default: erlaubnis = .offen
            }
        }
        #endif
    }

    func erlauben() async {
        #if canImport(AlarmKit)
        if #available(iOS 26.0, *), AlarmManager.shared.authorizationState == .notDetermined {
            _ = try? await AlarmManager.shared.requestAuthorization()
        }
        #endif
        erlaubnisLesen()
    }

    private func abgleichen() async {
        erlaubnisLesen()
        #if canImport(AlarmKit)
        guard #available(iOS 26.0, *), erlaubnis == .ja else { return }
        let manager = AlarmManager.shared
        guard let bekannt = try? manager.alarms else { return }
        let jetzt = Date()
        let soll = WeckerPlan.ziele(liste, versatz: versatz, jetzt: jetzt)
        let s = WeckerPlan.schritte(alt: geplant, soll: soll, vorhanden: Set(bekannt.map(\.id)), jetzt: jetzt)
        for id in s.vergessen { geplant[id] = nil }
        for id in s.abbrechen {
            if let alt = geplant[id] { try? manager.cancel(id: alt.uuid) }
            geplant[id] = nil
        }
        for id in s.planen {
            guard let ziel = soll[id] else { continue }
            let uuid = UUID()
            let alt = geplant[id]
            do {
                _ = try await manager.schedule(id: uuid, configuration: Self.konfiguration(ziel))
                geplant[id] = GeplanterWecker(uuid: uuid, ziel: ziel)
                sichern()
                if let alt { try? manager.cancel(id: alt.uuid) }
            } catch {
                meldung = mnemoT("iOS hat einen Wecker nicht angenommen: ", "iOS did not accept an alarm: ") + ziel.text
            }
        }
        sichern()
        // Alarms of this app that no entry belongs to any more, for example after a crash.
        let meine = Set(geplant.values.map(\.uuid))
        for a in (try? manager.alarms) ?? [] where !meine.contains(a.id) && a.state == .scheduled { try? manager.cancel(id: a.id) }
        #endif
    }

    private func sichern() {
        UserDefaults.standard.set(try? JSONEncoder().encode(geplant), forKey: Self.speicher)
    }

    #if canImport(AlarmKit)
    @available(iOS 26.0, *)
    private struct Daten: AlarmMetadata {}

    @available(iOS 26.0, *)
    private static func konfiguration(_ z: WeckerZiel) -> AlarmManager.AlarmConfiguration<Daten> {
        let titel = LocalizedStringResource("\(z.text)")
        let alarm: AlarmPresentation.Alert
        if #available(iOS 26.1, *) {
            alarm = .init(title: titel)
        } else {
            alarm = .init(title: titel, stopButton: AlarmButton(text: "Stopp", textColor: .white, systemImageName: "stop.fill"))
        }
        let wochentage: [Locale.Weekday] = [.sunday, .monday, .tuesday, .wednesday, .thursday, .friday, .saturday]
        let zeit: Alarm.Schedule = z.tage.isEmpty
            ? .fixed(Date(timeIntervalSince1970: z.feuert))
            : .relative(.init(time: .init(hour: z.stunde, minute: z.minute), repeats: .weekly(z.tage.map { wochentage[$0 - 1] })))
        return .alarm(schedule: zeit, attributes: AlarmAttributes(presentation: AlarmPresentation(alert: alarm), metadata: Daten(), tintColor: M.cyan))
    }
    #endif
}

// --- Dashboard card --------------------------------------------------------------------
struct TimerPanel: View {
    @ObservedObject private var modell = WeckerModell.shared
    @State private var satz = ""

    var body: some View {
        Panel {
            VStack(alignment: .leading, spacing: 12) {
                MonoLabel(text: mnemoT("Timer und Wecker", "Timers and alarms"))
                TimelineView(.periodic(from: .now, by: 1)) { uhr in
                    VStack(alignment: .leading, spacing: 10) {
                        ForEach(modell.liste.filter { $0.klingelt && modell.rest($0, uhr.date) > -60 }) { e in zeile(e, uhr.date) }
                    }
                }
                HStack(spacing: 8) {
                    ForEach([5, 10, 15], id: \.self) { n in
                        Button { stellen("Timer \(n) Minuten") } label: {
                            Text("\(n) min").font(.system(size: 14, weight: .semibold)).foregroundStyle(M.cyan)
                                .frame(maxWidth: .infinity, minHeight: 44)
                                .overlay(RoundedRectangle(cornerRadius: 10).stroke(M.line2, lineWidth: 1))
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(mnemoT("Timer \(n) Minuten", "Timer \(n) minutes"))
                    }
                }
                HStack(spacing: 8) {
                    TextField(mnemoT("Weck mich um 7", "Weck mich um 7 (German)"), text: $satz)
                        .modifier(Eingabe()).onSubmit { stellen(satz) }
                    Button { stellen(satz) } label: { Image(systemName: "alarm").foregroundStyle(M.cyan).frame(minWidth: 44, minHeight: 44) }
                        .accessibilityLabel(mnemoT("Stellen", "Set"))
                        .disabled(satz.trimmingCharacters(in: .whitespaces).isEmpty)
                }
                if !modell.meldung.isEmpty { Text(modell.meldung).font(.system(size: 13)).foregroundStyle(M.fg) }
                Text(hinweis).font(.system(size: 11)).foregroundStyle(modell.erlaubnis == .nein ? M.warn : M.muted)
                if modell.erlaubnis == .offen {
                    Button(mnemoT("Wecker erlauben", "Allow alarms")) { Task { await modell.erlauben(); await modell.laden() } }
                        .font(.system(size: 13, weight: .semibold)).tint(M.cyan)
                }
            }
            .disabled(modell.arbeitet)
        }
        // Timers may be set or stopped elsewhere while the dashboard is open.
        .task { while !Task.isCancelled { await modell.laden(); try? await Task.sleep(nanoseconds: 30_000_000_000) } }
    }

    private func zeile(_ e: ZeitEintrag, _ jetzt: Date) -> some View {
        HStack(spacing: 10) {
            // The bell only stands for an alarm that iOS has accepted.
            Image(systemName: modell.geplant[e.id] == nil ? "bell.slash" : "bell.fill")
                .foregroundStyle(modell.geplant[e.id] == nil ? M.muted : M.cyan)
                .accessibilityLabel(modell.geplant[e.id] == nil ? mnemoT("klingelt hier nicht", "does not ring here") : mnemoT("klingelt hier", "rings here"))
            VStack(alignment: .leading, spacing: 2) {
                Text(e.text).font(.system(size: 14, weight: .semibold)).foregroundStyle(M.fg).lineLimit(2)
                if !e.timer { Text(e.wann).font(.system(size: 11)).foregroundStyle(M.muted) }
            }
            Spacer()
            Text(WeckerPlan.rest(modell.rest(e, jetzt))).font(.system(size: 16, weight: .semibold, design: .monospaced)).foregroundStyle(M.fg)
            Button { Task { await modell.loeschen(e) } } label: {
                Image(systemName: "xmark.circle.fill").font(.system(size: 20)).foregroundStyle(M.muted).frame(minWidth: 44, minHeight: 44)
            }
            .buttonStyle(.plain).accessibilityLabel(mnemoT("Stoppen: ", "Stop: ") + e.text)
        }
    }

    private var hinweis: String {
        switch modell.erlaubnis {
        case .zuAlt: return mnemoT("Echte Wecker gibt es ab iOS 26. Hier kommt nur die Mitteilung.", "Real alarms need iOS 26. Here only the notification arrives.")
        case .offen: return mnemoT("Mit deiner Erlaubnis klingelt es auch bei stummem iPhone.", "With your permission it also rings when the iPhone is silent.")
        case .nein: return mnemoT("Wecker sind nicht erlaubt. Ändern: Einstellungen → Apps → Mnemo.", "Alarms are not allowed. Change it in Settings → Apps → Mnemo.")
        case .ja: return mnemoT("Klingelt auch bei stummem iPhone. Woanders gestellte Timer nur, wenn die App sie vorher abgeholt hat (Glocke).",
                                "Also rings when the iPhone is silent. Timers set elsewhere only if the app fetched them before (bell).")
        }
    }

    private func stellen(_ text: String) {
        Task { if await modell.senden(text) != nil { satz = "" } }
    }
}

// --- Shortcuts and Siri ------------------------------------------------------------------
struct TimerStellen: AppIntent {
    static let title: LocalizedStringResource = "Mnemo-Timer stellen"
    static let description = IntentDescription("Stellt einen Timer auf deinem Mnemosyneum. Er klingelt auf diesem iPhone und am Mnemo-Terminal.")

    @Parameter(title: "Minuten", inclusiveRange: (1, 1440)) var minuten: Int
    @Parameter(title: "Wofür") var wofuer: String?

    static var parameterSummary: some ParameterSummary { Summary("Timer für \(\.$minuten) Minuten stellen") { \.$wofuer } }

    @MainActor
    func perform() async throws -> some IntentResult & ProvidesDialog {
        let zweck = (wofuer ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let satz = "Timer \(minuten) Minuten" + (zweck.isEmpty ? "" : " für \(zweck)")
        guard let antwort = await WeckerModell.shared.senden(satz) else {
            return .result(dialog: "Der Server ist nicht erreichbar. Es läuft kein Timer.")
        }
        return .result(dialog: "\(antwort)")
    }
}

struct MnemoKurzbefehle: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: TimerStellen(), phrases: ["Timer mit \(.applicationName)", "Stell einen Timer mit \(.applicationName)"],
                    shortTitle: "Timer stellen", systemImageName: "timer")
    }
}
