"""Offline tests: what a sentence wants from the light and which lamps get it (ADR-0228).

Run with python3 -B scripts/rag/test_lichtbitte.py. Home Assistant is replaced, no lamp is switched.
"""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rag import vorlesen  # noqa: E402

for name in ("homeassistant", "homeassistant.const", "homeassistant.core", "homeassistant.helpers", "homeassistant.helpers.area_registry",
             "homeassistant.helpers.device_registry", "homeassistant.helpers.entity_registry"):
    sys.modules.setdefault(name, MagicMock())
paket = types.ModuleType("mnemo_komponente")
paket.__path__ = [str(vorlesen._KOMPONENTE)]
sys.modules["mnemo_komponente"] = paket
from mnemo_komponente import licht  # noqa: E402
from mnemo_komponente.lichtbitte import lichtbitte  # noqa: E402

RAEUME = ["Wohnzimmer", "Küche", "Schlafzimmer", "Werkstatt", "Badezimmer", "Bad"]
LAMPEN = ["Stehlampe1", "Stehlampe2", "Kleine Lampe", "WohnzimmerDecke", "Küche"]


def bitte(satz):
    return lichtbitte(satz, RAEUME, LAMPEN)


def lampe(name, raum, kann, an=False, da=True, kelvin=None, govee=False, hell=0):
    return {"id": "light." + name.lower(), "name": name, "raum": raum, "an": an, "da": da, "govee": govee, "kann": set(kann), "min": 2000, "max": 6500, "kelvin": kelvin, "hell": hell}


class SatzTest(unittest.TestCase):
    def test_weisstoene(self):
        for satz, kelvin in (("Mnemo, schalte das Licht auf warmweiß", 2700), ("Schalte das Licht auf warm weiß.", 2700), ("Mach das Licht warmweiss", 2700),
                             ("stelle das Licht im Schlafzimmer auf Kaltweiß", 5500), ("Mach die Werkstatt gemütlich", 2700), ("Licht auf Tageslicht", 6500),
                             ("Kannst du das Licht auf 3000 Kelvin stellen?", 3000), ("Licht wie Kerzenschein bitte", 2000), ("Mach das Licht weiß", 4000)):
            with self.subTest(satz):
                self.assertEqual(bitte(satz)["kelvin"], kelvin)

    def test_farben(self):
        for satz, farbe in (("Schalte das Licht in der Werkstatt auf rot", (255, 0, 0)), ("mach das Wohnzimmerlicht türkis", (0, 220, 200)), ("Färbe die Stehlampe hellblau", (110, 180, 255))):
            with self.subTest(satz):
                self.assertEqual(bitte(satz)["farbe"], farbe)
        self.assertEqual((bitte("mach das Wohnzimmerlicht türkis")["raum"], bitte("Färbe die Stehlampe hellblau")["lampe"]), ("Wohnzimmer", "Stehlampe"))
        self.assertEqual(bitte("Stell die Kleine Lampe auf blau, 30 Prozent")["prozent"], 30)
        self.assertEqual((bitte("Mach das Licht etwas wärmer")["waermer"], bitte("Mach das Licht kälter")["waermer"]), (1, -1))
        self.assertTrue(bitte("Alle Lichter auf blau")["alle"])

    def test_helligkeit(self):
        """Home Assistant took these for a shutter or the volume (2027-01-02)."""
        for satz, prozent in (("Stelle das Licht im Badezimmer auf 50 Prozent", 50), ("Licht im Bad auf 30%", 30), ("Dimme das Licht im Bad auf 20 Prozent", 20),
                              ("Mach das Licht im Bad ganz hell", 100), ("Stell das Badlicht auf maximum", 100), ("Mach das Licht ganz dunkel", 5)):
            with self.subTest(satz):
                self.assertEqual((bitte(satz)["prozent"], "heller" in bitte(satz)), (prozent, False))
        for satz, stufe in (("Mach das Licht im Badezimmer heller", 1), ("Mach das Licht im Bad etwas dunkler", -1), ("Dimme das Licht im Bad", -1), ("Mach das Wohnzimmer heller", 1),
                            ("Kannst du das Licht dimmen?", -1)):
            with self.subTest(satz):
                self.assertEqual(bitte(satz)["heller"], stufe)
        self.assertEqual([bitte(s)["raum"] for s in ("Mach das Licht im Bad rot", "Badezimmerlicht blau", "Mach das Licht beim Badminton rot")], ["Bad", "Badezimmer", ""])

    def test_anderes_bleibt_anderes(self):
        for satz in ("Schalte das Licht aus", "Mach das Licht im Bad an", "Warum ist der Himmel blau?", "Welche Farbe hat das Licht der Sonne?",
                     "Mach die rote Lampe an", "Mach es wärmer im Badezimmer", "Stelle die Heizung wärmer", "Ist das Licht im Wohnzimmer blau?", "Was bedeutet warmweiß?",
                     "Kannst du mir erklären, warum das Licht blau ist?", "Wie warm ist es im Schlafzimmer?", "Mir ist kalt",
                     "Stelle die Lautstärke im Wohnzimmer auf 30 Prozent", "Rollladen im Bad auf 50 Prozent", "Mach den Bildschirm im Wohnzimmer dunkler", "Mach die Musik lauter",
                     "Warum wird es draußen dunkler?", "Wie viel Prozent der Lampen sind an?", "Schalte das Licht im Bad aus"):
            with self.subTest(satz):
                self.assertIsNone(bitte(satz))


class LampenTest(unittest.TestCase):
    def auftrag(self, satz, lampen, raum="Wohnzimmer"):
        w = bitte(satz)
        return licht.auftrag(w, lampen, w["raum"] or raum)

    def test_nur_was_schon_leuchtet(self):
        lampen = [lampe("Decke", "Wohnzimmer", ["color_temp", "rgb"], an=True), lampe("Stehlampe1", "Wohnzimmer", ["color_temp"]), lampe("Fern", "Küche", ["rgb"], an=True)]
        self.assertEqual(self.auftrag("Schalte das Licht auf warmweiß", lampen), ([("light.decke", {"color_temp_kelvin": 2700})], "Okay, Wohnzimmer: warmweiß."))
        lampen[0]["an"] = False                                     # dark room: all of them come on
        self.assertEqual(len(self.auftrag("Schalte das Licht auf warmweiß", lampen)[0]), 2)

    def test_heller_und_dunkler(self):
        bad = [lampe("Hue", "Badezimmer", ["brightness"], an=True, hell=40), lampe("Govee", "Badezimmer", ["color_temp", "rgb"], an=True, hell=90), lampe("Aus", "Badezimmer", ["rgb"])]
        self.assertEqual(self.auftrag("Stelle das Licht im Badezimmer auf 50 Prozent", bad)[0], [("light.hue", {"brightness_pct": 50}), ("light.govee", {"brightness_pct": 50})])
        self.assertEqual(self.auftrag("Mach das Licht im Badezimmer heller", bad), ([("light.hue", {"brightness_pct": 65}), ("light.govee", {"brightness_pct": 100})], "Okay, Badezimmer: heller, jetzt 65 Prozent."))
        bad[0]["hell"] = 10
        self.assertEqual(self.auftrag("Mach das Licht im Badezimmer dunkler", bad)[0][0][1], {"brightness_pct": 5})      # never off by itself
        aus = [lampe("Hue", "Badezimmer", ["brightness"])]
        self.assertEqual(self.auftrag("Dimme das Licht im Badezimmer", aus), ([], "Badezimmer: Da ist gerade kein Licht an."))
        self.assertEqual(self.auftrag("Mach das Licht im Badezimmer heller", aus)[0], [("light.hue", {"brightness_pct": 50})])
        self.assertEqual(self.auftrag("Mach das Licht im Badezimmer auf 20 Prozent", [lampe("Dose", "Badezimmer", ["onoff"])])[1], "Dose kann nur an und aus.")
        self.assertEqual(self.auftrag("Mach das Licht im Badezimmer lila, 30 Prozent", bad), ([("light.govee", {"brightness_pct": 30, "rgb_color": [150, 0, 255]})], "Okay, Badezimmer: lila, 30 Prozent."))

    def test_ehrliche_antworten(self):
        weiss, dimmbar = lampe("Lampe A", "Küche", ["color_temp"]), lampe("Lampe B", "Küche", ["brightness"])
        self.assertEqual(self.auftrag("Mach das Licht rot", [weiss], "Küche"), ([], "Lampe A kann nur Weißtöne."))
        self.assertEqual(self.auftrag("Mach das Licht warmweiß", [dimmbar], "Küche"), ([], "Lampe B kann nur heller und dunkler."))
        tot = [lampe("Stehlampe1", "Wohnzimmer", ["rgb"], da=False), lampe("Stehlampe2", "Wohnzimmer", ["rgb"], da=False)]
        self.assertEqual(self.auftrag("Mach das Licht rot", tot), ([], "Stehlampe1 und Stehlampe2 antworten gerade nicht. Ist der Strom an?"))
        # Real case: the lamp had power, only its own app blocked the home network.
        self.assertIn("LAN-Steuerung", self.auftrag("Mach das Licht lila", [lampe("Decke", "Wohnzimmer", ["rgb"], da=False, govee=True)])[1])
        aufrufe, antwort = self.auftrag("Mach das Licht rot", [*tot[:1], lampe("Decke", "Wohnzimmer", ["rgb"])])
        self.assertEqual((aufrufe, antwort), ([("light.decke", {"rgb_color": [255, 0, 0]})], "Okay, Wohnzimmer: rot. Stehlampe1 antwortet gerade nicht."))

    def test_grenzen_und_schritte(self):
        an = lampe("Decke", "Wohnzimmer", ["color_temp"], an=True, kelvin=2300)
        self.assertEqual(self.auftrag("Mach das Licht wärmer", [an])[0], [("light.decke", {"color_temp_kelvin": 2000})])        # not below what it can
        self.assertEqual(self.auftrag("Mach das Licht kälter", [an])[0], [("light.decke", {"color_temp_kelvin": 3000})])
        self.assertEqual(self.auftrag("Licht blau, 40 Prozent", [lampe("X", "Wohnzimmer", ["hs"])])[0], [("light.x", {"brightness_pct": 40, "rgb_color": [0, 0, 255]})])


if __name__ == "__main__":
    unittest.main()
