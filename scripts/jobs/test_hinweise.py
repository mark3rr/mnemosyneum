# =============================================================================
# test_hinweise.py -- notices for the Mnemo-Terminal (ADR-0207)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_hinweise.py
# =============================================================================
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hinweise  # noqa: E402

GESUND = {"containers": {"items": [{"name": "ollama", "healthy": True}]}, "disks": [{"name": "System", "pct": 60}], "icloud": {}}
KRANK = {"containers": {"items": [{"name": "ollama", "healthy": False}]}, "disks": [{"name": "Private", "pct": 93.4}],
         "icloud": {"needs_auth": True}}


class HinweiseTest(unittest.TestCase):
    def setUp(self):
        hinweise._seit.clear()

    def test_ruhe(self):
        self.assertEqual(hinweise.sammeln([], [], GESUND, {}), {"anzahl": 0, "neueste": None, "eintraege": []})

    def test_kein_privater_inhalt(self):
        offen = [{"id": "a", "werkzeug": "nachricht_senden", "titel": "iMessage an Alex: Geheim", "zeit": 2,
                  "parameter": {"ziel": "Alex", "text": "Geheim"}},
                 {"id": "b", "werkzeug": "notiz_anlegen", "titel": "Notiz anlegen: Geheim", "zeit": 1}]
        listen = [{"id": "c", "liste": "Arzt", "titel": "Geheim", "zeit": 3}, {"id": "d", "liste": "Einkaufen", "titel": "Brot", "zeit": 4}]
        r = hinweise.sammeln(offen, listen, GESUND, {})
        self.assertEqual((r["anzahl"], r["neueste"], [e["id"] for e in r["eintraege"]]), (4, "d", ["d", "c", "a", "b"]))
        for wort in ("Geheim", "Alex", "Arzt"):
            self.assertNotIn(wort, json.dumps(r, ensure_ascii=False))
        self.assertIn("Brot", r["eintraege"][0]["text"])

    def test_neustart_ist_keine_warnung_dauerhafter_ausfall_schon(self):
        texte = lambda t: [e["text"] for e in hinweise.sammeln([], [], KRANK, {}, jetzt=t)["eintraege"]]  # noqa: E731
        self.assertNotIn("Dienst gestört: ollama", texte(1000))
        self.assertIn("Dienst gestört: ollama", texte(1200))
        self.assertIn("Festplatte Private zu 93 % voll", texte(1200))
        hinweise.sammeln([], [], GESUND, {}, jetzt=1300)          # recovered in between: starts over
        self.assertNotIn("Dienst gestört: ollama", texte(1400))

    def test_warnung_behaelt_ihre_kennung(self):
        ids = [{e["id"] for e in hinweise.sammeln([], [], KRANK, {}, jetzt=t)["eintraege"] if "Festplatte" in e["text"]} for t in (1000, 5000)]
        self.assertEqual(ids[0], ids[1])

    def test_backup_und_obergrenze(self):
        laeufe = {str(n): {"status": "failed", "finished": f"2026-12-{n + 1:02d}T03:00:00+01:00"} for n in range(25)}
        r = hinweise.sammeln([], [], GESUND, {**laeufe, "ok": {"status": "ok"}})
        self.assertEqual((r["anzahl"], len(r["eintraege"])), (25, hinweise.HOECHSTENS))


if __name__ == "__main__":
    unittest.main()
