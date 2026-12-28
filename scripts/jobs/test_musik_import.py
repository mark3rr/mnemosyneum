"""Offline tests: purchased music from the Mac into the collection (ADR-0224).

Run with python3 -B scripts/jobs/test_musik_import.py. Uses ffmpeg to make short sounds; Navidrome,
the Mac and the real collection are not touched.
"""
import io
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mac_agent  # noqa: E402
import musik_import as m  # noqa: E402


def ton(pfad: Path, sekunden: int = 5) -> bytes:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={sekunden}", "-c:a", "aac", str(pfad)], check=True)
    return pfad.read_bytes()


def lied(kennung, titel, kuenstler="Queen", dauer=5, **mehr):
    return {"id": kennung, "titel": titel, "kuenstler": kuenstler, "album": "Ein/Album", "dauer": dauer, "nr": 3, **mehr}


class ImportTest(unittest.TestCase):
    def setUp(self):
        self._ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self._ordner.cleanup)
        self.w = Path(self._ordner.name)
        for name in ("musik", "quelle", "daten"):
            (self.w / name).mkdir()
        with sqlite3.connect(self.w / "daten/navidrome.db") as db:
            db.execute("CREATE TABLE media_file (title TEXT, artist TEXT, duration REAL, missing INT)")
            db.executemany("INSERT INTO media_file VALUES (?, ?, ?, ?)", [
                ("Under Pressure (feat. David Bowie)", "Queen & David Bowie", 248.0, 0), ("Weg", "Queen", 5.0, 1)])
        orte = {"/music": str(self.w / "musik"), "/music-source": str(self.w / "quelle"), "/data": str(self.w / "daten")}
        for p in (patch.object(m, "ZUSTAND", self.w / "musik.json"), patch.object(m, "_orte", lambda: orte), patch.object(m, "MIN_FREI", 0)):
            p.start()
            self.addCleanup(p.stop)
        m.einstellen(True)

    def senden(self, kennung, inhalt):
        return m.datei(kennung, io.BytesIO(inhalt).read, len(inhalt))["status"]

    def test_laden_pruefen_einsortieren(self):
        self.assertEqual(m.liste([lied("AAAA0001", "Neu: Lied?"), lied("AAAA0002", "Under Pressure", dauer=247), lied("böse", "x")]), {"laden": ["AAAA0001"]})
        self.assertEqual(self.senden("AAAA0001", ton(self.w / "a.m4a")), "importiert")
        datei = self.w / "quelle/Mnemosyneum-Import/Queen/Ein_Album/03 Neu_ Lied_.m4a"
        self.assertTrue(datei.is_file())
        link = self.w / "musik/Queen/Ein_Album/03 Neu_ Lied_.m4a"
        self.assertEqual(str(link.readlink()), "/music-source/Mnemosyneum-Import/Queen/Ein_Album/03 Neu_ Lied_.m4a")
        self.assertEqual([p.name for p in (self.w / "quelle").iterdir()], ["Mnemosyneum-Import"])      # no leftovers
        self.assertEqual(m.uebersicht()["zahlen"] | {"importiert": 1, "vorhanden": 1, "offen": 0}, m.uebersicht()["zahlen"])
        self.assertEqual(self.senden("AAAA0001", b"noch einmal"), "importiert")                          # a repetition changes nothing

    def test_dubletten(self):
        bestand = m._bestand(m._orte())
        ja = lambda titel, kuenstler="Queen", dauer=248: m._ist_da({"titel": titel, "kuenstler": kuenstler, "dauer": dauer}, bestand)   # noqa: E731
        self.assertTrue(ja("Under Pressure"))
        self.assertTrue(ja("under pressure ft. David Bowie", dauer=0))                                   # length unknown
        self.assertFalse(ja("Under Pressure (Remix)"))
        self.assertFalse(ja("Under Pressure", dauer=300))                                                # another version
        self.assertFalse(ja("Under Pressure", "Vanilla Ice"))
        self.assertFalse(ja("Weg", dauer=5))                                                             # file is gone
        m.liste([lied("AAAA0001", "Neu"), lied("AAAA0002", "Neu")])                                      # bought twice
        inhalt = ton(self.w / "a.m4a")
        self.assertEqual([self.senden("AAAA0001", inhalt), self.senden("AAAA0002", inhalt)], ["importiert", "vorhanden"])

    def test_geschuetzt_und_kaputt(self):
        m.liste([lied("AAAA0001", "Geschützt"), lied("AAAA0002", "Kaputt")])
        geschuetzt = ton(self.w / "a.m4a").replace(b"mp4a", b"drms")
        self.assertEqual(self.senden("AAAA0001", geschuetzt), "geschuetzt")
        self.assertEqual([self.senden("AAAA0002", b"kein Ton" * 50) for _ in range(3)], ["offen", "offen", "fehler"])
        self.assertFalse((self.w / "quelle/Mnemosyneum-Import").exists())
        self.assertEqual({p["status"] for p in m.uebersicht()["probleme"]}, {"geschuetzt", "fehler"})
        self.assertEqual(m.einstellen(True, nochmal=True)["zahlen"]["offen"], 2)

    def test_abbruch_und_ausgeschaltet(self):
        m.liste([lied("AAAA0001", "Neu")])
        with self.assertRaises(m.MusikFehler):
            m.datei("AAAA0001", io.BytesIO(b"kurz").read, 1000)
        with self.assertRaises(m.MusikFehler):
            self.senden("AAAA0009", b"x")
        m.einstellen(False)
        for aufruf in (lambda: m.liste([]), lambda: self.senden("AAAA0001", b"x")):
            with self.assertRaises(m.MusikFehler):
                aufruf()

    def test_nicht_erhaeltlich_und_fertigmeldung(self):
        m.liste([lied("AAAA0001", "Neu"), lied("AAAA0002", "Fort")])
        self.senden("AAAA0001", ton(self.w / "a.m4a"))
        self.assertIsNone(m.fertig_text())
        self.assertEqual(m.fehler("AAAA0002", "nicht_erhaeltlich"), {"status": "nicht_erhaeltlich"})
        self.assertIn("1 neu", m.fertig_text()[1])
        m.liste([lied("AAAA0003", "Alt")])
        self.assertEqual(m.fehler("AAAA0003", "lokal_geschuetzt"), {"status": "geschuetzt"})
        self.assertEqual(m.liste([lied("AAAA0003", "Alt")]), {"laden": []})                              # not again and again
        self.assertIn("1 gibt Apple nur mit Kopierschutz", m.fertig_text()[1])
        self.assertIsNone(m.fertig_text())                                                               # told once

    def test_paket_fuer_paket(self):
        def anlegen(daten):
            mac_agent._musik_anlegen(daten, ["musik_kaeufe"])
            return daten["auftraege"]
        daten = {"auftraege": []}
        self.assertEqual(len(anlegen(daten)), 1)
        self.assertEqual(len(anlegen(daten)), 1)                                                         # one at a time
        self.assertEqual(len(m.liste([lied(f"AAAA{n:04d}", f"Lied {n}") for n in range(50)])["laden"]), m.PAKET)
        a = daten["auftraege"][0]
        a.update(status="fertig", fertig=time.time())
        self.assertEqual(len(anlegen(daten)), 1)                                                         # a pause in between
        a["fertig"] -= m.PAUSE + 1
        self.assertEqual(len(anlegen(daten)), 2)
        daten["auftraege"][1].update(status="laeuft", abgeholt=time.time() - m.HAENGT - 1)
        self.assertEqual(anlegen(daten)[1]["status"], "laeuft")                                          # the list came just now
        with patch.object(m, "HAENGT", -1):
            self.assertEqual(anlegen(daten)[1]["status"], "verloren")
        m.einstellen(False)
        self.assertEqual(len(anlegen({"auftraege": []})), 0)


if __name__ == "__main__":
    unittest.main()
