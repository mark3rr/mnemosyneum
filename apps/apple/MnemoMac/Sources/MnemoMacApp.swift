// =============================================================================
// MnemoMacApp.swift -- entry point of the macOS app "Mnemosyneum" (ADR-0172)
// -----------------------------------------------------------------------------
// A menu bar app (no Dock icon, LSUIElement in project.yml). It starts the agent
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
        Task { @MainActor in Agent.shared.starten() }
    }

    var body: some Scene {
        MenuBarExtra {
            MenueView()
                .environmentObject(agent)
        } label: {
            // The Mnemosyneum logo; the nodes grow while a tool runs (Oberflaeche.swift).
            Image(nsImage: MenueLogo.bild(beschaeftigt: agent.lauf != nil))
        }
        .menuBarExtraStyle(.window)

        // The main window: always available from the menu ("Fenster öffnen"), see Hauptfenster.swift.
        Window("Mnemosyneum", id: HauptfensterID.wert) {
            HauptfensterView()
                .environmentObject(agent)
        }

        Settings {
            EinstellungenView()
                .environmentObject(agent)
        }
    }
}
