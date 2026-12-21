// =============================================================================
// Erinnerungen.swift -- reminder sync on the Mac via EventKit (ADR-0178)
// -----------------------------------------------------------------------------
// Der Mac ist für die vom Server benannten Listen (Standard „KI-Aufgaben") der
// AUTONOME Ausführer: er liest sie aus der Erinnerungen-App (EventKit), wendet
// die vom Server anstehenden Änderungen an (hinzufügen/abhaken) und meldet den
// Stand zurück. iCloud synchronisiert das dann auf iPhone und iPad -- ohne
// iPhone-Brücke und ohne „Ja" pro Änderung (das ist der bewusste Unterschied
// zur iPhone-Lösung aus ADR-0173; jede Liste läuft über genau EINEN Weg).
//
// Aufgerufen nach jeder Server-Meldung aus Agent.swift mit dem `erinnerungen`-
// Block der Antwort. Opt-in: der Block ist nur aktiv, wenn der Eigentümer den
// Schalter auf der Seite /mac eingeschaltet hat. Berechtigung „Erinnerungen:
// Voller Zugriff" wird einmal angefragt (Nutzungstext in project.yml); ohne sie
// passiert nichts.
//
// Nicht sandboxed, aber Hardened Runtime: EventKit braucht daher das Entitlement
// com.apple.security.personal-information.calendars (deckt Erinnerungen mit ab),
// sonst verweigert macOS den Zugriff stumm -- so wie photos-library für Fotos
// (Resources/MnemoMac.entitlements). Dazu der Nutzungstext in project.yml.
// (Fund der MacBook-Sitzung, 2026-12-15.)
// =============================================================================
import Foundation
import EventKit

final class Erinnerungen {
    static let shared = Erinnerungen()
    private let speicher = EKEventStore()

    /// Verarbeitet den `erinnerungen`-Block einer Server-Meldung: Änderungen
    /// anwenden, Listen auslesen, Ergebnis zurückmelden. Fehler bleiben lokal,
    /// damit die Poll-Schleife nie daran hängenbleibt.
    func verarbeiten(_ block: MeldeAntwort.Erinnerungen?) async {
        guard let block, block.aktiv else { return }
        guard await zugriff() else { return }   // keine Berechtigung -> bleibt aus

        // Erst den lokalen EventKit-Cache aus iCloud auffrischen: GETEILTE Listen
        // (z. B. „Einkaufen") propagieren verzögert, sonst liest der Mac einen
        // alten Stand und meldet neue Einträge (Brezel, Spundekäse) nicht.
        speicher.refreshSourcesIfNecessary()

        // 1) Anstehende Änderungen anwenden (hinzufügen/abhaken).
        var ergebnisse: [[String: Any]] = []
        for a in block.offen ?? [] {
            let r = await anwenden(a)
            ergebnisse.append(["id": a.id, "ok": r.ok, "grund": r.grund])
        }
        // 2) Jede verwaltete Liste auslesen (Snapshot für Server/Chat).
        var snapshots: [[String: Any]] = []
        for name in block.listen ?? [] {
            if let eintraege = await eintraege(liste: name) {
                snapshots.append(["name": name, "eintraege": eintraege])
            }
        }
        // 3) Alle Listennamen melden, damit die Seite /mac sie als Ein-Klick-
        //    Häkchen anbietet (reines Lesen -- nichts wird synchronisiert, solange
        //    der Eigentümer die Liste nicht anhakt).
        let verfuegbar = verfuegbareListen()
        // 4) Zurückmelden (sobald es etwas zu melden gibt -- auch nur die Listennamen).
        if !snapshots.isEmpty || !ergebnisse.isEmpty || !verfuegbar.isEmpty {
            try? await ServerAPI.erinnerungenMelden(listen: snapshots, ergebnisse: ergebnisse, verfuegbar: verfuegbar)
        }
        Zustand.setzen("erinnerungen", uhrzeit())
    }

    // --- Berechtigung ------------------------------------------------------------
    /// Einmal „Voller Zugriff" anfragen; EventKit merkt sich die Antwort.
    private func zugriff() async -> Bool {
        if #available(macOS 14.0, *) {
            return (try? await speicher.requestFullAccessToReminders()) ?? false
        } else {
            return await withCheckedContinuation { fertig in
                speicher.requestAccess(to: .reminder) { ok, _ in fertig.resume(returning: ok) }
            }
        }
    }

    // --- Listen (Kalender vom Typ Erinnerung) ------------------------------------
    private func kalender(_ name: String) -> EKCalendar? {
        speicher.calendars(for: .reminder).first { $0.title == name }
    }

    /// Namen aller Erinnerungslisten -- für die Ein-Klick-Auswahl auf /mac.
    private func verfuegbareListen() -> [String] {
        speicher.calendars(for: .reminder).map { $0.title }
            .sorted { $0.localizedCaseInsensitiveCompare($1) == .orderedAscending }
    }

    /// Die verwaltete Liste finden oder (einmalig) in derselben Quelle wie die
    /// Standard-Erinnerungsliste anlegen -- meist iCloud, dann synct sie überall.
    private func kalenderOderNeu(_ name: String) -> EKCalendar? {
        if let k = kalender(name) { return k }
        guard let quelle = speicher.defaultCalendarForNewReminders()?.source
                ?? speicher.sources.first(where: { $0.sourceType == .calDAV })
                ?? speicher.sources.first else { return nil }
        let neu = EKCalendar(for: .reminder, eventStore: speicher)
        neu.title = name
        neu.source = quelle
        return (try? speicher.saveCalendar(neu, commit: true)) != nil ? neu : nil
    }

    // --- Lesen -------------------------------------------------------------------
    private func eintraege(liste name: String) async -> [[String: Any]]? {
        guard let kal = kalender(name) else { return nil }   // noch nicht vorhanden -> nichts melden
        let reminders = await holen(kalender: kal)
        return reminders.map { ["titel": $0.title ?? "", "erledigt": $0.isCompleted] }
    }

    private func holen(kalender kal: EKCalendar) async -> [EKReminder] {
        let pred = speicher.predicateForReminders(in: [kal])
        return await withCheckedContinuation { fertig in
            speicher.fetchReminders(matching: pred) { fertig.resume(returning: $0 ?? []) }
        }
    }

    // --- Schreiben ---------------------------------------------------------------
    private func anwenden(_ a: MeldeAntwort.Erinnerungen.Aenderung) async -> (ok: Bool, grund: String) {
        switch a.aktion {
        case "hinzufuegen":
            guard let kal = kalenderOderNeu(a.liste) else { return (false, "Liste nicht gefunden") }
            let r = EKReminder(eventStore: speicher)
            r.calendar = kal
            r.title = a.titel
            do { try speicher.save(r, commit: true); return (true, "") }
            catch { return (false, "schreiben fehlgeschlagen") }
        case "abhaken":
            guard let kal = kalender(a.liste) else { return (false, "Liste nicht gefunden") }
            // Den ersten offenen Eintrag mit diesem Titel abhaken.
            let offen = await holen(kalender: kal).first { $0.title == a.titel && !$0.isCompleted }
            guard let r = offen else { return (false, "nicht gefunden") }
            r.isCompleted = true
            do { try speicher.save(r, commit: true); return (true, "") }
            catch { return (false, "schreiben fehlgeschlagen") }
        default:
            return (false, "Aktion unbekannt")
        }
    }

    // --- Hilfen ------------------------------------------------------------------
    private func uhrzeit() -> String {
        let f = DateFormatter(); f.dateFormat = "HH:mm"; return f.string(from: Date())
    }
}
