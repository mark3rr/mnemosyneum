// Offline check for reading aloud piece by piece (ADR-0192). From MnemoMac:
//   swiftc Sources/Vorlesen.swift Tests/VorlesenTests.swift -o /tmp/t && /tmp/t
import Foundation

@main
@MainActor
struct VorlesenTests {
    static var fehler = 0
    static func pruefe(_ ok: Bool, _ was: String) { print(ok ? "ok  " : "FAIL", was); if !ok { fehler += 1 } }
    static func ohneLeer(_ s: String) -> String { s.filter { !$0.isWhitespace } }
    struct Weg: Error {}

    static func main() async {
        let satz = "Das ist ein ganz normaler Satz über das Wetter in Köln. "
        let lang = String(repeating: satz, count: 26)
        let t = Vorlesen.teile(lang)
        pruefe(ohneLeer(t.joined()) == ohneLeer(lang), "nothing lost or doubled")
        pruefe(t[0].count <= 120, "first piece is short (\(t.map(\.count)))")
        pruefe(t.allSatisfy { $0.count <= Vorlesen.maxLaenge }, "no piece too long")
        pruefe(t.count <= 7, "1450 characters stay below the request limit (\(t.count))")
        pruefe(Vorlesen.teile("Ja.") == ["Ja."], "short answer is one piece")
        pruefe(Vorlesen.teile(" \n--- ") == [], "nothing to say")
        let wurst = String(repeating: "Wort ", count: 300)
        pruefe(ohneLeer(Vorlesen.teile(wurst).joined()) == ohneLeer(wurst), "text without full stops is complete")
        pruefe(Vorlesen.teile(String(repeating: "x", count: 900)).allSatisfy { $0.count <= 350 }, "one endless word")
        print("     ", Vorlesen.teile("Am 27. Dezember sind es ca. 3,5 Grad, z. B. in Köln. Morgen wird es kälter."))

        // Order, and the next piece is requested while the current one plays.
        var ablauf: [String] = []
        let rest = await Vorlesen.abspielen(["a", "b", "c"], laden: { s in
            await MainActor.run { ablauf.append("lade \(s)") }; return Data(s.utf8)
        }, spielen: { d in
            let s = String(decoding: d, as: UTF8.self)
            ablauf.append("start \(s)"); try? await Task.sleep(nanoseconds: 50_000_000); ablauf.append("ende \(s)")
            return true
        })
        pruefe(rest == nil && ablauf == ["lade a", "start a", "lade b", "ende a", "start b", "lade c", "ende b", "start c", "ende c"],
               "loads one ahead: \(ablauf)")

        var gespielt = 0
        let offen = await Vorlesen.abspielen(["a", "b", "c"], laden: { s in if s == "b" { throw Weg() }; return Data() },
                                             spielen: { _ in gespielt += 1; return true })
        pruefe(offen == "b c" && gespielt == 1, "server gone: only the unread rest is left")
        let stumm = await Vorlesen.abspielen(["a", "b"], laden: { _ in Data() }, spielen: { _ in false })
        pruefe(stumm == "a b", "playing failed: everything is left")

        gespielt = 0
        let lauf = Task { await Vorlesen.abspielen(["a", "b"], laden: { _ in try await Task.sleep(nanoseconds: 5_000_000_000); return Data() },
                                                   spielen: { _ in gespielt += 1; return true }) }
        try? await Task.sleep(nanoseconds: 50_000_000)
        let start = Date(); lauf.cancel(); let danach = await lauf.value
        pruefe(danach == nil && gespielt == 0 && Date().timeIntervalSince(start) < 1, "switched off: stops at once, no other voice")
        print(fehler == 0 ? "ALLES OK" : "\(fehler) FEHLER"); exit(fehler == 0 ? 0 : 1)
    }
}
