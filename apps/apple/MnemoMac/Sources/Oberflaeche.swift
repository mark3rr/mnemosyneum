// =============================================================================
// Oberflaeche.swift -- menu bar icon, menu entries, settings (ADR-0172)
// -----------------------------------------------------------------------------
// The app has one window (Hauptfenster.swift), which shows the run, the actions
// and the messages. This file keeps the menu bar icon (MenueLogo), the small
// menu under it (MenueMenue) and the settings window (EinstellungenView).
// Settings: server address, app key, Immich key, start at login, SSH key, MCP.
// =============================================================================
import AppKit
import ServiceManagement
import SwiftUI

// --- Colours of the dashboard (services/system/mnemo-tools/dashboard) --------------
enum Farbe {
    static let hintergrund = Color(red: 6 / 255, green: 9 / 255, blue: 18 / 255)
    static let flaeche = Color(red: 16 / 255, green: 25 / 255, blue: 43 / 255)
    static let field = Color(red: 10 / 255, green: 18 / 255, blue: 33 / 255)
    static let linie = Color(red: 40 / 255, green: 56 / 255, blue: 83 / 255)
    static let text = Color(red: 242 / 255, green: 245 / 255, blue: 1)
    static let gedaempft = Color(red: 165 / 255, green: 179 / 255, blue: 207 / 255)
    static let cyan = Color(red: 103 / 255, green: 228 / 255, blue: 1)
    static let violett = Color(red: 193 / 255, green: 182 / 255, blue: 1)
    static let ok = Color(red: 115 / 255, green: 232 / 255, blue: 179 / 255)
    static let warning = Color(red: 1, green: 174 / 255, blue: 130 / 255)
    static let surface = LinearGradient(
        colors: [Color(red: 19 / 255, green: 30 / 255, blue: 51 / 255),
                 Color(red: 13 / 255, green: 21 / 255, blue: 38 / 255)],
        startPoint: .topLeading, endPoint: .bottomTrailing)
}

extension View {
    func studioCard() -> some View {
        let shape = RoundedRectangle(cornerRadius: 18, style: .continuous)
        return padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Farbe.surface, in: shape)
            .overlay(shape.strokeBorder(Farbe.linie))
    }

    func studioCaption() -> some View {
        font(.system(size: 10, weight: .semibold, design: .monospaced))
            .tracking(1).foregroundStyle(Farbe.cyan)
    }
}

struct StudioButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var enabled
    var primary = false

    func makeBody(configuration: Configuration) -> some View {
        let shape = RoundedRectangle(cornerRadius: 10, style: .continuous)
        return configuration.label
            .font(.system(size: 12, weight: .semibold))
            .padding(.horizontal, 12).frame(minHeight: 32)
            .foregroundStyle(primary ? Farbe.field : Farbe.text)
            .background(primary ? Farbe.cyan : Farbe.field, in: shape)
            .overlay(shape.strokeBorder(primary ? .clear : Farbe.linie))
            .opacity(enabled ? (configuration.isPressed ? 0.75 : 1) : 0.55)
    }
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

/// The menu bar label. It is the one view that always exists, so it also carries out
/// FensterBefehl (Mitteilungen.swift): code without a view cannot call openWindow.
struct MenueSymbol: View {
    let beschaeftigt: Bool
    @Environment(\.openWindow) private var fensterOeffnen

    var body: some View {
        Image(nsImage: MenueLogo.bild(beschaeftigt: beschaeftigt))
            .onReceive(NotificationCenter.default.publisher(for: FensterBefehl.oeffnen)) { _ in fensterOeffnen(id: HauptfensterID.wert) }
            .onReceive(NotificationCenter.default.publisher(for: FensterBefehl.postfachEntsperren)) { _ in fensterOeffnen(id: HauptfensterID.wert) }
    }
}

// --- Menu bar: only the entries that open or leave the app ---------------------------
/// The menu under the menu bar icon. Everything else lives in the one window (Hauptfenster.swift).
struct MenueMenue: View {
    @Environment(\.openWindow) private var fensterOeffnen
    // ADR-0192: the voice-activation toggle. The model is injected by the app.
    @EnvironmentObject private var sprache: SprachModell
    @AppStorage(FensterAnzeige.sprache) private var spracheAktiv = false

    var body: some View {
        Button("Fenster öffnen") { NSApp.activate(ignoringOtherApps: true); fensterOeffnen(id: HauptfensterID.wert) }
        Button("Dashboard öffnen") { NSApp.activate(ignoringOtherApps: true); fensterOeffnen(id: DashboardFensterID.wert) }
        Button("Postfächer öffnen (Touch ID)") { FensterBefehl.fensterZeigen(entsperren: true) }
        Divider()
        // Local wake word -> question -> answer; off by default.
        Toggle("Sprachaktivierung", isOn: $spracheAktiv)
            .onChange(of: spracheAktiv) { _, an in sprache.setzen(aktiv: an) }
        Text(sprachStatus).font(.caption).foregroundStyle(.secondary)
        Divider()
        Button("Beenden") { NSApp.terminate(nil) }
    }

    private var sprachStatus: String {
        switch sprache.zustand {
        case .aus: return "aus"
        case .bereit: return "hört auf „\(sprache.weckwort)“"
        case .hoert: return "Frage wird aufgenommen …"
        case .fragt: return "fragt die Wissensbasis …"
        case .pausiert: return "pausiert (Bildschirm aus oder gesperrt)"
        case .keineBerechtigung: return "Mikrofon/Spracherkennung nicht erlaubt"
        case .fehler(let m): return "Fehler: \(m)"
        }
    }
}

// --- Settings ---------------------------------------------------------------------------
/// Keys of the window's display choices (Einstellungen -> Fenster).
enum FensterAnzeige {
    static let logo = "fenster_logo", nachrichten = "fenster_nachrichten", sprachmodell = "fenster_sprachmodell"
}

struct EinstellungenView: View {
    @EnvironmentObject var agent: Agent
    @AppStorage(FensterAnzeige.logo) private var zeigeLogo = true
    @AppStorage(FensterAnzeige.nachrichten) private var zeigeNachrichten = true
    @AppStorage(FensterAnzeige.sprachmodell) private var zeigeSprachmodell = true
    @State private var server = Einstellungen.server
    @State private var appSchluessel = Einstellungen.appSchluessel
    @State private var dashboard = Einstellungen.dashboard
    @State private var immichSchluessel = Einstellungen.immichSchluessel
    @AppStorage(IMessageFreigabe.schluessel) private var imessageEmpfaenger = ""
    @State private var beiAnmeldung = SMAppService.mainApp.status == .enabled
    @State private var sshOeffentlich = ""
    @State private var hinweis = ""

    var body: some View {
        Form {
            Section("Fenster") {
                Toggle("ASCII-Logo", isOn: $zeigeLogo)
                Toggle("Nachrichten mit dem Server", isOn: $zeigeNachrichten)
                Toggle("Sprachmodell (Chat)", isOn: $zeigeSprachmodell)
            }
            Section("Mnemosyneum") {
                TextField("Server-Adresse", text: $server, prompt: Text("https://mnemosyneum.fritz.box:9443"))
                SecureField("App-Schlüssel (Seite /mac → App einrichten)", text: $appSchluessel)
                TextField("Dashboard-Adresse", text: $dashboard, prompt: Text("https://mnemosyneum.fritz.box:1443/"))
                Text("Für „Dashboard öffnen“ im Menü. Standard: gleicher Host wie der Server, Port 1443.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section("Fotos nach Immich") {
                SecureField("Eigener Immich-API-Schlüssel", text: $immichSchluessel)
                Text("Bleibt im Schlüsselbund dieses Macs; die Bilder landen in deinem eigenen Immich-Konto.")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Section("iMessage (Morgenbriefing)") {
                TextEditor(text: $imessageEmpfaenger)
                    .font(.system(size: 12, design: .monospaced))
                    .frame(minHeight: 46)
                Text("Freigegebene Empfänger, einer pro Zeile (Telefonnummer oder Apple-ID-E-Mail). Der Mac sendet nur an diese – Aufträge an andere lehnt er ab. Leer = kein Versand.")
                    .font(.caption).foregroundStyle(.secondary)
                KontakteAuswahl(freigabe: $imessageEmpfaenger)
            }
            Section("Betrieb") {
                Toggle("Bei der Anmeldung starten", isOn: $beiAnmeldung)
                    .onChange(of: beiAnmeldung) { _, an in
                        do { if an { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() } }
                        catch { hinweis = "Anmeldeobjekt: \(error.localizedDescription)" }
                    }
                Text("Nötig, damit die täglichen Läufe ohne dich passieren.").font(.caption).foregroundStyle(.secondary)
            }
            MCPSettings()
            Section("Dateiübertragung (SSH)") {
                Text(sshOeffentlich.isEmpty ? "–" : sshOeffentlich).font(.system(size: 10, design: .monospaced)).textSelection(.enabled).lineLimit(3)
                Text("Wird dem Server automatisch gemeldet; auf der Seite /mac einmal freigeben.").font(.caption).foregroundStyle(.secondary)
            }
            HStack {
                Button("Speichern") {
                    Einstellungen.server = server
                    Einstellungen.appSchluessel = appSchluessel
                    Einstellungen.dashboard = dashboard.trimmingCharacters(in: .whitespaces)
                    Einstellungen.immichSchluessel = immichSchluessel
                    hinweis = "Gespeichert – die nächste Meldung nutzt die neuen Werte."
                }
                .keyboardShortcut(.defaultAction)
                Text(hinweis).font(.caption).foregroundStyle(.secondary)
            }
        }
        .formStyle(.grouped)
        .frame(width: 560, height: 780)
        .task { sshOeffentlich = (try? await SSHSchluessel.oeffentlich()) ?? "" }
    }
}

// --- Read-only local MCP access (ADR-0172) -----------------------------------
private struct MCPSettings: View {
    @AppStorage(MCPStatus.accessKey) private var enabled = false
    @State private var feedback = ""
    private let german = Locale.preferredLanguages.first?.hasPrefix("de") ?? true

    var body: some View {
        Section("MCP") {
            Toggle(german ? "Statuszugriff erlauben" : "Allow status access", isOn: $enabled)
                .onChange(of: enabled) { _, _ in feedback = "" }
            Text(german
                 ? "Lokale KI-Clients können Serverwerte und das Alter der letzten Abgleiche lesen. Nur mit vertrauenswürdigen Clients verwenden. Diese können Antworten weitergeben."
                 : "Local AI clients can read server metrics and the age of recent syncs. Use trusted clients only. They may share results.")
                .font(.caption).foregroundStyle(.secondary)
            if enabled {
                Button(german ? "MCP-Konfiguration kopieren" : "Copy MCP configuration") {
                    // Copy only the installed executable path and the stdio flag.
                    guard let path = Bundle.main.executableURL?.path,
                          let json = MCPStatus.configuration(path: path) else {
                        feedback = german ? "App-Pfad fehlt." : "Missing app path."
                        return
                    }
                    NSPasteboard.general.clearContents()
                    if NSPasteboard.general.setString(json, forType: .string) {
                        feedback = german ? "Kopiert. Im Client einfügen und neu verbinden."
                                          : "Copied. Paste into your client and reconnect."
                    } else {
                        feedback = german ? "Kopieren fehlgeschlagen." : "Could not copy."
                    }
                }
                if !feedback.isEmpty {
                    Text(feedback).font(.caption).foregroundStyle(.secondary)
                }
            }
        }
    }
}
