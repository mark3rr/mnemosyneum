"""Offline checks for the MCP server (ADR-0186). Run: python3 -IB scripts/mcp/test_mnemo_mcp.py.

The HTTP layer is mocked, so no service needs to run. Verifies the JSON-RPC
handshake, the tool list and that each tool shapes the backend answer and never
crashes on a backend error."""
import importlib.util
from pathlib import Path
import unittest
from unittest import mock


spec = importlib.util.spec_from_file_location("mnemo_mcp", Path(__file__).with_name("mnemo_mcp.py"))
mcp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mcp)


class McpServerTests(unittest.TestCase):
    def call(self, name, arguments):
        return mcp.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                           "params": {"name": name, "arguments": arguments}})

    def test_initialize_and_tools_list(self):
        init = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                           "params": {"protocolVersion": mcp.PROTOCOL, "capabilities": {},
                                      "clientInfo": {"name": "t", "version": "1"}}})["result"]
        self.assertEqual(init["protocolVersion"], mcp.PROTOCOL)
        self.assertEqual(init["serverInfo"]["name"], "mnemosyneum")
        self.assertIn("tools", init["capabilities"])
        tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertEqual([t["name"] for t in tools],
                         ["wissen_fragen", "wissen_suchen", "web_suchen",
                          "web_seite_lesen", "web_seite_rendern", "system_status"])
        self.assertTrue(all("_run" not in t for t in tools))
        self.assertTrue(all(t["inputSchema"]["type"] == "object" for t in tools))

    def test_notifications_ping_and_unknowns(self):
        self.assertIsNone(mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(mcp.handle({"jsonrpc": "2.0", "id": 5, "method": "ping"})["result"], {})
        self.assertIn("error", mcp.handle({"jsonrpc": "2.0", "id": 6, "method": "foo/bar"}))
        self.assertIn("error", self.call("gibt_es_nicht", {}))
        self.assertIsNone(mcp.handle({"not": "jsonrpc"}))

    @mock.patch.object(mcp, "_http")
    def test_wissen_fragen_shapes_answer_and_sources(self, http):
        http.return_value = {"answer": "42", "sources": [{"title": "Quelle A"}, {"uri": "u2"}]}
        result = self.call("wissen_fragen", {"question": "Was?", "kurz": True})["result"]
        self.assertFalse(result["isError"])
        text = result["content"][0]["text"]
        self.assertIn("42", text)
        self.assertIn("Quelle A", text)
        self.assertEqual(http.call_args.args[0], "POST")
        self.assertTrue(http.call_args.args[1].endswith("/v1/ask"))

    @mock.patch.object(mcp, "_http")
    def test_wissen_suchen_reads_hits(self, http):
        http.return_value = {"hits": [{"title": "T1", "chunk_text": "abc"}, {"source_uri": "s2"}]}
        text = self.call("wissen_suchen", {"query": "x", "top_k": 2})["result"]["content"][0]["text"]
        self.assertIn("T1", text)
        self.assertIn("abc", text)
        self.assertIn("s2", text)

    @mock.patch.object(mcp, "_http")
    def test_web_suchen_filters_and_dedupes(self, http):
        # Zwei saubere Treffer (einer doppelt) und eine hostlose Brave-Weiterleitung,
        # die verworfen werden muss. Erwartet: ein sauberer Treffer, kein go/v1.
        http.return_value = {"results": [
            {"title": "Echt", "url": "https://de.wikipedia.org/wiki/X", "content": "Inhalt"},
            {"title": "Weiterleitung", "url": "http:///go/v1/ABC", "content": "weg"},
            {"title": "Dublette", "url": "https://de.wikipedia.org/wiki/X", "content": "nochmal"},
        ]}
        text = self.call("web_suchen", {"query": "x", "max": 5})["result"]["content"][0]["text"]
        self.assertIn("Echt", text)
        self.assertIn("https://de.wikipedia.org/wiki/X", text)
        self.assertNotIn("go/v1", text)          # hostlose Weiterleitung gefiltert
        self.assertEqual(text.count("de.wikipedia.org/wiki/X"), 1)   # dedupliziert
        # SearXNG wird per GET mit format=json angefragt
        self.assertEqual(http.call_args.args[0], "GET")
        self.assertIn("format=json", http.call_args.args[1])

    @mock.patch.object(mcp, "_http")
    def test_web_suchen_error_is_a_result(self, http):
        http.side_effect = OSError("down")
        text = self.call("web_suchen", {"query": "x"})["result"]["content"][0]["text"]
        self.assertIn("nicht erreichbar", text)

    def test_ssrf_guard_blocks_private_and_loopback(self):
        # Literale IPs: kein DNS nötig, offline sicher.
        self.assertFalse(mcp._ist_oeffentlich("127.0.0.1"))
        self.assertFalse(mcp._ist_oeffentlich("10.0.0.1"))
        self.assertFalse(mcp._ist_oeffentlich("192.168.178.1"))
        self.assertTrue(mcp._ist_oeffentlich("93.184.216.34"))     # öffentlich

    def test_web_seite_lesen_blocks_local_url_without_network(self):
        # Zeigt den SSRF-Schutz end-to-end: eine lokale Adresse wird gar nicht
        # erst geholt (keine Netzabhängigkeit im Test).
        text = self.call("web_seite_lesen", {"url": "http://127.0.0.1:5060/"})["result"]["content"][0]["text"]
        self.assertIn("blockiert", text)

    @mock.patch.object(mcp, "_seite_holen")
    def test_web_seite_lesen_strips_html(self, holen):
        holen.return_value = (
            b"<html><head><title>Titel</title></head><body>Hallo"
            b"<script>evil()</script> Welt</body></html>", "text/html", "https://example.com/x")
        text = self.call("web_seite_lesen", {"url": "https://example.com/x"})["result"]["content"][0]["text"]
        self.assertIn("Titel", text)
        self.assertIn("Hallo", text)
        self.assertIn("Welt", text)
        self.assertNotIn("evil", text)          # <script> entfernt
        self.assertIn("https://example.com/x", text)

    @mock.patch.object(mcp, "_http")
    def test_web_seite_rendern_shapes_result(self, http):
        http.return_value = {"title": "T", "text": "Inhalt der Seite", "url": "https://x.example/a"}
        text = self.call("web_seite_rendern", {"url": "https://x.example/a"})["result"]["content"][0]["text"]
        self.assertIn("T", text)
        self.assertIn("Inhalt der Seite", text)
        self.assertIn("https://x.example/a", text)
        self.assertEqual(http.call_args.args[0], "POST")
        self.assertTrue(http.call_args.args[1].endswith("/v1/web/rendern"))

    @mock.patch.object(mcp, "_http")
    def test_web_seite_rendern_error_is_a_result(self, http):
        http.return_value = {"error": "Adresse nicht öffentlich erreichbar (blockiert)"}
        text = self.call("web_seite_rendern", {"url": "http://127.0.0.1/"})["result"]["content"][0]["text"]
        self.assertIn("nicht rendern", text)
        self.assertIn("blockiert", text)

    @mock.patch.object(mcp, "_http")
    def test_system_status_summary(self, http):
        http.return_value = {"hostname": "H", "uptime": 7200, "cpu": {"pct": 5},
                             "mem": {"pct": 20, "used": 1e9, "total": 4e9},
                             "gpus": [{"index": 0, "util": 1, "temp": 40, "mem_used": 100,
                                       "mem_total": 200, "name": "L4"}],
                             "containers": {"healthy": 3, "total": 3}}
        text = self.call("system_status", {})["result"]["content"][0]["text"]
        self.assertIn("H", text)
        self.assertIn("GPU 0", text)
        self.assertIn("3/3", text)

    @mock.patch.object(mcp, "_http")
    def test_backend_error_is_a_result_not_a_crash(self, http):
        http.side_effect = OSError("boom")
        result = self.call("wissen_fragen", {"question": "x"})["result"]
        self.assertTrue(result["isError"])
        self.assertIn("Fehler", result["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
