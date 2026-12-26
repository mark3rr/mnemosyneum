# =============================================================================
# test_stimmen.py -- own voices: rating recordings and using the best (ADR-0212)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_stimmen.py   (needs ffmpeg and numpy)
# Works in a temporary folder with synthetic sound; OmniVoice is never touched.
# =============================================================================
import io
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stimmen_manager as sm  # noqa: E402

SATZ = "Der Fuchs springt heute über den Bach"


def ton(sekunden: float, rauschen: float = 0.0005, pegel: float = 0.3) -> bytes:
    """Speech-like bursts (0.4 s sound, 0.1 s pause) over background noise, as WAV."""
    n = int(sekunden * 48000)
    zeit = np.arange(n) / 48000
    x = pegel * np.sin(2 * np.pi * 180 * zeit) * ((zeit % 0.5) < 0.4)
    x = np.clip(x + np.random.default_rng(1).normal(0, rauschen, n), -1, 1)
    puffer = io.BytesIO()
    with wave.open(puffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return puffer.getvalue()


class StimmenTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        sm.STIMMEN = Path(tmp.name) / "stimmen"
        sm.CFG = Path(tmp.name) / "stimme.json"
        self.neu_geladen = 0
        sm._reload = self._zaehlen

    def _zaehlen(self):
        self.neu_geladen += 1

    def _auf(self, audio, name="Alex", gehoert=SATZ):
        return sm.aufnehmen(name, SATZ, audio, hoeren=lambda pcm: gehoert)

    def test_bessere_aufnahme_wird_verwendet_schlechtere_nicht(self):
        erste = self._auf(ton(6, rauschen=0.02))
        self.assertTrue(erste["verwendet"])
        gute = self._auf(ton(6))
        self.assertGreater(gute["punkte"], erste["punkte"])
        self.assertTrue(gute["verwendet"])
        self.assertFalse(self._auf(ton(1.5))["verwendet"])
        self.assertEqual(self.neu_geladen, 2)            # the third one changed nothing
        self.assertEqual(sm.einzeln("alex")["aktiv"], gute["id"])

    def test_referenz_behaelt_die_volle_abtastrate(self):
        self._auf(ton(5))
        with wave.open(str(sm._ordner("alex") / "ref.wav")) as w:
            self.assertEqual((w.getframerate(), w.getnchannels()), (24000, 1))

    def test_hinweise(self):
        self.assertEqual(self._auf(ton(1.2))["hinweis"], "kurz")
        self.assertEqual(self._auf(ton(28))["hinweis"], "lang")
        self.assertEqual(self._auf(ton(6, rauschen=0.03))["hinweis"], "rauschen")
        self.assertEqual(self._auf(ton(6, pegel=1.6))["hinweis"], "laut")
        self.assertEqual(self._auf(ton(6))["hinweis"], "")

    def test_falscher_text_wird_abgewiesen_und_nicht_gespeichert(self):
        with self.assertRaises(sm.StimmeFehler):
            self._auf(ton(6), gehoert="etwas völlig anderes gesagt")
        self.assertEqual(sm.liste()["stimmen"], [])

    def test_ohne_spracherkennung_geht_es_trotzdem(self):
        def kaputt(pcm):
            raise OSError("not reachable")
        self.assertTrue(sm.aufnehmen("Alex", SATZ, ton(6), hoeren=kaputt)["verwendet"])

    def test_wahl_nach_gehoer_bleibt_bis_automatik(self):
        a = self._auf(ton(6, rauschen=0.02))
        b = self._auf(ton(6))
        self.assertEqual(sm.festlegen("alex", a["id"])["aktiv"], a["id"])
        c = self._auf(ton(7))
        self.assertFalse(c["verwendet"])
        self.assertIn(sm.festlegen("alex", "")["aktiv"], (b["id"], c["id"]))

    def test_loeschen(self):
        a, b = self._auf(ton(6, rauschen=0.02)), self._auf(ton(6))
        self.assertEqual(sm.aufnahme_loeschen("alex", b["id"])["aktiv"], a["id"])
        with self.assertRaises(sm.StimmeFehler):
            sm.aufnahme_loeschen("alex", a["id"])         # the only one left

    def test_alte_stimme_ohne_aufnahmen_wird_uebernommen(self):
        d = sm.STIMMEN / "de_DE" / "alt"
        d.mkdir(parents=True)
        with wave.open(io.BytesIO(ton(6))) as w:          # same sound, stored with 16 kHz as before
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)[::3]
        with wave.open(str(d / "ref.wav"), "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(x.tobytes())
        vorher = (d / "ref.wav").read_bytes()
        (d / "ref.txt").write_text(SATZ)
        alt = sm.einzeln("alt")
        self.assertEqual([a["id"] for a in alt["aufnahmen"]], [alt["aktiv"]])
        self.assertEqual(((d / "ref.wav").read_bytes(), self.neu_geladen), (vorher, 0))   # only looked at
        self.assertTrue(self._auf(ton(6), name="alt")["verwendet"])                       # clearer: replaces it

    def test_eingebaute_stimme_bleibt_unberuehrt(self):
        d = sm.STIMMEN / "de_DE" / "lena"
        d.mkdir(parents=True)
        (d / "instruct.txt").write_text("female")
        with self.assertRaises(sm.StimmeFehler):
            self._auf(ton(6), name="Lena")
        self.assertFalse((d / "ref.wav").exists())


if __name__ == "__main__":
    unittest.main()
