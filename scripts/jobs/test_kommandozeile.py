"""Offline tests: the command line of the dashboard (ADR-0232).

Run with python3 -B scripts/jobs/test_kommandozeile.py. A real pseudo terminal, but "cat" and "bash"
instead of the server's tmux; files only in a temporary folder.
"""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anmeldung  # noqa: E402
import kommandozeile as k  # noqa: E402

PASSWORT = "nur zum testen"
ID = "0123456789abcdef"


class KommandozeileTest(unittest.TestCase):
    befehl = ["cat"]

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        for ziel, name, wert in ((anmeldung, "ORDNER", Path(t.name)), (k, "ZULETZT", Path(t.name) / "kommandozeile.json"), (k, "_anhaengen", lambda f: self.befehl)):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        anmeldung._fehler.clear()
        k._zugaenge.clear()
        anmeldung.setzen(PASSWORT)

    def auf(self):
        return k.oeffnen(PASSWORT, "10.0.0.2", "iPhone · Safari")

    def laufen(self, token):
        """Connects like a page; returns (connection, what was shown so far, thread)."""
        v, zeigt = k.verbinden(token, ID, "server", 80, 24), bytearray()

        def strom():
            try:
                k.uebertragen(v, zeigt.extend)
            finally:
                k.trennen(v)
        th = threading.Thread(target=strom, daemon=True)
        th.start()
        return v, zeigt, th

    def warten(self, bedingung):
        ende = time.time() + 5
        while not bedingung() and time.time() < ende:
            time.sleep(0.02)
        self.assertTrue(bedingung())

    def fehler(self, code, tun, *args):
        with self.assertRaises((k.CliFehler, anmeldung.AnmeldeFehler)) as f:
            tun(*args)
        self.assertEqual(f.exception.code, code)

    def test_zu_ohne_passwort(self):
        self.fehler(401, k.oeffnen, "falsch", "10.0.0.2", "")
        for token in (None, "", "erfunden"):
            self.fehler(401, k.verbinden, token, ID, "server", 80, 24)
            self.fehler(401, k.eingeben, token, ID, "x")
        anmeldung.entfernen()                              # a dashboard without a password: stays closed
        self.fehler(409, k.oeffnen, "", "10.0.0.2", "")
        self.assertFalse(k.stand()["passwort_gesetzt"])

    def test_raten_wird_gebremst(self):
        for _ in range(3):
            self.fehler(401, k.oeffnen, "falsch", "10.0.0.9", "")
        self.fehler(429, k.oeffnen, PASSWORT, "10.0.0.9", "")

    def test_tippen_und_sehen(self):
        token = self.auf()
        v, zeigt, th = self.laufen(token)
        k.eingeben(token, ID, "Grüße\r")
        self.warten(lambda: zeigt.decode().count("Grüße") == 2)     # the echo and the answer of cat
        self.fehler(401, k.eingeben, "fremd", ID, "x")
        self.fehler(404, k.eingeben, self.auf(), ID, "x")            # another opening does not reach this window
        self.fehler(413, k.eingeben, token, ID, "x" * (k.MAX_EINGABE + 1))
        k.schliessen(token)
        th.join(6)
        self.assertEqual((k._verbindungen, v["zu"], v["prozess"].poll() is not None), ({}, True, True))
        self.fehler(401, k.eingeben, token, ID, "x")

    def test_groesse_kommt_an(self):
        self.befehl = ["bash", "--norc", "-c", "trap 'stty size' WINCH; while :; do sleep 0.05; done"]
        token = self.auf()
        _, zeigt, th = self.laufen(token)
        time.sleep(0.3)
        k.groesse(token, ID, 47, 19)
        self.warten(lambda: b"19 47" in zeigt)
        self.fehler(400, k.groesse, token, ID, "viel", 1)
        k.schliessen()
        th.join(6)
        self.assertFalse(th.is_alive())

    def test_laeuft_ab(self):
        token = self.auf()
        with mock.patch.object(k, "LEERLAUF_S", 0):
            self.fehler(401, k.verbinden, token, ID, "server", 80, 24)
        token = self.auf()
        with mock.patch.object(k, "HOECHSTENS_S", 0):
            self.fehler(401, k.verbinden, token, ID, "server", 80, 24)

    def test_neues_passwort_wirft_hinaus(self):
        """job_api.py calls schliessen() when the password changes."""
        token = self.auf()
        k.schliessen()
        self.fehler(401, k.eingeben, token, ID, "x")


if __name__ == "__main__":
    unittest.main()
