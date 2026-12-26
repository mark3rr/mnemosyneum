// Offline check for Vorschlaege.swift (ADR-0213): a small stand-in for the server, no network.
// From apps/apple/MnemoWatch:
//   swiftc -parse-as-library "Mnemo iOS App/Vorschlaege.swift" Tests/VorschlaegeTests.swift -o /tmp/t && /tmp/t
// With a path as argument it also draws the cards into that PNG file.
import SwiftUI
import AppKit

// The few parts of the app that the file needs.
enum M { static let fg = Color.white, muted = Color.gray, ok = Color.green, crit = Color.red, warn = Color.orange, cyan = Color.cyan, panel = Color(white: 0.12), bg = Color.black }
func mnemoT(_ de: String, _ en: String?) -> String { de }
enum NachrichtenFehler: Error { case keinSchluessel, abgelaufen, nichtGefunden, server }
@MainActor final class NachrichtenModell: ObservableObject { @Published var token: String? = "t"; func sperren() { token = nil } }

@MainActor enum NachrichtenClient {
    static var offen: [[String: Any]] = [], verlauf: [[String: Any]] = [], ausgefuehrt: [String] = []
    static var sitzung = true, antwortVerloren = false, anfrageVerloren = false, macFehler = false, posts = 0
    static func anfrage(_ methode: String, _ pfad: String, token: String?, koerper: [String: Any]? = nil) async throws -> Data {
        try? await Task.sleep(nanoseconds: 5_000_000)
        guard sitzung, token == "t" else { throw NachrichtenFehler.abgelaufen }
        if pfad == "/v1/vorschlaege/offen" { return try JSONSerialization.data(withJSONObject: ["offen": offen]) }
        if pfad == "/v1/vorschlaege/verlauf" { return try JSONSerialization.data(withJSONObject: ["verlauf": verlauf]) }
        posts += 1
        if anfrageVerloren { anfrageVerloren = false; throw NachrichtenFehler.server }
        let id = pfad.components(separatedBy: "/").last!
        guard var v = offen.first(where: { $0["id"] as? String == id }) else { throw NachrichtenFehler.nichtGefunden }
        offen.removeAll { $0["id"] as? String == id }
        let ja = koerper!["ok"] as! Bool
        v["status"] = ja ? (macFehler ? "fehler" : "ja") : "nein"; v["ergebnis"] = macFehler ? "Fehler: Mac nicht eingerichtet" : "eingereiht"
        if ja && !macFehler { ausgefuehrt.append(id) }
        verlauf.insert(v, at: 0)
        if antwortVerloren { antwortVerloren = false; throw URLError(.timedOut) }
        return try JSONSerialization.data(withJSONObject: ["id": id, "status": v["status"]!, "ergebnis": v["ergebnis"]!])
    }
}

@main struct VorschlaegeTests {
    @MainActor static func main() async throws {
        let lang = String(repeating: "Ein langer Text mit Umlauten äöü. ", count: 12) + "ENDE"
        let notiz: [String: Any] = ["id": "a1", "werkzeug": "notiz_anlegen", "titel": "Notiz anlegen: Pack…", "von": "chat", "zeit": 1798300000.5, "status": "offen",
                                    "parameter": ["titel": "Packliste", "text": "Zelt\nSchlafsack", "ordner": "Notizen"]]
        let sms: [String: Any] = ["id": "b2", "werkzeug": "nachricht_senden", "titel": "iMessage: Ein langer…", "von": "sprache", "zeit": 1798300100, "status": "offen",
                                  "parameter": ["text": lang, "ziel": "Beispiel Person", "kopie_an": "unerwartet"]]
        let neu: [String: Any] = ["id": "c3", "werkzeug": "drucken", "titel": "Seite drucken", "zeit": 1798300200, "status": "offen",
                                  "parameter": ["anzahl": 2, "farbe": true, "seiten": [1, 2], "ziel": ["name": "Flur"], "leer": NSNull()]]
        typealias C = NachrichtenClient
        func neuStart(_ v: [[String: Any]]) -> VorschlaegeModell { C.offen = v; C.verlauf = []; C.ausgefuehrt = []; C.posts = 0; C.sitzung = true; C.macFehler = false; return VorschlaegeModell() }

        var m = neuStart([notiz, sms, neu])
        var ok = await m.laden("t"); precondition(ok && m.offen.count == 3)
        precondition(m.offen[0].felder.map(\.id) == ["ordner", "titel", "text"])
        precondition(m.offen[1].felder.map(\.id) == ["ziel", "text", "kopie_an"])              // unexpected fields are shown, too
        precondition(m.offen[1].felder[1].text == lang)                                         // full text, not the short title
        precondition(m.offen[2].felder.map(\.text) == ["2", "ja", "–", "1, 2", "name: Flur"])
        let bilder = m.offen

        ok = await m.beantworten(m.offen[0], ja: true, token: "t")                              // yes
        precondition(ok && C.ausgefuehrt == ["a1"] && m.offen.count == 2 && m.meldung!.hasPrefix("Eingereiht") && !m.fehlgeschlagen && m.verlauf.count == 1)
        ok = await m.beantworten(m.offen[0], ja: false, token: "t")                             // no
        precondition(ok && C.ausgefuehrt == ["a1"] && m.meldung!.hasPrefix("Abgelehnt"))

        m = neuStart([notiz]); _ = await m.laden("t"); let v = m.offen[0]                       // double tap
        let doppelt = m; async let eins = doppelt.beantworten(v, ja: true, token: "t"); async let zwei = doppelt.beantworten(v, ja: true, token: "t")
        _ = await (eins, zwei); precondition(C.posts == 1 && C.ausgefuehrt == ["a1"])
        ok = await m.beantworten(v, ja: true, token: "t")                                       // answered elsewhere: 404
        precondition(ok && C.ausgefuehrt == ["a1"] && m.meldung == "Schon beantwortet." && m.offen.isEmpty)

        m = neuStart([notiz]); _ = await m.laden("t"); C.sitzung = false                        // session ended
        ok = await m.beantworten(m.offen[0], ja: true, token: "t"); precondition(!ok && C.ausgefuehrt.isEmpty)

        m = neuStart([notiz]); _ = await m.laden("t"); C.antwortVerloren = true                 // confirmation lost
        ok = await m.beantworten(m.offen[0], ja: true, token: "t")
        precondition(ok && m.offen.isEmpty && m.fehlgeschlagen && m.meldung!.hasPrefix("Keine Bestätigung") && m.verlauf[0].status == "ja")
        m = neuStart([notiz]); _ = await m.laden("t"); C.anfrageVerloren = true                 // request lost
        ok = await m.beantworten(m.offen[0], ja: true, token: "t")
        precondition(ok && m.offen.count == 1 && m.meldung!.hasPrefix("Nicht angekommen") && C.ausgefuehrt.isEmpty)

        m = neuStart([sms]); _ = await m.laden("t"); C.macFehler = true                         // the server could not queue it
        ok = await m.beantworten(m.offen[0], ja: true, token: "t"); precondition(ok && m.fehlgeschlagen && m.meldung!.contains("Mac nicht eingerichtet"))
        m.leeren(); precondition(m.offen.isEmpty && m.verlauf.isEmpty && m.meldung == nil)
        print("Proposal checks passed")

        if CommandLine.arguments.count > 1 {
            let bild = ImageRenderer(content: VStack(alignment: .leading, spacing: 16) { ForEach(bilder) { VorschlagKarte(vorschlag: $0, gesperrt: false) { _ in }.padding(12).frame(width: 370, alignment: .leading).background(M.panel) } }.padding(12).background(M.bg).environment(\.colorScheme, .dark))
            bild.scale = 2
            try NSBitmapImageRep(cgImage: bild.cgImage!).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
        }
    }
}
