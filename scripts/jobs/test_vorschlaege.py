# =============================================================================
# test_vorschlaege.py -- the "propose, then confirm" queue (ADR-0213)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_vorschlaege.py
# Uses a temporary queue file and a stubbed mac_agent: no real proposal is
# touched and no Mac job is queued.
# =============================================================================
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
AUFTRAEGE = []
_stub = types.ModuleType("mac_agent")
_stub.auftrag = lambda werkzeug, parameter=None, von="": AUFTRAEGE.append(werkzeug)
sys.modules["mac_agent"] = _stub

import vorschlaege  # noqa: E402
import werkzeuge  # noqa: E402


class VorschlaegeTest(unittest.TestCase):
    def setUp(self):
        AUFTRAEGE.clear()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        vorschlaege.ORDNER = Path(self._tmp.name)
        vorschlaege.DATEI = vorschlaege.ORDNER / "vorschlaege.json"

    def _neu(self) -> str:
        return werkzeuge.ausfuehren("nachricht_senden", {"ziel": "Alex", "text": "Hallo"}, "chat")["id"]

    def test_vorschlag_fuehrt_nichts_aus(self):
        self._neu()
        self.assertEqual(AUFTRAEGE, [])

    def test_doppeltes_ja_laeuft_nur_einmal(self):
        vid = self._neu()
        vorschlaege.ergebnis(vid, True)
        with self.assertRaises(vorschlaege.VorschlagFehler):
            vorschlaege.ergebnis(vid, True)
        self.assertEqual(AUFTRAEGE, ["imessage"])
        self.assertEqual(vorschlaege.offen(), [])

    def test_nein_bleibt_nein(self):
        vid = self._neu()
        vorschlaege.ergebnis(vid, False)
        with self.assertRaises(vorschlaege.VorschlagFehler):
            vorschlaege.ergebnis(vid, True)
        self.assertEqual(AUFTRAEGE, [])

    def test_notiz_nur_in_erlaubte_ordner(self):
        with self.assertRaises(werkzeuge.WerkzeugFehler):
            werkzeuge.ausfuehren("notiz_anlegen", {"ordner": "Notizen", "text": "x"}, "chat")
        for ordner in ("Rezepte", "Mnemo", "", None):
            werkzeuge.ausfuehren("notiz_anlegen", {"ordner": ordner, "text": "x"}, "chat")
        self.assertEqual([v["parameter"]["ordner"] for v in vorschlaege.offen()],
                         ["Rezepte", "Mnemo", "Mnemo", "Mnemo"])

    def test_zu_langer_text_wird_abgewiesen_statt_gekuerzt(self):
        with self.assertRaises(werkzeuge.WerkzeugFehler):
            werkzeuge.ausfuehren("nachricht_senden", {"ziel": "Alex", "text": "x" * 2001}, "chat")
        self.assertEqual(vorschlaege.offen(), [])

    def test_volle_warteschlange_verdraengt_nichts(self):
        erster = self._neu()
        for _ in range(vorschlaege.MAX_OFFEN - 1):
            self._neu()
        with self.assertRaises(vorschlaege.VorschlagFehler):
            self._neu()
        self.assertEqual(vorschlaege.offen()[0]["id"], erster)


if __name__ == "__main__":
    unittest.main()
