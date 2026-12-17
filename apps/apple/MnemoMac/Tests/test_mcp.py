"""Mac stdio smoke test for ADR-0172. Run python3 Tests/test_mcp.py.

Needs only Python 3 and the Mac Swift compiler. Build a throwaway process
with synthetic preferences and a fake HTTPS provider. Never launch the app.
"""
import json
from pathlib import Path
import select
import subprocess
import tempfile


FIXTURE = r'''
import Foundation

// The mock never needs a live TLS session or the installation certificate.
enum MnemoVertrauen {
    static func pruefen(_ challenge: URLAuthenticationChallenge,
                        _ handler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        fatalError("Unexpected network access")
    }
}

@main enum Offline {
    static func main() {
        let enabled = CommandLine.arguments.last == "on"
        let prefs = MCPSettingsSnapshot(enabled: enabled, server: "https://example.invalid:9443",
                                        drive: "2001-01-01T00:00:00Z", photos: "PRIVATE")
        for bad in ["http://example.invalid", "https://example.invalid/path", "https://example.invalid/?token=x"] {
            precondition(MCPSettingsSnapshot(enabled: true, server: bad).statsURL == nil)
        }
        MCPStdio(settings: { prefs }, fetch: { @Sendable url in
            precondition(enabled && url.absoluteString == "https://example.invalid:9443/v1/stats")
            return Data(#"{"ts":1,"hostname":"PRIVATE","cpu":{"pct":2},"mem":{"pct":61},"containers":{"total":3,"gesamt":4,"items":["PRIVATE"]},"nachtschicht":{"status":"wartet","grund":"PRIVATE"}}"#.utf8)
        }).run()
    }
}
'''


def exercise(binary, mode):
    with subprocess.Popen([binary, mode], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          bufsize=0) as child:
        def send(message):
            wire = message if isinstance(message, str) else json.dumps(message)
            child.stdin.write((wire + "\n").encode())

        def request(method, params=None):
            send({"id": 1, "jsonrpc": "2.0", "method": method, "params": params or {}})
            result = receive()
            assert result["id"] == 1
            return result

        def receive():
            assert select.select([child.stdout], [], [], 5)[0], "No MCP reply"
            line = child.stdout.readline()
            assert b"PRIVATE" not in line
            return json.loads(line)

        try:
            meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                    "io.modelcontextprotocol/clientCapabilities": {}}
            result = request("server/discover", {"_meta": meta})["result"]
            assert result["resultType"] == "complete"
            assert "2026-07-28" in result["supportedVersions"]
            assert "tools" in result["capabilities"]
            send("{")
            assert receive()["error"]["code"] == -32700
            send("x" * 66000)
            assert receive()["error"]["code"] == -32600
            assert request("tools/list")["error"]["code"] == -32602
            init = {"protocolVersion": "2025-11-25", "capabilities": {},
                    "clientInfo": {"name": "offline", "version": "1"}}
            assert request("initialize", init)["result"]["protocolVersion"] == init["protocolVersion"]
            send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            listed = request("tools/list")["result"]["tools"]
            tool = {"name": "mnemo_server_status"}
            if mode == "off":
                assert listed == []
                assert "error" in request("tools/call", tool)
                return
            assert [t["name"] for t in listed] == ["mnemo_server_status", "mnemo_mac_sync_status"]
            assert all(t["annotations"]["readOnlyHint"] for t in listed)
            assert "error" in request("tools/call", {"name": "unknown"})
            assert "error" in request("tools/call", dict(tool, arguments={"url": "PRIVATE"}))
            status = request("tools/call", dict(tool, _meta=meta))["result"]
            assert status["resultType"] == "complete" and not status["isError"]
            values = json.loads(status["content"][0]["text"])
            assert values.pop("sample_age_seconds") > 0
            assert values == {"cpu_percent": 2, "ram_percent": 61, "containers_running": 3,
                              "containers_total": 4, "night_shift": "waiting"}
            local = request("tools/call", {"name": "mnemo_mac_sync_status"})["result"]
            assert json.loads(local["content"][0]["text"]) == {
                "icloud_run_age": "7d_or_more", "photos_run_age": "unknown"}
        finally:
            child.stdin.close()
            if not child.poll() and not select.select([child.stdout], [], [], 5)[0]:
                child.kill()
            assert child.wait(timeout=5) == 0


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[1] / "Sources"
    with tempfile.TemporaryDirectory() as folder:
        fixture = Path(folder) / "Fixture.swift"
        fixture.write_text(FIXTURE)
        binary = Path(folder) / "offline"
        subprocess.run(["xcrun", "swiftc", "-module-cache-path", str(Path(folder) / "cache"),
                        source / "MCPStatus.swift", source / "MCPStdio.swift",
                        fixture, "-o", binary], check=True)
        exercise(binary, "off")
        exercise(binary, "on")
    print("MCP offline checks passed")
