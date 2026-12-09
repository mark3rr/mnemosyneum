// =============================================================================
// ICloudSync.swift -- tool "icloud_sync": iCloud Drive -> server (ADR-0172)
// -----------------------------------------------------------------------------
// rsync over SSH to apple-connector@<server>:. -- the server pins that account
// to the chosen target with rrsync (write-only), so the app writes relative to
// "." and never knows the server path.
//
// Optimised storage (measured 2026-12-08: 41 GB in iCloud, 28 MB local, 86 GB
// free): most files are dataless placeholders. Letting rsync read them directly
// failed on the video copy ("mmap: Operation timed out" on a cloud-only .m4v,
// whole run aborted with code 12). So the work goes in BATCHES:
//   1. take the next files up to BATCH_BYTES / BATCH_FILES,
//   2. ask macOS to download the cloud-only ones and wait until all are local,
//   3. rsync exactly this batch (--include per file, --exclude everything else;
//      rrsync refuses --files-from, simple filters pass),
//   4. evict the files this run downloaded (the owner's own local files stay).
//      Downloads are listed in Application Support (icloud-geladen.json), so files
//      fetched by an aborted run are evicted later too; the end of every run evicts
//      whatever on that list is local.
// Before each batch: at least MIN_FREI must stay free on the Mac, else the run
// stops and the next one continues (rsync skips what arrived). One SSH
// connection is reused for all batches (ControlMaster).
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

    private static let batchBytes: Int64 = 5 * 1_000_000_000      // contract: at most ~5 GB downloaded at once
    private static let batchDateien = 400                         // keeps the rsync command line short
    private static let minFrei: Int64 = 20 * 1_000_000_000        // never below 20 GB free on the Mac
    private static let mindestRate: Double = 1_000_000            // bytes/s assumed for the download timeout

    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        guard let u = kontext.antwort.uebertragung, u.bereit else {
            throw ServerFehler(text: "Übertragung nicht bereit: Zielordner wählen und SSH-Schlüssel auf der Seite /mac freigeben")
        }
        let wurzel = Pfade.icloudDrive
        guard FileManager.default.fileExists(atPath: wurzel.path) else { throw ServerFehler(text: "iCloud Drive ist auf diesem Mac nicht eingerichtet") }
        let ausnahmen = kontext.antwort.icloud?.ausschliessen ?? []

        // --- Inventory -----------------------------------------------------------------
        await MainActor.run { lauf.aktuell = "Bestand aufnehmen …"; lauf.ziel = "Server · " + Einstellungen.serverHost }
        let dateien = Self.bestand(wurzel, ausnahmen: ausnahmen)
        let summe = dateien.reduce(Int64(0)) { $0 + $1.groesse }
        await MainActor.run { lauf.dateienGesamt = dateien.count; lauf.bytesGesamt = summe }

        // Short on purpose: a Unix socket path may have at most 104 characters on macOS,
        // and ssh appends a random suffix. The per-user temporary folder
        // (/var/folders/...) was too long -- the first real run failed there (2026-12-08).
        let steuerung = "/tmp/mnemo-ssh-%C"
        let ssh = "ssh -i \(Pfade.sshSchluessel.path) -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new"
            + " -o ServerAliveInterval=30 -o ControlMaster=auto -o ControlPath=\(steuerung) -o ControlPersist=120"
        var teilweise = false

        // Files this app downloaded itself, kept across runs and restarts. Without it a
        // file fetched by an aborted run looked like one of the owner's own local files
        // on the next run and was never evicted again (~350 MB stuck on 2026-12-08).
        var geladen = Geladen.laden()

        // --- Batches -------------------------------------------------------------------
        let portionen = Self.portionen(dateien)
        do {
            for (nr, batch) in portionen.enumerated() {
                try Task.checkCancellation()
                let batchGroesse = batch.reduce(Int64(0)) { $0 + ($1.lokal ? 0 : $1.groesse) }
                guard Self.frei() - batchGroesse > Self.minFrei else {
                    throw ServerFehler(text: "Abgebrochen: weniger als 20 GB frei auf dem Mac – der nächste Lauf macht weiter")
                }
                // Record before downloading, so an abort in the middle still knows them.
                geladen.pfade.formUnion(batch.filter { !$0.lokal }.map(\.pfad))
                geladen.speichern()
                let fehlt = try await Self.herunterladen(batch, wurzel: wurzel, lauf: lauf, teil: (nr + 1, portionen.count))
                if !fehlt.isEmpty { teilweise = true }
                // Still cloud-only after the wait: left out of this batch -- reading them
                // would make rsync time out and abort (the video copy, 2026-12-08).
                let senden = batch.filter { !fehlt.contains($0.pfad) }

                if senden.isEmpty { continue }                            // nothing local yet: next run
                // Filters instead of a file list (rrsync refuses --files-from): include the
                // batch's files and exactly their parent folders, exclude everything else.
                // "--include=*/" (descend everywhere) created the whole empty folder tree on
                // the server, and -m against that is refused by rrsync (openrsync sends
                // --prune-empty-dirs, not in rrsync's list) -- both found 2026-12-08.
                var argumente = ["-rlt", "--exclude=.DS_Store", "--exclude=*.icloud", "-e", ssh]
                argumente += ausnahmen.map { "--exclude=/" + Self.maskieren($0) + "/" }
                argumente += Self.elternordner(senden.map(\.pfad)).map { "--include=/" + Self.maskieren($0) + "/" }
                argumente += senden.map { "--include=/" + Self.maskieren($0.pfad) }
                argumente += ["--exclude=*"]
                argumente += [wurzel.path + "/", "\(u.benutzer)@\(Einstellungen.serverHost):."]
                let (code, fehler) = try await Prozess.ausfuehren("/usr/bin/rsync", argumente, verzeichnis: wurzel)

                // Evict what THIS run sent -- also after a failed batch, to free the space.
                // Only files rsync actually copied: files still downloading (left in `fehlt`)
                // are not touched; the next run takes them and evicts them then. Evicting a
                // file mid-download blocked the agent for minutes (2026-12-08).
                // "Downloaded by this app" includes files left local by an earlier, aborted run.
                for d in senden where !d.lokal || geladen.pfade.contains(d.pfad) {
                    let url = wurzel.appendingPathComponent(d.pfad)
                    await Self.auslagern(url)
                    if !Self.istLokal(url) { geladen.pfade.remove(d.pfad) }
                }
                geladen.speichern()
                // 23/24: some files vanished or could not be read -- continue, retried next run
                guard code == 0 || code == 23 || code == 24 else { throw ServerFehler(text: "rsync beendet mit \(code): \(fehler)") }
                if code != 0 { teilweise = true }
                await MainActor.run {
                    lauf.dateienFertig += batch.count
                    lauf.bytesFertig += batch.reduce(Int64(0)) { $0 + $1.groesse }   // left-out files count as handled for this run
                    lauf.ladeBytes = 0                                                // now counted above, not as "loaded from iCloud"
                    lauf.aktuell = (batch.last?.pfad ?? "") as String
                }
            }
        } catch {
            // Also after a failed or cancelled run: free what this app left local.
            await Self.aufraeumen(&geladen, wurzel: wurzel)
            throw error
        }
        await Self.aufraeumen(&geladen, wurzel: wurzel)

        Zustand.setzen("letzter_abgleich", ISO8601DateFormatter().string(from: Date()))
        Zustand.setzen("icloud_gb", Self.gb(summe))
        return "\(dateien.count) Dateien abgeglichen (\(Self.gb(summe)))"
            + (ausnahmen.isEmpty ? "" : ", ausgelassen: \(ausnahmen.joined(separator: ", "))")
            + (teilweise ? " – einige Dateien folgen beim nächsten Lauf" : "")
    }

    // --- Helpers --------------------------------------------------------------------
    private struct Datei { let pfad: String; let groesse: Int64; let lokal: Bool }

    /// Relative paths of files this app asked iCloud to download (Application Support,
    /// survives restarts). Entries leave the list once the file is cloud-only again or gone.
    private struct Geladen: Codable {
        var pfade: Set<String> = []
        static let datei = Pfade.appOrdner.appendingPathComponent("icloud-geladen.json")
        static func laden() -> Geladen {
            (try? JSONDecoder().decode(Geladen.self, from: Data(contentsOf: datei))) ?? Geladen()
        }
        func speichern() { try? JSONEncoder().encode(self).write(to: Self.datei, options: .atomic) }
    }

    /// Bytes of the file actually on disk (grows while iCloud downloads it; 0 for a placeholder).
    private static func aufPlatte(_ url: URL) -> Int64 {
        let frisch = URL(fileURLWithPath: url.path)
        return Int64((try? frisch.resourceValues(forKeys: [.totalFileAllocatedSizeKey]))?.totalFileAllocatedSize ?? 0)
    }

    /// Asks iCloud again for files that are not arriving: `brctl download` per file on
    /// a background queue (fire and forget, so the wait loop and the reports go on).
    /// Repeated `brctl download` got the stuck video files moving (2026-12-08).
    private static func erneutAnfordern(_ urls: [URL]) {
        DispatchQueue.global(qos: .utility).async {
            for url in urls {
                guard FileManager.default.isExecutableFile(atPath: "/usr/bin/brctl") else {
                    try? FileManager.default.startDownloadingUbiquitousItem(at: url)
                    continue
                }
                let prozess = Process()
                prozess.executableURL = URL(fileURLWithPath: "/usr/bin/brctl")
                prozess.arguments = ["download", url.path]
                prozess.standardOutput = FileHandle.nullDevice
                prozess.standardError = FileHandle.nullDevice
                try? prozess.run()
                prozess.waitUntilExit()
            }
        }
    }

    /// Whether the file is fully downloaded right now (a fresh URL: values are cached per URL object).
    private static func istLokal(_ url: URL) -> Bool {
        let frisch = URL(fileURLWithPath: url.path)
        return (try? frisch.resourceValues(forKeys: [.ubiquitousItemDownloadingStatusKey]))?.ubiquitousItemDownloadingStatus == .current
    }

    /// End of every run: evict each listed file that is local now (e.g. a download that
    /// finished after its batch gave up waiting), and forget files that are gone. Files
    /// still downloading stay listed and are evicted by a later run.
    private static func aufraeumen(_ geladen: inout Geladen, wurzel: URL) async {
        for pfad in geladen.pfade {
            let url = wurzel.appendingPathComponent(pfad)
            guard FileManager.default.fileExists(atPath: url.path) else { geladen.pfade.remove(pfad); continue }
            guard istLokal(url) else { continue }
            await auslagern(url)
            if !istLokal(url) { geladen.pfade.remove(pfad) }
        }
        geladen.speichern()
    }

    /// Every file (placeholders included) with its logical size and whether it is local now.
    private static func bestand(_ wurzel: URL, ausnahmen: [String]) -> [Datei] {
        var liste: [Datei] = []
        let keys: [URLResourceKey] = [.fileSizeKey, .isRegularFileKey, .ubiquitousItemDownloadingStatusKey]
        guard let e = FileManager.default.enumerator(at: wurzel, includingPropertiesForKeys: keys) else { return liste }
        let praefix = wurzel.standardizedFileURL.path + "/"
        for case let url as URL in e {
            let rel = String(url.standardizedFileURL.path.dropFirst(praefix.count))
            if ausnahmen.contains(where: { rel == $0 || rel.hasPrefix($0 + "/") }) { e.skipDescendants(); continue }
            guard let v = try? url.resourceValues(forKeys: Set(keys)), v.isRegularFile == true,
                  url.lastPathComponent != ".DS_Store" else { continue }
            liste.append(Datei(pfad: rel, groesse: Int64(v.fileSize ?? 0), lokal: v.ubiquitousItemDownloadingStatus == .current))
        }
        return liste
    }

    /// Consecutive slices of at most batchBytes (to download) and batchDateien files.
    private static func portionen(_ dateien: [Datei]) -> [[Datei]] {
        var alle: [[Datei]] = [], jetzt: [Datei] = [], bytes: Int64 = 0
        for d in dateien {
            let neu = d.lokal ? 0 : d.groesse
            if !jetzt.isEmpty && (bytes + neu > batchBytes || jetzt.count >= batchDateien) {
                alle.append(jetzt); jetzt = []; bytes = 0
            }
            jetzt.append(d); bytes += neu
        }
        if !jetzt.isEmpty { alle.append(jetzt) }
        return alle
    }

    /// Start the downloads of the cloud-only files and wait until all are local.
    /// Returns the paths still not local when the time ran out or nothing arrived for
    /// 5 minutes (left out of the batch; the next run tries again). After a minute
    /// without progress the open files are requested again.
    /// While waiting, the run window shows how much of the batch has arrived and
    /// which batch it is ("Portion 2/17 · 1,2 GB von 3,4 GB aus iCloud"); the rest
    /// of the run is still estimated from the byte counts.
    private static func herunterladen(_ batch: [Datei], wurzel: URL, lauf: Lauf, teil: (nr: Int, von: Int)) async throws -> Set<String> {
        let fehlend = batch.filter { !$0.lokal }
        guard !fehlend.isEmpty else { return [] }
        for d in fehlend { try? FileManager.default.startDownloadingUbiquitousItem(at: wurzel.appendingPathComponent(d.pfad)) }
        let gesamt = fehlend.reduce(Int64(0)) { $0 + $1.groesse }
        let bis = Date().addingTimeInterval(max(600, Double(gesamt) / mindestRate))
        var offen = fehlend
        // Stall handling (2026-12-08: iCloud silently dropped a batch's downloads and
        // the run waited out the full time limit with nothing arriving). Progress is
        // measured in bytes on disk, so one large file that is still coming counts.
        var letzterStand: Int64 = -1
        var letzterFortschritt = Date()
        var letzterAnstoss = Date()
        while Date() < bis {
            try Task.checkCancellation()
            offen = offen.filter { d in
                // A fresh URL each time: resource values are cached per URL object.
                let url = URL(fileURLWithPath: wurzel.appendingPathComponent(d.pfad).path)
                return (try? url.resourceValues(forKeys: [.ubiquitousItemDownloadingStatusKey]))?.ubiquitousItemDownloadingStatus != .current
            }
            let geladen = fehlend.filter { d in !offen.contains { $0.pfad == d.pfad } }.reduce(Int64(0)) { $0 + $1.groesse }
            await MainActor.run {
                lauf.ladeBytes = geladen
                lauf.aktuell = "Portion \(teil.nr)/\(teil.von) · \(gb(geladen)) von \(gb(gesamt)) aus iCloud"
            }
            if offen.isEmpty { return [] }

            let stand = geladen + offen.reduce(Int64(0)) { $0 + Self.aufPlatte(wurzel.appendingPathComponent($1.pfad)) }
            if stand > letzterStand { letzterStand = stand; letzterFortschritt = Date() }
            let still = Date().timeIntervalSince(letzterFortschritt)
            // Nothing for 5 minutes: finish the batch with what is local; the rest
            // stays listed and comes with a later run.
            if still > 300 { break }
            // Nothing for a minute: ask iCloud again, through brctl like the eviction
            // (the Foundation call may not reach iCloud without the container entitlement).
            if still > 60 && Date().timeIntervalSince(letzterAnstoss) > 60 {
                letzterAnstoss = Date()
                Self.erneutAnfordern(offen.map { wurzel.appendingPathComponent($0.pfad) })
            }
            try await Task.sleep(nanoseconds: 2_000_000_000)
        }
        return Set(offen.map(\.pfad))
    }

    /// Frees the local copy of one file, with a time limit. evictUbiquitousItem waits
    /// for iCloud's answer and can block for minutes; it runs on a background queue
    /// so the agent's report loop keeps going. After 30 s the wait ends and the call
    /// is left to finish on its own; the file is then evicted by a later run.
    private static func auslagern(_ url: URL) async {
        await withCheckedContinuation { (weiter: CheckedContinuation<Void, Never>) in
            let einmal = Einmal(weiter)
            DispatchQueue.global(qos: .utility).async {
                Self.brctlAuslagern(url)
                einmal.ausloesen()
            }
            DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + 30) { einmal.ausloesen() }
        }
    }

    /// Eviction through `brctl evict`, the command-line form of the same iCloud action.
    /// FileManager.evictUbiquitousItem never returned when called from the app (the
    /// unsandboxed app has no iCloud container entitlement; 2026-12-08 sample and a
    /// test with brctl, 0.7 s per file). Falls back to FileManager if brctl is missing.
    private static func brctlAuslagern(_ url: URL) {
        guard FileManager.default.isExecutableFile(atPath: "/usr/bin/brctl") else {
            try? FileManager.default.evictUbiquitousItem(at: url)
            return
        }
        let prozess = Process()
        prozess.executableURL = URL(fileURLWithPath: "/usr/bin/brctl")
        prozess.arguments = ["evict", url.path]
        prozess.standardOutput = FileHandle.nullDevice
        prozess.standardError = FileHandle.nullDevice
        do {
            try prozess.run()
            prozess.waitUntilExit()
        } catch {
            // Not evicted: the file stays local and is retried on a later run.
        }
    }

    /// Resumes a continuation at most once, whichever of the two callers gets there first.
    private final class Einmal: @unchecked Sendable {
        private let schutz = NSLock()
        private var weiter: CheckedContinuation<Void, Never>?
        init(_ weiter: CheckedContinuation<Void, Never>) { self.weiter = weiter }
        func ausloesen() {
            schutz.lock()
            let wartend = weiter
            weiter = nil
            schutz.unlock()
            wartend?.resume()
        }
    }

    /// All parent folders of the given relative paths, shortest first ("a", "a/b").
    private static func elternordner(_ pfade: [String]) -> [String] {
        var ordner = Set<String>()
        for p in pfade {
            var teile = p.split(separator: "/").dropLast()
            while !teile.isEmpty { ordner.insert(teile.joined(separator: "/")); teile = teile.dropLast() }
        }
        return ordner.sorted { $0.count < $1.count }
    }

    /// rsync filter patterns treat * ? [ and \ specially -- escape them in file names.
    private static func maskieren(_ pfad: String) -> String {
        var aus = ""
        for c in pfad { if "*?[\\".contains(c) { aus.append("\\") }; aus.append(c) }
        return aus
    }

    private static func frei() -> Int64 {
        let v = try? Pfade.icloudDrive.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        return v?.volumeAvailableCapacityForImportantUsage ?? Int64.max
    }

    static func gb(_ bytes: Int64) -> String { String(format: "%.1f GB", Double(bytes) / 1e9).replacingOccurrences(of: ".", with: ",") }
}
