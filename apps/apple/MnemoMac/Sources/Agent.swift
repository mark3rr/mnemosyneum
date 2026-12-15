// =============================================================================
// Agent.swift -- the loop: report, fetch jobs, run tools, return results (ADR-0172)
// -----------------------------------------------------------------------------
// Runs from app start until quit, without anyone watching:
//   - reports every `intervall` seconds (server says 30) while the Mac is awake;
//   - runs fetched jobs one after the other (never two tools at once -- both
//     move gigabytes);
//   - on network errors waits longer each time (30 s ... 5 min) and tries again;
//   - reports its SSH key once, so the owner can approve it on the page /mac.
// Interrupted runs simply continue on the next job: rsync is incremental and
// Immich skips pictures it already has.
// =============================================================================
import Foundation
import SwiftUI

@MainActor
final class Agent: ObservableObject {
    static let shared = Agent()

    @Published private(set) var verbunden = false
    @Published private(set) var letzteMeldung: Date?
    @Published private(set) var meldungFehler: String?
    @Published private(set) var antwort: MeldeAntwort?
    @Published private(set) var lauf: Lauf?
    @Published private(set) var letztesErgebnis: String?
    /// Messages from the administrators, newest last; the menu shows the latest one.
    @Published private(set) var nachrichten: [Nachricht] = []

    private var schleife: Task<Void, Never>?
    private var sofort = false                       // "run now": report again right away

    func starten() {
        guard schleife == nil else { return }
        schleife = Task { await self.melden_schleife() }
    }

    /// Jobs wait here and run one after the other on their own task, so a long run
    /// never stops the report loop. Without that, the server saw the Mac as offline
    /// during every run (the report is what it sees; 2026-12-08).
    private var warteschlange: [(auftrag: Auftrag, antwort: MeldeAntwort)] = []
    private var arbeitet = false

    private func einreihen(_ antwort: MeldeAntwort) {
        warteschlange += antwort.auftraege.map { (auftrag: $0, antwort: antwort) }
        guard !arbeitet else { return }
        arbeitet = true
        Task {
            while !warteschlange.isEmpty {
                let naechster = warteschlange.removeFirst()
                await ausfuehren(naechster.auftrag, naechster.antwort)
            }
            arbeitet = false
        }
    }

    /// From the menu: ask the server to queue a tool, then fetch it at once.
    func jetzt(_ werkzeug: String) {
        Task {
            do { try await ServerAPI.selbst(werkzeug); sofort = true } catch { meldungFehler = error.localizedDescription }
        }
    }

    /// From the menu: send a message to the administrators. Keeps the text on failure.
    func nachrichtSenden(_ text: String) async -> Bool {
        do { try await ServerAPI.nachrichtSenden(text); return true }
        catch { meldungFehler = error.localizedDescription; return false }
    }

    // --- The loop ------------------------------------------------------------------
    private func melden_schleife() async {
        var pause: UInt64 = 30
        while !Task.isCancelled {
            if Einstellungen.eingerichtet {
                do {
                    let a = try await ServerAPI.melden(werkzeuge: WerkzeugListe.alle.map(\.name), zustand: Zustand.alle)
                    antwort = a; verbunden = true; letzteMeldung = Date(); meldungFehler = nil
                    // The server hands each message over once; keep the last few on screen.
                    if let neu = a.nachrichten, !neu.isEmpty { nachrichten = Array((nachrichten + neu).suffix(5)) }
                    pause = UInt64(max(10, a.intervall))
                    if a.uebertragung?.ssh_gemeldet == false { try? await ServerAPI.sshMelden(try await SSHSchluessel.oeffentlich()) }
                    await Erinnerungen.shared.verarbeiten(a.erinnerungen)   // ADR-0178: Erinnerungs-Sync (EventKit)
                    einreihen(a)
                } catch {
                    verbunden = false; meldungFehler = error.localizedDescription
                    pause = min(300, pause * 2)          // back off while the server is unreachable
                }
            }
            // Sleep in short steps so "run now" does not wait half a minute.
            var geschlafen: UInt64 = 0
            while geschlafen < pause && !sofort && !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 1_000_000_000); geschlafen += 1
            }
            sofort = false
        }
    }

    private func ausfuehren(_ auftrag: Auftrag, _ antwort: MeldeAntwort) async {
        guard let werkzeug = WerkzeugListe.finden(auftrag.werkzeug) else {
            // Not in the fixed list: refuse, never guess.
            try? await ServerAPI.ergebnis(auftrag.id, ok: false, ausgabe: "Unbekanntes Werkzeug \(auftrag.werkzeug) – abgelehnt")
            return
        }
        let neu = Lauf(titel: werkzeug.titel)
        lauf = neu
        var ok = true, text = ""
        do {
            text = try await werkzeug.ausfuehren(WerkzeugKontext(auftrag: auftrag, antwort: antwort), neu)
        } catch {
            ok = false; text = error.localizedDescription
        }
        neu.fertig = true
        neu.aktuell = ok ? "Fertig · \(text)" : "Fehler · \(text)"
        letztesErgebnis = "\(werkzeug.titel): \(neu.aktuell)"
        try? await ServerAPI.ergebnis(auftrag.id, ok: ok, ausgabe: text)
        // The result stays in letztesErgebnis and is shown by the window until the next run.
        lauf = nil
    }
}
