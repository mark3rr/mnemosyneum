"""Offline-Checks fürs Morgenbriefing (ADR-0197).
Lauf: python3 -IB scripts/jobs/test_morgenbriefing.py

Erinnerungslisten, Push und Telegram sind gemockt -- es wird nichts gelesen oder
gesendet. Prüft Inhaltsaufbau, Fälligkeit (Uhrzeit + einmal pro Tag), Kanal-
Verteilung (whatsapp/imessage noch nicht verfügbar) und Inert-ohne-Konfig."""
import datetime as dt
import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock


_HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(_HIER))                     # erinnerungen/push_notify auflösen
spec = importlib.util.spec_from_file_location("morgenbriefing", _HIER / "morgenbriefing.py")
mb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mb)


class MorgenbriefingTests(unittest.TestCase):
    def test_listen_inhalt_offen_zuerst_ohne_trenner(self):
        listen = {"Einkaufen": {"stand": 1, "eintraege": [
            {"titel": "—————", "erledigt": False},
            {"titel": "Milch", "erledigt": False},
            {"titel": "Brot", "erledigt": True}]}}
        with mock.patch.object(mb.erinnerungen, "listen", return_value=listen):
            t = mb._inhalt_listen({"listen": ["Einkaufen"]})
        self.assertIn("Milch", t)
        self.assertNotIn("Brot", t)          # erledigt
        self.assertNotIn("—", t)             # Trennzeile übersprungen

    def test_nie_uebertragene_liste_ist_nicht_leer(self):
        with mock.patch.object(mb.erinnerungen, "listen", return_value={"Leer": {"eintraege": []}}):
            self.assertEqual(mb._inhalt_listen({"listen": ["Leer", "Aufgaben"]}), "Leer: nichts offen\nAufgaben: noch nicht vom Mac übertragen")

    def test_termine_nennen_den_tag(self):
        heute = dt.date(2026, 12, 29)                # ein Dienstag
        for zeit, soll in (("2026-12-29T20:30:00+01:00", "Heute 20:30"), ("2026-12-30T05:00:00+01:00", "Morgen 05:00"), ("2026-12-31", "Do 31.12. ganztägig"), ("2026-12-28", "Heute ganztägig"), ("", "")):
            with self.subTest(zeit):
                self.assertEqual(mb._wann(zeit, heute), soll)

    def test_gewaehlte_liste_wird_uebertragen(self):
        stand = {"listen": {}, "schreiben": [], "mac_aktiv": True, "mac_listen": ["Einkaufen"], "mac_verfuegbar": ["Einkaufen", "Aufgaben", "Geschenke"]}
        with mock.patch.object(mb.erinnerungen, "_laden", return_value=stand), mock.patch.object(mb.erinnerungen, "_speichern") as speichern:
            self.assertEqual(mb.erinnerungen.mac_mitnehmen(["Aufgaben", "Einkaufen", "Gibt es nicht"]), ["Aufgaben"])
            self.assertEqual(stand["mac_listen"], ["Einkaufen", "Aufgaben"])     # Geschenke hat niemand gewählt
            speichern.assert_called_once()
            stand["mac_aktiv"] = False
            self.assertEqual(mb.erinnerungen.mac_mitnehmen(["Geschenke"]), [])

    def test_baue_briefing_titel_und_block(self):
        with mock.patch.object(mb, "_inhalt_listen", return_value="Einkaufen: Milch"), \
             mock.patch.object(mb, "_inhalt_termine", return_value="Heute 09:00 Zahnarzt"):
            titel, text = mb.baue_briefing({"name": "Alex",
                "inhalte": [{"typ": "listen"}, {"typ": "termine"}]})
        self.assertEqual(titel, "Guten Morgen, Alex")
        self.assertIn("Milch", text)
        self.assertIn("Zahnarzt", text)

    def test_faellige_uhrzeit_und_einmal_pro_tag(self):
        cfg = {"empfaenger": [
            {"name": "A", "aktiv": True, "zeit": "07:00"},
            {"name": "B", "aktiv": True, "zeit": "09:00"},
            {"name": "C", "aktiv": False, "zeit": "06:00"}]}
        jetzt = dt.datetime(2026, 12, 22, 8, 0)      # nach 07:00, vor 09:00
        faellig = [e["name"] for e in mb.faellige(cfg, jetzt, {})]
        self.assertEqual(faellig, ["A"])             # B zu früh, C inaktiv
        # A heute schon gesendet -> nicht mehr fällig
        schon = {"A": "2026-12-22"}
        self.assertEqual(mb.faellige(cfg, jetzt, schon), [])

    def test_senden_an_verteilt_kanaele(self):
        e = {"name": "Alex", "inhalte": [],
             "kanaele": [{"typ": "push"}, {"typ": "telegram", "chat_id": 7},
                         {"typ": "imessage", "ziel": "+49123"}, {"typ": "whatsapp"}]}
        with mock.patch.object(mb, "_sende_push", return_value={"sent": 1}) as push, \
             mock.patch.object(mb, "_sende_telegram", return_value={"ok": True}) as tg, \
             mock.patch.object(mb, "_sende_imessage", return_value={"ok": True}) as im:
            r = mb.senden_an(e)
        push.assert_called_once()
        tg.assert_called_once()
        self.assertEqual(tg.call_args.args[0], 7)              # chat_id
        im.assert_called_once()
        self.assertEqual(im.call_args.args[0], "+49123")       # iMessage-Ziel
        self.assertIn("nicht verfügbar", r["kanaele"]["whatsapp"]["fehler"])

    def test_imessage_ohne_ziel_fehler(self):
        # Ohne Ziel wird nichts an den Mac übergeben, sondern ein klarer Fehler.
        self.assertIn("kein Ziel", mb._sende_imessage(None, "T", "x")["fehler"])

    def test_inert_ohne_konfig(self):
        with mock.patch.object(mb, "konfig", return_value=None):
            self.assertEqual(mb.senden_faellige(), [])

    def test_senden_faellige_markiert_gesendet(self):
        cfg = {"empfaenger": [{"name": "A", "aktiv": True, "zeit": "07:00", "kanaele": [], "inhalte": []}]}
        jetzt = dt.datetime(2026, 12, 22, 8, 0)
        gespeichert = {}
        with mock.patch.object(mb, "konfig", return_value=cfg), \
             mock.patch.object(mb, "_zustand_laden", return_value={}), \
             mock.patch.object(mb, "_zustand_speichern", side_effect=lambda z: gespeichert.update(z)):
            r = mb.senden_faellige(jetzt)
        self.assertEqual(len(r), 1)
        self.assertEqual(gespeichert.get("A"), "2026-12-22")


if __name__ == "__main__":
    unittest.main()
