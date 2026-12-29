# =============================================================================
# test_terminal_seiten.py -- calendar, notes and lists for the Mnemo-Terminal (ADR-0229)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_terminal_seiten.py
# No Home Assistant, no proposal queue: both are replaced.
# =============================================================================
import datetime as dt
import json
import os
import sys
import tempfile
import time
import types
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import terminal_seiten as ts  # noqa: E402


class TermineTest(unittest.TestCase):
    def setUp(self):
        os.environ["TZ"] = "Europe/Berlin"
        time.tzset()
        self.jetzt = dt.datetime(2026, 12, 29, 18, 0).astimezone()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.cfg = Path(ordner.name) / "k.json"
        p = unittest.mock.patch.object(ts, "CFG", self.cfg)
        p.start()
        self.addCleanup(p.stop)

    def _termine(self, *ereignisse):
        self.fragen = []
        return ts.termine(self.jetzt, lambda pfad: self.fragen.append(pfad) or list(ereignisse))["termine"]

    def test_uhrzeit_ganztags_und_reihenfolge(self):
        t = self._termine({"start": {"dateTime": "2026-12-30T17:00:00+00:00"}, "end": {"dateTime": "2026-12-30T18:30:00+00:00"}, "summary": "Elternabend", "location": "Schule\nRaum 5"},
                          {"start": {"date": "2026-12-30"}, "end": {"date": "2026-12-31"}, "summary": "Oma"})
        self.assertEqual(t, [{"tag": "2026-12-30", "von": "", "bis": "", "titel": "Oma", "ort": ""},
                             {"tag": "2026-12-30", "von": "18:00", "bis": "19:30", "titel": "Elternabend", "ort": "Schule, Raum 5"}])

    def test_mehrere_tage_stehen_an_jedem_tag_und_nicht_in_der_vergangenheit(self):
        t = self._termine({"start": {"date": "2026-12-27"}, "end": {"date": "2027-01-01"}, "summary": "Urlaub"})
        self.assertEqual([z["tag"] for z in t], ["2026-12-29", "2026-12-30", "2026-12-31"])
        t = self._termine({"start": {"dateTime": "2026-12-30T22:00:00+01:00"}, "end": {"dateTime": "2026-12-31T02:00:00+01:00"}, "summary": "Nacht"})
        self.assertEqual([(z["tag"][-2:], z["von"], z["bis"]) for z in t], [("30", "22:00", ""), ("31", "", "02:00")])
        t = self._termine({"start": {"dateTime": "2026-12-30T22:00:00+01:00"}, "end": {"dateTime": "2026-12-31T00:00:00+01:00"}, "summary": "Bis Mitternacht"})
        self.assertEqual(len(t), 1)

    def test_doppelte_und_kaputte(self):
        e = {"start": {"date": "2026-12-30"}, "end": {"date": "2026-12-31"}, "summary": "Oma"}
        self.assertEqual(len(self._termine(e, e, {"start": None}, {"start": {"dateTime": "Quatsch"}})), 1)

    def test_eigene_kalender_nur_mit_gueltigem_namen(self):
        self.cfg.write_text(json.dumps({"kalender": ["calendar.a", "../states", "calendar.b"], "tage": 3}))
        self._termine()
        self.assertEqual([f.split("?")[0] for f in self.fragen], ["/api/calendars/calendar.a", "/api/calendars/calendar.b"])

    def test_home_assistant_weg(self):
        def weg(pfad):
            raise OSError
        with self.assertRaises(ts.SeitenFehler) as f:
            ts.termine(self.jetzt, weg)
        self.assertEqual(f.exception.code, 503)


class NotizTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        p = unittest.mock.patch.object(ts, "BEKANNT", Path(ordner.name) / "terminal" / "n.json")
        p.start()
        self.addCleanup(p.stop)
        self.da = []

    def test_wird_vorschlag_und_kommt_nur_einmal_an(self):
        n = {"id": "20261229-180000-123", "text": "Router braucht ein Netzteil\n12 Volt"}
        self.assertEqual([ts.notiz(n, self.da.append) for _ in range(3)], [n["id"]] * 3)
        self.assertEqual(self.da, [{"titel": "Router braucht ein Netzteil", "text": n["text"]}])
        self.assertNotIn("Router", ts.BEKANNT.read_text())           # ids only

    def test_abgelehnter_vorschlag_gilt_nicht_als_angekommen(self):
        def voll(p):
            raise ValueError
        n = {"id": "20261229-180000-124", "text": "x"}
        with self.assertRaises(ValueError):
            ts.notiz(n, voll)
        ts.notiz(n, self.da.append)
        self.assertEqual(len(self.da), 1)

    def test_unsinn(self):
        for body in ({}, {"id": "20261229-180000-1"}, {"id": "../../x", "text": "a"}, {"id": "20261229-180000-1", "text": "a" * 2001}):
            with self.assertRaises(ts.SeitenFehler):
                ts.notiz(body, self.da.append)
        self.assertEqual(self.da, [])

    def test_geht_durch_die_bestaetigung(self):                       # ADR-0191: the terminal only proposes
        import vorschlaege
        with unittest.mock.patch.object(vorschlaege, "vorschlagen", side_effect=lambda *a, **k: self.da.append((a, k)) or {"id": "1", "titel": "t"}):
            ts.notiz({"id": "20261229-180000-125", "text": "Hallo"})
        (name, _, parameter), rest = self.da[0]
        self.assertEqual((name, parameter["ordner"], parameter["text"], rest["von"]), ("notiz_anlegen", "Mnemo", "Hallo", "terminal"))


class ListenTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.cfg = Path(ordner.name) / "terminal-listen.json"
        for name, wert in (("BEKANNT_LISTEN", Path(ordner.name) / "l.json"), ("CFG_LISTEN", self.cfg)):
            p = unittest.mock.patch.object(ts, name, wert)
            p.start()
            self.addCleanup(p.stop)
        self.da = []
        self.lang = ("Sehr langer Eintrag " * 8).strip()
        eintraege = {"Haus": [{"titel": "Filter wechseln"}, {"titel": "Alt", "erledigt": True}, {"titel": self.lang}], "Einkaufen": [{"titel": "Milch"}], "KI-Aufgaben": [{"titel": "x"}]}
        self.quelle = types.SimpleNamespace(
            listen=lambda: {n: {"eintraege": e} for n, e in eintraege.items()}, mac_konfig=lambda: {"aktiv": True, "listen": ["KI-Aufgaben"]},
            offene_aenderungen=lambda ziel: [{"liste": "Haus", "titel": "Neu", "aktion": "hinzufuegen"}, {"liste": "Einkaufen", "titel": "Brot", "aktion": "hinzufuegen"}],
            vorschlagen=lambda *a: self.da.append(a))

    def test_nur_offenes_und_einkaufen_fehlt(self):
        haus, ki = ts.listen(self.quelle)["listen"]
        self.assertEqual((haus["name"], haus["eintraege"][0], len(haus["eintraege"]), haus["nur_lesen"]), ("Haus", "Filter wechseln", 2, False))
        self.assertLessEqual(len(haus["eintraege"][1]), 100)
        self.assertEqual(haus["wartet"], [{"titel": "Neu", "aktion": "hinzufuegen"}])
        self.assertTrue(ki["nur_lesen"])

    def test_aendern_ist_ein_vorschlag_und_kommt_einmal_an(self):
        a = {"id": "20261229-180000-1", "liste": "Haus", "titel": "Filter wechseln", "aktion": "abhaken"}
        for _ in range(3):
            ts.liste_aendern(a, self.quelle)
        self.assertEqual(self.da, [("Haus", "Filter wechseln", "abhaken")])
        ts.liste_aendern({**a, "id": "20261229-180000-2", "titel": self.lang[:100].strip()}, self.quelle)
        self.assertEqual(self.da[1][1], self.lang)                   # the full title, or the app would not find it

    def test_gekuerzter_titel_muss_eindeutig_sein(self):
        gleich = "Sehr langer Anfang, der sich nicht unterscheidet, "
        self.quelle.listen = lambda: {"Haus": {"eintraege": [{"titel": gleich + "rot"}, {"titel": gleich + "blau"}]}}
        with self.assertRaises(ts.SeitenFehler) as f:
            ts.liste_aendern({"id": "20261229-180000-5", "liste": "Haus", "titel": gleich[:40], "aktion": "abhaken"}, self.quelle)
        self.assertEqual((f.exception.code, self.da), (409, []))

    def test_abhaken_ohne_ja_nur_wo_erlaubt(self):                    # owner's decision 2026-12-29
        self.quelle.mac_konfig = lambda: {"listen": ["Einkaufen", "KI-Aufgaben"]}
        haken = {"id": "20261229-180000-6", "liste": "Einkaufen", "titel": "Milch", "aktion": "abhaken"}
        for kaputt in (None, "[]", "{", '{"abhaken_ohne_ja": null}'):
            if kaputt is not None:
                self.cfg.write_text(kaputt)
            with self.assertRaises(ts.SeitenFehler):
                ts.liste_aendern(haken, self.quelle)
        self.cfg.write_text('{"abhaken_ohne_ja": ["Einkaufen"]}')
        ts.liste_aendern(haken, self.quelle)
        self.assertEqual(self.da, [("Einkaufen", "Milch", "abhaken")])
        for falsch in ({"aktion": "hinzufuegen"}, {"liste": "KI-Aufgaben", "titel": "x"}):       # ticking only, and only there
            with self.assertRaises(ts.SeitenFehler):
                ts.liste_aendern({**haken, "id": "20261229-180000-7", **falsch}, self.quelle)
        self.assertEqual(len(self.da), 1)
        self.assertTrue(next(l for l in ts.listen(self.quelle)["listen"] if l["name"] == "KI-Aufgaben")["nur_lesen"])
        self.quelle.mac_konfig = lambda: {"listen": ["Haus", "KI-Aufgaben"]}
        self.cfg.write_text('{"abhaken_ohne_ja": ["Haus"]}')
        self.assertEqual([(l["nur_lesen"], l["hinzufuegen"]) for l in ts.listen(self.quelle)["listen"]], [(False, False), (True, False)])

    def test_einkauf_abhaken(self):
        ts.liste_aendern({"id": "20261229-180000-4", "liste": "Einkaufen", "titel": "Milch", "aktion": "abhaken"}, self.quelle)
        self.assertEqual(self.da, [("Einkaufen", "Milch", "abhaken")])
        self.assertEqual(ts.einkauf_wartet("Einkaufen", self.quelle), [{"titel": "Brot", "aktion": "hinzufuegen"}])

    def test_unerlaubtes(self):
        a = {"id": "20261229-180000-3", "liste": "Haus", "titel": "x", "aktion": "hinzufuegen"}
        for falsch in ({"liste": "KI-Aufgaben"}, {"liste": "Gibtsnicht"}, {"aktion": "loeschen"}, {"titel": " "}, {"id": ""}):
            with self.assertRaises(ts.SeitenFehler):
                ts.liste_aendern({**a, **falsch}, self.quelle)
        self.assertEqual(self.da, [])


if __name__ == "__main__":
    unittest.main()
