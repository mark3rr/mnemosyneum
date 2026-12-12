// =============================================================================
// MnemoMacApp.swift -- entry point of the macOS app "Mnemosyneum" (ADR-0172)
// -----------------------------------------------------------------------------
// A menu bar app (LSUIElement in project.yml; a Dock icon only while the window
// exists, see Mitteilungen.swift). It starts the agent
// right away: the agent reports to the Mnemosyneum server every ~30 s, fetches
// jobs and runs tools from a fixed list -- without anyone watching (the server
// schedules the daily runs, see docs/architecture/MAC-AGENT.md "Runs without
// anyone"). The settings window is the only place that needs a person, once.
// =============================================================================
import SwiftUI

@main
struct MnemoMacApp: App {
    @StateObject private var agent = Agent.shared

    init() {
        // Start the agent loop as soon as the app runs (also when launched as a
        // login item, where no window ever opens).
        Task { @MainActor in
            Agent.shared.starten()
            Mitteilungen.shared.starten()       // notifications for new messages to "mac"
        }
    }

    var body: some Scene {
        // The menu bar only opens the window (and quits); everything else is in the window.
        MenuBarExtra {
            MenueMenue()
        } label: {
            // The Mnemosyneum logo; the nodes grow while a tool runs. MenueSymbol also
            // opens the window when a notification asks for it (Oberflaeche.swift).
            MenueSymbol(beschaeftigt: agent.lauf != nil)
        }
        .menuBarExtraStyle(.menu)

        // The one window of the app: small, always openable (Hauptfenster.swift).
        Window("Mnemosyneum", id: HauptfensterID.wert) {
            HauptfensterView()
                .environmentObject(agent)
        }
        .defaultSize(width: 360, height: 620)
        .windowResizability(.contentSize)

        Settings {
            EinstellungenView()
                .environmentObject(agent)
        }
    }
}
