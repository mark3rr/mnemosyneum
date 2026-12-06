// =============================================================================
// Mnemosyneum -- Apple-Watch-App (watchOS, SwiftUI)
// -----------------------------------------------------------------------------
// Datei : MnemoWatchApp.swift   (App-Einstiegspunkt)
// Zweck : Das Mnemosyneum von der Uhr bedienen -- Fragen stellen (lokale KI
//         ueber die Home-Assistant-Assist-Pipeline), Szenen/Skripte ausloesen,
//         Status sehen. Redet direkt mit der Home-Assistant-REST-API.
// Bauen : Xcode -> neue watchOS-App (SwiftUI), diese Dateien einfuegen.
//         Beim ersten Start in "Einstellungen" die HA-Adresse + einen
//         Langzeit-Token eintragen (HA: Profil -> Sicherheit -> Token).
// =============================================================================
import SwiftUI

@main
struct MnemoWatchApp: App {
    init() { MnemoSync.shared.starten() }   // Einstellungen vom iPhone empfangen
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}
