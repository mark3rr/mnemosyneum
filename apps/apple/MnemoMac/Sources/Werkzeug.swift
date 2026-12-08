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
    /// Bytes of the current batch already downloaded from iCloud, before rsync has copied them.
    /// Shown during the download wait so a slow iCloud does not look like a stall; reset after each batch.
    @Published var ladeBytes: Int64 = 0
    /// False while the run window is hidden, covered or the screen is locked; the logo then stops animating.
    @Published var sichtbar = true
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
/// Thread-safe text buffer for a pipe (the readability handlers run on their own queue).
private final class Puffer: @unchecked Sendable {
    private var text = ""
    private let lock = NSLock()
    func anhaengen(_ s: String) -> [String] {            // returns the complete lines
        lock.lock(); defer { lock.unlock() }
        text += s
        var zeilen: [String] = []
        while let i = text.firstIndex(of: "\n") {
            zeilen.append(String(text[..<i]))
            text = String(text[text.index(after: i)...])
        }
        return zeilen
    }
    func rest() -> String { lock.lock(); defer { lock.unlock() }; let r = text; text = ""; return r }
}

/// Collects the end of stderr (only the tail is reported).
private final class Ende: @unchecked Sendable {
    private var text = ""
    private let lock = NSLock()
    func anhaengen(_ s: String) { lock.lock(); text = String((text + s).suffix(4000)); lock.unlock() }
    var wert: String { lock.lock(); defer { lock.unlock() }; return String(text.suffix(600)) }
}

enum Prozess {
    /// Runs a program and hands every stdout line to `zeile` as it arrives.
    /// Returns (exit code, the end of stderr). `abbrechen` lets the caller stop it.
    /// stdout AND stderr are read while the program runs: reading stderr only at
    /// the end blocked rsync as soon as it wrote more than the pipe buffer
    /// (~64 KB, e.g. many errors) -- found in the review on the Mac, 2026-12-08.
    static func ausfuehren(_ programm: String, _ argumente: [String], verzeichnis: URL? = nil,
                           zeile: @escaping @Sendable (String) -> Void = { _ in },
                           abbrechen: @escaping () -> Bool = { false }) async throws -> (Int32, String) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: programm)
        p.arguments = argumente
        if let verzeichnis { p.currentDirectoryURL = verzeichnis }
        let aus = Pipe(), fehler = Pipe()
        p.standardOutput = aus
        p.standardError = fehler
        let puffer = Puffer(), ende = Ende()
        aus.fileHandleForReading.readabilityHandler = { h in
            let daten = h.availableData
            guard !daten.isEmpty else { return }
            for z in puffer.anhaengen(String(decoding: daten, as: UTF8.self)) { zeile(z) }
        }
        fehler.fileHandleForReading.readabilityHandler = { h in
            let daten = h.availableData
            if !daten.isEmpty { ende.anhaengen(String(decoding: daten, as: UTF8.self)) }
        }
        try p.run()
        while p.isRunning {
            if abbrechen() { p.terminate() }
            try await Task.sleep(nanoseconds: 300_000_000)
        }
        // Stop the handlers, then drain what is still in the pipes -- including a
        // last line without a newline.
        aus.fileHandleForReading.readabilityHandler = nil
        fehler.fileHandleForReading.readabilityHandler = nil
        let restAus = aus.fileHandleForReading.readDataToEndOfFile()
        for z in puffer.anhaengen(String(decoding: restAus, as: UTF8.self)) { zeile(z) }
        let letzte = puffer.rest()
        if !letzte.isEmpty { zeile(letzte) }
        ende.anhaengen(String(decoding: fehler.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self))
        return (p.terminationStatus, ende.wert)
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
