# =============================================================================
# test_terminal_schutz.py -- each request only once, and the lock (ADR-0217)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_terminal_schutz.py
# Webspace and server are replaced; nothing is switched, sent or locked for real.
# =============================================================================
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import terminal_relay_poller as p  # noqa: E402
import terminal_zustand as z  # noqa: E402

KEY = os.urandom(32)


class SchutzTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        o = Path(ordner.name)
        self.clients = o / "clients.json"
        self._sperren(False)
        self.ausgefuehrt, self.antworten, self.offen = [], [], []

        def lokal(pfad, key, body):
            self.ausgefuehrt.append(body["text"])
            return {"antwort": f"Antwort {len(self.ausgefuehrt)}"}
        for ziel, name, wert in ((p, "GESEHEN", o / "gesehen.txt"), (z, "CLIENTS", self.clients), (z, "KONTAKT", o / "g" / "kontakt.json"),
                                 (p, "_local_post", lokal), (p, "_get", lambda *a: {"offen": self.offen}),
                                 (p, "_post", lambda url, tok, b: self.antworten.append(p._entschluesseln(KEY, b["c"]).decode()))):
            m = mock.patch.object(ziel, name, wert)
            m.start()
            self.addCleanup(m.stop)
        self._neustart()

    def _sperren(self, an):
        self.clients.write_text(json.dumps({"mac": {"scopes": ["mac"]}, "geraet": {"key": "k", "scopes": ["terminal"], "enabled": not an}}))

    @staticmethod
    def _neustart():
        p._gesehen = None
        p._antworten.clear()

    def _runde(self, *jobs):
        self.offen = [{"id": f"{i:016x}", "art": art, "c": c} for i, (art, c) in enumerate(jobs)]
        p._runde("api", "w", KEY, p._local_terminal_key())

    def test_wiederholung_schaltet_nur_einmal(self):
        c = p._verschluesseln(KEY, "Licht an")
        self._runde(("frage", c), ("frage", c))                  # the device sent it twice
        self.assertEqual((self.ausgefuehrt, self.antworten), (["Licht an"], ["Antwort 1", "Antwort 1"]))
        self._neustart()                                         # still known after a restart
        self._runde(("frage", c), ("sprache", c))
        self.assertEqual(self.ausgefuehrt, ["Licht an"])
        self.assertIn("schon beantwortet", self.antworten[-1])
        self._runde(("frage", p._verschluesseln(KEY, "Licht an")))   # asked again by the owner
        self.assertEqual(self.ausgefuehrt, ["Licht an", "Licht an"])

    def test_antwort_nicht_angekommen(self):
        c = p._verschluesseln(KEY, "Licht um")
        with mock.patch.object(p, "_post", side_effect=OSError), self.assertRaises(OSError):
            self._runde(("frage", c))
        self._runde(("frage", c))                                # next round: same answer, not switched back
        self.assertEqual((self.ausgefuehrt, self.antworten), (["Licht um"], ["Antwort 1"]))

    def test_veraendertes_wird_nicht_ausgefuehrt(self):
        c = p._verschluesseln(KEY, "Licht an")
        self._runde(("frage", ("A" if c[0] != "A" else "B") + c[1:]), ("frage", "AAAA"), ("frage", p._verschluesseln(os.urandom(32), "x")))
        self.assertEqual((self.ausgefuehrt, self.antworten), ([], []))

    def test_ohne_gedaechtnis_keine_ausfuehrung(self):
        with mock.patch.object(p, "GESEHEN", Path("/proc/gibtsnicht")), self.assertRaises(OSError):
            self._runde(("frage", p._verschluesseln(KEY, "Licht an")))
        self.assertEqual(self.ausgefuehrt, [])

    def test_sperre(self):
        self._sperren(True)
        c = p._verschluesseln(KEY, "Licht an")
        self._runde(("frage", c), ("status", p._verschluesseln(KEY, "{}")), ("sprache", p._verschluesseln(KEY, "x")))
        self.assertEqual(self.antworten[0], "Dieses Terminal ist gesperrt.")
        self.assertEqual([json.loads(a) for a in self.antworten[1:]], [{"fehler": "Dieses Terminal ist gesperrt."}, {"frage": "", "antwort": "Dieses Terminal ist gesperrt."}])
        self.assertEqual((z.zustand()["gesperrt"], z.zustand()["kontakt"]["weg"]), (True, "relais"))
        self._sperren(False)
        self._neustart()
        self._runde(("frage", c))                                # nothing queued up is carried out later
        self.assertEqual(self.ausgefuehrt, [])


if __name__ == "__main__":
    unittest.main()
