// =============================================================================
// Postfach.swift -- the message module in the Mac app's window (ADR-0173)
// -----------------------------------------------------------------------------
// Section "POSTFÄCHER" in the one window (Hauptfenster.swift): the owner unlocks
// with Touch ID (account password as fallback), the app opens a message session
// bound to the address "mac" with its own app key, and shows one conversation
// at a time with claude, iphone, watch, sprachmodell or coder.
// Routes (Job API, docs/architecture/NACHRICHTEN.md):
//   GET    /v1/nachrichten/adressen            mailboxes
//   POST   /v1/nachrichten/sitzung {adresse}   open a session (the server allows
//                                              the app key only the address "mac")
//   DELETE /v1/nachrichten/sitzung             close it
//   POST   /v1/nachrichten/senden {von, an, text}
//   GET    /v1/nachrichten/postfach/mac        messages to or from this Mac
// The session token lives only in memory; it is dropped when the window closes
// or the server answers 401 (30 minutes idle). Messages never start anything on
// this Mac -- they are only shown. "sprachmodell" and "coder" are answered by
// the server itself (Ask-API, coding router); the answer arrives in this mailbox. The older one-way channel to the
// administrators (/v1/mac/nachricht, section "NACHRICHTEN") stays as it is.
// =============================================================================
import SwiftUI
import LocalAuthentication
import Combine

struct PostfachNachricht: Decodable, Identifiable, Equatable {
    let id: String
    let von: String
    let an: String
    let text: String
    let zeit: Double
}

@MainActor
final class PostfachModell: ObservableObject {
    static let eigeneAdresse = "mac"

    @Published var token: String?
    @Published var adressen: [(id: String, name: String)] = []
    @Published var partner = "claude"
    @Published var nachrichten: [PostfachNachricht] = []
    @Published var fehler: String?

    private enum Fehler: Error { case abgelaufen, server(String) }

    /// Touch ID (or the account password), then a session bound to "mac".
    func entsperren() async {
        fehler = nil
        let kontext = LAContext()
        var grund: NSError?
        guard kontext.canEvaluatePolicy(.deviceOwnerAuthentication, error: &grund) else {
            fehler = "Kein Touch ID und kein Passwort verfügbar – Postfächer bleiben gesperrt."; return
        }
        do {
            guard try await kontext.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Postfächer öffnen") else { return }
        } catch { return }                                       // cancelled: stay locked
        // After Touch ID the window comes to the front: the system dialog leaves a menu bar
        // app behind the frontmost app otherwise.
        FensterBefehl.fensterZeigen()
        do {
            struct Sitzung: Decodable { let token: String }
            struct Liste: Decodable { let adressen: [String: String] }
            let s = try JSONDecoder().decode(Sitzung.self, from: try await anfrage("POST", "/nachrichten/sitzung", json: ["adresse": Self.eigeneAdresse]))
            token = s.token
            let l = try JSONDecoder().decode(Liste.self, from: try await anfrage("GET", "/nachrichten/adressen"))
            adressen = l.adressen.filter { $0.key != Self.eigeneAdresse }
                .map { (id: $0.key, name: $0.value) }
                .sorted { ($0.id == "claude" ? 0 : 1, $0.name) < ($1.id == "claude" ? 0 : 1, $1.name) }
            if !adressen.contains(where: { $0.id == partner }), let erste = adressen.first { partner = erste.id }
            await laden()
        } catch Fehler.server(let text) {
            fehler = text
        } catch {
            fehler = "Server nicht erreichbar."
        }
    }

    func laden() async {
        guard token != nil else { return }
        struct Antwort: Decodable { let nachrichten: [PostfachNachricht] }
        do {
            nachrichten = try JSONDecoder().decode(Antwort.self, from: try await anfrage("GET", "/nachrichten/postfach/\(Self.eigeneAdresse)")).nachrichten
        } catch Fehler.abgelaufen { sperren() }
        catch { fehler = "Nachrichten nicht geladen." }
    }

    func senden(_ text: String) async -> Bool {
        guard token != nil else { return false }
        do {
            _ = try await anfrage("POST", "/nachrichten/senden", json: ["von": Self.eigeneAdresse, "an": partner, "text": text])
            await laden()
            // The models answer within seconds: look again soon instead of waiting for the 15 s tick.
            if partner == "sprachmodell" || partner == "coder" {
                Task {
                    for pause in [4, 6] {
                        try? await Task.sleep(nanoseconds: UInt64(pause) * 1_000_000_000)
                        await laden()
                    }
                }
            }
            return true
        } catch Fehler.abgelaufen { sperren(); return false }
        catch { fehler = "Nicht gesendet."; return false }
    }

    /// Locks the section and ends the session on the server.
    func sperren() {
        if token != nil { Task { _ = try? await anfrage("DELETE", "/nachrichten/sitzung") } }
        token = nil
        nachrichten = []
    }

    /// Messages between this Mac and the chosen partner, oldest first.
    var verlauf: [PostfachNachricht] {
        let ich = Self.eigeneAdresse
        return nachrichten.filter { ($0.von == partner && $0.an == ich) || ($0.von == ich && $0.an == partner) }
    }

    /// One request with the app key and, once open, the session token. https only.
    private func anfrage(_ methode: String, _ pfad: String, json: [String: String]? = nil) async throws -> Data {
        guard let url = URL(string: Einstellungen.server + "/v1" + pfad), url.scheme == "https" else {
            throw Fehler.server("Server-Adresse ungültig (nur https://)")
        }
        var r = URLRequest(url: url, timeoutInterval: 15)
        r.httpMethod = methode
        r.setValue(Einstellungen.appSchluessel, forHTTPHeaderField: "X-Mnemo-Api-Key")
        if let token { r.setValue(token, forHTTPHeaderField: "X-Nachrichten-Sitzung") }
        if let json {
            r.setValue("application/json", forHTTPHeaderField: "Content-Type")
            r.httpBody = try JSONSerialization.data(withJSONObject: json)
        }
        let (daten, antwort) = try await MnemoVertrauen.shared.session.data(for: r)
        let code = (antwort as? HTTPURLResponse)?.statusCode ?? 0
        if code == 401 && token != nil { throw Fehler.abgelaufen }
        guard (200...299).contains(code) else {
            let text = ((try? JSONSerialization.jsonObject(with: daten)) as? [String: Any])
                .flatMap { $0["error"] as? [String: Any] }?["message"] as? String
            throw Fehler.server(text ?? "Server antwortete mit \(code)")
        }
        return daten
    }
}

/// The compact section inside the 360 pt window.
struct PostfachView: View {
    @StateObject private var modell = PostfachModell()
    @State private var entwurf = ""
    // Refresh while unlocked; each call also keeps the server session alive.
    private let takt = Timer.publish(every: 15, on: .main, in: .common).autoconnect()

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("POSTFÄCHER")
                    .font(.system(size: 9, weight: .medium, design: .monospaced)).tracking(1.2).foregroundStyle(Farbe.gedaempft)
                Spacer()
                if modell.token != nil {
                    Button { modell.sperren() } label: { Image(systemName: "lock") }
                        .buttonStyle(.plain).foregroundStyle(Farbe.gedaempft).help("Postfächer sperren")
                }
            }
            if modell.token == nil {
                Button("Mit Touch ID öffnen") { Task { await modell.entsperren() } }
                    .buttonStyle(.bordered).tint(Farbe.cyan).controlSize(.small)
            } else {
                Picker("An", selection: $modell.partner) {
                    ForEach(modell.adressen, id: \.id) { a in Text(a.name).tag(a.id) }
                }
                .pickerStyle(.menu).controlSize(.small)
                // Shortcuts to the two models; the server answers them within a few seconds.
                HStack(spacing: 6) {
                    Button("Chat-Modell") { modell.partner = "sprachmodell" }
                    Button("Coding-Modell") { modell.partner = "coder" }
                }
                .buttonStyle(.bordered).controlSize(.mini).tint(Farbe.violett)
                if modell.verlauf.isEmpty {
                    Text("Noch keine Nachrichten.").font(.system(size: 11)).foregroundStyle(Farbe.gedaempft)
                } else {
                    ForEach(modell.verlauf.suffix(6)) { n in
                        let eigen = n.von == PostfachModell.eigeneAdresse
                        Text(n.text)
                            .font(.system(size: 12)).foregroundStyle(Farbe.text).textSelection(.enabled)
                            .padding(6)
                            .background(eigen ? Farbe.cyan.opacity(0.16) : Farbe.flaeche, in: RoundedRectangle(cornerRadius: 8))
                            .frame(maxWidth: .infinity, alignment: eigen ? .trailing : .leading)
                    }
                }
                HStack {
                    TextField("Nachricht", text: $entwurf).textFieldStyle(.roundedBorder).onSubmit(senden)
                    Button("Senden", action: senden)
                        .disabled(entwurf.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                }
            }
            if let f = modell.fehler { Text(f).font(.system(size: 11)).foregroundStyle(.red).lineLimit(3) }
        }
        .onReceive(takt) { _ in Task { await modell.laden() } }
        // Unlock asked for by a click on a notification or the menu (Mitteilungen.swift).
        .onAppear { entsperrenWennGewuenscht() }
        .onReceive(NotificationCenter.default.publisher(for: FensterBefehl.postfachEntsperren)) { _ in entsperrenWennGewuenscht() }
        // Closing the window locks the mailboxes again.
        .onDisappear { modell.sperren() }
    }

    private func entsperrenWennGewuenscht() {
        guard FensterBefehl.entsperrenAusstehend else { return }
        FensterBefehl.entsperrenAusstehend = false
        if modell.token == nil { Task { await modell.entsperren() } }
    }

    private func senden() {
        let text = entwurf.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        Task { if await modell.senden(text) { entwurf = "" } }
    }
}
