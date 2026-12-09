// =============================================================================
// Hauptfenster.swift -- the main window of the Mac app (ADR-0172)
// -----------------------------------------------------------------------------
// A normal window next to the menu bar icon, always openable from the menu
// ("Fenster öffnen"). It shows the connection and the messages with the server,
// and the box to send a message to the server (Antwortfeld, same as the menu).
// The chat with the language model is shown here as a placeholder until the
// server issues the app its own key for the Ask API (decision of the owner).
// Opened by: MenueView (Oberflaeche.swift) and the window scene (MnemoMacApp.swift).
// =============================================================================
import SwiftUI

/// Identifier of the main window scene, used by the menu to open it.
enum HauptfensterID {
    static let wert = "hauptfenster"
}

struct HauptfensterView: View {
    @EnvironmentObject var agent: Agent
    @State private var nachrichtText = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            // Connection and last report
            HStack(spacing: 8) {
                Circle().fill(agent.verbunden ? Farbe.ok : Farbe.gedaempft).frame(width: 9, height: 9)
                Text(agent.verbunden ? "Verbunden mit \(Einstellungen.serverHost)" :
                     Einstellungen.eingerichtet ? "Keine Verbindung" : "Noch nicht eingerichtet")
                    .font(.headline)
                Spacer()
                if let m = agent.letzteMeldung {
                    Text("Letzte Meldung " + m.formatted(date: .omitted, time: .shortened))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }

            if let f = agent.meldungFehler { Text(f).font(.caption).foregroundStyle(.red).lineLimit(3) }
            if let l = agent.lauf { ProgressView(value: l.anteil) { Text(l.titel).font(.caption) } }

            // Messages from the server (the app keeps the last five)
            GroupBox("Vom Server") {
                if agent.nachrichten.isEmpty {
                    Text("Noch keine Nachrichten.").font(.caption).foregroundStyle(.secondary)
                } else {
                    VStack(alignment: .leading, spacing: 6) {
                        ForEach(agent.nachrichten.reversed()) { n in
                            Text(n.text).font(.callout).frame(maxWidth: .infinity, alignment: .leading)
                        }
                    }
                }
            }

            // Reply box: sends to the server (direction "mac")
            HStack {
                TextField("Nachricht an den Server", text: $nachrichtText)
                    .textFieldStyle(.roundedBorder)
                    .onSubmit(senden)
                Button("Senden", action: senden)
                    .disabled(nachrichtText.trimmingCharacters(in: .whitespaces).isEmpty || !agent.verbunden)
            }

            // Language model chat: placeholder until the app has its own Ask-API key
            GroupBox("Sprachmodell") {
                Text("Der Chat mit dem Sprachmodell wird eingerichtet, sobald die App einen eigenen Schlüssel für die Ask-API bekommt.")
                    .font(.caption).foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
            }

            Spacer(minLength: 0)
        }
        .padding(20)
        .frame(minWidth: 480, minHeight: 420)
    }

    /// Sends the reply box's text; it is cleared only when the server accepted it.
    private func senden() {
        let text = nachrichtText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        Task { if await agent.nachrichtSenden(text) { nachrichtText = "" } }
    }
}
