// =============================================================================
// ICloudSync.swift -- tool "icloud_sync": iCloud Drive -> server (ADR-0172)
// -----------------------------------------------------------------------------
// One rsync of iCloud Drive's local root to apple-connector@<server>:. over SSH.
// The server pins that account to the chosen target with rrsync (write-only),
// so the app writes relative to "." and never knows the server path.
//
// Optimised storage (measured 2026-12-08: 41 GB in iCloud, 28 MB local, 86 GB
// free): most files are dataless placeholders. rsync reading such a file makes
// macOS download it on the spot. To keep the Mac's SSD from filling up, every
// file rsync has sent is evicted again right away -- but only files that were
// NOT local before the run (the owner's own downloaded files stay). Below
// MIN_FREI free space the run stops; the next one continues (rsync is
// incremental).
//
// Never deletes anything: no --delete on the server (an iCloud that looks empty
// for a moment -- signed out, not yet synced -- must not wipe the copy), and
// nothing in iCloud. macOS ships openrsync: only options it knows are used
// (no --chmod; the server's default ACL sets the permissions).
// =============================================================================
import Foundation

struct ICloudSync: Werkzeug {
    let name = "icloud_sync"
    let titel = "iCloud Drive wird abgeglichen"

    private static let minFrei: Int64 = 20 * 1_000_000_000      // stop below 20 GB free on the Mac
    private static let vorlauf = 2                               // evict with a lag of 2 files (rsync may still read)

    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        guard let u = kontext.antwort.uebertragung, u.bereit else {
            throw ServerFehler(text: "Übertragung nicht bereit: Zielordner wählen und SSH-Schlüssel auf der Seite /mac freigeben")
        }
        let wurzel = Pfade.icloudDrive
        guard FileManager.default.fileExists(atPath: wurzel.path) else { throw ServerFehler(text: "iCloud Drive ist auf diesem Mac nicht eingerichtet") }
        let ausnahmen = kontext.antwort.icloud?.ausschliessen ?? []

        // --- 1. Inventory: logical sizes, which files are local already --------------
        await MainActor.run { lauf.aktuell = "Bestand aufnehmen …"; lauf.ziel = "Server · " + Einstellungen.serverHost }
        let bestand = Self.bestand(wurzel, ausnahmen: ausnahmen)
        await MainActor.run { lauf.dateienGesamt = bestand.groessen.count; lauf.bytesGesamt = bestand.summe }

        // --- 2. rsync, evicting behind it --------------------------------------------
        var ssh = "ssh -i \(Pfade.sshSchluessel.path) -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new"
        ssh += " -o ServerAliveInterval=30"
        var argumente = ["-rlt", "-v", "--exclude=.DS_Store", "--exclude=*.icloud", "-e", ssh]
        argumente += ausnahmen.map { "--exclude=/\($0)" }
        argumente += [wurzel.path + "/", "\(u.benutzer)@\(Einstellungen.serverHost):."]

        let warteschlange = Warteschlange()
        var platzFehlt = false
        let (code, fehler) = try await Prozess.ausfuehren("/usr/bin/rsync", argumente, verzeichnis: wurzel, zeile: { z in
            // openrsync -v prints the relative path of each file it sends
            let pfad = z.trimmingCharacters(in: .whitespaces)
            guard let groesse = bestand.groessen[pfad] else { return }
            warteschlange.hinzu(pfad)
            Task { @MainActor in
                lauf.dateienFertig += 1; lauf.bytesFertig += groesse; lauf.aktuell = (pfad as NSString).lastPathComponent
            }
            for alt in warteschlange.abholen(behalten: Self.vorlauf) where !bestand.lokalVorher.contains(alt) {
                try? FileManager.default.evictUbiquitousItem(at: wurzel.appendingPathComponent(alt))
            }
        }, abbrechen: {
            platzFehlt = Self.frei() < Self.minFrei
            return platzFehlt
        })

        // --- 3. Release whatever is still downloaded because of this run --------------
        for rest in warteschlange.abholen(behalten: 0) where !bestand.lokalVorher.contains(rest) {
            try? FileManager.default.evictUbiquitousItem(at: wurzel.appendingPathComponent(rest))
        }
        if platzFehlt { throw ServerFehler(text: "Abgebrochen: weniger als 20 GB frei auf dem Mac – der nächste Lauf macht weiter") }
        // rsync 23/24: some files vanished or could not be read (e.g. still downloading) -- partial, retried next run
        guard code == 0 || code == 23 || code == 24 else { throw ServerFehler(text: "rsync beendet mit \(code): \(fehler)") }

        let fertig = await MainActor.run { (lauf.dateienFertig, lauf.bytesFertig) }
        let text = "\(fertig.0) Dateien übertragen (\(Self.gb(fertig.1)) von \(Self.gb(bestand.summe)))"
            + (ausnahmen.isEmpty ? "" : ", ausgelassen: \(ausnahmen.joined(separator: ", "))")
            + (code == 0 ? "" : " – einige Dateien beim nächsten Lauf")
        Zustand.setzen("letzter_abgleich", ISO8601DateFormatter().string(from: Date()))
        Zustand.setzen("icloud_gb", Self.gb(bestand.summe))
        return text
    }

    // --- Helpers --------------------------------------------------------------------
    private struct Bestand { var groessen: [String: Int64] = [:]; var lokalVorher: Set<String> = []; var summe: Int64 = 0 }

    /// Logical size of every file (placeholders included) and which ones are already local.
    private static func bestand(_ wurzel: URL, ausnahmen: [String]) -> Bestand {
        var b = Bestand()
        let keys: [URLResourceKey] = [.fileSizeKey, .isRegularFileKey, .ubiquitousItemDownloadingStatusKey]
        guard let e = FileManager.default.enumerator(at: wurzel, includingPropertiesForKeys: keys) else { return b }
        let praefix = wurzel.standardizedFileURL.path + "/"
        for case let url as URL in e {
            let rel = String(url.standardizedFileURL.path.dropFirst(praefix.count))
            if ausnahmen.contains(where: { rel == $0 || rel.hasPrefix($0 + "/") }) { e.skipDescendants(); continue }
            guard let v = try? url.resourceValues(forKeys: Set(keys)), v.isRegularFile == true,
                  url.lastPathComponent != ".DS_Store" else { continue }
            let groesse = Int64(v.fileSize ?? 0)
            b.groessen[rel] = groesse; b.summe += groesse
            if v.ubiquitousItemDownloadingStatus == .current { b.lokalVorher.insert(rel) }
        }
        return b
    }

    private static func frei() -> Int64 {
        let v = try? Pfade.icloudDrive.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        return v?.volumeAvailableCapacityForImportantUsage ?? Int64.max
    }

    static func gb(_ bytes: Int64) -> String { String(format: "%.1f GB", Double(bytes) / 1e9).replacingOccurrences(of: ".", with: ",") }
}

/// Files rsync has sent, waiting to be evicted (filled from rsync's output thread).
final class Warteschlange: @unchecked Sendable {
    private var pfade: [String] = []
    private let lock = NSLock()
    func hinzu(_ p: String) { lock.lock(); pfade.append(p); lock.unlock() }
    /// Everything except the newest `behalten` entries.
    func abholen(behalten: Int) -> [String] {
        lock.lock(); defer { lock.unlock() }
        guard pfade.count > behalten else { return [] }
        let raus = Array(pfade.prefix(pfade.count - behalten))
        pfade.removeFirst(raus.count)
        return raus
    }
}
