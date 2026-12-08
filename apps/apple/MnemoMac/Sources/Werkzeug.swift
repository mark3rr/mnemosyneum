// =============================================================================
// Werkzeug.swift -- the tool interface, run progress, child processes (ADR-0172)
// -----------------------------------------------------------------------------
// The agent only runs tools from WerkzeugListe.alle -- a fixed list in the
// code. A job for any other name is refused (the server checks its own list
// too). A new tool = a new type conforming to Werkzeug + one line in the list.
// =============================================================================
import Foundation

// --- What every tool gets and returns ------------------------------------------
struct WerkzeugKontext {
    let auftrag: Auftrag
    let antwort: MeldeAntwort          // latest report answer: target, exclusions, Immich, ...
}

protocol Werkzeug {
    /// Name as the server knows it (mac_agent.WERKZEUGE).
    var name: String { get }
    /// Title for the run window.
    var titel: String { get }
    /// Runs the job; returns a short summary for the server (no file names --
    /// the page /mac shows it and iCloud file names may be private).
    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String
}

enum WerkzeugListe {
    static let alle: [Werkzeug] = [ICloudSync(), FotosSync(), StatusWerkzeug()]
    static func finden(_ name: String) -> Werkzeug? { alle.first { $0.name == name } }
}

/// Report the state now (the next report carries it anyway).
struct StatusWerkzeug: Werkzeug {
    let name = "status"
    let titel = "Zustand melden"
    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        Zustand.alle.map { "\($0.key): \($0.value)" }.sorted().joined(separator: ", ")
    }
}

// --- Small persistent state, reported to the server ------------------------------
enum Zustand {
    private static let standard = UserDefaults.standard
    static func setzen(_ schluessel: String, _ wert: String) { standard.set(wert, forKey: "zustand." + schluessel) }
    static var alle: [String: String] {
        standard.dictionaryRepresentation().reduce(into: [:]) { erg, paar in
            if paar.key.hasPrefix("zustand."), let v = paar.value as? String { erg[String(paar.key.dropFirst(8))] = v }
        }
    }
}

// --- Progress of the running tool (shown in the run window) ----------------------
@MainActor
final class Lauf: ObservableObject {
    let titel: String
    @Published var ziel = ""
    @Published var dateienFertig = 0
    @Published var dateienGesamt = 0
    @Published var bytesFertig: Int64 = 0
    @Published var bytesGesamt: Int64 = 0
    @Published var aktuell = "Vorbereiten …"
    @Published var fertig = false
    let start = Date()

    init(titel: String) { self.titel = titel }

    var anteil: Double {
        if bytesGesamt > 0 { return min(1, Double(bytesFertig) / Double(bytesGesamt)) }
        if dateienGesamt > 0 { return min(1, Double(dateienFertig) / Double(dateienGesamt)) }
        return 0
    }

    /// Remaining time from the rate so far; nil until there is enough to say.
    var rest: TimeInterval? {
        let vergangen = Date().timeIntervalSince(start)
        guard anteil > 0.02, vergangen > 5 else { return nil }
        return vergangen / anteil - vergangen
    }
}

// --- Child processes (rsync, ssh-keygen) -----------------------------------------
enum Prozess {
    /// Runs a program and hands every stdout line to `zeile` as it arrives.
    /// Returns (exit code, the last lines of stderr). `abbrechen` lets the caller
    /// stop it (e.g. when the Mac runs out of space).
    static func ausfuehren(_ programm: String, _ argumente: [String], verzeichnis: URL? = nil,
                           zeile: @escaping (String) -> Void = { _ in },
                           abbrechen: @escaping () -> Bool = { false }) async throws -> (Int32, String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: programm)
        p.arguments = argumente
        if let verzeichnis { p.currentDirectoryURL = verzeichnis }
        let aus = Pipe(), fehler = Pipe()
        p.standardOutput = aus
        p.standardError = fehler
        var rest = ""
        aus.fileHandleForReading.readabilityHandler = { h in
            let daten = h.availableData
            guard !daten.isEmpty, let text = String(data: daten, encoding: .utf8) else { return }
            rest += text
            while let i = rest.firstIndex(of: "\n") {
                zeile(String(rest[..<i]))
                rest = String(rest[rest.index(after: i)...])
            }
        }
        try p.run()
        while p.isRunning {
            if abbrechen() { p.terminate() }
            try await Task.sleep(nanoseconds: 300_000_000)
        }
        aus.fileHandleForReading.readabilityHandler = nil
        let fehlertext = String(data: fehler.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        return (p.terminationStatus, String(fehlertext.suffix(600)))
    }
}

// --- SSH key for the file transfer -------------------------------------------------
enum SSHSchluessel {
    /// The public key; creates the pair with ssh-keygen the first time.
    static func oeffentlich() async throws -> String {
        let pub = Pfade.sshSchluessel.appendingPathExtension("pub")
        if !FileManager.default.fileExists(atPath: pub.path) {
            try? FileManager.default.createDirectory(at: Pfade.sshSchluessel.deletingLastPathComponent(),
                                                     withIntermediateDirectories: true)
            let (code, fehler) = try await Prozess.ausfuehren("/usr/bin/ssh-keygen",
                ["-q", "-t", "ed25519", "-N", "", "-C", "mnemosyneum-mac", "-f", Pfade.sshSchluessel.path])
            guard code == 0 else { throw ServerFehler(text: "ssh-keygen: \(fehler)") }
        }
        return try String(contentsOf: pub, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
