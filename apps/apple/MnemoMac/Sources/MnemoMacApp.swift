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

// --- Voice activation wiring (ADR-0192) --------------------------------------
// Composition root for the local voice feature: one shared SprachModell whose
// answer provider reuses the existing mailbox path ("sprachmodell", the Ask-API
// with knowledge search) via a dedicated PostfachModell. Keeping it here keeps
// Sprachaktivierung.swift free of server/networking details.
@MainActor
enum VoiceWiring {
    static let postfach = PostfachModell()
    static let sprache = SprachModell { frage in
        try await fragenUeberPostfach(frage, postfach)
    }
}

/// Ask the knowledge base through the "sprachmodell" mailbox and wait for the
/// reply. Reuses PostfachModell's public API only (session unlock via Touch ID,
/// send, poll) -- the same route the window's chat uses.
/// The partner id "sprachmodell" is the server's language-model mailbox
/// (Postfach.swift); its replies arrive as messages with von == "sprachmodell".
@MainActor
func fragenUeberPostfach(_ frage: String, _ p: PostfachModell) async throws -> String {
    p.partner = "sprachmodell"
    if p.token == nil { await p.entsperren() }
    guard p.token != nil else { throw ServerFehler(text: "Postfach nicht entsperrt (Touch ID)") }
    // The answer is the first reply that was not there before sending. Comparing
    // message ids, not timestamps: server time and Mac clock may differ.
    await p.laden()
    let bekannt = Set(p.nachrichten.map(\.id))
    guard await p.senden(frage) else { throw ServerFehler(text: "Frage konnte nicht gesendet werden") }
    // Poll for the answer for up to ~60 s (the server answers asynchronously; a
    // knowledge search plus the model can take longer than a plain chat reply).
    for _ in 0..<30 {
        try? await Task.sleep(nanoseconds: 2_000_000_000)
        await p.laden()
        if let antwort = p.nachrichten.last(where: { $0.von == "sprachmodell" && !bekannt.contains($0.id) }) {
            return antwort.text
        }
    }
    throw ServerFehler(text: "Keine Antwort erhalten")
}

struct MnemoMacApp: App {
    @StateObject private var agent = Agent.shared

    init() {
        // Start the agent loop as soon as the app runs (also when launched as a
        // login item, where no window ever opens).
        Task { @MainActor in
            Agent.shared.starten()
            Mitteilungen.shared.starten()       // notifications for new messages to "mac"
            // ADR-0192: speak answers in the Mnemosyneum's own voice (Piper, same
            // as Assist) via the server; falls back to a local voice if offline.
            VoiceWiring.sprache.stimmeGeber = { try await ServerAPI.tts($0) }
            // Resume voice activation if the owner left it on. Off by default;
            // nothing listens until the menu toggle is switched on once.
            if UserDefaults.standard.bool(forKey: FensterAnzeige.sprache) {
                VoiceWiring.sprache.starten()
            }
        }
    }

    var body: some Scene {
        // The menu bar only opens the window (and quits); everything else is in the window.
        MenuBarExtra {
            MenueMenue()
                .environmentObject(VoiceWiring.sprache)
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
