// Which addresses count as the dashboard's own pages (ADR-0222). Runs on the Mac, no server:
//   swiftc -parse-as-library "Mnemo iOS App/DashboardSitzung.swift" Tests/DashboardSitzungTests.swift -o /tmp/t && /tmp/t
import Foundation

enum Einstellungen { static var stats = "https://server.test:1443/api/stats" }
func mnemoT(_ de: String, _ en: String?) -> String { de }
enum MnemoTrust { static let session = URLSession.shared }

@main enum Tests {
    static func main() {
        func u(_ s: String) -> URL { URL(string: s)! }
        for s in ["https://server.test:1443/karte", "https://SERVER.test:9443/", "https://server.test:12443/"] {
            precondition(DashboardSitzung.eigene(u(s)), s)
        }
        // Other services of the same host, other hosts, no encryption, a prepared user name.
        for s in ["https://server.test/", "https://server.test:8443/", "http://server.test:1443/", "https://boese.test:1443/",
                  "https://server.test.boese.test:1443/", "https://server.test:1443@boese.test/", "https://x@server.test:1443/", "blob:https://server.test:1443/a"] {
            precondition(!DashboardSitzung.eigene(u(s)), s)
        }
        precondition(!DashboardSitzung.eigene(nil))

        func ziel(_ w: String) -> String? {
            var c = URLComponents(string: "https://server.test:1443/anmelden")!
            c.queryItems = [URLQueryItem(name: "weiter", value: w)]
            return DashboardSitzung.ziel(c.url!)?.absoluteString
        }
        let start = "https://server.test:1443/"
        precondition(ziel("/jobs?x=1&y=2") == "https://server.test:1443/jobs?x=1&y=2")
        precondition(ziel("https://server.test:12443/") == "https://server.test:12443/")
        for s in ["https://boese.test/", "//boese.test/", "javascript:alert(1)", "/anmelden?weiter=/x", "http://server.test:1443/"] {
            precondition(ziel(s) == start, s)
        }
        precondition(DashboardSitzung.ziel(u("https://server.test:1443/anmelden"))?.absoluteString == start)
        Einstellungen.stats = "http://server.test:1443/api/stats"
        precondition(DashboardSitzung.basis == nil && !DashboardSitzung.eigene(u("https://server.test:1443/")))
        print("ALLES OK")
    }
}
