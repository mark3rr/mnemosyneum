# =============================================================================
# test_anmeldung.py -- password for the dashboard (ADR-0222)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_anmeldung.py
# Temporary folder only; the clock is moved, nothing waits for real.
# =============================================================================
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anmeldung as a  # noqa: E402


class AnmeldungTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.uhr = 1_000_000.0
        for name, wert in (("ORDNER", Path(ordner.name) / "a"), ("SCRYPT", {**a.SCRYPT, "n": 2 ** 4})):
            p = mock.patch.object(a, name, wert)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(a.time, "time", side_effect=lambda: self.uhr)
        p.start()
        self.addCleanup(p.stop)
        a._fehler.clear()

    def test_ohne_passwort_offen_kaputte_datei_zu(self):
        self.assertFalse(a.gesetzt())
        a.setzen("langes Passwort")
        self.assertTrue(a.gesetzt())
        (a.ORDNER / "passwort.json").write_text("{kaputt")
        self.assertTrue(a.gesetzt())
        with self.assertRaises(a.AnmeldeFehler):
            a.pruefen("langes Passwort", "x")

    def test_nichts_im_klartext(self):
        a.setzen("langes Passwort")
        token = a.beginnen(True, "iPhone · Safari")
        alles = "".join(f.read_text() for f in a.ORDNER.iterdir())
        self.assertNotIn("langes", alles)
        self.assertNotIn(token, alles)
        self.assertEqual({f.stat().st_mode & 0o777 for f in a.ORDNER.iterdir()}, {0o600})
        with self.assertRaises(a.AnmeldeFehler):
            a.setzen("kurz")

    def test_raten_wird_gebremst(self):
        a.setzen("langes Passwort")
        for _ in range(3):
            with self.assertRaises(a.AnmeldeFehler) as f:
                a.pruefen("falsch", "handy")
            self.assertEqual(f.exception.code, 401)
        with self.assertRaises(a.AnmeldeFehler) as f:
            a.pruefen("langes Passwort", "handy")                       # even the right one has to wait
        self.assertEqual(f.exception.code, 429)
        a.pruefen("langes Passwort", "laptop")                          # another device is not held up
        self.uhr += 11
        a.pruefen("langes Passwort", "handy")
        self.assertEqual(a._wartezeit("handy", self.uhr), 0)
        for n in range(a.FEHLER_ALLE + 1):                              # guessing from many addresses
            with self.assertRaises(a.AnmeldeFehler):
                a.pruefen("falsch", f"g{n}")
        self.assertGreater(a._wartezeit("ganz neu", self.uhr), 0)

    def test_dauer(self):
        kurz, lang = a.beginnen(False, "x"), a.beginnen(True, "y")
        self.uhr += a.KURZ_S + 1
        self.assertEqual((a.gueltig(kurz), a.gueltig(lang)), (False, True))
        self.uhr += a.LANG_S - 10                                       # counts from the last use
        self.assertTrue(a.gueltig(lang))
        self.uhr += a.LANG_S + 10
        self.assertFalse(a.gueltig(lang))
        for unsinn in (None, "", "x", "y" * 500):
            self.assertFalse(a.gueltig(unsinn))

    def test_beenden(self):
        x, y, z = (a.beginnen(True, n) for n in "xyz")
        a.beenden(token=x)
        self.assertEqual([a.gueltig(t) for t in (x, y, z)], [False, True, True])
        a.beenden(sitzung_id=next(s["id"] for s in a.liste(y) if not s["diese"]))
        self.assertEqual([s["geraet"] for s in a.liste(y)], ["y"])
        w = a.beginnen(True, "w")
        a.beenden(ausser=y)
        self.assertEqual([a.gueltig(t) for t in (y, w)], [True, False])
        a.setzen("neues Passwort")                                      # a new password signs everybody out
        self.assertFalse(a.gueltig(y))

    def test_ziel_nur_auf_diesem_server(self):
        for ziel in ("/jobs?x=1", "/", "https://server.test:9443/jobs", "https://server.test/csr-editor/"):
            self.assertEqual(a.ziel_erlaubt(ziel, "server.test:1443"), ziel)
        for ziel in ("//boese.test", "https://boese.test/", "javascript:alert(1)", "http://server.test/", "https://server.test@boese.test/", "/\\boese.test", "\t//boese.test", ""):
            self.assertEqual(a.ziel_erlaubt(ziel, "server.test:1443"), "/", ziel)

    def test_geraetename(self):
        self.assertEqual(a.geraetename("Mnemo-App (iPhone)"), "iPhone · Mnemo-App")
        self.assertEqual(a.geraetename("Mozilla/5.0 (Windows NT 10.0) AppleWebKit Chrome/140 Safari/537 Edg/140"), "Windows · Edge")
        self.assertEqual(a.geraetename(""), "Gerät · Browser")

    def test_cookie(self):
        kopf = a.cookie_kopf("abc", True)
        for teil in ("Secure", "HttpOnly", "SameSite=Lax", "Path=/", "Max-Age="):
            self.assertIn(teil, kopf)
        self.assertNotIn("Max-Age", a.cookie_kopf("abc", False))         # gone when the browser closes
        self.assertIn("Max-Age=0", a.cookie_kopf("", False))
        self.assertEqual(a.aus_cookie(f"x=1; {a.COOKIE}=abc; y=2"), "abc")
        self.assertIsNone(a.aus_cookie("x=1"))


if __name__ == "__main__":
    unittest.main()
