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
    @Environment(\.scenePhase) private var phase
    init() {
        MnemoSync.shared.starten()              // Einstellungen an die Uhr schicken
        ErinnerungHochladen.shared.starten()    // geteilte Erinnerungslisten beobachten
        NachrichtenHinweis.shared.starten()     // Mitteilung bei neuen Nachrichten (Nachrichten.swift)
        Ankunft.shared.starten()                // Geofence: Ankunftsbenachrichtigungen (opt-in, Ankunft.swift)
    }
    var body: some Scene {
        WindowGroup {
            ContentView()
                .preferredColorScheme(.dark)
        }
        .onChange(of: phase) { _, neu in
            switch neu {
            case .active:
                Task { _ = try? await ErinnerungHochladen.shared.hochladen() }
                Task { await NachrichtenHinweis.shared.pruefen() }
                Task { await WeckerModell.shared.laden() }              // timers and alarms (Wecker.swift)
            case .background: ErinnerungHochladen.planen()
            default: break
            }
        }
        // Hintergrund-Aktualisierung: gewaehlte Listen hochladen, nach neuen Nachrichten
        // fragen, naechste planen. Wie oft, entscheidet iOS (meist mehrmals am Tag).
        .backgroundTask(.appRefresh(ErinnerungHochladen.aufgabe)) {
            await ErinnerungHochladen.planen()
            await WeckerModell.shared.laden()               // first: an alarm must not wait for the rest
            _ = try? await ErinnerungHochladen.shared.hochladen()
            await NachrichtenHinweis.shared.pruefen()
        }
    }
}
