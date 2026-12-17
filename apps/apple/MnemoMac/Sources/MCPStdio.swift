// MCPStdio.swift — local JSON-RPC endpoint for Mnemosyneum --mcp (ADR-0172).
// Standard input and output only. No listener, shell, agent or keychain.
// Protocol and offline tests are documented in docs/architecture/MAC-AGENT.md.
import Foundation

final class MCPStdio {
    typealias Object = [String: Any]
    private let settings: () -> MCPSettingsSnapshot
    private let fetch: (URL) async throws -> Data
    private let queue = DispatchQueue(label: "mnemo.mcp.responses")
    private var pending: [AnyHashable: (token: UUID, task: Task<Void, Never>)] = [:]
    private var legacyVersion: String?
    private var legacyReady = false
    private let modern = "2026-07-28"
    private let legacy = ["2025-11-25", "2025-06-18", "2025-03-26"]
    private let info = ["name": "mnemosyneum", "version": "1.0"]
    private let capabilities = ["tools": ["listChanged": false]]

    init(settings: @escaping () -> MCPSettingsSnapshot = MCPStatus.settings,
         fetch: @escaping (URL) async throws -> Data = MCPStatusSession.fetch) {
        self.settings = settings
        self.fetch = fetch
    }

    // --- Framing and dispatch -------------------------------------------------
    func run() {
        // Bound each line before decoding and resynchronize at the next newline.
        // Input stays responsive to cancellation during an HTTPS request.
        var line = Data()
        var oversized = false
        while true {
            let bytes = FileHandle.standardInput.availableData
            if bytes.isEmpty { break }
            for byte in bytes {
                if byte == 10 {
                    queue.sync {
                        if oversized { fail(NSNull(), -32600, "Request too large") }
                        else { receive(line) }
                    }
                    line.removeAll(keepingCapacity: true)
                    oversized = false
                } else if line.count < 65536 {
                    line.append(byte)
                } else {
                    oversized = true
                }
            }
        }
        queue.sync {
            for job in pending.values { job.task.cancel() }
            pending.removeAll()
        }
    }

    private func receive(_ line: Data) {
        guard String(data: line, encoding: .utf8) != nil,
              let value = try? JSONSerialization.jsonObject(with: line, options: .fragmentsAllowed)
        else { return fail(NSNull(), -32700, "Parse error") }
        guard let message = value as? Object, message["jsonrpc"] as? String == "2.0",
              let method = message["method"] as? String, message["result"] == nil, message["error"] == nil
        else { return fail(NSNull(), -32600, "Invalid request") }
        let params = message["params"] as? Object ?? [:]
        guard let rawID = message["id"] else {
            // Notifications never execute tools and never get replies.
            if method == "notifications/initialized", legacyVersion != nil { legacyReady = true }
            if method == "notifications/cancelled", let id = requestID(params["requestId"]) {
                pending.removeValue(forKey: id)?.task.cancel()
            }
            return
        }
        guard let id = requestID(rawID), pending[id] == nil
        else { return fail(NSNull(), -32600, "Invalid or duplicate request ID") }
        guard message["params"] == nil || message["params"] is Object,
              params["_meta"] == nil || params["_meta"] is Object
        else { return fail(id, -32602, "Invalid params") }

        // Modern clients negotiate on every request. Legacy stdio clients
        // instead initialize the process once and then notify readiness.
        let meta = params["_meta"] as? Object ?? [:]
        let version = meta["io.modelcontextprotocol/protocolVersion"]
        if let version {
            guard let requested = version as? String, meta["io.modelcontextprotocol/clientCapabilities"] is Object
            else { return fail(id, -32602, "Invalid request metadata") }
            guard requested == modern else {
                return fail(id, -32022, "Unsupported protocol version",
                            data: ["requested": requested, "supported": [modern] + legacy])
            }
        } else if method == "initialize" {
            guard legacyVersion == nil, let requested = params["protocolVersion"] as? String,
                  params["capabilities"] is Object, let client = params["clientInfo"] as? Object,
                  client["name"] is String, client["version"] is String
            else { return fail(id, -32602, "Invalid initialization") }
            let negotiated = legacy.contains(requested) ? requested : legacy[0]
            legacyVersion = negotiated
            return reply(id, ["protocolVersion": negotiated, "capabilities": capabilities,
                              "serverInfo": info], modern: false)
        } else if !legacyReady && !(method == "ping" && legacyVersion != nil) {
            return fail(id, -32602, "Missing request metadata or initialization")
        }

        let current = version != nil
        switch method {
        case "server/discover" where current:
            reply(id, ["supportedVersions": [modern] + legacy, "capabilities": capabilities,
                       "_meta": ["io.modelcontextprotocol/serverInfo": info]], modern: true)
        case "ping":
            reply(id, [:], modern: current)
        case "tools/list":
            guard params["cursor"] == nil else { return fail(id, -32602, "Invalid cursor") }
            reply(id, ["tools": settings().enabled ? tools : []], modern: current)
        case "tools/call":
            guard let name = params["name"] as? String,
                  params["arguments"] == nil || (params["arguments"] as? Object)?.isEmpty == true,
                  params.keys.allSatisfy({ ["name", "arguments", "_meta"].contains($0) })
            else { return fail(id, -32602, "Expected a tool name and no arguments") }
            call(id, name, modern: current)
        default:
            fail(id, -32601, "Method not found")
        }
    }

    private func requestID(_ value: Any?) -> AnyHashable? {
        if let text = value as? String { return text }
        guard let number = value as? NSNumber, CFGetTypeID(number) != CFBooleanGetTypeID()
        else { return nil }
        return Int(exactly: number)
    }

    // --- Two fixed read-only tools -------------------------------------------
    private var tools: [Object] {
        func tool(_ name: String, _ description: String) -> Object {
            ["name": name, "description": description,
             "inputSchema": ["type": "object", "properties": Object(), "additionalProperties": false],
             "annotations": ["readOnlyHint": true, "destructiveHint": false,
                             "idempotentHint": true, "openWorldHint": false]]
        }
        return [
            tool(MCPStatus.serverTool, "Read server CPU, RAM, container counts, sample age and night shift state."),
            tool(MCPStatus.syncTool, "Read age ranges of the last recorded iCloud Drive and Photos runs. Runs may be partial.")
        ]
    }

    private func call(_ id: AnyHashable, _ name: String, modern: Bool) {
        let snapshot = settings()
        guard snapshot.enabled else { return fail(id, -32602, "MCP status access is off") }
        switch name {
        case MCPStatus.syncTool:
            toolResult(id, snapshot.syncSummary(), modern: modern)
        case MCPStatus.serverTool:
            guard let url = snapshot.statsURL, pending.count < 4
            else { return toolResult(id, nil, modern: modern) }
            let token = UUID()
            let task = Task {
                let data = try? await fetch(url)
                // Only the network wait runs outside the serial queue. Finish
                // synchronously here so no escaping closure holds an untyped ID.
                queue.sync { [self] in
                    // A client may reuse an ID after cancellation. A late reply
                    // must not finish the newer request or leak revoked data.
                    guard pending[id]?.token == token else { return }
                    pending.removeValue(forKey: id)
                    let now = settings()
                    guard now.enabled, now.statsURL == url
                    else { return toolResult(id, nil, modern: modern) }
                    toolResult(id, data.flatMap { MCPStatus.summary($0) }, modern: modern)
                }
            }
            pending[id] = (token, task)
        default:
            fail(id, -32602, "Unknown tool")
        }
    }

    // --- Framed output. Only fixed errors cross the process boundary. ---------
    private func toolResult(_ id: AnyHashable, _ values: Object?, modern: Bool) {
        var text = "Status unavailable. Check access and the saved HTTPS server address."
        if let values, let encoded = try? JSONSerialization.data(withJSONObject: values, options: .sortedKeys) {
            text = String(decoding: encoded, as: UTF8.self)
        }
        reply(id, ["content": [["type": "text", "text": text]], "isError": values == nil], modern: modern)
    }

    private func reply(_ id: AnyHashable, _ result: Object, modern: Bool) {
        var payload = result
        if modern { payload["resultType"] = "complete" }
        send(["jsonrpc": "2.0", "id": id.base, "result": payload])
    }

    private func fail(_ id: AnyHashable, _ code: Int, _ message: String, data: Object? = nil) {
        var error: Object = ["code": code, "message": message]
        if let data { error["data"] = data }
        send(["jsonrpc": "2.0", "id": id.base, "error": error])
    }

    private func send(_ payload: Object) {
        do {
            var line = try JSONSerialization.data(withJSONObject: payload, options: .sortedKeys)
            line.append(10)
            try FileHandle.standardOutput.write(contentsOf: line)
        } catch { exit(1) } // The client closed its pipe.
    }
}
