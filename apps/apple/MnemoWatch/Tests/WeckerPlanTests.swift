// Offline check for WeckerPlan.swift (ADR-0218): which alarms are scheduled, cancelled or left
// alone. No network, no AlarmKit. From apps/apple/MnemoWatch:
//   swiftc -parse-as-library "Mnemo iOS App/WeckerPlan.swift" Tests/WeckerPlanTests.swift -o /tmp/t && /tmp/t
import Foundation

@main struct WeckerPlanTests {
    static func main() {
        var k = Calendar(identifier: .gregorian); k.timeZone = TimeZone(identifier: "Europe/Berlin")!
        func am(_ tag: Int, _ h: Int, _ m: Int, monat: Int = 12, jahr: Int = 2026) -> Double {
            k.date(from: DateComponents(year: jahr, month: monat, day: tag, hour: h, minute: m))!.timeIntervalSince1970
        }
        let jetzt = Date(timeIntervalSince1970: am(28, 10, 0)), t = jetzt.timeIntervalSince1970       // a Monday
        func e(_ id: String, _ zeit: Double, klingelt: Bool = true, wdh: String = "", text: String = "Nudeln") -> ZeitEintrag {
            ZeitEintrag(id: id, text: text, zeit: zeit, timer: wdh.isEmpty, klingelt: klingelt, wdh: wdh, wann: "")
        }
        func ziele(_ l: [ZeitEintrag], _ versatz: Double = 0) -> [String: WeckerZiel] { WeckerPlan.ziele(l, versatz: versatz, jetzt: jetzt, kalender: k) }
        func alt(_ z: [String: WeckerZiel]) -> [String: GeplanterWecker] { z.mapValues { GeplanterWecker(uuid: UUID(), ziel: $0) } }
        func schritte(_ a: [String: GeplanterWecker], _ s: [String: WeckerZiel], fehlt: Bool = false, nach: Double = 0) -> WeckerPlan.Schritte {
            WeckerPlan.schritte(alt: a, soll: s, vorhanden: fehlt ? [] : Set(a.values.map(\.uuid)), jetzt: jetzt.addingTimeInterval(nach))
        }

        // Only ringing entries in the future; the server's clock decides.
        precondition(ziele([e("a", t + 480), e("b", t + 60, klingelt: false), e("c", t)]).keys.sorted() == ["a"])
        precondition(ziele([e("a", t + 480)], 30)["a"]!.feuert == t + 450)                 // server 30 s ahead
        precondition(ziele([e("a", t + 20)], 30).isEmpty)

        // Repeated ones become weekly alarms.
        let taeglich = ziele([e("w", am(29, 7, 0), wdh: "täglich")])["w"]!
        precondition(taeglich.tage == Array(1...7) && taeglich.stunde == 7 && taeglich.minute == 0)
        precondition(ziele([e("w", am(29, 7, 0), wdh: "werktags")])["w"]!.tage == [2, 3, 4, 5, 6])
        precondition(ziele([e("w", am(31, 19, 5), wdh: "donnerstag")])["w"]! == WeckerZiel(text: "Nudeln", feuert: am(31, 19, 5), tage: [5], stunde: 19, minute: 5))
        precondition(ziele([e("w", am(30, 7, 0), wdh: "täglich")])["w"]!.tage.isEmpty)      // starts the day after tomorrow: once first
        precondition(ziele([e("w", t + 60, wdh: "alle zwei Wochen")])["w"]!.tage.isEmpty)   // unknown: at least once

        // Steps.
        let soll = ziele([e("a", t + 480), e("b", t + 900)])
        precondition(schritte([:], soll).planen == ["a", "b"])
        let a = alt(soll)
        precondition(schritte(a, soll) == .init())                                          // nothing changed
        precondition(schritte(a, ziele([e("a", t + 481), e("b", t + 900)])) == .init())     // measured one second differently
        precondition(schritte(a, ziele([e("a", t + 600), e("b", t + 900)])).planen == ["a"]) // moved
        precondition(schritte(a, ziele([e("a", t + 480, text: "Reis"), e("b", t + 900)])).planen == ["a"])
        precondition(schritte(a, soll, fehlt: true).planen == ["a", "b"])                   // iOS lost them
        precondition(schritte(a, ziele([e("b", t + 900)])).abbrechen == ["a"])              // stopped elsewhere
        let geklingelt = schritte(a, ziele([e("b", t + 900)]), nach: 481)
        precondition(geklingelt.vergessen == ["a"] && geklingelt.abbrechen.isEmpty)         // ringing: do not silence it
        // The daily one moves on by a day under the same id: the weekly alarm stays as it is.
        let w = alt(["w": taeglich])
        precondition(schritte(w, WeckerPlan.ziele([e("w", am(30, 7, 0), wdh: "täglich")], versatz: 0, jetzt: Date(timeIntervalSince1970: am(29, 7, 1)), kalender: k)) == .init())
        precondition(schritte(w, [:]).abbrechen == ["w"] && schritte(w, [:], nach: 90_000).abbrechen == ["w"])
        // Same clock time across the change to summer time (2027-03-28).
        let maerz = Date(timeIntervalSince1970: am(27, 8, 0, monat: 3, jahr: 2027))
        let sommer = WeckerPlan.ziele([e("w", am(28, 7, 0, monat: 3, jahr: 2027), wdh: "täglich")], versatz: 0, jetzt: maerz, kalender: k)["w"]!
        precondition(sommer.tage.count == 7 && sommer.stunde == 7)

        precondition(WeckerPlan.rest(299.2) == "5:00" && WeckerPlan.rest(59) == "0:59" && WeckerPlan.rest(3900) == "1:05:00" && WeckerPlan.rest(-3) == "0:00")
        // The server's answer as it is.
        let json = #"{"offen":[{"id":"4c9e","text":"Nudeln","zeit":1798450000,"timer":true,"klingelt":true,"wdh":"","wann":"heute um 11 Uhr"}],"jetzt":1798449000.5}"#
        struct Antwort: Decodable { let offen: [ZeitEintrag]; let jetzt: Double; let antwort: String? }
        precondition(try! JSONDecoder().decode(Antwort.self, from: Data(json.utf8)).offen[0].text == "Nudeln")
        print("ALLES OK")
    }
}
