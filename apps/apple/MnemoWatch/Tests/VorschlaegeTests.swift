// Offline check for Vorschlaege.swift (ADR-0213): a small stand-in for the server, no network.
// From apps/apple/MnemoWatch:
//   swiftc -parse-as-library "Mnemo iOS App/Vorschlaege.swift" Tests/VorschlaegeTests.swift -o /tmp/t && /tmp/t
// With a path as argument it also draws the cards into that PNG file.
import SwiftUI
import AppKit

// The few parts of the app that the file needs.
enum M { static let fg = Color.white, muted = Color.gray, ok = Color.green, crit = Color.red, warn = Color.orange, cyan = Color.cyan, panel = Color(white: 0.12), bg = Color.black }
func mnemoT(_ de: String, _ en: String?) -> String { de }
enum NachrichtenFehler: Error {
    case keinSchluessel, abgelaufen, nichtGefunden, server, gebremst
    static let zuVieleAnfragen = "Bitte in einer Minute noch einmal versuchen."
}
@MainActor final class NachrichtenModell: ObservableObject { @Published var token: String? = "t"; func abgelaufen(_ alt: String) { token = nil } }

@MainActor enum NachrichtenClient {
    enum Verlust { case keiner, anfrage, bestaetigung, bestaetigungUndNetz }
    static var offen: [[String: Any]] = [], verlauf: [[String: Any]] = [], ausgefuehrt: [String] = []
    static var sitzung = true, netz = true, gebremst = false, status: String?, verlust = Verlust.keiner, anfragen = 0

    static func anfrage(_ methode: String, _ pfad: String, token: String?, koerper: [String: Any]? = nil) async throws -> Data {
        anfragen += 1
        try await Task.sleep(nanoseconds: 5_000_000)
        guard netz else { throw URLError(.notConnectedToInternet) }
        guard !gebremst else { throw NachrichtenFehler.gebremst }
        guard sitzung, token == "t" else { throw NachrichtenFehler.abgelaufen }
        if pfad == "/v1/vorschlaege/offen" { return try JSONSerialization.data(withJSONObject: ["offen": offen]) }
        if pfad == "/v1/vorschlaege/verlauf" { return try JSONSerialization.data(withJSONObject: ["verlauf": verlauf]) }
        let verloren = verlust; verlust = .keiner
        if verloren == .anfrage { throw URLError(.networkConnectionLost) }
        let id = pfad.components(separatedBy: "/").last!
        guard var v = offen.first(where: { $0["id"] as? String == id }) else { throw NachrichtenFehler.nichtGefunden }
        offen.removeAll { $0["id"] as? String == id }
        let ergebnis = koerper!["ok"] as! Bool ? (status ?? "ja") : "nein"
        v["status"] = ergebnis; v["ergebnis"] = ergebnis == "fehler" ? "Fehler: Mac nicht eingerichtet" : "eingereiht"
        if ergebnis == "ja" { ausgefuehrt.append(id) }
        verlauf.insert(v, at: 0)
        if verloren == .bestaetigungUndNetz { netz = false }
        if verloren != .keiner { throw URLError(.timedOut) }
        return try JSONSerialization.data(withJSONObject: ["id": id, "status": ergebnis, "ergebnis": v["ergebnis"]!])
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
        func neuStart(_ v: [[String: Any]]) -> VorschlaegeModell {
            C.offen = v; C.verlauf = []; C.ausgefuehrt = []; C.anfragen = 0
            C.sitzung = true; C.netz = true; C.gebremst = false; C.status = nil; C.verlust = .keiner
            return VorschlaegeModell()
        }

        var m = neuStart([notiz, sms, neu])
        precondition(!m.geladen)
        var stand = await m.laden("t"); precondition(stand == .aktuell && m.geladen && m.offen.count == 3 && C.anfragen == 1)
        precondition(m.offen[0].felder.map(\.id) == ["ordner", "titel", "text"])
        precondition(m.offen[1].felder.map(\.id) == ["ziel", "text", "kopie_an"])              // unexpected fields are shown, too
        precondition(m.offen[1].felder[1].text == lang)                                         // full text, not the short title
        precondition(m.offen[2].felder.map(\.text) == ["2", "ja", "–", "1, 2", "name: Flur"])
        let bilder = m.offen
        _ = await m.laden("t", mitVerlauf: true); precondition(C.anfragen == 2)                 // the view reuses the tab's list

        stand = await m.beantworten(m.offen[0], ja: true, token: "t")                           // yes
        precondition(stand == .aktuell && C.ausgefuehrt == ["a1"] && m.offen.count == 2 && m.meldung!.hasPrefix("Eingereiht") && !m.fehlgeschlagen)
        precondition(C.anfragen == 3 && m.verlauf.map(\.status) == ["ja"] && m.verlauf[0].titel == "Notiz anlegen: Pack…")   // one request, no reload
        stand = await m.beantworten(m.offen[0], ja: false, token: "t")                          // no
        precondition(stand == .aktuell && C.ausgefuehrt == ["a1"] && m.meldung!.hasPrefix("Abgelehnt") && m.verlauf.map(\.status) == ["nein", "ja"])

        m = neuStart([notiz]); _ = await m.laden("t"); let v = m.offen[0], doppelt = m          // double tap
        async let eins = doppelt.beantworten(v, ja: true, token: "t"); async let zwei = doppelt.beantworten(v, ja: true, token: "t")
        _ = await (eins, zwei); precondition(C.anfragen == 2 && C.ausgefuehrt == ["a1"])
        stand = await m.beantworten(v, ja: true, token: "t")                                    // answered elsewhere: 404
        precondition(stand == .aktuell && C.ausgefuehrt == ["a1"] && m.meldung == "Schon beantwortet." && m.offen.isEmpty)

        m = neuStart([notiz]); _ = await m.laden("t"); C.sitzung = false                        // session ended
        stand = await m.beantworten(m.offen[0], ja: true, token: "t"); precondition(stand == .abgelaufen && C.ausgefuehrt.isEmpty)

        m = neuStart([notiz]); _ = await m.laden("t"); C.gebremst = true                        // too many requests (429)
        stand = await m.beantworten(m.offen[0], ja: true, token: "t")
        precondition(stand == .aktuell && C.anfragen == 2 && m.offen.count == 1 && C.ausgefuehrt.isEmpty && m.fehlgeschlagen)
        precondition(m.meldung == "Nicht angenommen. Bitte in einer Minute noch einmal versuchen.")
        _ = await m.laden("t", neu: true); precondition(m.ladefehler!.contains("in einer Minute") && m.offen.count == 1)
        C.gebremst = false; stand = await m.beantworten(m.offen[0], ja: true, token: "t"); precondition(C.ausgefuehrt == ["a1"] && m.meldung!.hasPrefix("Eingereiht"))

        m = neuStart([notiz]); _ = await m.laden("t"); C.verlust = .bestaetigung                // confirmation lost
        stand = await m.beantworten(m.offen[0], ja: true, token: "t")
        precondition(stand == .aktuell && m.offen.isEmpty && m.fehlgeschlagen && m.meldung!.hasPrefix("Keine Bestätigung") && m.verlauf[0].status == "ja")
        m = neuStart([notiz]); _ = await m.laden("t"); C.verlust = .anfrage                     // request lost
        stand = await m.beantworten(m.offen[0], ja: true, token: "t")
        precondition(stand == .aktuell && m.offen.count == 1 && m.meldung!.hasPrefix("Nicht angekommen") && C.ausgefuehrt.isEmpty)
        m = neuStart([notiz]); _ = await m.laden("t"); C.verlust = .bestaetigungUndNetz         // and the look-up fails, too: claim nothing
        stand = await m.beantworten(m.offen[0], ja: true, token: "t")
        precondition(stand == .unklar && m.offen.count == 1 && m.meldung!.contains("steht noch nicht fest") && m.ladefehler != nil)
        C.netz = true; stand = await m.laden("t", mitVerlauf: true, neu: true)
        precondition(stand == .aktuell && m.ladefehler == nil && m.offen.isEmpty && m.verlauf[0].status == "ja")

        m = neuStart([sms]); _ = await m.laden("t"); C.status = "fehler"                        // the server could not queue it
        stand = await m.beantworten(m.offen[0], ja: true, token: "t"); precondition(m.fehlgeschlagen && m.meldung!.contains("Mac nicht eingerichtet") && m.verlauf[0].status == "fehler")
        m = neuStart([sms]); _ = await m.laden("t"); C.status = "neuartig"                      // a status this app does not know
        stand = await m.beantworten(m.offen[0], ja: true, token: "t"); precondition(m.fehlgeschlagen && m.meldung!.hasPrefix("Keine Bestätigung"))

        m = neuStart([notiz]); C.netz = false; stand = await m.laden("t")                       // first load fails: unknown is not empty
        precondition(stand == .unklar && !m.geladen && m.ladefehler != nil)
        m = neuStart([notiz]); let weg = m; let t = Task { await weg.laden("t") }; t.cancel()   // the view went away
        _ = await t.value; precondition(m.ladefehler == nil && !m.geladen)
        _ = await m.laden("t"); m.leeren(); precondition(m.offen.isEmpty && m.verlauf.isEmpty && m.meldung == nil && !m.geladen)
        print("Proposal checks passed")

        if CommandLine.arguments.count > 1 {
            let bild = ImageRenderer(content: VStack(alignment: .leading, spacing: 16) { ForEach(bilder) { VorschlagKarte(vorschlag: $0, gesperrt: false) { _ in }.padding(12).frame(width: 370, alignment: .leading).background(M.panel) } }.padding(12).background(M.bg).environment(\.colorScheme, .dark))
            bild.scale = 2
            try NSBitmapImageRep(cgImage: bild.cgImage!).representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
        }
    }
}
