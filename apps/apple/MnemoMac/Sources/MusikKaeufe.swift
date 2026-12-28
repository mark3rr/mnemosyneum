// =============================================================================
// MusikKaeufe.swift -- songs bought in the iTunes Store -> own collection (ADR-0224)
// -----------------------------------------------------------------------------
// The server queues a Mac job "musik_kaeufe" without parameters. This tool sends the list of
// purchases, fetches the at most 20 songs the server asks for and hands over their files.
//
// Safety: only tracks whose cloud status is "purchased", never music from the subscription.
// Nothing in the Music library is changed or deleted, nothing is played, and no copy
// protection is removed: a protected local file is reported and stays where it is.
// Titles go only to the owner's own server, the job result carries nothing but numbers.
// macOS asks once whether Mnemosyneum may control "Musik"; the owner answers that prompt.
// =============================================================================
import AppKit
import Foundation

/// One purchase as it is reported.
struct Kauf: Equatable {
    let id: String
    let titel: String
    let kuenstler: String
    let album: String
    let dauer: Double
    let nr: Int
    let cd: Int

    var json: [String: Any] {
        ["id": id, "titel": titel, "kuenstler": kuenstler, "album": album, "dauer": dauer, "nr": nr, "cd": cd]
    }
}

struct MusikKaeufeWerkzeug: Werkzeug {
    let name = "musik_kaeufe"
    let titel = "Gekaufte Musik holen"

    static let mindestensFrei: Int64 = 20_000_000_000
    static let proPaket = 20                        // the server names no more, this only makes sure
    static let ladeZeit: TimeInterval = 300         // for one song

    // Songs only: bought albums also bring videos and PDF booklets.
    // One event per property for all purchases. The ids are read again at the end: if the library
    // changed in between, the lists could belong to different songs.
    static let skript = """
    -- Music answers nothing about its library while it waits for a person (first start, sign-in,
    -- locked screen). Asked briefly first, because a waiting script stops the whole app.
    on bereit()
        with timeout of 15 seconds
            tell application "Music" to return (count of playlists) as text
        end timeout
    end bereit

    on kaeufe()
        with timeout of 300 seconds
            tell application "Music"
                set auswahl to a reference to (every track of library playlist 1 whose cloud status is purchased and media kind is song and kind does not contain "PDF")
                set kennungen to persistent ID of auswahl
                if (count of kennungen) is 0 then return {}
                set ergebnis to {kennungen, name of auswahl, artist of auswahl, album of auswahl, duration of auswahl, track number of auswahl, disc number of auswahl}
                if (persistent ID of auswahl) is not equal to kennungen then error "Mediathek in Bewegung" number 9003
                return ergebnis
            end tell
        end timeout
    end kaeufe

    on ort(kennung)
        with timeout of 60 seconds
            tell application "Music"
                set treffer to (every file track of library playlist 1 whose persistent ID is kennung)
                if (count of treffer) is 0 then return ""
                set o to location of item 1 of treffer
                if o is missing value then return ""
                return POSIX path of o
            end tell
        end timeout
    end ort

    on laden(kennung)
        with timeout of 60 seconds
            tell application "Music"
                set treffer to (every track of library playlist 1 whose persistent ID is kennung and cloud status is purchased)
                if (count of treffer) is 0 then error "nicht in der Mediathek" number 9004
                download item 1 of treffer
            end tell
        end timeout
    end laden
    """

    struct Zaehler { var importiert = 0, vorhanden = 0, geschuetzt = 0, fehler = 0 }

    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String {
        try Self.platzPruefen()
        await MainActor.run { lauf.aktuell = "Lese Käufe aus Musik …" }
        try await Self.musikStarten()
        try await Self.bereitPruefen()
        let kaeufe = try Self.auswerten(try await Self.rufen("kaeufe", []))
        var zaehler = Zaehler()
        do {
            let laden = try await ServerAPI.musikListe(kaeufe.map(\.json)).prefix(Self.proPaket)
            // Only what was read as a purchase a moment ago, whatever the server asks for.
            let bekannt = Set(kaeufe.map(\.id))
            let paket = laden.filter(bekannt.contains)
            await MainActor.run { lauf.dateienGesamt = paket.count }
            for (i, id) in paket.enumerated() {
                try Task.checkCancellation()
                try Self.platzPruefen()
                await MainActor.run { lauf.aktuell = "Hole Lied \(i + 1) von \(paket.count) …" }
                try await Self.uebergeben(id, &zaehler)
                await MainActor.run { lauf.dateienFertig = i + 1 }
            }
        } catch let f as ServerFehler where f.code == 409 {
            return Self.zusammenfassung(kaeufe.count, zaehler) + ", auf der Seite ausgeschaltet"
        }
        return Self.zusammenfassung(kaeufe.count, zaehler)
    }

    /// Fetches one song and hands it over. Problems with this song are reported to the server and
    /// counted; only problems with the server itself end the package.
    private static func uebergeben(_ id: String, _ z: inout Zaehler) async throws {
        let datei: URL
        do {
            datei = try await holen(id)
        } catch let f as LiedFehler {
            z.fehler += 1
            return try await ServerAPI.musikFehler(id, grund: f.rawValue)
        }
        guard !geschuetzt(datei) else {
            z.geschuetzt += 1
            return try await ServerAPI.musikFehler(id, grund: "lokal_geschuetzt")
        }
        switch try await ServerAPI.musikDatei(id, datei) {
        case "importiert": z.importiert += 1
        case "vorhanden": z.vorhanden += 1
        case "geschuetzt": z.geschuetzt += 1
        default: z.fehler += 1
        }
    }

    /// Reasons the server tries again (three times at most).
    enum LiedFehler: String, Error { case laden = "laden_fehlgeschlagen", zeit = "zeitueberschreitung" }

    /// The local file, downloaded first if it is not there yet.
    private static func holen(_ id: String) async throws -> URL {
        if let da = try await ort(id) { return da }
        do { _ = try await rufen("laden", [id]) } catch let f as NotizWerkzeug.Fehler {
            if f.nummer == -1743 || f.nummer == -600 { throw f }      // no permission, Music has quit
            throw LiedFehler.laden
        }
        let ende = Date().addingTimeInterval(ladeZeit)
        var letzte: Int64 = -1
        while Date() < ende {
            try await Task.sleep(nanoseconds: 3_000_000_000)
            guard let datei = try await ort(id) else { continue }
            // Complete when it stopped growing.
            let groesse = (try? FileManager.default.attributesOfItem(atPath: datei.path)[.size] as? Int64) ?? 0
            if groesse > 0 && groesse == letzte { return datei }
            letzte = groesse
        }
        throw LiedFehler.zeit
    }

    private static func ort(_ id: String) async throws -> URL? {
        let pfad = try await rufen("ort", [id]).stringValue ?? ""
        return pfad.isEmpty || !FileManager.default.fileExists(atPath: pfad) ? nil : URL(fileURLWithPath: pfad)
    }

    @MainActor
    private static func rufen(_ handler: String, _ argumente: [String]) throws -> NSAppleEventDescriptor {
        try NotizWerkzeug.aufrufen(skript, handler, argumente, app: "Musik")
    }

    /// Opens Music hidden and without taking the focus. A running Music stays as it is.
    @MainActor
    private static func musikStarten() async throws {
        let kennung = "com.apple.Music"
        guard NSRunningApplication.runningApplications(withBundleIdentifier: kennung).isEmpty else { return }
        guard let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: kennung) else {
            throw NotizWerkzeug.Fehler("Die App Musik fehlt")
        }
        let art = NSWorkspace.OpenConfiguration()
        art.activates = false
        art.hides = true
        art.addsToRecentItems = false
        _ = try await NSWorkspace.shared.openApplication(at: app, configuration: art)
        try await Task.sleep(nanoseconds: 5_000_000_000)
    }

    private static func bereitPruefen() async throws {
        // macOS asks the owner here. Off the main thread: until the answer the app keeps working.
        let status = await Task.detached { () -> OSStatus in
            let ziel = NSAppleEventDescriptor(bundleIdentifier: "com.apple.Music")
            return AEDeterminePermissionToAutomateTarget(ziel.aeDesc, typeWildCard, typeWildCard, true)
        }.value
        guard status == noErr else {
            throw NotizWerkzeug.Fehler(status == OSStatus(errAEEventNotPermitted)
                ? "keine Berechtigung, Musik zu steuern (Systemeinstellungen → Datenschutz & Sicherheit → Automation → Mnemosyneum → Musik)"
                : "Musik ist nicht erreichbar (\(status))")
        }
        do { _ = try await rufen("bereit", []) } catch let f as NotizWerkzeug.Fehler where f.nummer == -1712 {
            throw NotizWerkzeug.Fehler("Musik gibt die Mediathek nicht frei – Mac entsperren, Musik öffnen und bestätigen, was dort erscheint")
        }
    }

    static func platzPruefen(_ frei: Int64? = nil) throws {
        let wert = try frei ?? Int64(FileManager.default.homeDirectoryForCurrentUser
            .resourceValues(forKeys: [.volumeAvailableCapacityKey]).volumeAvailableCapacity ?? 0)
        guard wert >= mindestensFrei else {
            throw NotizWerkzeug.Fehler("zu wenig Platz auf dem Mac (\(wert / 1_000_000_000) GB frei, 20 GB müssen bleiben)")
        }
    }

    static func geschuetzt(_ datei: URL) -> Bool { datei.pathExtension.lowercased() == "m4p" }

    /// {{ids}, {names}, {artists}, {albums}, {seconds}, {track numbers}, {disc numbers}} -> Swift values.
    static func auswerten(_ d: NSAppleEventDescriptor) throws -> [Kauf] {
        guard d.numberOfItems > 0 else { return [] }
        let spalten = (1...7).compactMap { d.atIndex($0) }
        guard d.numberOfItems == 7, spalten.count == 7,
              Set(spalten.map(\.numberOfItems)).count == 1 else {
            throw NotizWerkzeug.Fehler("Antwort von Musik unlesbar")
        }
        guard spalten[0].numberOfItems > 0 else { return [] }
        return (1...spalten[0].numberOfItems).compactMap { i in
            guard let id = spalten[0].atIndex(i)?.stringValue, !id.isEmpty else { return nil }
            func text(_ s: Int) -> String { spalten[s].atIndex(i)?.stringValue ?? "" }
            func zahl(_ s: Int) -> Int { Int(spalten[s].atIndex(i)?.int32Value ?? 0) }
            return Kauf(id: id, titel: text(1), kuenstler: text(2), album: text(3),
                        dauer: spalten[4].atIndex(i)?.doubleValue ?? 0, nr: zahl(5), cd: zahl(6))
        }
    }

    static func zusammenfassung(_ kaeufe: Int, _ z: Zaehler) -> String {
        "\(kaeufe) Käufe gelesen, \(z.importiert) übernommen, \(z.vorhanden) schon vorhanden, "
            + "\(z.geschuetzt) geschützt, \(z.fehler) nicht geladen"
    }
}
