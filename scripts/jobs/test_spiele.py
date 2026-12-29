"""Tests of the games collection (ADR-0227). Run: python3 -B scripts/jobs/test_spiele.py

No network and no device: the free library and the share of the handheld are stand-ins.
"""
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spiele_manager as s  # noqa: E402

EINTRAG = {"slug": "libbet", "title": "Libbet", "platform": "GB", "basepath": "database-gb", "gameLicense": "Zlib", "developer": [{"name": "A"}, {"name": "B"}],
           "website": ["https://example.org/libbet"], "files": [{"filename": "manual.pdf"}, {"filename": "libbet.gb", "default": True}], "screenshots": ["a.png"]}
LISTE = """  gb                                  D        0  Tue Jan  1 02:00:55 1980

\\roms\\gb
  .                                   D        0  Tue Jan  1 02:00:55 1980
  Mein Spiel (World).gb               A    32768  Tue Jan  1 02:00:55 1980
  gamelist.xml                        A       99  Tue Jan  1 02:00:55 1980

\\roms\\ports\\Quake
  pak0.pak                            A  9999999  Tue Jan  1 02:00:55 1980

\t\t58163328 blocks of size 1024. 1000 blocks available
"""


class SpieleTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.ort = Path(ordner.name)
        for name, wert in (("bibliothek", lambda: self.ort), ("EINSTELLUNG", self.ort / "e.json"), ("MIN_FREI", 0)):
            p = mock.patch.object(s, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def laden(self, name, inhalt=b"spiel", system=""):
        return s.hochladen(name, system, io.BytesIO(inhalt).read, len(inhalt))

    def test_hochladen_erkennt_das_system(self):
        g = self.laden("Tobu_Tobu Girl (World) [!].GB")
        self.assertEqual((g["system"], g["titel"]), ("gb", "Tobu Tobu Girl"))
        self.assertTrue((self.ort / "gb" / "Tobu_Tobu Girl (World) [!].gb").is_file())
        self.assertTrue(self.laden("anderer name.gb")["schon_da"])                        # same content, kept once
        self.assertEqual(self.laden("anderer name.gb", b"neu")["datei"], "anderer name.gb")
        self.assertEqual(len(s.uebersicht()["spiele"]), 2)
        self.assertEqual([p.name for p in self.ort.glob(".neu-*")], [])

    def test_zip_nach_dem_inhalt(self):
        def packen(*namen):
            b = io.BytesIO()
            with zipfile.ZipFile(b, "w") as z:
                for n in namen:
                    z.writestr(n, n)
            return b.getvalue()
        self.assertEqual(self.laden("a.zip", packen("x.sfc", "liesmich.txt"))["system"], "snes")
        self.assertEqual(self.laden("b.zip", packen("chip.u1", "chip.u2"))["system"], "fbneo")
        self.assertEqual(self.laden("c.zip", packen("y.gb"), "gbc")["system"], "gbc")
        with self.assertRaises(s.SpieleFehler):
            self.laden("d.zip", b"kein zip")

    def test_schlechte_namen(self):
        for name in ("spiel.exe", "ohneendung", ".gb", "", "../../etc/passwd"):
            with self.subTest(name), self.assertRaises(s.SpieleFehler):
                self.laden(name)
        g = self.laden('../../boese"; rm -r *.gb')
        self.assertRegex(g["datei"], r"^[\w .,()\[\]!&'+-]+$")
        self.assertEqual((self.ort / "gb" / g["datei"]).parent, self.ort / "gb")

    def test_aendern_und_loeschen(self):
        k = self.laden("a.gb")["id"]
        self.assertEqual((s.aendern(k, {"titel": "  Neu  "})["titel"], s.aendern(k, {"stern": True})["stern"]), ("Neu", True))
        s.loeschen(k)
        self.assertEqual((s.uebersicht()["spiele"], list((self.ort / "gb").iterdir())), ([], []))
        with self.assertRaises(s.SpieleFehler):
            s.datei("../../../etc")

    def test_freie_spiele(self):
        def holen(adresse, grenze):
            if "/api/search" in adresse:
                return json.dumps({"results": 1, "entries": [EINTRAG, {**EINTRAG, "slug": "x", "files": [{"filename": "x.exe"}]}]}).encode()
            if "/api/entry/" in adresse:
                return json.dumps(EINTRAG).encode()
            self.assertIn("/static/database-gb/entries/libbet/", adresse)
            return b"\x89PNG..." if adresse.endswith(".png") else b"rom"
        with mock.patch.object(s, "_holen", holen):
            d = s.frei_suchen("libbet")
            self.assertEqual([(e["slug"], e["von"], e["lizenz"], e["da"]) for e in d["treffer"]], [("libbet", "A, B", "Zlib", False)])
            g = s.frei_holen("libbet")
            self.assertEqual((g["system"], g["titel"], g["frei"], g["bild"]), ("gb", "Libbet", "libbet", "png"))
            self.assertTrue(s.bild(g["id"]).read_bytes().startswith(b"\x89PNG"))
            self.assertTrue(s.frei_suchen("libbet")["treffer"][0]["da"])
            with self.assertRaises(s.SpieleFehler):
                s.frei_holen("../boese")

    def test_geraet_lesen(self):
        self.laden("Mein Spiel (World).gb")
        with mock.patch.object(s, "_smb", return_value=LISTE):
            d = s.geraet()
        self.assertEqual([(g["system"], g["titel"], g["hier"]) for g in d["spiele"]], [("gb", "Mein Spiel", True)])     # no gamelist, no port
        self.assertEqual(d["frei"], 1024 * 1000)

    def test_letzte_adresse_wenn_der_name_schweigt(self):
        gut = [(0, 0, 0, "", ("192.168.7.5", 445))]
        with mock.patch.object(s.socket, "getaddrinfo", side_effect=[OSError(), gut, *[OSError()] * 4]), mock.patch.object(s.socket, "create_connection") as da:
            self.assertEqual(s._ip(), "192.168.7.5")
            self.assertEqual(s._ip(), "192.168.7.5")                        # the name is lost, the device still answers
            da.assert_called_once()
        with mock.patch.object(s.socket, "getaddrinfo", side_effect=OSError()), mock.patch.object(s.socket, "create_connection", side_effect=OSError()), self.assertRaises(s.SpieleFehler):
            s._ip()

    def test_wartet_bis_das_geraet_da_ist(self):
        k = self.laden("a.gb")["id"]
        aus = s.SpieleFehler("aus", 409)
        with mock.patch.object(s, "geraet", side_effect=aus):
            self.assertEqual(s.aufspielen_oder_merken([k]), {"unterwegs": False})
            self.assertEqual((s.uebersicht()["wartet"], s.nachliefern()), (1, False))
        with mock.patch.object(s, "geraet", return_value={"spiele": []}), mock.patch.object(s, "_smb", return_value="") as smb, mock.patch.object(s, "_spielliste") as liste:
            self.assertTrue(s.nachliefern())
            for faden in s.threading.enumerate():
                if faden.name == "spiele":
                    faden.join(5)
            self.assertTrue(any('put "' in b for ruf in smb.call_args_list for b in ruf.args[0]))
            liste.assert_called_once()
        self.assertEqual((s.uebersicht()["wartet"], s._auftrag["fehler"]), (0, ""))
        with self.assertRaises(s.SpieleFehler):
            s.aufspielen_oder_merken(["0" * 16])

    def test_spielliste_behaelt_fremde_eintraege(self):
        k = self.laden("a.gb")["id"]
        spiel = {**s._index()[k], "kennung": k, "titel": "Schöner Name", "text": "Worum es geht", "jahr": 1992}
        dort = {"liste": "<gameList><game><path>./a.gb</path><name>a</name><playcount>3</playcount></game><game><path>b.gb</path><name>B</name></game></gameList>"}

        def smb(befehle, zeit=60):
            for b in befehle:
                if b.startswith("get "):
                    Path(b.split('"')[1]).write_text(dort["liste"])
                elif b.startswith("put "):
                    dort["liste"] = Path(b.split('"')[1]).read_text()
                    dort["geschrieben"] = dort.get("geschrieben", 0) + 1
            return ""
        with mock.patch.object(s, "_smb", smb):
            s._spielliste("gb", [spiel])
            self.assertEqual(dort["liste"].count("<game>"), 2)
            for teil in ("<name>Schöner Name</name>", "<playcount>3</playcount>", "<name>B</name>", "<desc>Worum es geht</desc>", "19920101T000000"):
                self.assertIn(teil, dort["liste"])
            s._spielliste("gb", [spiel])                           # nothing new, nothing written
            self.assertEqual(dort["geschrieben"], 1)

    def test_abbruch_wird_wiederholt(self):
        with mock.patch.object(s.time, "sleep"), mock.patch.object(s, "_smb", side_effect=[s.SpieleFehler("weg"), s.SpieleFehler("weg"), ""]) as smb:
            s._mit_geduld(["ls"], 60)
            self.assertEqual(smb.call_count, 3)
            smb.side_effect = s.SpieleFehler("weg")
            with self.assertRaises(s.SpieleFehler):
                s._mit_geduld(["ls"], 60)

    def test_geraet_nur_im_heimnetz(self):
        with mock.patch.object(s.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("8.8.8.8", 445))]), self.assertRaises(s.SpieleFehler):
            s.geraet()
        for name in ("-N", "a b", "x;ls", "//fremd"):
            with self.subTest(name), self.assertRaises(s.SpieleFehler):
                s.adresse_setzen(name)

    def test_einstellungen_des_geraets(self):
        alt = "# Kopf\nsystem.splash.select=all\n;emulationstation.theme.folder=x\naudio.volume=90\n"
        neu, vorher = s._conf_aendern(alt, s.DESIGN_WERTE)
        self.assertIn("system.splash.select=custom\n", neu)
        self.assertTrue(neu.endswith("emulationstation.theme.folder=mnemo-boy\n"))
        self.assertEqual(vorher, {"emulationstation.theme.folder": None, "system.splash.select": "all"})
        wieder = s._conf_aendern(neu, vorher)[0]
        self.assertIn("system.splash.select=all\n", wieder)
        self.assertNotIn("\nemulationstation.theme.folder=", wieder)
        self.assertIn("audio.volume=90", wieder)

    def test_kein_befehl_im_namen(self):
        with mock.patch.object(s, "_smb", side_effect=AssertionError("reached the device")):
            for system, name in (("gb", 'a"; del *; "'), ("gb", "../x"), ("..", "a.gb"), ("gb", ""), ("gb", "a\nb")):
                with self.subTest(name), self.assertRaises(s.SpieleFehler):
                    s.auf_geraet_loeschen(system, name)


if __name__ == "__main__":
    unittest.main()
