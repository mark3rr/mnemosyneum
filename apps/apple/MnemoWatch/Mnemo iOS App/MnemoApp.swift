// =============================================================================
// Mnemosyneum -- iPhone-App (iOS, SwiftUI)
// -----------------------------------------------------------------------------
// Datei : MnemoApp.swift   (App-Einstiegspunkt)
// Zweck : Das Mnemosyneum vom iPhone -- Live-Telemetrie und Dienste wie im
//         Browser-Dashboard, Fragen an die lokale KI, HA-Szenen/Skripte,
//         HA-Sensoren. Netzwerk + Design-Tokens: Shared/MnemoKern.swift
//         (gemeinsam mit der Watch-App).
// =============================================================================
import SwiftUI

@main
struct MnemoApp: App {
    init() { MnemoSync.shared.starten() }   // Einstellungen an die Uhr schicken
    var body: some Scene {
        WindowGroup {
            ContentView()
                .preferredColorScheme(.dark)
        }
    }
}
