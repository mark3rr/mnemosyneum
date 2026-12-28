# =============================================================================
# test_vorlesefluss.py -- reading aloud piece by piece (ADR-0207, firmware 1.0.55)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_vorlesefluss.py     (needs ffmpeg and numpy)
# =============================================================================
import io
import shutil
import subprocess
import sys
import unittest
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vorlesefluss as v  # noqa: E402


def ton(sekunden, hz=440):
    x = (np.sin(np.arange(int(v.RATE * sekunden)) * 2 * np.pi * hz / v.RATE) * 9000).astype(np.int16)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setparams((1, 2, v.RATE, 0, "NONE", ""))
        w.writeframes(x.tobytes())
    return b.getvalue(), len(x)


class StueckeTest(unittest.TestCase):
    def test_nichts_geht_verloren_und_stuecke_wachsen(self):
        text = " ".join(f"Das ist der Satz mit der Nummer {n} und er ist nicht besonders lang." for n in range(30))
        teile = v.stuecke(text)
        self.assertEqual(" ".join(teile), text)
        self.assertLess(len(teile[0]), 80)
        self.assertTrue(all(len(t) <= v.MAX_LAENGE for t in teile))
        self.assertGreater(len(teile[3]), 2 * len(teile[0]))

    def test_grenzfaelle(self):
        self.assertEqual(v.stuecke(""), [])
        self.assertEqual(v.stuecke("Ja."), ["Ja."])
        self.assertEqual(v.stuecke("Am 3. Februar kommt z. B. der Schornsteinfeger."), ["Am 3. Februar kommt z. B. der Schornsteinfeger."])
        lang = "wort " * 300
        self.assertEqual(" ".join(v.stuecke(lang)), lang.strip())
        self.assertTrue(all(0 < len(t) <= v.MAX_LAENGE for t in v.stuecke("x" * 1000)))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg fehlt")
class TonTest(unittest.TestCase):
    def test_ganze_bloecke_und_nahtlos(self):
        (a, na), (b, nb) = ton(1.234), ton(0.77, 880)
        x, y = v.bloecke(a), v.bloecke(b)
        self.assertEqual((len(x) % v.BLOCK, len(y) % v.BLOCK), (0, 0))
        self.assertIn(b"data", v.kopf()[:256])
        # As the terminal gets it: one head, blocks of both pieces, no true length.
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "pipe:1"], input=v.kopf() + x + y, capture_output=True)
        pcm = np.frombuffer(r.stdout, dtype=np.int16).astype(float)
        self.assertEqual(len(pcm), (len(x) + len(y)) // v.BLOCK * v.WERTE_JE_BLOCK)
        self.assertGreater(np.abs(pcm[:na]).max(), 8000)
        self.assertLess(np.abs(pcm[na + 50:len(x) // v.BLOCK * v.WERTE_JE_BLOCK - 50]).max(initial=0), 200)     # padding is silent
        anfang = len(x) // v.BLOCK * v.WERTE_JE_BLOCK
        spektrum = np.abs(np.fft.rfft(pcm[anfang:anfang + nb]))
        self.assertAlmostEqual(np.argmax(spektrum) * v.RATE / nb, 880, delta=3)

    def test_falsches_format(self):
        with self.assertRaises(Exception):
            v.bloecke(b"RIFFkaputt")


if __name__ == "__main__":
    unittest.main()
