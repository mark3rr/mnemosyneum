// =============================================================================
// Mnemosyneum -- iPhone app: signing in to the dashboard (ADR-0222)
// -----------------------------------------------------------------------------
// With a password set, every dashboard page asks for it. The iPhone is locked by
// iOS already, so the app signs itself in: it sends the administrator key ONCE
// from native code and gets a session cookie. The pages only see the word
// "sitzung", which is worth nothing without that cookie; the key itself never
// reaches a page (before, Wissenskarte.swift put it into localStorage).
// Without that key the owner types the dashboard password once; AppSperre.swift
// keeps it behind Face ID, and it does not reach a page either.
//
// Also here: which addresses belong to the dashboard. No UIKit, so
// Tests/DashboardSitzungTests.swift runs on the Mac.
// =============================================================================
import Foundation
import WebKit

enum DashboardSitzung {
    static let cookie = "__Host-mnemo-sitzung"
    static let marke = "sitzung"

    /// Same server as the telemetry (settings -> dashboard).
    static var basis: URL? {
        guard var c = URLComponents(string: Einstellungen.stats), c.scheme == "https", c.host != nil else { return nil }
        c.path = "/"; c.query = nil; c.fragment = nil; c.user = nil; c.password = nil
        return c.url
    }

    /// The dashboard, the Job API's own address and Fritzing: the sites behind the dashboard
    /// password. Chat, wiki, vault ... have the same host name but their own login, which the
    /// owner already has in Safari's view.
    static func eigene(_ url: URL?) -> Bool {
        guard let url, let basis, url.scheme?.lowercased() == "https", url.user == nil, url.password == nil,
              let host = url.host?.lowercased(), host == basis.host?.lowercased() else { return false }
        return [basis.port ?? 443, 9443, 12443].contains(url.port ?? 443)
    }

    static func istAnmeldeseite(_ url: URL?) -> Bool { eigene(url) && url?.path == "/anmelden" }

    /// Where the sign-in page would have led to: a path on the same site or another own address.
    static func ziel(_ anmeldeseite: URL) -> URL? {
        guard let w = URLComponents(url: anmeldeseite, resolvingAgainstBaseURL: false)?
                .queryItems?.first(where: { $0.name == "weiter" })?.value,
              let u = URL(string: w, relativeTo: anmeldeseite)?.absoluteURL, eigene(u), !istAnmeldeseite(u) else {
            return URL(string: "/", relativeTo: anmeldeseite)?.absoluteURL
        }
        return u
    }

    /// Runs before every page. Only for own addresses: the view never shows others, and if it
    /// ever did, they would learn nothing but a word.
    static var skript: WKUserScript {
        WKUserScript(source: """
        try{localStorage.setItem('mnemoJobApiKey','\(marke)');localStorage.setItem('mnemo-admin-key','\(marke)');\
        localStorage.setItem('mnemoSitzung','lang');}catch(e){}
        """, injectionTime: .atDocumentStart, forMainFrameOnly: true)
    }

    // --- Requests ---------------------------------------------------------------
    /// True once the store holds a session the server accepts. Without a key the pages show
    /// the password form; `neu` drops the stored session first.
    @MainActor
    static func anmelden(_ speicher: WKHTTPCookieStore, schluessel: String, geraet: String = "iPhone", neu: Bool = false,
                         session: URLSession = MnemoTrust.session) async -> Bool {
        guard let basis else { return false }
        if !neu, let da = await speicher.allCookies().first(where: { $0.name == cookie && $0.domain == basis.host }),
           await gilt(da.value, basis, session) { return true }
        guard !schluessel.isEmpty, case .ok(let frisch) = await holen(schluessel: schluessel, passwort: nil, geraet, basis, session) else { return false }
        await speicher.setCookie(frisch)
        return true
    }

    private enum Ergebnis { case ok(HTTPCookie), falsch, fehler(String) }

    /// With the dashboard password. nil = signed in, otherwise what to tell, and whether it was wrong.
    @MainActor
    static func anmelden(_ speicher: WKHTTPCookieStore, passwort: String, geraet: String = "iPhone",
                         session: URLSession = MnemoTrust.session) async -> (text: String, falsch: Bool)? {
        let keine = mnemoT("Server nicht erreichbar.", "Server unreachable.")
        guard let basis else { return (keine, false) }
        switch await holen(schluessel: nil, passwort: passwort, geraet, basis, session) {
        case .ok(let c): await speicher.setCookie(c); return nil
        case .falsch: return (mnemoT("Das Passwort stimmt nicht.", "Wrong password."), true)
        case .fehler(let t): return (t.isEmpty ? keine : t, false)
        }
    }

    /// Asks like a page would, with word and cookie. GET /v1/anmeldung cannot tell: without
    /// a password it says "signed in" to everybody, but the word needs the cookie all the same.
    private static func gilt(_ token: String, _ basis: URL, _ session: URLSession) async -> Bool {
        guard let url = URL(string: "/v1/geraete/terminal", relativeTo: basis) else { return false }
        var r = anfrage(url)
        r.setValue(marke, forHTTPHeaderField: "X-Mnemo-Api-Key")
        r.setValue("\(cookie)=\(token)", forHTTPHeaderField: "Cookie")
        guard let (_, antwort) = try? await session.data(for: r) else { return false }
        return (antwort as? HTTPURLResponse)?.statusCode == 200
    }

    private static func holen(schluessel: String?, passwort: String?, _ geraet: String, _ basis: URL, _ session: URLSession) async -> Ergebnis {
        guard let url = URL(string: "/v1/anmeldung", relativeTo: basis)?.absoluteURL else { return .fehler("") }
        var r = anfrage(url)
        r.httpMethod = "POST"
        if let schluessel { r.setValue(schluessel, forHTTPHeaderField: "X-Mnemo-Api-Key") }
        r.setValue("1", forHTTPHeaderField: "X-Mnemo-Anmeldung")
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        // The server names the device in its list of sessions after this.
        r.setValue("Mnemo-App (\(geraet))", forHTTPHeaderField: "User-Agent")
        var koerper: [String: Any] = ["bleiben": true]
        if let passwort { koerper["passwort"] = passwort }
        r.httpBody = try? JSONSerialization.data(withJSONObject: koerper)
        guard let (daten, antwort) = try? await session.data(for: r), let h = antwort as? HTTPURLResponse else { return .fehler("") }
        if h.statusCode == 401 { return .falsch }
        guard h.statusCode == 200, let kopf = h.value(forHTTPHeaderField: "Set-Cookie"),
              let c = HTTPCookie.cookies(withResponseHeaderFields: ["Set-Cookie": kopf], for: url).first(where: { $0.name == cookie }) else {
            // Too many attempts: the server says how long to wait.
            let e = (try? JSONSerialization.jsonObject(with: daten) as? [String: Any])?["error"] as? [String: Any]
            return .fehler(e?["message"] as? String ?? "")
        }
        return .ok(c)
    }

    private static func anfrage(_ url: URL) -> URLRequest {
        var r = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 6)
        r.httpShouldHandleCookies = false      // the session lives in the web view's store only
        return r
    }
}
