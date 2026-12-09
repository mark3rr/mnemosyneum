// =============================================================================
// Oberflaeche.swift -- run window, menu, settings (ADR-0172)
// -----------------------------------------------------------------------------
// Run window: the design draft (Design/lauf-fenster-entwurf.html) in SwiftUI --
// dashboard colours, the breathing ASCII logo, progress, files, amount, rest,
// current file. It opens by itself when a tool starts and closes a few seconds
// after it ends, so a run without anyone watching leaves no window behind.
// Menu (menu bar): connection, last result, "run now", settings, quit.
// Settings: server address, app key, Immich key, start at login, SSH key.
// =============================================================================
import AppKit
import ServiceManagement
import SwiftUI

// --- Colours of the dashboard (services/system/mnemo-tools/dashboard) --------------
enum Farbe {
    static let hintergrund = Color(red: 6 / 255, green: 9 / 255, blue: 18 / 255)
    static let flaeche = Color(red: 16 / 255, green: 24 / 255, blue: 44 / 255).opacity(0.72)
    static let linie = Color(red: 120 / 255, green: 160 / 255, blue: 255 / 255).opacity(0.18)
    static let text = Color(red: 230 / 255, green: 236 / 255, blue: 255 / 255)
    static let gedaempft = Color(red: 133 / 255, green: 147 / 255, blue: 184 / 255)
    static let cyan = Color(red: 72 / 255, green: 224 / 255, blue: 255 / 255)
    static let violett = Color(red: 155 / 255, green: 123 / 255, blue: 255 / 255)
    static let ok = Color(red: 74 / 255, green: 222 / 255, blue: 128 / 255)
}

// --- Menu bar icon: the Mnemosyneum logo --------------------------------------------
/// The logo drawn in code -- hexagon, "M" and three nodes, same geometry as the
/// favicon (services/system/mnemo-tools/dashboard/favicon.svg, 64x64 units).
/// A template image: macOS tints it for light and dark menu bars. While a tool
/// runs, the nodes are drawn larger. (First version used the SF Symbol
/// "hexagon" -- the owner missed the M and the nodes, 2026-12-08.)
enum MenueLogo {
    static func bild(beschaeftigt: Bool) -> NSImage {
        let groesse = NSSize(width: 18, height: 18)
        let bild = NSImage(size: groesse, flipped: true) { rect in
            let f = rect.width / 64                     // favicon units -> points
            func p(_ x: CGFloat, _ y: CGFloat) -> NSPoint { NSPoint(x: x * f, y: y * f) }
            NSColor.black.setStroke()
            NSColor.black.setFill()
            let sechseck = NSBezierPath()
            sechseck.move(to: p(32, 7))
            for (x, y) in [(53.6, 19.5), (53.6, 44.5), (32, 57), (10.4, 44.5), (10.4, 19.5)] { sechseck.line(to: p(x, y)) }
            sechseck.close()
            sechseck.lineWidth = 4.2 * f
            sechseck.lineJoinStyle = .round
            sechseck.stroke()
            let m = NSBezierPath()
            m.move(to: p(21, 42)); m.line(to: p(21, 23)); m.line(to: p(32, 35)); m.line(to: p(43, 23)); m.line(to: p(43, 42))
            m.lineWidth = 5.4 * f
            m.lineCapStyle = .round
            m.lineJoinStyle = .round
            m.stroke()
            let r = (beschaeftigt ? 6.2 : 4.4) * f
            for (x, y) in [(32.0, 7.0), (53.6, 44.5), (10.4, 44.5)] {
                NSBezierPath(ovalIn: NSRect(x: x * f - r, y: y * f - r, width: 2 * r, height: 2 * r)).fill()
            }
            return true
        }
        bild.isTemplate = true
        return bild
    }
}

// --- Run window --------------------------------------------------------------------
struct LaufView: View {
    @ObservedObject var lauf: Lauf

    var body: some View {
        VStack(spacing: 0) {
            HStack(alignment: .center, spacing: 22) {
                ASCIILogo(angehalten: !lauf.sichtbar)
                VStack(alignment: .leading, spacing: 10) {
                    Text(lauf.titel)
                        .font(.system(size: 19, weight: .semibold))
                        .foregroundStyle(LinearGradient(colors: [Farbe.text, Farbe.cyan, Farbe.violett], startPoint: .leading, endPoint: .trailing))
                    Text(lauf.ziel).font(.system(size: 12)).foregroundStyle(Farbe.gedaempft)
                    ProgressView(value: lauf.anteil).progressViewStyle(.linear).tint(Farbe.cyan)
                    HStack(spacing: 10) {
                        kachel("DATEIEN", "\(lauf.dateienFertig.formatted()) / \(lauf.dateienGesamt.formatted())")
                        // Includes what the current batch has already come down from iCloud (ladeBytes).
                        kachel("ÜBERTRAGEN", ICloudSync.gb(lauf.bytesFertig + lauf.ladeBytes))
                        kachel("REST", lauf.fertig ? "fertig" : lauf.rest.map { Self.dauer($0) } ?? "–")
                    }
                    Text("› " + lauf.aktuell).font(.system(size: 11, design: .monospaced)).foregroundStyle(Farbe.gedaempft)
                        .lineLimit(1).truncationMode(.middle)
                }
                .frame(minWidth: 330)
            }
            .padding(22)
            HStack {
                Circle().fill(Agent.shared.verbunden ? Farbe.ok : Farbe.gedaempft).frame(width: 7, height: 7)
                Text("verbunden mit \(Einstellungen.serverHost)")
                Spacer()
                Text("Mnemosyneum · Mac-Agent")
            }
            .font(.system(size: 10.5, design: .monospaced)).foregroundStyle(Farbe.gedaempft)
            .padding(.horizontal, 14).padding(.vertical, 8)
            .background(Farbe.hintergrund.opacity(0.6))
        }
        .background(Farbe.hintergrund)
        .preferredColorScheme(.dark)
    }

    private func kachel(_ titel: String, _ wert: String) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(titel).font(.system(size: 9.5, weight: .medium, design: .monospaced)).tracking(1.4).foregroundStyle(Farbe.gedaempft)
            Text(wert).font(.system(size: 13, weight: .semibold, design: .monospaced)).foregroundStyle(Farbe.text).lineLimit(1)
        }
        .padding(8).frame(maxWidth: .infinity, alignment: .leading)
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(Farbe.linie))
    }

    private static func dauer(_ s: TimeInterval) -> String {
        s < 90 ? "\(Int(s)) s" : s < 5400 ? "\(Int(s / 60)) min" : String(format: "%.1f h", s / 3600)
    }
}

/// One floating window per run, created in code (the app has no window scene of its own).
@MainActor
enum LaufFenster {
    private static var fenster: NSWindow?

    static func zeigen(_ lauf: Lauf) {
        let f = fenster ?? NSWindow(contentRect: NSRect(x: 0, y: 0, width: 760, height: 380),
                                    styleMask: [.titled, .closable, .fullSizeContentView], backing: .buffered, defer: false)
        f.title = "Mnemosyneum · Mac-Agent"
        f.titlebarAppearsTransparent = true
        f.isReleasedWhenClosed = false
        f.level = .floating
        f.contentView = NSHostingView(rootView: LaufView(lauf: lauf))
        f.center()
        f.orderFrontRegardless()
        fenster = f
        beobachten(f, lauf)
    }

    /// Follows whether anyone can see the window (hidden, covered, or screen locked).
    /// The logo pauses while nobody sees it: measured at ~25 % CPU for an invisible
    /// animation otherwise (2026-12-08, Mac locked during a run).
    private static var beobachter: NSObjectProtocol?

    private static func beobachten(_ f: NSWindow, _ lauf: Lauf) {
        lauf.sichtbar = f.occlusionState.contains(.visible)
        if let altes = beobachter { NotificationCenter.default.removeObserver(altes) }
        beobachter = NotificationCenter.default.addObserver(
            forName: NSWindow.didChangeOcclusionStateNotification, object: f, queue: .main) { _ in
            let sichtbar = f.occlusionState.contains(.visible)
            Task { @MainActor in lauf.sichtbar = sichtbar }
        }
    }

    static func spaeterSchliessen(nach sekunden: Double) {
        Task { @MainActor in
            try? await Task.sleep(nanoseconds: UInt64(sekunden * 1_000_000_000))
            if Agent.shared.lauf == nil { fenster?.orderOut(nil) }
        }
    }
}

// --- Menu (menu bar) ------------------------------------------------------------------
struct MenueView: View {
    @EnvironmentObject var agent: Agent
    @Environment(\.openSettings) private var einstellungenOeffnen
    @Environment(\.openWindow) private var fensterOeffnen
    @State private var nachrichtText = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Circle().fill(agent.verbunden ? Farbe.ok : Farbe.gedaempft).frame(width: 8, height: 8)
                Text(agent.verbunden ? "Verbunden mit \(Einstellungen.serverHost)" :
                     Einstellungen.eingerichtet ? "Keine Verbindung" : "Noch nicht eingerichtet").font(.headline)
            }
            if let f = agent.meldungFehler { Text(f).font(.caption).foregroundStyle(.red).lineLimit(3) }
            if let e = agent.letztesErgebnis { Text(e).font(.caption).foregroundStyle(.secondary).lineLimit(3) }
            if let l = agent.lauf { ProgressView(value: l.anteil) { Text(l.titel).font(.caption) } }
            // Messages with the administrators (ADR-0172): latest one from the server, and a reply box.
            if let n = agent.nachrichten.last { Text("Vom Server: \(n.text)").font(.caption).lineLimit(4) }
            HStack {
                TextField("Nachricht an den Server", text: $nachrichtText).textFieldStyle(.roundedBorder).onSubmit(senden)
                Button("Senden", action: senden)
                    .disabled(nachrichtText.trimmingCharacters(in: .whitespaces).isEmpty || !agent.verbunden)
            }
            Divider()
            Button("iCloud Drive jetzt abgleichen") { agent.jetzt("icloud_sync") }.disabled(agent.lauf != nil || !agent.verbunden)
            if agent.antwort?.fotos?.aktiv == true {
                Button("Fotos jetzt nach Immich") { agent.jetzt("fotos_sync") }.disabled(agent.lauf != nil || !agent.verbunden)
            }
            Divider()
            Button("Fenster öffnen") { NSApp.activate(ignoringOtherApps: true); fensterOeffnen(id: HauptfensterID.wert) }
            Button("Einstellungen …") { NSApp.activate(ignoringOtherApps: true); einstellungenOeffnen() }
            Button("Beenden") { NSApp.terminate(nil) }
        }
        .padding(14)
        .frame(width: 300)
    }

    /// Sends the reply box's text; it is cleared only when the server accepted it.
    private func senden() {
        let text = nachrichtText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        Task { if await agent.nachrichtSenden(text) { nachrichtText = "" } }
    }
}

// --- Settings ---------------------------------------------------------------------------
struct EinstellungenView: View {
    @EnvironmentObject var agent: Agent
    @State private var server = Einstellungen.server
    @State private var appSchluessel = Einstellungen.appSchluessel
    @State private var immichSchluessel = Einstellungen.immichSchluessel
    @State private var beiAnmeldung = SMAppService.mainApp.status == .enabled
    @State private var sshOeffentlich = ""
    @State private var hinweis = ""

    var body: some View {
        Form {
            Section("Mnemosyneum") {
                TextField("Server-Adresse", text: $server, prompt: Text("https://mnemosyneum.fritz.box:9443"))
                SecureField("App-Schlüssel (Seite /mac → App einrichten)", text: $appSchluessel)
            }
            Section("Fotos nach Immich") {
                SecureField("Eigener Immich-API-Schlüssel", text: $immichSchluessel)
                Text("Bleibt im Schlüsselbund dieses Macs; die Bilder landen in deinem eigenen Immich-Konto.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section("Betrieb") {
                Toggle("Bei der Anmeldung starten", isOn: $beiAnmeldung)
                    .onChange(of: beiAnmeldung) { _, an in
                        do { if an { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() } }
                        catch { hinweis = "Anmeldeobjekt: \(error.localizedDescription)" }
                    }
                Text("Nötig, damit die täglichen Läufe ohne dich passieren.").font(.caption).foregroundStyle(.secondary)
            }
            Section("Dateiübertragung (SSH)") {
                Text(sshOeffentlich.isEmpty ? "–" : sshOeffentlich).font(.system(size: 10, design: .monospaced)).textSelection(.enabled).lineLimit(3)
                Text("Wird dem Server automatisch gemeldet; auf der Seite /mac einmal freigeben.").font(.caption).foregroundStyle(.secondary)
            }
            HStack {
                Button("Speichern") {
                    Einstellungen.server = server
                    Einstellungen.appSchluessel = appSchluessel
                    Einstellungen.immichSchluessel = immichSchluessel
                    hinweis = "Gespeichert – die nächste Meldung nutzt die neuen Werte."
                }
                .keyboardShortcut(.defaultAction)
                Text(hinweis).font(.caption).foregroundStyle(.secondary)
            }
        }
        .formStyle(.grouped)
        .frame(width: 520)
        .task { sshOeffentlich = (try? await SSHSchluessel.oeffentlich()) ?? "" }
    }
}
