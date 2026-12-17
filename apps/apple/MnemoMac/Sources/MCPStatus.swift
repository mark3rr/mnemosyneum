// MCPStatus.swift — restricted data sources for the Mac app's --mcp mode (ADR-0172).
// Foundation only. Keep the two projections separate from the agent and its
// authenticated API. Clients cannot supply URLs, field lists or credentials.
import Foundation

enum MCPStatus {
    static let accessKey = "allowMCPStatus"
    static let serverTool = "mnemo_server_status"
    static let syncTool = "mnemo_mac_sync_status"

    static func configuration(path: String) -> String? {
        let entry: [String: Any] = ["command": path, "args": ["--mcp"]]
        let config = ["mcpServers": ["mnemosyneum": entry]]
        guard let data = try? JSONSerialization.data(withJSONObject: config,
                                                       options: [.prettyPrinted, .withoutEscapingSlashes])
        else { return nil }
        return String(data: data, encoding: .utf8)
    }

    // The setting can be revoked while the client process is still alive.
    // Read only these preferences. Never enumerate defaults or read the keychain.
    static func settings() -> MCPSettingsSnapshot {
        let prefs = UserDefaults.standard
        guard prefs.bool(forKey: accessKey) else { return MCPSettingsSnapshot() }
        return MCPSettingsSnapshot(enabled: true, server: prefs.string(forKey: "server"),
                                   drive: prefs.string(forKey: "zustand.letzter_abgleich"),
                                   photos: prefs.string(forKey: "zustand.letzte_fotos"))
    }

    // Never return raw fields. In particular, container names, device names,
    // model names and the night shift's free-text reason can identify people.
    private struct Sample: Decodable {
        struct Usage: Decodable { let pct: Double }
        struct Containers: Decodable { let total: Int; let gesamt: Int }
        struct Night: Decodable { let status: String? }
        let ts: Double
        let cpu, mem: Usage
        let containers: Containers?
        let nachtschicht: Night?
    }

    static func summary(_ data: Data, now: Date = Date()) -> [String: Any]? {
        guard let s = try? JSONDecoder().decode(Sample.self, from: data),
              (0...100).contains(s.cpu.pct), (0...100).contains(s.mem.pct),
              s.ts > 0, s.ts <= now.timeIntervalSince1970 + 60 else { return nil }
        let states = ["laeuft": "running", "pausiert": "paused", "wartet": "waiting",
                      "fertig": "done", "aus": "off"]
        var result: [String: Any] = [
            "sample_age_seconds": Int(max(0, now.timeIntervalSince1970 - s.ts)),
            "cpu_percent": Int(s.cpu.pct.rounded()), "ram_percent": Int(s.mem.pct.rounded()),
            "night_shift": states[s.nachtschicht?.status ?? ""] ?? "unknown"
        ]
        if let counts = s.containers, counts.total >= 0, counts.gesamt >= counts.total {
            // The dashboard counts running containers without a health check too.
            result["containers_running"] = counts.total
            result["containers_total"] = counts.gesamt
        }
        return result
    }
}

struct MCPSettingsSnapshot {
    var enabled = false
    var server: String?
    var drive: String?
    var photos: String?

    var statsURL: URL? {
        // The Mac agent's setting is the HTTPS origin of the Job API.
        guard let server, var url = URLComponents(string: server),
              url.scheme?.lowercased() == "https", !(url.host ?? "").isEmpty,
              url.user == nil, url.password == nil, url.query == nil, url.fragment == nil,
              url.path.isEmpty || url.path == "/" else { return nil }
        url.path = "/v1/stats"
        return url.url
    }

    func syncSummary(now: Date = Date()) -> [String: String] {
        // A recorded run can be partial. Buckets avoid disclosing a person's
        // exact schedule, and an absent date cannot imply a successful sync.
        func bucket(_ raw: String?) -> String {
            guard let raw, let date = ISO8601DateFormatter().date(from: raw), date <= now
            else { return "unknown" }
            switch now.timeIntervalSince(date) {
            case ..<3600: return "under_1h"
            case ..<86400: return "1h_to_24h"
            case ..<604800: return "1d_to_7d"
            default: return "7d_or_more"
            }
        }
        return ["icloud_run_age": bucket(drive), "photos_run_age": bucket(photos)]
    }
}

// Use the app's installation CA and system roots. A separate ephemeral
// session cannot reuse the agent's login, follow redirects or send cookies.
final class MCPStatusSession: NSObject, URLSessionTaskDelegate {
    // URLSession's async byte stream may deliver the server trust challenge
    // to the task delegate. Both entry points must enforce the same policy.
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        urlSession(session, didReceive: challenge, completionHandler: completionHandler)
    }

    func urlSession(_ session: URLSession, didReceive challenge: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust
        else { return completionHandler(.cancelAuthenticationChallenge, nil) }
        MnemoVertrauen.pruefen(challenge, completionHandler)
    }

    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }

    static func fetch(_ url: URL) async throws -> Data {
        let config = URLSessionConfiguration.ephemeral
        config.urlCredentialStorage = nil
        config.httpCookieStorage = nil
        config.urlCache = nil
        config.timeoutIntervalForResource = 10
        let verifier = MCPStatusSession()
        let session = URLSession(configuration: config, delegate: verifier, delegateQueue: nil)
        defer { session.invalidateAndCancel() }
        let (bytes, response) = try await session.bytes(from: url, delegate: verifier)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200,
              http.mimeType == "application/json" else { throw URLError(.badServerResponse) }
        var data = Data()
        for try await byte in bytes {
            guard data.count < 512 * 1024 else { throw URLError(.dataLengthExceedsMaximum) }
            data.append(byte)
        }
        return data
    }
}
