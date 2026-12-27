# =============================================================================
# test_stimmen.py -- own voices: rating recordings and using the best (ADR-0212)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_stimmen.py   (needs ffmpeg and numpy)
# Works in a temporary folder with synthetic sound; OmniVoice is never touched.
# =============================================================================
import io
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pegel  # noqa: E402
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


class PegelTest(unittest.TestCase):
    """Every spoken answer passes ton_angleichen() (ha_tts.synthesize)."""

    @staticmethod
    def _sprachpegel(audio):
        roh = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                             input=audio, capture_output=True).stdout
        return float(np.percentile(pegel.rahmen_dbfs(np.frombuffer(roh, dtype=np.float32), 16000), 60))

    def test_leise_und_laut_werden_gleich(self):
        for staerke in (0.006, 0.9):
            neu, typ = pegel.ton_angleichen(ton(4, rauschen=0.00001, pegel=staerke))
            self.assertEqual(typ, "audio/mpeg")
            self.assertAlmostEqual(self._sprachpegel(neu), pegel.SPRACHE_DBFS, delta=1.5)

    def test_tempo_verkuerzt_ohne_die_tonhoehe_zu_aendern(self):
        def lesen(audio):
            roh = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                                 input=audio, capture_output=True).stdout
            x = np.frombuffer(roh, dtype=np.float32)
            return len(x) / 16000, float(np.argmax(np.abs(np.fft.rfft(x))) * 16000 / len(x))
        original = ton(6)
        (lang, ton_a), (kurz, ton_b) = lesen(original), lesen(pegel.ton_angleichen(original, 1.2)[0])
        self.assertAlmostEqual(kurz, lang / 1.2, delta=0.15)
        self.assertAlmostEqual(ton_a, ton_b, delta=6)

    def test_stille_bleibt_stille(self):
        self.assertIsNone(pegel.ton_angleichen(ton(2, rauschen=0.0002, pegel=0)))


class StimmenTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        sm.STIMMEN = Path(tmp.name) / "stimmen"
        sm.CFG = Path(tmp.name) / "stimme.json"
        self.neu_geladen = 0
        sm._reload = self._zaehlen
        self.ha = []
        sm._ueberall = lambda name: self.ha.append(name) or True   # never the real Home Assistant

    def _zaehlen(self):
        self.neu_geladen += 1

    def _auf(self, audio, name="Alex", gehoert=SATZ):
        return sm.aufnehmen(name, SATZ, audio, hoeren=lambda pcm: gehoert)

    def test_bessere_aufnahme_wird_nur_vorgeschlagen(self):
        erste = self._auf(ton(6, rauschen=0.02))
        self.assertTrue(erste["verwendet"])
        gute = self._auf(ton(6))
        self.assertGreater(gute["punkte"], erste["punkte"])
        self.assertEqual((gute["verwendet"], gute["besser"]), (False, True))
        self.assertFalse(self._auf(ton(1.5))["besser"])
        stand = sm.einzeln("alex")
        self.assertEqual((stand["aktiv"], stand["vorschlag"]), (erste["id"], gute["id"]))
        self.assertEqual(self.neu_geladen, 1)
        self.assertEqual(sm.festlegen("alex", gute["id"])["vorschlag"], "")
        self.assertEqual(self.neu_geladen, 2)

    def test_leise_aufnahme_wird_angehoben_und_abgewertet(self):
        """2026-12-26: a -47 dBFS recording got 100 points and made the answers barely audible."""
        normal, leise = self._auf(ton(6)), self._auf(ton(6, rauschen=0.00001, pegel=0.006))
        self.assertEqual(leise["hinweis"], "leise")
        self.assertLess(leise["punkte"], normal["punkte"])
        for a in (normal, leise):
            with wave.open(str(sm._ordner("alex") / "aufnahmen" / f"{a['id']}.wav")) as w:
                x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16) / 32768
            db = pegel.rahmen_dbfs(x, 24000)
            self.assertAlmostEqual(float(np.percentile(db, 60)), pegel.SPRACHE_DBFS, delta=1.5)
            self.assertLess(np.abs(x).max(), 0.95)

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

    def test_tempo_und_stimme_bleiben_nebeneinander(self):
        self._auf(ton(6))
        sm.tempo_setzen(1.2)
        sm.waehlen("alex")
        self.assertEqual((sm.liste()["gewaehlt"], sm.liste()["tempo"]), ("alex", 1.2))
        sm.loeschen("alex")
        self.assertEqual((sm.liste()["gewaehlt"], sm.liste()["tempo"]), ("", 1.2))
        self.assertEqual(self.ha, ["alex", ""])            # chosen, then back to the default voice
        with self.assertRaises(sm.StimmeFehler):
            sm.tempo_setzen(9)

    def test_loeschen(self):
        a, b = self._auf(ton(6, rauschen=0.02)), self._auf(ton(6))
        self.assertEqual(sm.aufnahme_loeschen("alex", a["id"])["aktiv"], b["id"])   # the one in use
        a = b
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
        self.assertTrue(self._auf(ton(6), name="alt")["besser"])                          # clearer: suggested

    def test_eingebaute_stimme_bleibt_unberuehrt(self):
        d = sm.STIMMEN / "de_DE" / "lena"
        d.mkdir(parents=True)
        (d / "instruct.txt").write_text("female")
        with self.assertRaises(sm.StimmeFehler):
            self._auf(ton(6), name="Lena")
        self.assertFalse((d / "ref.wav").exists())


if __name__ == "__main__":
    unittest.main()
