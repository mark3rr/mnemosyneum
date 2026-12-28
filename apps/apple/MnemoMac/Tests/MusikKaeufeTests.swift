// Offline check for the tool "musik_kaeufe" (ADR-0224). It never talks to Music: a small
// AppleScript returns the same structure. From MnemoMac:
//   swiftc Sources/Notiz.swift Sources/MusikKaeufe.swift Tests/MusikKaeufeTests.swift -o /tmp/t && /tmp/t
import Foundation

// The few types of the app that the source files need.
struct Auftrag { let parameter: [String: String]? }
struct WerkzeugKontext { let auftrag: Auftrag }
final class Lauf { var aktuell = "", dateienGesamt = 0, dateienFertig = 0 }
protocol Werkzeug {
    var name: String { get }
    var titel: String { get }
    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String
}
struct ServerFehler: Error { var code = 0 }
enum RezepteLesenWerkzeug { static let ordner = "Rezepte" }
enum ServerAPI {
    static func musikListe(_ lieder: [[String: Any]]) async throws -> [String] { [] }
    static func musikDatei(_ id: String, _ datei: URL) async throws -> String { "" }
    static func musikFehler(_ id: String, grund: String) async throws {}
}

@main
struct MusikKaeufeTests {
    @MainActor static func main() throws {
        let probe = """
        on kaeufe()
            return {{"A1", "B2"}, {"Lied „eins“", "Zwei"}, {"Björk", ""}, {"Album", ""}, {201.5, 60}, {3, 0}, {1, 0}}
        end kaeufe
        on leer()
            return {}
        end leer
        on schief()
            return {{"A1"}, {}, {}, {}, {}, {}, {}}
        end schief
        on verboten()
            error "nein" number -1743
        end verboten
        """
        func ruf(_ h: String) throws -> NSAppleEventDescriptor { try NotizWerkzeug.aufrufen(probe, h, [], app: "Musik") }
        let k = try MusikKaeufeWerkzeug.auswerten(try ruf("kaeufe"))
        precondition(k == [Kauf(id: "A1", titel: "Lied „eins“", kuenstler: "Björk", album: "Album", dauer: 201.5, nr: 3, cd: 1),
                           Kauf(id: "B2", titel: "Zwei", kuenstler: "", album: "", dauer: 60, nr: 0, cd: 0)])
        precondition(JSONSerialization.isValidJSONObject(k.map(\.json)))
        let leer = try MusikKaeufeWerkzeug.auswerten(try ruf("leer"))
        precondition(leer.isEmpty)
        do { _ = try MusikKaeufeWerkzeug.auswerten(try ruf("schief")); preconditionFailure("uneven lists accepted") } catch {}
        do { _ = try ruf("verboten"); preconditionFailure("no error") } catch let f as NotizWerkzeug.Fehler {
            precondition(f.nummer == -1743 && f.errorDescription!.contains("Musik") && !f.errorDescription!.contains("Notizen"))
        }
        // The real script has to compile against the Music app's dictionary (it is not run).
        var fehler: NSDictionary?
        precondition(NSAppleScript(source: MusikKaeufeWerkzeug.skript)!.compileAndReturnError(&fehler), "\(fehler ?? [:])")
        precondition(MusikKaeufeWerkzeug.geschuetzt(URL(fileURLWithPath: "/x/Lied.M4P")))
        precondition(!MusikKaeufeWerkzeug.geschuetzt(URL(fileURLWithPath: "/x/Lied.m4a")))
        try MusikKaeufeWerkzeug.platzPruefen(20_000_000_000)
        do { try MusikKaeufeWerkzeug.platzPruefen(19_999_999_999); preconditionFailure("too little space accepted") } catch {}
        print("ok")
    }
}
