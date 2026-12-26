// Offline check for unlocking in Nachrichten.swift (ADR-0213): what the app says when Face ID
// fails. Face ID and the server are replaced here, nothing is asked and nothing is sent.
// From apps/apple/MnemoWatch:
//   swiftc -parse-as-library "Mnemo iOS App/Nachrichten.swift" "Mnemo iOS App/Vorschlaege.swift" Tests/EntsperrenTests.swift -o /tmp/t && /tmp/t
import LocalAuthentication
import SwiftUI

// The few parts of the app that the two files need.
enum M { static let fg = Color.white, muted = Color.gray, ok = Color.green, crit = Color.red, warn = Color.orange, cyan = Color.cyan, panel = Color.black, bg = Color.black, bg2 = Color.black, line = Color.gray, line2 = Color.gray }
func mnemoT(_ de: String, _ en: String?) -> String { de }
enum Wissenskarte { static let schluessel = "test" }
enum DiensteClient { static let konfigURL = URL(string: "http://test/dashboard-config.js") }
enum MnemoTrust {
    static let session: URLSession = { let c = URLSessionConfiguration.ephemeral; c.protocolClasses = [Server.self]; return URLSession(configuration: c) }()
}
struct ErinnerungenView: View { let nachrichten: NachrichtenModell; var body: some View { EmptyView() } }

enum Titelart { case inline }                 // the title style exists on iOS only
extension View { func navigationBarTitleDisplayMode(_ art: Titelart) -> some View { self } }

/// Takes the place of the real Face ID (same name, so the app's code uses it here).
final class LAContext {
    static var vorhanden = true, fehler: Int?
    func canEvaluatePolicy(_ policy: LAPolicy, error: NSErrorPointer) -> Bool { Self.vorhanden }
    func evaluatePolicy(_ policy: LAPolicy, localizedReason: String) async throws -> Bool {
        if let f = Self.fehler { throw NSError(domain: LAErrorDomain, code: f) }
        return true
    }
}
/// Takes the place of the server.
final class Server: URLProtocol {
    static var anfragen: [String] = []
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func startLoading() {
        let pfad = request.url!.path; Self.anfragen.append(request.httpMethod! + " " + pfad)
        let text = pfad.hasSuffix("sitzung") ? #"{"token": "t"}"# : pfad.hasSuffix("adressen") ? #"{"adressen": {}}"# : #"{"nachrichten": []}"#
        client?.urlProtocol(self, didReceive: HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: nil, headerFields: nil)!, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(text.utf8)); client?.urlProtocolDidFinishLoading(self)
    }
    override func stopLoading() {}
}

@main struct EntsperrenTests {
    @MainActor static func main() async {
        let m = NachrichtenModell(), hinweis = "Nicht entsperrt. Bitte noch einmal versuchen."
        for (code, erwartet) in [(-1000, hinweis), (LAError.authenticationFailed.rawValue, hinweis),       // -1000: the window did not open in time
                                 (LAError.userCancel.rawValue, nil), (LAError.systemCancel.rawValue, nil), (LAError.appCancel.rawValue, nil)] {
            LAContext.fehler = code; await m.entsperren()
            precondition(m.token == nil && m.fehler == erwartet, "\(code): \(m.fehler ?? "nil")")
        }
        precondition(Server.anfragen.isEmpty)                                     // no session without Face ID
        LAContext.fehler = -1000; await m.entsperren(); precondition(m.fehler == hinweis)
        LAContext.fehler = nil; await m.entsperren()                              // the next tap works, the message is gone
        precondition(m.token == "t" && m.fehler == nil && Server.anfragen.first == "POST /v1/nachrichten/sitzung")
        m.sperren(); LAContext.vorhanden = false; await m.entsperren()
        precondition(m.token == nil && m.fehler!.hasPrefix("Keine Gerätesperre"))
        print("Unlock checks passed")
    }
}
