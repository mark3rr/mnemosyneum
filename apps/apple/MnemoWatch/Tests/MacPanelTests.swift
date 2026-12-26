// Offline check for MacPanel.swift (ADR-0172): which messages the dashboard shows and how
// their time is written. No network. From apps/apple/MnemoWatch:
//   swiftc -parse-as-library "Mnemo iOS App/MacPanel.swift" "Mnemo iOS App/MacStatus.swift" Tests/MacPanelTests.swift -o /tmp/t && /tmp/t
import SwiftUI

// The few parts of the app that the two files need.
enum M { static let fg = Color.white, muted = Color.gray, cyan = Color.cyan }
func mnemoT(_ de: String, _ en: String?) -> String { de }
struct Panel<Inhalt: View>: View { @ViewBuilder var inhalt: Inhalt; var body: some View { inhalt } }
struct MonoLabel: View { let text: String; var body: some View { Text(text) } }
struct LiveDot: View { let live: Bool; var body: some View { Circle() } }
struct Eingabe: ViewModifier { func body(content: Content) -> some View { content } }
struct PrimaryButton: View { let titel, symbol: String; let laeuft, aktiv: Bool; let aktion: () -> Void; var body: some View { Button(titel, action: aktion) } }
enum Wissenskarte { static let schluessel = "" }
enum DiensteClient { static let konfigURL: URL? = nil }
enum MnemoTrust { static let session = URLSession.shared }
enum HAFehler: Error { case ungueltigeAdresse }

@main struct MacPanelTests {
    @MainActor static func main() {
        let jetzt = Calendar.current.date(from: DateComponents(year: 2026, month: 12, day: 26, hour: 22, minute: 5))!
        func n(_ vorStunden: Double) -> MacStatus.Nachricht {
            .init(id: "\(vorStunden)", richtung: "mac", text: "x", zeit: jetzt.timeIntervalSince1970 - vorStunden * 3600)
        }
        func gezeigt(_ stunden: [Double]) -> [Double] { MacPanel.aktuelle(stunden.map(n), jetzt: jetzt).map { Double($0.id)! } }
        precondition(gezeigt([]) == [] && gezeigt([24, 120, 170]) == [])          // nothing recent: no message at all
        precondition(gezeigt([1, 23.9, 24.1, 120]) == [1, 23.9])
        precondition(gezeigt([1, 2, 3, 4]) == [1, 2, 3])                          // at most three, newest first
        precondition(gezeigt([-0.1, 30]) == [-0.1])                               // the server's clock runs ahead

        func zeit(_ vorStunden: Double) -> (text: String, uhr: String) {
            let s = n(vorStunden).zeit
            return (MacPanel.zeit(s, jetzt: jetzt), Date(timeIntervalSince1970: s).formatted(date: .omitted, time: .shortened))
        }
        precondition(zeit(22).text == zeit(22).uhr)                               // 00:05 today: the time alone
        precondition(zeit(22.5).text.contains("25") && zeit(22.5).text.hasSuffix(zeit(22.5).uhr))   // 23:35 the day before
        print("Mac panel checks passed:", zeit(22).text, "|", zeit(22.5).text)
    }
}
