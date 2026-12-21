// Mac reminder bridge for the agent heartbeat (ADR-0178).
// Requires full EventKit reminder access and the calendars entitlement.
// Only lists explicitly routed to this Mac may be read or changed. iCloud
// propagation is asynchronous. A fresh upload cannot force a cloud refresh.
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

        // Refresh the local store before reading shared calendars.
        speicher.refreshSourcesIfNecessary()

        // 1) Anstehende Änderungen anwenden (hinzufügen/abhaken).
        var ergebnisse: [[String: Any]] = []
        for a in block.offen ?? [] {
            let r = await anwenden(a)
            ergebnisse.append(["id": a.id, "ok": r.ok, "grund": r.grund])
        }
        // Never replace a valid server snapshot after a failed EventKit read.
        var snapshots: [[String: Any]] = []
        for name in block.listen ?? [] {
            if let eintraege = await eintraege(liste: name) {
                snapshots.append(["name": name, "eintraege": eintraege])
            }
        }
        // Discovery does not upload the contents of unselected calendars.
        let verfuegbar = verfuegbareListen()
        guard !snapshots.isEmpty || !ergebnisse.isEmpty || !verfuegbar.isEmpty else { return }
        do {
            try await ServerAPI.erinnerungenMelden(listen: snapshots, ergebnisse: ergebnisse, verfuegbar: verfuegbar)
            if snapshots.count == (block.listen ?? []).count {
                Zustand.setzen("erinnerungen", uhrzeit())
            }
        } catch {
            // Keep the last successful time. The next heartbeat retries the read.
        }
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

    // MARK: - Snapshots
    private func eintraege(liste name: String) async -> [[String: Any]]? {
        let matches = speicher.calendars(for: .reminder).filter { $0.title == name }
        guard matches.count == 1, let kal = matches.first,
              let reminders = await holen(kalender: kal) else { return nil }
        return reminderWindow(reminders, completed: { $0.isCompleted }).map {
            ["titel": $0.title ?? "", "erledigt": $0.isCompleted]
        }
    }

    private func holen(kalender kal: EKCalendar) async -> [EKReminder]? {
        let pred = speicher.predicateForReminders(in: [kal])
        return await withCheckedContinuation { fertig in
            speicher.fetchReminders(matching: pred) { fertig.resume(returning: $0) }
        }
    }

    // --- Schreiben ---------------------------------------------------------------
    private func anwenden(_ a: MeldeAntwort.Erinnerungen.Aenderung) async -> (ok: Bool, grund: String) {
        // A shared and a personal list can have the same title. Never pick
        // an arbitrary one for an autonomous edit.
        if speicher.calendars(for: .reminder).filter({ $0.title == a.liste }).count > 1 {
            return (false, "Listenname nicht eindeutig")
        }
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
            let offen = await holen(kalender: kal)?.first { $0.title == a.titel && !$0.isCompleted }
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
