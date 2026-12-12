// =============================================================================
// Hauptfenster.swift -- the one window of the Mac app (ADR-0172)
// -----------------------------------------------------------------------------
// The app has exactly one window. It is small (360 pt wide), always openable
// from the menu bar icon ("Fenster öffnen"), and holds everything:
//   - the animated Mnemosyneum logo (ASCIILogo, shared with the iPhone app);
//   - connection and the last report to the server;
//   - the current run (progress, files, amount, rest) while a tool works;
//   - the actions of the old menu: iCloud Drive now, photos to Immich now,
//     settings, quit;
//   - messages with the server, and a box to reply (sent as direction "mac");
//   - the mailboxes of the message module behind Touch ID (Postfach.swift);
//   - a pointer to the language-model chat, which runs in the mailboxes.
// Opened by: MenueMenue (Oberflaeche.swift) and the window scene (MnemoMacApp.swift).
// =============================================================================
import SwiftUI

/// Identifier of the one window scene; the menu opens it by this id.
enum HauptfensterID {
    static let wert = "hauptfenster"
}

struct HauptfensterView: View {
    @EnvironmentObject var agent: Agent
    @Environment(\.openSettings) private var einstellungenOeffnen
    @State private var nachrichtText = ""
    /// False while the window is hidden, covered or the screen is locked: the logo then stops.
    @State private var sichtbar = true
    // What the window shows; chosen in the settings (Einstellungen -> Fenster), stored on this Mac.
    @AppStorage(FensterAnzeige.logo) private var zeigeLogo = true
    @AppStorage(FensterAnzeige.nachrichten) private var zeigeNachrichten = true
    @AppStorage(FensterAnzeige.sprachmodell) private var zeigeSprachmodell = true

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if zeigeLogo {
                ASCIILogo(schrift: 5, angehalten: !sichtbar)
                    .frame(maxWidth: .infinity)
            }

            verbindung

            // Result of the last run, until the next one starts.
            if let e = agent.letztesErgebnis, agent.lauf == nil {
                Text(e).font(.system(size: 10.5)).foregroundStyle(Farbe.gedaempft).lineLimit(2)
            }

            if let l = agent.lauf { laufAnzeige(l) }

            aktionen

            if zeigeNachrichten { nachrichten }

            // Message module (Postfach.swift): conversations behind Touch ID.
            if zeigeNachrichten { PostfachView() }

            if zeigeSprachmodell { sprachmodell }

            fuss
        }
        .padding(16)
        .frame(width: 360)
        .background(Farbe.hintergrund)
        .preferredColorScheme(.dark)
        .background(FensterSichtbarkeit { sichtbar = $0 })
        // In the Dock while the window exists; minimising keeps it there, closing removes it
        // (SwiftUI does not call onDisappear for a minimised window).
        .onAppear { DockSymbol.zeigen() }
        .onDisappear { DockSymbol.verstecken() }
    }

    // --- Connection ----------------------------------------------------------------
    private var verbindung: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 8) {
                Circle().fill(agent.verbunden ? Farbe.ok : Farbe.gedaempft).frame(width: 8, height: 8)
                Text(agent.verbunden ? "Verbunden mit \(Einstellungen.serverHost)" :
                     Einstellungen.eingerichtet ? "Keine Verbindung" : "Noch nicht eingerichtet")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(Farbe.text)
            }
            if let m = agent.letzteMeldung {
                Text("Letzte Meldung " + m.formatted(date: .omitted, time: .shortened))
                    .font(.system(size: 10.5, design: .monospaced)).foregroundStyle(Farbe.gedaempft)
            }
            if let f = agent.meldungFehler {
                Text(f).font(.system(size: 11)).foregroundStyle(.red).lineLimit(3)
            }
        }
    }

    // --- Current run (the former separate run window, now part of this one) --------
    private func laufAnzeige(_ l: Lauf) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(l.titel)
                .font(.system(size: 15, weight: .semibold))
                .foregroundStyle(LinearGradient(colors: [Farbe.text, Farbe.cyan, Farbe.violett], startPoint: .leading, endPoint: .trailing))
            Text(l.ziel).font(.system(size: 11)).foregroundStyle(Farbe.gedaempft)
            ProgressView(value: l.anteil).progressViewStyle(.linear).tint(Farbe.cyan)
            Text("› " + l.aktuell)
                .font(.system(size: 10.5, design: .monospaced)).foregroundStyle(Farbe.gedaempft)
                .lineLimit(1).truncationMode(.middle)
            HStack(spacing: 8) {
                kachel("DATEIEN", "\(l.dateienFertig.formatted()) / \(l.dateienGesamt.formatted())")
                kachel("ÜBERTRAGEN", ICloudSync.gb(l.bytesFertig + l.ladeBytes))
                kachel("REST", l.fertig ? "fertig" : l.rest.map { Self.dauer($0) } ?? "–")
            }
        }
    }

    private func kachel(_ titel: String, _ wert: String) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(titel).font(.system(size: 9, weight: .medium, design: .monospaced)).tracking(1.2).foregroundStyle(Farbe.gedaempft)
            Text(wert).font(.system(size: 12, weight: .semibold, design: .monospaced)).foregroundStyle(Farbe.text).lineLimit(1)
        }
        .padding(7).frame(maxWidth: .infinity, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: 9).stroke(Farbe.linie))
    }

    private static func dauer(_ s: TimeInterval) -> String {
        s < 90 ? "\(Int(s)) s" : s < 5400 ? "\(Int(s / 60)) min" : String(format: "%.1f h", s / 3600)
    }

    // --- Actions (the former menu) ----------------------------------------------------
    private var aktionen: some View {
        VStack(alignment: .leading, spacing: 8) {
            Button("iCloud Drive jetzt abgleichen") { agent.jetzt("icloud_sync") }
                .disabled(agent.lauf != nil || !agent.verbunden)
            if agent.antwort?.fotos?.aktiv == true {
                Button("Fotos jetzt nach Immich") { agent.jetzt("fotos_sync") }
                    .disabled(agent.lauf != nil || !agent.verbunden)
            }
        }
        .buttonStyle(.bordered)
        .tint(Farbe.cyan)
        .controlSize(.small)
    }

    // --- Messages ------------------------------------------------------------------------
    private var nachrichten: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("NACHRICHTEN")
                .font(.system(size: 9, weight: .medium, design: .monospaced)).tracking(1.2).foregroundStyle(Farbe.gedaempft)
            if agent.nachrichten.isEmpty {
                Text("Noch keine Nachrichten vom Server.").font(.system(size: 11)).foregroundStyle(Farbe.gedaempft)
            } else {
                ForEach(agent.nachrichten.suffix(3).reversed()) { n in
                    Text(n.text).font(.system(size: 12)).foregroundStyle(Farbe.text)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            HStack {
                TextField("Nachricht an den Server", text: $nachrichtText)
                    .textFieldStyle(.roundedBorder)
                    .onSubmit(senden)
                Button("Senden", action: senden)
                    .disabled(nachrichtText.trimmingCharacters(in: .whitespaces).isEmpty || !agent.verbunden)
            }
        }
    }

    // --- Language model: a pointer to the mailboxes (the server answers there) ------------
    private var sprachmodell: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("SPRACHMODELL")
                .font(.system(size: 9, weight: .medium, design: .monospaced)).tracking(1.2).foregroundStyle(Farbe.gedaempft)
            // The server answers the mailboxes "sprachmodell" (Ask-API with knowledge search)
            // and "coder" (coding router) itself; the chat happens in POSTFÄCHER.
            Text("Chat- und Coding-Modell antworten in den Postfächern: oben öffnen und „Chat-Modell“ oder „Coding-Modell“ wählen.")
                .font(.system(size: 11)).foregroundStyle(Farbe.gedaempft)
        }
    }

    // --- Footer ----------------------------------------------------------------------------
    private var fuss: some View {
        HStack {
            Button("Einstellungen …") { NSApp.activate(ignoringOtherApps: true); einstellungenOeffnen() }
            Spacer()
            Button("Beenden") { NSApp.terminate(nil) }
        }
        .font(.system(size: 11))
        .buttonStyle(.plain)
        .foregroundStyle(Farbe.gedaempft)
    }

    /// Sends the reply box's text; it is cleared only when the server accepted it.
    private func senden() {
        let text = nachrichtText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        Task { if await agent.nachrichtSenden(text) { nachrichtText = "" } }
    }
}

/// Reports whether the window the view sits in is visible (not hidden, covered or locked).
/// Uses the window's occlusion state; the logo animation follows it so a hidden window costs no CPU.
struct FensterSichtbarkeit: NSViewRepresentable {
    let aenderung: (Bool) -> Void

    func makeNSView(context: Context) -> NSView { SichtbarkeitsBeobachter(aenderung) }
    func updateNSView(_ nsView: NSView, context: Context) {}

    final class SichtbarkeitsBeobachter: NSView {
        private let aenderung: (Bool) -> Void
        private var beobachter: NSObjectProtocol?

        init(_ aenderung: @escaping (Bool) -> Void) {
            self.aenderung = aenderung
            super.init(frame: .zero)
        }

        required init?(coder: NSCoder) { fatalError("not used") }

        override func viewDidMoveToWindow() {
            super.viewDidMoveToWindow()
            guard let fenster = window else { return }
            meldeStand(fenster)
            if let altes = beobachter { NotificationCenter.default.removeObserver(altes) }
            beobachter = NotificationCenter.default.addObserver(
                forName: NSWindow.didChangeOcclusionStateNotification, object: fenster, queue: .main) { [weak self] _ in
                Task { @MainActor in self?.meldeStand(fenster) }
            }
        }

        @MainActor private func meldeStand(_ fenster: NSWindow) {
            aenderung(fenster.occlusionState.contains(.visible))
        }
    }
}
