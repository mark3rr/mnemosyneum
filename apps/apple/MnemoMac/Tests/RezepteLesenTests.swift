// Offline check for the tools "rezepte_lesen" and "notiz" (ADR-0206). It never talks to
// Notes: small AppleScripts return the same structure. From MnemoMac:
//   swiftc Sources/Notiz.swift Sources/RezepteLesen.swift Tests/RezepteLesenTests.swift -o /tmp/t && /tmp/t
import Foundation

// The few types of the app that the two source files need.
struct Auftrag { let parameter: [String: String]? }
struct WerkzeugKontext { let auftrag: Auftrag }
final class Lauf { var aktuell = "" }
protocol Werkzeug {
    var name: String { get }
    var titel: String { get }
    func ausfuehren(_ kontext: WerkzeugKontext, _ lauf: Lauf) async throws -> String
}
enum ServerAPI {
    static func rezepteMelden(ordner: String, notizen: [[String: Any]]) async throws {}
}

@main
struct RezepteLesenTests {
    @MainActor static func main() async throws {
        let probe = """
        on lesen(ordner)
            set d to current date
            return {{{"id-1", "Tiramisù", "Tiramisù" & linefeed & "4 Eier, 500 g Mascarpone „frisch“", d}, {"id-2", ordner, "", d}}, 3}
        end lesen
        on leer(ordner)
            return {{}, 0}
        end leer
        on fehlt(ordner)
            error "Ordner fehlt" number 9002
        end fehlt
        """
        // Handler call with an argument, umlauts, line breaks, dates and the locked count.
        let (notizen, gesperrt) = RezepteLesenWerkzeug.auswerten(try NotizWerkzeug.aufrufen(probe, "lesen", ["Süß\" & \"es"]))
        precondition(notizen.count == 2 && gesperrt == 3)
        precondition(notizen[0].titel == "Tiramisù" && notizen[0].text.contains("\n4 Eier, 500 g Mascarpone „frisch“"))
        precondition(notizen[1].titel == "Süß\" & \"es")          // an argument stays text
        precondition(abs(notizen[0].geaendert!.timeIntervalSinceNow) < 60)
        precondition(JSONSerialization.isValidJSONObject(notizen.map(\.json)))

        let leer = RezepteLesenWerkzeug.auswerten(try NotizWerkzeug.aufrufen(probe, "leer", ["x"]))
        precondition(leer.notizen.isEmpty && leer.gesperrt == 0)

        do { _ = try NotizWerkzeug.aufrufen(probe, "fehlt", ["x"]); preconditionFailure("no error") }
        catch { precondition(error.localizedDescription.contains("gibt es in Notizen nicht")) }

        // Limits: empty notes out, newest first, long texts cut.
        let viele = (0..<700).map { RezeptNotiz(id: "\($0)", titel: "R\($0)", text: String(repeating: "x", count: 30_000), geaendert: Date(timeIntervalSince1970: Double($0))) }
        let kurz = RezepteLesenWerkzeug.begrenzen(viele + [RezeptNotiz(id: "leer", titel: "", text: " \n", geaendert: Date())])
        precondition(kurz.count == 500 && kurz[0].id == "699" && kurz[0].text.count == 20_000)

        precondition(RezepteLesenWerkzeug.zusammenfassung(1, von: 1, gesperrt: 0) == "1 Rezept gelesen")
        precondition(RezepteLesenWerkzeug.zusammenfassung(12, von: 14, gesperrt: 1) == "12 Rezepte gelesen, 2 leere oder überzählige ausgelassen, 1 gesperrte übersprungen")

        // Both real scripts must compile. Compiling sends no event to Notes.
        for quelle in [RezepteLesenWerkzeug.skript, NotizWerkzeug.skript] {
            var fehler: NSDictionary?
            precondition(NSAppleScript(source: quelle)!.compileAndReturnError(&fehler), "\(fehler ?? [:])")
        }
        precondition(!RezepteLesenWerkzeug.skript.contains("make new") && !RezepteLesenWerkzeug.skript.contains("delete"))

        // Folders: two for creating, one of them for reading. No name, another name, another
        // spelling or a path is refused. The jobs carry no content on purpose: a tool that
        // let the folder pass stops at the empty note and never reaches Notes.
        precondition(RezepteLesenWerkzeug.ordner == "Rezepte")
        for (ordner, erwartet) in [("Rezepte", "leere Notiz"), ("Mnemo", "leere Notiz"), (nil, "kein Ordner"), (" ", "kein Ordner"),
                                   ("Notizen", "nur die Ordner „Rezepte“ und „Mnemo“"), ("mnemo", "nur die Ordner"), ("Mnemo/Privat", "nur die Ordner")] {
            let auftrag = Auftrag(parameter: ordner.map { ["ordner": $0] })
            do { _ = try await NotizWerkzeug().ausfuehren(WerkzeugKontext(auftrag: auftrag), Lauf()); preconditionFailure("no error") }
            catch { precondition(error.localizedDescription.hasPrefix(erwartet), "\(ordner ?? "nil"): \(error.localizedDescription)") }
        }
        print("Notes tool checks passed")
    }
}
