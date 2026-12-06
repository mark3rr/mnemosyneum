// =============================================================================
// Mnemosyneum -- iPhone-App (iOS, SwiftUI) -- Add-on zur Watch-App
// -----------------------------------------------------------------------------
// Datei : MnemoApp.swift   (App-Einstiegspunkt)
// Zweck : Das Mnemosyneum vom iPhone bedienen -- Fragen (lokale KI ueber die
//         Home-Assistant-Assist-Pipeline), Szenen/Skripte ausloesen, Status.
//         Teilt die Logik mit der Watch-App (gleicher Home-Assistant-Client).
// Bauen : Xcode -> neues iOS-App-Projekt (SwiftUI), diese Dateien einfuegen.
//         Beim ersten Start unter "Einstellungen" HA-Adresse + Token eintragen.
// =============================================================================
import SwiftUI

@main
struct MnemoApp: App {
    var body: some Scene {
        WindowGroup { ContentView() }
    }
}
