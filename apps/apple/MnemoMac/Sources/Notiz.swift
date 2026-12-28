// =============================================================================
// Notiz.swift -- create a note in Apple Notes (ADR-0206, ADR-0213)
// -----------------------------------------------------------------------------
// The server queues a Mac job "notiz" with parameter {ordner, titel, text}
// (text = the finished note content) and this tool creates ONE new note in
// the Notes app through Apple Events.
//
// Safety (owner's decisions 2026-12-24 and 2026-12-26): the tool only ever
// CREATES notes and only in the folders "Rezepte" and "Mnemo". A job with any
// other folder, or without one, is refused; nothing is read, changed or
// deleted. Reading has its own folder, "Rezepte" alone (RezepteLesen.swift).
// Title and text go to Notes as AppleScript handler ARGUMENTS, never pasted
// into script source, and are HTML-escaped, so no job content can change the
// script or the note's markup.
// macOS asks once whether Mnemosyneum may control "Notizen" (Automation);
// the owner answers that prompt.
// =============================================================================
import Carbon      // OSA constants for the AppleScript subroutine call
import Foundation

struct NotizWerkzeug: Werkzeug {
    let name = "notiz"
    let titel = "Notiz anlegen"

    /// The only folders the server may write to. For creating only: a folder added
    /// here does not become readable.
    static let erlaubteOrdner = ["Rezepte", "Mnemo"]
    /// Recipes are a few kB; this only stops runaway jobs.
    private let maxZeichen = 50_000

    // Notes may need a while on its first event (app start, iCloud sync, a new
    // folder): the default Apple Event timeout gave -1712 on the owner's Mac.
    // So: start Notes first, wait until it runs, then allow up to 120 s.
    static let notizenStarten = """
    on notizenStarten()
        tell application "Notes" to launch
        repeat 40 times
            if application "Notes" is running then exit repeat
            delay 0.25
        end repeat
    end notizenStarten
    """

    static let skript = notizenStarten + "\n" + """
    on anlegen(ordner, inhalt)
        notizenStarten()
        with timeout of 120 seconds
            tell application "Notes"
                set konto to default account
                if not (exists folder ordner of konto) then make new folder at konto with properties {name:ordner}
                make new note at folder ordner of konto with properties {body:inhalt}
            end tell
        end timeout
    end anlegen
    """

    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        let p = kontext.auftrag.parameter ?? [:]
        let ordner = try Self.ordnerPruefen(p["ordner"])
        let ueberschrift = (p["titel"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let text = (p["text"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !ueberschrift.isEmpty || !text.isEmpty else { throw Fehler("leere Notiz – nichts angelegt") }
        guard ueberschrift.count + text.count <= maxZeichen else {
            throw Fehler("Notiz zu lang (\(ueberschrift.count + text.count) Zeichen) – nichts angelegt")
        }
        await MainActor.run { lauf.aktuell = "Lege Notiz an …" }
        let html = Self.html(titel: ueberschrift, text: text)
        try await MainActor.run { _ = try Self.aufrufen(Self.skript, "anlegen", [ordner, html]) }
        return "Notiz in „\(ordner)“ angelegt"
    }

    /// The job has to name one of the allowed folders. Without a name the note is
    /// refused, too: guessing would file it where nobody looks for it.
    static func ordnerPruefen(_ name: String?) throws -> String {
        let ordner = (name ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !ordner.isEmpty else { throw Fehler("kein Ordner angegeben – nichts angelegt") }
        guard erlaubteOrdner.contains(ordner) else {
            let liste = erlaubteOrdner.map { "„\($0)“" }.joined(separator: " und ")
            throw Fehler("nur die Ordner \(liste) sind freigegeben – nichts angelegt")
        }
        return ordner
    }

    /// Notes takes HTML in `body`; its first line becomes the note title.
    /// The server's text already starts with the title -- don't repeat it.
    static func html(titel: String, text: String) -> String {
        var zeilen = text.components(separatedBy: .newlines)
        if let erste = zeilen.first, erste.trimmingCharacters(in: .whitespaces) == titel { zeilen.removeFirst() }
        let kopf = titel.isEmpty ? "" : "<div><h1>\(escape(titel))</h1></div>"
        let rumpf = zeilen.map { $0.isEmpty ? "<div><br></div>" : "<div>\(escape($0))</div>" }.joined()
        return kopf + rumpf
    }

    static func escape(_ s: String) -> String {
        s.replacingOccurrences(of: "&", with: "&amp;")
            .replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
            .replacingOccurrences(of: "\"", with: "&quot;")
    }

    /// Runs one handler of a script with text arguments and returns its result.
    /// The arguments never become part of the script source.
    @MainActor
    static func aufrufen(_ skript: String, _ handler: String, _ argumente: [String],
                         app: String = "Notizen") throws -> NSAppleEventDescriptor {
        guard let script = NSAppleScript(source: skript) else { throw Fehler("Skript nicht ladbar") }
        var fehler: NSDictionary?
        guard script.compileAndReturnError(&fehler) else { throw meldung(fehler, app) }

        let liste = NSAppleEventDescriptor.list()
        for (i, text) in argumente.enumerated() { liste.insert(NSAppleEventDescriptor(string: text), at: i + 1) }
        let aufruf = NSAppleEventDescriptor(eventClass: AEEventClass(kASAppleScriptSuite),
                                            eventID: AEEventID(kASSubroutineEvent),
                                            targetDescriptor: nil,
                                            returnID: AEReturnID(kAutoGenerateReturnID),
                                            transactionID: AETransactionID(kAnyTransactionID))
        // AppleScript stores handler names in lower case; the event must use that form.
        aufruf.setParam(NSAppleEventDescriptor(string: handler.lowercased()), forKeyword: AEKeyword(keyASSubroutineName))
        aufruf.setParam(liste, forKeyword: keyDirectObject)
        let ergebnis = script.executeAppleEvent(aufruf, error: &fehler)
        if let fehler { throw meldung(fehler, app) }
        return ergebnis
    }

    /// A short, actionable German message for the server (no note content in it).
    private static func meldung(_ info: NSDictionary?, _ app: String) -> Fehler {
        let nummer = info?[NSAppleScript.errorNumber] as? Int ?? 0
        return Fehler(text(nummer, info, app), nummer: nummer)
    }

    private static func text(_ nummer: Int, _ info: NSDictionary?, _ app: String) -> String {
        if nummer == -1712 {
            return "\(app) hat nicht rechtzeitig geantwortet (Zeitüberschreitung) – \(app) einmal öffnen und erneut versuchen"
        }
        if nummer == -1743 {
            return "keine Berechtigung, \(app) zu steuern (Systemeinstellungen → Datenschutz & Sicherheit → Automation → Mnemosyneum → \(app))"
        }
        // Own numbers from RezepteLesen.swift.
        if nummer == 9001 { return "Der Ordner hat sich beim Lesen geändert – beim nächsten Lauf erneut versuchen" }
        if nummer == 9002 { return "Den Ordner „\(RezepteLesenWerkzeug.ordner)“ gibt es in Notizen nicht" }
        // From MusikKaeufe.swift.
        if nummer == 9003 { return "Die Mediathek hat sich beim Lesen geändert – beim nächsten Lauf erneut versuchen" }
        let text = info?[NSAppleScript.errorMessage] as? String ?? "unbekannter Fehler"
        return "\(app)-Fehler \(nummer): \(text)"
    }

    struct Fehler: LocalizedError {
        let errorDescription: String?
        var nummer = 0                               // of the AppleScript error, 0 = our own
        init(_ text: String, nummer: Int = 0) { errorDescription = text; self.nummer = nummer }
    }
}
