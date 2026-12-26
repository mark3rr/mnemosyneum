// =============================================================================
// RezepteLesen.swift -- read the recipes in Apple Notes (ADR-0206, owner's wish
//                       2026-12-26: "access to the existing recipes")
// -----------------------------------------------------------------------------
// The server queues a Mac job "rezepte_lesen". This tool reads the notes in the
// folder "Rezepte" (with its subfolders) of the default account and reports them
// with POST /v1/mac/rezepte, so chat, voice and the terminal can answer from them.
//
// Safety: read only. Nothing is created, changed or deleted here (creating stays
// in Notiz.swift). The folder is fixed in the app, a job cannot ask for another
// one. Locked notes are skipped. The texts go only to the owner's own server;
// the job result carries nothing but the number of notes.
// =============================================================================
import Foundation

/// One note as it is reported.
struct RezeptNotiz: Equatable {
    let id: String
    let titel: String
    let text: String
    let geaendert: Date?

    var json: [String: Any] {
        ["id": id, "titel": titel, "text": text, "geaendert": Int(geaendert?.timeIntervalSince1970 ?? 0)]
    }
}

struct RezepteLesenWerkzeug: Werkzeug {
    let name = "rezepte_lesen"
    let titel = "Rezepte aus Notizen lesen"

    /// The only folder that is read. Fixed here on purpose, not taken from the folders
    /// Notiz.swift may write to: "Mnemo" is for creating only (owner, 2026-12-26).
    static let ordner = "Rezepte"
    /// Recipes are a few kB; these limits only stop a runaway folder.
    static let maxNotizen = 500
    static let maxZeichen = 20_000

    // Whole lists per folder (five events) instead of four events per note. The ids are
    // read again at the end: if iCloud changed the folder in between, the lists could
    // belong to different notes, so the run fails and the next job tries again.
    static let skript = NotizWerkzeug.notizenStarten + "\n" + """
    on lesen(ordner)
        notizenStarten()
        with timeout of 120 seconds
            tell application "Notes"
                set konto to default account
                if not (exists folder ordner of konto) then error "Ordner fehlt" number 9002
                set o to folder ordner of konto
            end tell
        end timeout
        return sammeln(o)
    end lesen

    on sammeln(o)
        with timeout of 120 seconds
        tell application "Notes"
            set gefunden to {}
            set gesperrt to count of (every note of o whose password protected is true)
            set auswahl to a reference to (every note of o whose password protected is false)
            set kennungen to id of auswahl
            if (count of kennungen) > 0 then
                set namen to name of auswahl
                set texte to plaintext of auswahl
                set zeiten to modification date of auswahl
                if (id of auswahl) is not equal to kennungen then error "Ordner in Bewegung" number 9001
                repeat with i from 1 to count of kennungen
                    set end of gefunden to {item i of kennungen, item i of namen, item i of texte, item i of zeiten}
                end repeat
            end if
            repeat with unterordner in folders of o
                set {weitere, n} to my sammeln(contents of unterordner)
                set gefunden to gefunden & weitere
                set gesperrt to gesperrt + n
            end repeat
            return {gefunden, gesperrt}
        end tell
        end timeout
    end sammeln
    """

    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        await MainActor.run { lauf.aktuell = "Lese Rezepte aus Notizen …" }
        let (notizen, gesperrt) = try await MainActor.run {
            Self.auswerten(try NotizWerkzeug.aufrufen(Self.skript, "lesen", [Self.ordner]))
        }
        let gemeldet = Self.begrenzen(notizen)
        try await ServerAPI.rezepteMelden(ordner: Self.ordner, notizen: gemeldet.map(\.json))
        return Self.zusammenfassung(gemeldet.count, von: notizen.count, gesperrt: gesperrt)
    }

    /// {{{id, name, text, date}, ...}, number of locked notes} -> Swift values.
    static func auswerten(_ d: NSAppleEventDescriptor) -> (notizen: [RezeptNotiz], gesperrt: Int) {
        guard d.numberOfItems == 2, let liste = d.atIndex(1) else { return ([], 0) }
        var notizen: [RezeptNotiz] = []
        for i in stride(from: 1, through: liste.numberOfItems, by: 1) {
            guard let zeile = liste.atIndex(i), zeile.numberOfItems == 4,
                  let id = zeile.atIndex(1)?.stringValue, let titel = zeile.atIndex(2)?.stringValue,
                  let text = zeile.atIndex(3)?.stringValue else { continue }
            notizen.append(RezeptNotiz(id: id, titel: titel, text: text, geaendert: zeile.atIndex(4)?.dateValue))
        }
        return (notizen, Int(d.atIndex(2)?.int32Value ?? 0))
    }

    /// Drops empty notes, keeps the newest ones up to the limit and cuts very long texts.
    static func begrenzen(_ notizen: [RezeptNotiz]) -> [RezeptNotiz] {
        notizen
            .filter { !$0.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
            .sorted { ($0.geaendert ?? .distantPast) > ($1.geaendert ?? .distantPast) }
            .prefix(maxNotizen)
            .map { RezeptNotiz(id: $0.id, titel: $0.titel, text: String($0.text.prefix(maxZeichen)), geaendert: $0.geaendert) }
    }

    static func zusammenfassung(_ gemeldet: Int, von gefunden: Int, gesperrt: Int) -> String {
        var text = gemeldet == 1 ? "1 Rezept gelesen" : "\(gemeldet) Rezepte gelesen"
        if gefunden > gemeldet { text += ", \(gefunden - gemeldet) leere oder überzählige ausgelassen" }
        if gesperrt > 0 { text += ", \(gesperrt) gesperrte übersprungen" }
        return text
    }
}
