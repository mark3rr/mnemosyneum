// =============================================================================
// MnemoMacApp.swift -- entry point of the macOS app "Mnemosyneum" (ADR-0172)
// -----------------------------------------------------------------------------
// A menu bar app (LSUIElement in project.yml; a Dock icon only while the window
// exists, see Mitteilungen.swift). The GUI starts the agent
// right away: the agent reports to the Mnemosyneum server every ~30 s, fetches
// jobs and runs tools from a fixed list -- without anyone watching (the server
// schedules the daily runs, see docs/architecture/MAC-AGENT.md "Runs without
// anyone"). The settings window is the only place that needs a person, once.
// =============================================================================
import SwiftUI

@main
enum MnemoMacEntry {
    @MainActor static func main() {
        // The MCP client starts a second process. Decide before constructing
        // the SwiftUI App, its agent, notifications or any credential stores.
        let arguments = CommandLine.arguments.dropFirst()
        if arguments.contains("--mcp") {
            guard arguments.count == 1 else { exit(64) }
            // Stdin can block for the lifetime of the client. Keep the main
            // queue available to Foundation and the async HTTPS callbacks.
            DispatchQueue.global(qos: .utility).async {
                MCPStdio().run()
                exit(0)
            }
            dispatchMain()
        } else {
            MnemoMacApp.main()
        }
    }
}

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

        // Das Dashboard als eigenes Fenster (WKWebView, Dashboard.swift) -- damit es
        // auch läuft, wenn der Browser am Mac die Seite nicht lädt (private CA).
        Window("Dashboard", id: DashboardFensterID.wert) {
            DashboardFenster()
        }
        .defaultSize(width: 980, height: 720)

        Settings {
            EinstellungenView()
                .environmentObject(agent)
        }
    }
}
