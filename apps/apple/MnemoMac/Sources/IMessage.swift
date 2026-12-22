// =============================================================================
// IMessage.swift -- send a morning briefing as an iMessage (ADR-0197)
// -----------------------------------------------------------------------------
// Apple has no server API for iMessage, so the server queues a Mac job
// "imessage" with parameter {ziel, text} and this tool sends it through the
// Messages app (Apple Events).
//
// Safety: the Mac only sends to recipients the owner listed HERE, in this
// Mac's settings (Einstellungen -> iMessage). A job for any other recipient is
// refused, so a wrong or forged server job cannot write to anyone else from
// the owner's account. An empty list refuses everything.
//
// The text goes to Messages as an AppleScript handler ARGUMENT, never pasted
// into script source, so no recipient or text can change the script.
// macOS asks once whether Mnemosyneum may control "Nachrichten"
// (Automation); the owner answers that prompt.
// =============================================================================
import Carbon      // OSA constants for the AppleScript subroutine call
import Foundation

enum IMessageFreigabe {
    /// UserDefaults key: allowed recipients, one per line (phone number or Apple ID e-mail).
    static let schluessel = "imessage_empfaenger"

    static var liste: [String] {
        (UserDefaults.standard.string(forKey: schluessel) ?? "")
            .split(whereSeparator: \.isNewline)
            .map { $0.trimmingCharacters(in: .whitespaces) }
            .filter { !$0.isEmpty }
    }

    /// Comparable form: e-mail lower-cased; phone number reduced to digits with
    /// an optional leading "+", so "+49 151 234-567" matches "+49151234567".
    static func normal(_ ziel: String) -> String {
        let t = ziel.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.contains("@") { return t.lowercased() }
        let ziffern = t.filter(\.isNumber)
        return (t.hasPrefix("+") ? "+" : "") + ziffern
    }

    static func erlaubt(_ ziel: String) -> Bool {
        let n = normal(ziel)
        return !n.isEmpty && n != "+" && liste.contains { normal($0) == n }
    }
}

struct IMessageWerkzeug: Werkzeug {
    let name = "imessage"
    let titel = "iMessage senden"

    /// Briefings are short; the server already cuts at 2000 characters.
    private let maxZeichen = 4000

    private static let skript = """
    on sende(ziel, txt)
        tell application "Messages"
            set svc to 1st account whose service type = iMessage
            set bud to participant ziel of svc
            send txt to bud
        end tell
    end sende
    """

    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        let p = kontext.auftrag.parameter ?? [:]
        let ziel = (p["ziel"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        let text = (p["text"] ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !ziel.isEmpty else { throw Fehler("kein Empfänger angegeben – nichts gesendet") }
        guard !text.isEmpty else { throw Fehler("leerer Text – nichts gesendet") }
        guard text.count <= maxZeichen else { throw Fehler("Text zu lang (\(text.count) Zeichen) – nichts gesendet") }
        guard IMessageFreigabe.erlaubt(ziel) else {
            throw Fehler("Empfänger ist in der Mac-App nicht freigegeben (Einstellungen → iMessage) – nichts gesendet")
        }
        await MainActor.run { lauf.aktuell = "Sende über Nachrichten …" }
        try await MainActor.run { try Self.senden(ziel: ziel, text: text) }
        return "an 1 freigegebenen Empfänger gesendet"
    }

    /// Runs the handler "sende" with the recipient and text as arguments.
    @MainActor
    private static func senden(ziel: String, text: String) throws {
        guard let script = NSAppleScript(source: skript) else { throw Fehler("Skript nicht ladbar") }
        var fehler: NSDictionary?
        guard script.compileAndReturnError(&fehler) else { throw Fehler(meldung(fehler)) }

        let argumente = NSAppleEventDescriptor.list()
        argumente.insert(NSAppleEventDescriptor(string: ziel), at: 1)
        argumente.insert(NSAppleEventDescriptor(string: text), at: 2)
        let aufruf = NSAppleEventDescriptor(eventClass: AEEventClass(kASAppleScriptSuite),
                                            eventID: AEEventID(kASSubroutineEvent),
                                            targetDescriptor: nil,
                                            returnID: AEReturnID(kAutoGenerateReturnID),
                                            transactionID: AETransactionID(kAnyTransactionID))
        aufruf.setParam(NSAppleEventDescriptor(string: "sende"), forKeyword: AEKeyword(keyASSubroutineName))
        aufruf.setParam(argumente, forKeyword: keyDirectObject)
        script.executeAppleEvent(aufruf, error: &fehler)
        if let fehler { throw Fehler(meldung(fehler)) }
    }

    /// A short, actionable German message for the server (no recipient in it).
    private static func meldung(_ info: NSDictionary?) -> String {
        let nummer = info?[NSAppleScript.errorNumber] as? Int ?? 0
        switch nummer {
        case -1743:
            return "keine Berechtigung, Nachrichten zu steuern (Systemeinstellungen → Datenschutz & Sicherheit → Automation → Mnemosyneum → Nachrichten)"
        case -1728, -1719:
            return "kein iMessage-Konto oder Empfänger nicht erreichbar (in Nachrichten angemeldet?)"
        default:
            let text = info?[NSAppleScript.errorMessage] as? String ?? "unbekannter Fehler"
            return "Nachrichten-Fehler \(nummer): \(text)"
        }
    }

    struct Fehler: LocalizedError {
        let errorDescription: String?
        init(_ text: String) { errorDescription = text }
    }
}
