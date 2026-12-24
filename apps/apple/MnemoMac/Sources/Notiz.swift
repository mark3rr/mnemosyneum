// =============================================================================
// Notiz.swift -- save a recipe as a note in Apple Notes (ADR-0206)
// -----------------------------------------------------------------------------
// The server queues a Mac job "notiz" with parameter {ordner, titel, text}
// (text = the finished note content) and this tool creates ONE new note in
// the Notes app through Apple Events.
//
// Safety (owner's decision 2026-12-24): the tool only ever CREATES notes and
// only in the folder "Rezepte". Any other folder is refused, nothing is read,
// changed or deleted. Title and text go to Notes as AppleScript handler
// ARGUMENTS, never pasted into script source, and are HTML-escaped, so no
// job content can change the script or the note's markup.
// macOS asks once whether Mnemosyneum may control "Notizen" (Automation);
// the owner answers that prompt.
// =============================================================================
import Carbon      // OSA constants for the AppleScript subroutine call
import Foundation

struct NotizWerkzeug: Werkzeug {
    let name = "notiz"
    let titel = "Notiz anlegen"

    /// The only folder the server may write to.
    static let erlaubterOrdner = "Rezepte"
    /// Recipes are a few kB; this only stops runaway jobs.
    private let maxZeichen = 50_000

    // Notes may need a while on its first event (app start, iCloud sync, a new
    // folder): the default Apple Event timeout gave -1712 on the owner's Mac.
    // So: start Notes first, wait until it runs, then allow up to 120 s.
    private static let skript = """
    on anlegen(ordner, inhalt)
        tell application "Notes" to launch
        repeat 40 times
            if application "Notes" is running then exit repeat
            delay 0.25
        end repeat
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
        let ordner = (p["ordner"] ?? Self.erlaubterOrdner).trimmingCharacters(in: .whitespacesAndNewlines)
        let ueberschrift = (p["titel"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let text = (p["text"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard ordner == Self.erlaubterOrdner else {
            throw Fehler("nur der Ordner „\(Self.erlaubterOrdner)“ ist freigegeben – nichts angelegt")
        }
        guard !ueberschrift.isEmpty || !text.isEmpty else { throw Fehler("leere Notiz – nichts angelegt") }
        guard ueberschrift.count + text.count <= maxZeichen else {
            throw Fehler("Notiz zu lang (\(ueberschrift.count + text.count) Zeichen) – nichts angelegt")
        }
        await MainActor.run { lauf.aktuell = "Lege Notiz an …" }
        let html = Self.html(titel: ueberschrift, text: text)
        try await MainActor.run { try Self.anlegen(ordner: ordner, inhalt: html) }
        return "Notiz in „\(ordner)“ angelegt"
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

    /// Runs the handler "anlegen" with folder and HTML body as arguments.
    @MainActor
    private static func anlegen(ordner: String, inhalt: String) throws {
        guard let script = NSAppleScript(source: skript) else { throw Fehler("Skript nicht ladbar") }
        var fehler: NSDictionary?
        guard script.compileAndReturnError(&fehler) else { throw Fehler(meldung(fehler)) }

        let argumente = NSAppleEventDescriptor.list()
        argumente.insert(NSAppleEventDescriptor(string: ordner), at: 1)
        argumente.insert(NSAppleEventDescriptor(string: inhalt), at: 2)
        let aufruf = NSAppleEventDescriptor(eventClass: AEEventClass(kASAppleScriptSuite),
                                            eventID: AEEventID(kASSubroutineEvent),
                                            targetDescriptor: nil,
                                            returnID: AEReturnID(kAutoGenerateReturnID),
                                            transactionID: AETransactionID(kAnyTransactionID))
        aufruf.setParam(NSAppleEventDescriptor(string: "anlegen"), forKeyword: AEKeyword(keyASSubroutineName))
        aufruf.setParam(argumente, forKeyword: keyDirectObject)
        script.executeAppleEvent(aufruf, error: &fehler)
        if let fehler { throw Fehler(meldung(fehler)) }
    }

    /// A short, actionable German message for the server (no note content in it).
    private static func meldung(_ info: NSDictionary?) -> String {
        let nummer = info?[NSAppleScript.errorNumber] as? Int ?? 0
        if nummer == -1712 {
            return "Notizen hat nicht rechtzeitig geantwortet (Zeitüberschreitung) – Notizen einmal öffnen und erneut versuchen"
        }
        if nummer == -1743 {
            return "keine Berechtigung, Notizen zu steuern (Systemeinstellungen → Datenschutz & Sicherheit → Automation → Mnemosyneum → Notizen)"
        }
        let text = info?[NSAppleScript.errorMessage] as? String ?? "unbekannter Fehler"
        return "Notizen-Fehler \(nummer): \(text)"
    }

    struct Fehler: LocalizedError {
        let errorDescription: String?
        init(_ text: String) { errorDescription = text }
    }
}
