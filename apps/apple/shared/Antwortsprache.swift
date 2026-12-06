// =============================================================================
// Mnemosyneum -- language of the answers (ADR-0157 language packs, apps: ADR-0161)
// -----------------------------------------------------------------------------
// File : Antwortsprache.swift -- shared by the iPhone app and the Apple Watch app.
//        Add this ONE file to both Xcode targets (see apps/apple/LIESMICH.md).
// What : the language sent with "Fragen" to Home Assistant
//        (/api/conversation/process "language"). The Mnemosyneum agent passes it
//        on, and the language model answers in it -- in text this works for any
//        language; a language pack on the server (tile "Sprachen") is only
//        needed for the spoken voice. Before, both apps sent a fixed "de".
// Default: the device language (an English iPhone gets English answers).
// Only Foundation: compiles on iOS and watchOS alike.
// =============================================================================
import Foundation

enum Antwortsprache {
    /// "" = device language; otherwise an ISO 639-1 code.
    static let auswahl: [(code: String, name: String)] = [
        ("", "Gerätesprache"), ("de", "Deutsch"), ("en", "English"), ("fr", "Français"),
        ("es", "Español"), ("it", "Italiano"), ("nl", "Nederlands"), ("pl", "Polski"),
        ("pt", "Português"), ("tr", "Türkçe"), ("ru", "Русский"), ("uk", "Українська"),
        ("ar", "العربية"), ("zh", "中文"),
    ]

    static var gewaehlt: String {
        get { UserDefaults.standard.string(forKey: "antwort_sprache") ?? "" }
        set { UserDefaults.standard.set(newValue, forKey: "antwort_sprache") }
    }

    /// The code actually sent: the choice, else the device language, else German.
    static var code: String {
        if !gewaehlt.isEmpty { return gewaehlt }
        return Locale.current.language.languageCode?.identifier ?? "de"
    }
}
