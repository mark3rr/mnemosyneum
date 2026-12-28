# =============================================================================
# test_zeit_erinnerungen.py -- reminders with a time (ADR-0218)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_zeit_erinnerungen.py
# Own temporary file, nothing is sent.
# =============================================================================
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mitteilungen  # noqa: E402
import zeit_erinnerungen as z  # noqa: E402

ZONE = ZoneInfo("Europe/Berlin")
JETZT = datetime(2026, 12, 28, 9, 33, tzinfo=ZONE)              # a Monday

# sentence -> (expected time, expected text, repetition)
SAETZE = {
    "Erinnere mich in 20 Minuten an den Ofen": ("28.12. 09:53", "Ofen", ""),
    "erinnere mich an den Ofen in zwanzig Minuten.": ("28.12. 09:53", "Ofen", ""),
    "Erinnere mich in einer halben Stunde an die Wäsche": ("28.12. 10:03", "Wäsche", ""),
    "Erinnere mich in 1 Stunde und 15 Minuten ans Telefonieren": ("28.12. 10:48", "Telefonieren", ""),
    "Erinner mich in eineinhalb Stunden daran, den Müll rauszubringen": ("28.12. 11:03", "Müll rauszubringen", ""),
    "Erinnere mich um 18 Uhr an die Wäsche": ("28.12. 18:00", "Wäsche", ""),
    "Erinnere mich um 18:30 Uhr an die Wäsche": ("28.12. 18:30", "Wäsche", ""),
    "Erinnere mich um 18 Uhr 45 an die Wäsche": ("28.12. 18:45", "Wäsche", ""),
    "Erinnere mich um halb sieben an die Nachrichten": ("28.12. 18:30", "Nachrichten", ""),
    "Erinnere mich um viertel nach fünf an Tee": ("28.12. 17:15", "Tee", ""),
    "Erinnere mich um fünf vor halb neun an Tee": ("28.12. 20:25", "Tee", ""),
    "Erinnere mich um zehn nach acht an Tee": ("28.12. 20:10", "Tee", ""),
    "Erinnere mich um 8 Uhr morgens an Tee": ("29.12. 08:00", "Tee", ""),
    "Erinnere mich morgen um 9 an den Anruf": ("29.12. 09:00", "Anruf", ""),
    "Erinnere mich morgen um 3 an den Anruf": ("29.12. 15:00", "Anruf", ""),
    "Erinnere mich morgen früh an den Anruf": ("29.12. 08:00", "Anruf", ""),
    "Kannst du mich morgen Abend um 8 an die Pflanzen erinnern?": ("29.12. 20:00", "Pflanzen", ""),
    "Erinnere mich heute Abend daran, dass ich Mama anrufen muss": ("28.12. 19:00", "Mama anrufen", ""),
    "Erinnere mich übermorgen an den Termin": ("30.12. 09:00", "Termin", ""),
    "Erinnere mich am Freitag um 9 Uhr an den Zahnarzt": ("01.01. 09:00", "Zahnarzt", ""),
    "Erinnere mich am Montag um 8 Uhr früh an die Tonne": ("04.01. 08:00", "Tonne", ""),
    "Erinnere mich nächsten Montag an die Tonne": ("04.01. 09:00", "Tonne", ""),
    "Erinnere mich am 3. Februar um 14 Uhr an die Steuer": ("03.02. 14:00", "Steuer", ""),
    "Erinnere mich am 3.2. um 14.30 Uhr an die Steuer": ("03.02. 14:30", "Steuer", ""),
    "Erinnere mich in 3 Tagen um 7 Uhr an das Paket": ("31.12. 07:00", "Paket", ""),
    "Erinnere mich in zwei Wochen an die Rechnung": ("11.01. 09:00", "Rechnung", ""),
    "Erinnere mich jeden Tag um 8 Uhr an die Vitamine": ("29.12. 08:00", "Vitamine", "täglich"),
    "Erinnere mich werktags um 17 Uhr an die Pause": ("28.12. 17:00", "Pause", "werktags"),
    "Erinnere mich jeden Donnerstag um 19 Uhr an die Tonne": ("31.12. 19:00", "Tonne", "donnerstag"),
    "Weck mich um 7 Uhr": ("29.12. 07:00", "Aufstehen", ""),
    "Weck mich um 11": ("28.12. 11:00", "Aufstehen", ""),
    "Weck mich um 2": ("28.12. 14:00", "Aufstehen", ""),
    "Weck mich heute Abend um 7": ("28.12. 19:00", "Aufstehen", ""),
    "Weck mich morgen um 7": ("29.12. 07:00", "Aufstehen", ""),
    "Stell einen Timer auf 10 Minuten": ("28.12. 09:43", "Timer", ""),
    "Timer 5 Minuten": ("28.12. 09:38", "Timer", ""),
    "Timer 8 Minuten für die Nudeln": ("28.12. 09:41", "Nudeln", ""),
    "Stell mir bitte einen 8 Minuten Timer für Nudeln": ("28.12. 09:41", "Nudeln", ""),
    "Timer auf eine halbe Stunde": ("28.12. 10:03", "Timer", ""),
    # As speech recognition wrote it down on the terminal, and other orders of the words.
    "Timer, zwei Minuten.": ("28.12. 09:35", "Timer", ""),
    "Timer: zwei Minuten": ("28.12. 09:35", "Timer", ""),
    "Timer. Zwei Minuten.": ("28.12. 09:35", "Timer", ""),
    "Timer - 2 Minuten": ("28.12. 09:35", "Timer", ""),
    "2-Minuten-Timer": ("28.12. 09:35", "Timer", ""),
    "Zwei Minuten Timer bitte": ("28.12. 09:35", "Timer", ""),
    "Mach einen Timer, zwei Minuten.": ("28.12. 09:35", "Timer", ""),
    "Timer, 8 Minuten, für die Nudeln.": ("28.12. 09:41", "Nudeln", ""),
    "Stille einen Timer auf zwei Minuten.": ("28.12. 09:35", "Timer", ""),
    "Teimer zwei Minuten": ("28.12. 09:35", "Timer", ""),
    "Kannst du einen Timer auf zwei Minuten stellen?": ("28.12. 09:35", "Timer", ""),
    "Kannst du mir bitte für die Pizza einen Timer auf 12 Minuten stellen?": ("28.12. 09:45", "Pizza", ""),
    "Nudeltimer 8 Minuten": ("28.12. 09:41", "Nudel", ""),
    "Timer 1 Stunde 30 Minuten": ("28.12. 11:03", "Timer", ""),
    "Timer Tee grün 3 Minuten": ("28.12. 09:36", "Tee grün", ""),
    "Stelle den Wecker auf 7 Uhr": ("29.12. 07:00", "Aufstehen", ""),
    "Wecker, 6 Uhr 30.": ("29.12. 06:30", "Aufstehen", ""),
    "Stell den Wecker auf morgen, 8 Uhr": ("29.12. 08:00", "Aufstehen", ""),
    "Wecker jeden Tag um 7": ("29.12. 07:00", "Aufstehen", "täglich"),
    "Erinnere mich, in zwei Minuten, an den Ofen.": ("28.12. 09:35", "Ofen", ""),
    "Erinnerung um 18 Uhr: Ofen": ("28.12. 18:00", "Ofen", ""),
    "Erinnere mich um 12 an 2 Kisten Wasser": ("28.12. 12:00", "2 Kisten Wasser", ""),
    "Erinnere mich in 5 Minuten an: Tee, grün": ("28.12. 09:38", "Tee, grün", ""),
    "Erinnere mich um Mitternacht ans Feuerwerk": ("29.12. 00:00", "Feuerwerk", ""),
}


class Basis(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        for ziel, name, wert in ((z, "DATEI", Path(ordner.name) / "z.json"), (mitteilungen, "KONFIG", Path(ordner.name) / "k.json"),
                                 (z, "_systemzone", lambda: "Europe/Berlin"), (mitteilungen.ha_tts, "handys", lambda: [])):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)
        z._rueckfragen.clear()

    def sag(self, satz, jetzt=JETZT):
        return z.antwort(satz, "t", jetzt)


class VerstehenTest(Basis):
    def test_saetze(self):
        for satz, (wann, was, wdh) in SAETZE.items():
            with self.subTest(satz):
                z.DATEI.unlink(missing_ok=True)
                antwort = self.sag(satz)
                self.assertEqual(len(z.offene()), 1, antwort)
                e = z.offene()[0]
                self.assertEqual((f"{datetime.fromtimestamp(e['wann'], ZONE):%d.%m. %H:%M}", e["text"], e["wdh"]), (wann, was, wdh))

    def test_antwort_nennt_tag_und_uhrzeit(self):
        self.assertEqual(self.sag("Erinnere mich um 6 an Tee"), "Gut, ich erinnere dich heute um 18 Uhr: Tee.")
        self.assertIn("jeden Tag um 8 Uhr: Vitamine", self.sag("Erinnere mich jeden Tag um 8 Uhr an die Vitamine"))
        self.assertEqual(self.sag("Weck mich morgen um 7"), "Wecker gestellt: morgen um 7 Uhr. Am Handy kommt nur eine Mitteilung.")

    def test_andere_saetze_bleiben_fragen(self):
        for satz in ("Das erinnert mich an früher", "Erinnerst du dich an gestern?", "Wie spät ist es?", "Wie funktionieren Erinnerungen auf dem iPhone?",
                     "Schalte um 18 Uhr das Licht ein", "Was ist ein Timer-Baustein?", "Woran hast du mich erinnert?"):
            with self.subTest(satz):
                self.assertIsNone(self.sag(satz))
        self.assertEqual(z.offene(), [])

    def test_vorbei_oder_unmoeglich(self):
        self.assertIn("schon vorbei", self.sag("Erinnere mich heute um 8 Uhr früh an Tee"))
        self.assertIn("gibt es nicht", self.sag("Erinnere mich am 31.2. an Tee"))
        self.assertEqual(z.offene(), [])

    def test_rueckfrage(self):
        self.assertEqual(self.sag("Erinnere mich an den Ofen"), "Wann soll ich dich erinnern?")
        self.assertIsNone(z.antwort("um 18 Uhr", "anderes Gerät", JETZT))
        self.assertIn("heute um 18 Uhr: Ofen", self.sag("um 18 Uhr"))
        self.sag("Erinnere mich an den Ofen")
        self.assertIsNone(self.sag("Wer war Goethe?"))             # changed the subject
        self.assertIsNone(self.sag("um 18 Uhr"))


class VerwaltenTest(Basis):
    def test_liste_und_loeschen(self):
        self.assertIn("keine offenen", self.sag("Welche Erinnerungen habe ich?"))
        for s in ("Erinnere mich um 18 Uhr an den Ofen", "Erinnere mich morgen um 9 an den Anruf", "Erinnere mich morgen um 10 an den Anruf bei Alex"):
            self.sag(s)
        self.assertIn("3 offene Erinnerungen: heute um 18 Uhr: Ofen; morgen um 9 Uhr: Anruf", self.sag("Welche Erinnerungen habe ich?"))
        self.assertIn("mehrere", self.sag("Lösch die Erinnerung an den Anruf"))
        self.assertIn("Gelöscht: heute um 18 Uhr: Ofen", self.sag("Lösch die Erinnerung an den Ofen"))
        self.assertIn("Gelöscht: morgen um 9 Uhr", self.sag("Lösche die Erinnerung um 9 Uhr"))
        self.assertIn("finde ich nicht", self.sag("Lösch die Erinnerung an die Katze"))
        self.assertIn("wirklich", self.sag("Lösch alle Erinnerungen"))
        self.assertEqual(len(z.offene()), 1)
        self.sag("Lösch wirklich alle Erinnerungen")
        self.assertEqual(z.offene(), [])

    def test_ausgeschaltet_wird_gesagt(self):
        mitteilungen.dienst_setzen(z.DIENST, aktiv=False)
        self.assertIn("ausgeschaltet", self.sag("Erinnere mich um 18 Uhr an den Ofen"))


class TimerTest(Basis):
    def test_stellen_rest_stoppen(self):
        self.assertIn("kein Timer", self.sag("Wie lange läuft der Timer noch?"))
        self.assertEqual(self.sag("Timer 8 Minuten für die Nudeln"), "Timer für Nudeln läuft: 8 Minuten.")
        self.assertEqual(self.sag("Wie lange läuft der Timer noch?", JETZT + z.timedelta(seconds=260)), "Nudeln: noch 3 Minuten und 40 Sekunden.")
        self.sag("Timer 90 Sekunden")
        self.assertIn("mehrere", self.sag("Stopp den Timer"))
        self.assertEqual(self.sag("Stopp den Timer für die Nudeln"), "Timer gestoppt.")
        self.assertEqual(self.sag("Timer 90 Sekunden stoppen"), "Timer gestoppt.")
        self.sag("Timer 90 Sekunden")
        self.assertEqual(self.sag("Timer aus"), "Timer gestoppt.")
        self.assertEqual(z.offene(), [])
        for satz in ("Timer stopp.", "Mach den Timer aus!", "Stoppe den Timer", "Timer, bitte abbrechen", "Schalte den Timer aus"):
            self.sag("Timer 90 Sekunden")
            self.assertEqual(self.sag(satz), "Timer gestoppt.", satz)

    def test_timer_und_wecker_getrennt_stoppen(self):
        self.sag("Weck mich morgen um 7")
        self.sag("Timer 5 Minuten")
        self.assertEqual(self.sag("Stopp alle Timer"), "Timer gestoppt.")
        self.assertEqual([e["text"] for e in z.offene()], ["Aufstehen"])
        self.assertIn("kein Timer", self.sag("Stopp den Timer"))
        self.assertEqual(self.sag("Schalte den Wecker aus"), "Der Wecker ist aus.")

    def test_rueckfrage_wie_lange(self):
        self.assertEqual(self.sag("Stelle einen Timer."), "Wie lange?")
        self.assertEqual(self.sag("Zwei Minuten."), "Timer läuft: 2 Minuten.")
        self.sag("Timer")
        self.assertIsNone(self.sag("Wer war Goethe?"))

    def test_terminal_bekommt_restsekunden(self):
        self.sag("Timer 10 Minuten")
        self.sag("Weck mich um 11 Uhr")
        self.sag("Erinnere mich um 12 Uhr an Tee")                  # a reminder does not ring
        self.assertEqual([(t["in_s"], t["text"]) for t in z.laufende_timer(JETZT.timestamp() + 60)], [(540, "Timer"), (5160, "Aufstehen")])

    def test_taeglicher_wecker_klingelt_jeden_tag(self):
        self.sag("Weck mich jeden Tag um 11 Uhr")
        jetzt = JETZT.timestamp()
        erster = z.laufende_timer(jetzt)[0]
        with z._aendern() as d:
            d["offen"][0]["wann"] += 86400
        zweiter = z.laufende_timer(jetzt + 86400)[0]
        self.assertEqual(erster["in_s"], zweiter["in_s"])
        self.assertNotEqual(erster["id"], zweiter["id"])           # the terminal keeps ids that rang

    def test_uebersicht_fuer_die_app(self):
        with mock.patch.object(z, "_jetzt", return_value=JETZT):
            self.sag("Timer 10 Minuten")
            self.sag("Erinnere mich um 12 Uhr an Tee")
            self.assertEqual([(e["zeit"] - int(JETZT.timestamp()), e["timer"], e["klingelt"], e["wann"]) for e in z.uebersicht()],
                             [(600, True, True, "Timer, noch 10 Minuten"), (8820, False, False, "heute um 12 Uhr")])

    def test_licht_und_co_bleiben_beim_haus(self):
        for satz in ("Schalte das Licht aus", "Stopp", "Wie lange dauert ein Flug nach Rom?", "Wie funktioniert ein Timer?", "Wie stelle ich einen Timer auf 5 Minuten?", "Gibt es einen Timer für 5 Minuten Eier?",
                     "Der Timer in Excel löst nicht aus", "Welcher Wecker klingelt um 7 Uhr am lautesten?", "Was ist eine Erinnerung?", "Mach die Heizung an"):
            self.assertIsNone(self.sag(satz), satz)


class MeldenTest(Basis):
    def _faellig(self, wdh="", vor=5):
        with z._aendern() as d:
            d["offen"].append({"id": "a" * 12, "text": "Ofen", "wann": int(time.time()) - vor, "wdh": wdh})

    def _melden(self, **ergebnis):
        with mock.patch.object(mitteilungen, "senden", return_value=ergebnis) as s:
            return z.faellige_melden(), s

    def test_einmal(self):
        self._faellig()
        anzahl, s = self._melden(sent=1)
        self.assertEqual((anzahl, s.call_args.args), (1, ("zeiterinnerung", "Erinnerung", "Ofen")))
        self.assertEqual(self._melden(sent=1)[0], 0)
        self.assertTrue(z.fuer_terminal()[0]["text"].endswith(" Ofen"))
        self.assertEqual(z.fuer_terminal(time.time() + 13 * 3600), [])

    def test_nicht_zugestellt_kommt_noch_einmal(self):
        self._faellig()
        self._melden(sent=0)
        self.assertEqual(len(z.offene()), 1)
        self.assertEqual(self._melden(sent=1)[0], 0)               # not every second, but again after a pause
        with z._aendern() as d:
            d["offen"][0]["versuch"] -= z.WIEDERHOLEN_S
        self._melden(sent=1)
        self.assertEqual(z.offene(), [])

    def test_nach_ausfall_mit_hinweis(self):
        self._faellig(vor=3 * 86400)
        self.assertIn("war fällig am", self._melden(sent=1)[1].call_args.args[2])

    def test_wecker_klingelt_ueber_den_timer_dienst(self):
        self._faellig()
        with z._aendern() as d:
            d["offen"][0].update(text="Aufstehen", klingelt=True)
        self.assertEqual(self._melden(sent=1)[1].call_args.args[:3], ("timer", "Wecker", "Aufstehen"))
        with mock.patch.object(mitteilungen.ha_tts, "handys", lambda: ["mobile_app_x"]):
            self.assertEqual(self.sag("Weck mich morgen um 7"), "Wecker gestellt: morgen um 7 Uhr.")

    def test_wiederholung(self):
        self._faellig("täglich", vor=2 * 86400)
        self._melden(sent=1)
        self.assertTrue(0 < z.offene()[0]["wann"] - time.time() <= 86400 + 3600)   # +3600: change of daylight saving


if __name__ == "__main__":
    unittest.main()
