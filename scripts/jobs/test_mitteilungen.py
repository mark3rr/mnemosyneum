# =============================================================================
# test_mitteilungen.py -- one place for every notification (ADR-0216)
# -----------------------------------------------------------------------------
# Run with: python3 -B scripts/jobs/test_mitteilungen.py
# Everything that leaves the server is replaced: no push, speaker, bot or Mac.
# =============================================================================
import json
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alarme_manager  # noqa: E402
import mitteilungen as m  # noqa: E402
import morgenbriefing  # noqa: E402
import push_notify  # noqa: E402

GERAETE = [{"endpoint": "https://push.example/a", "label": "iPhone (App) · 1.1.2026"},
           {"endpoint": "https://push.example/b", "label": "iPad (App) · 2.1.2026"}]
IPHONE, IPAD = (f"push:{push_notify.geraet_id(g)}" for g in GERAETE)


class MitteilungenTest(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        o = Path(ordner.name)
        (o / "tg.json").write_text(json.dumps({"enabled": True, "token": "x", "allowlist": [111, 222]}))
        (o / "brief.json").write_text(json.dumps({"empfaenger": [{"name": "Alex", "kanaele": [{"typ": "telegram", "chat_id": 222}]}]}))
        self.gesendet = []                                        # (way, title, text, extra)

        def push_eins(sub, msg, ttl=0, urgency=""):
            self.gesendet.append(("push", msg["title"], msg["body"], sub["label"][:4]))
            return 201

        def weg(name):
            return lambda *a: self.gesendet.append((name, *a)) or {"ok": self.wege_gehen}
        self.wege_gehen, self.handys = True, []
        for ziel, name, wert in ((m, "KONFIG", o / "k.json"), (m, "STAND", o / "s.json"), (m, "TELEGRAM", o / "tg.json"),
                                 (m, "BRIEFING", o / "brief.json"), (m, "CLIENTS", o / "c.json"),
                                 (alarme_manager, "KONFIG_DATEI", o / "alarme.json"), (alarme_manager, "STATE_DATEI", o / "as.json"),
                                 (push_notify, "load_subscriptions", lambda: GERAETE), (push_notify, "send_one", push_eins),
                                 (m.ha_tts, "ansage", weg("voice")), (m.ha_tts, "ansage_ziel", lambda: "media_player.x"), (m.ha_tts, "lautsprecher", lambda: []), (m.ha_tts, "handys", lambda: self.handys),
                                 (m.ha_tts, "handy_laut", weg("laut")), (m, "LAUT_PAUSE_S", 0),
                                 (morgenbriefing, "_sende_telegram", weg("telegram")), (morgenbriefing, "_sende_imessage", weg("imessage"))):
            p = mock.patch.object(ziel, name, wert)
            p.start()
            self.addCleanup(p.stop)

    def wege(self):
        return [g[0] for g in self.gesendet]

    # --- defaults and switches
    def test_ohne_einstellung_wie_bisher(self):
        self.assertEqual(m.senden("auftraege", "Fertig", "x")["sent"], 1)
        self.assertEqual([g[3] for g in self.gesendet], ["iPho", "iPad"])
        self.assertTrue(m.weg_offen("vorschlaege", "app"))
        self.assertTrue(m.weg_offen("system", "terminal"))

    def test_ausgeschaltet_schweigt(self):
        m.dienst_setzen("auftraege", aktiv=False)
        self.assertTrue(m.senden("auftraege", "Fertig", "x")["aus"])
        self.assertEqual(self.gesendet, [])

    def test_letzter_weg_weg_heisst_aus_und_merkt_ihn_sich(self):
        self.assertEqual(m.dienst_setzen("logo", kanaele=[]), {"aktiv": False, "kanaele": ["push"], "nachts": False})
        self.assertEqual(m.dienst_setzen("logo", aktiv=True)["kanaele"], ["push"])

    def test_unerlaubtes_wird_abgelehnt(self):
        for dienst, wege in (("system", ["push"]), ("mac", ["imessage"]), ("logo", ["app"]), ("logo", ["push:../x"]), ("gibtsnicht", ["push"]), ("logo", "push")):
            with self.subTest(dienst=dienst, wege=wege), self.assertRaises(m.MitteilungFehler):
                m.dienst_setzen(dienst, kanaele=wege)

    # --- where to
    def test_nur_ein_geraet(self):
        m.dienst_setzen("logo", kanaele=[IPAD])
        m.senden("logo", "Fertig", "x")
        self.assertEqual([g[3] for g in self.gesendet], ["iPad"])

    def test_neu_angemeldetes_geraet_verliert_nichts(self):
        m.dienst_setzen("logo", kanaele=["push:0000000000"])      # id of a subscription that is gone
        m.senden("logo", "Fertig", "x")
        self.assertEqual(len(self.gesendet), 2)

    def test_ausfall_ersetzt_push(self):
        self.wege_gehen = False
        m.dienst_setzen("backup", kanaele=["voice"])
        self.assertEqual(m.senden("backup", "Backup", "fehlgeschlagen")["wege"], {"voice": False, "push": True})
        self.gesendet.clear()
        self.assertEqual(m.testen("backup")["wege"], {"voice": False})   # a test shows the failure

    def test_privates_nur_im_push(self):
        m.dienst_setzen("nachtschicht", kanaele=["push", "voice", "telegram", "imessage", "terminal"])
        m.senden("nachtschicht", "Bericht", "Geheim")
        for weg, *rest in self.gesendet:
            self.assertEqual("Geheim" in json.dumps(rest), weg == "push", weg)
        self.assertNotIn("Geheim", json.dumps(m.terminal_eintraege()) + m.STAND.read_text())
        self.assertEqual([e["text"] for e in m.terminal_eintraege()], ["Wochenbericht: neue Mitteilung"])

    def test_laut_ohne_inhalt_und_nur_wenn_moeglich(self):
        self.assertEqual(m.einstellung("timer")["kanaele"], ["push", "terminal"])     # no Home Assistant app here
        self.handys = ["mobile_app_x"]
        self.assertEqual(m.einstellung("timer")["kanaele"], ["push", "terminal", "laut"])
        self.assertNotIn("laut", m.einstellung("backup")["kanaele"])                  # by default only for timers
        m.senden("timer", "Timer abgelaufen", "Geheim")
        for _ in range(100):
            if self.wege().count("laut") == m.LAUT_MAL:
                break
            time.sleep(0.01)
        laut = [g for g in self.gesendet if g[0] == "laut"]
        self.assertEqual(laut, [("laut", "mobile_app_x", "Die Zeit ist um")] * m.LAUT_MAL)
        self.handys = ["mobile_app_x", "mobile_app_y"]                                 # several: never a guess
        self.assertEqual(m._laut_ziel(), "")
        with self.assertRaises(m.MitteilungFehler):
            m.einstellungen_setzen({"laut": "mobile_app_z"})
        m.einstellungen_setzen({"laut": "mobile_app_y"})
        self.assertEqual(m._laut_ziel(), "mobile_app_y")

    def test_telegram_nie_automatisch(self):
        self.assertIsNone(m._telegram_ziel())
        chats = m._telegram_chats()
        self.assertEqual([c["name"] for c in chats], ["Chat …111", "Alex"])
        m.einstellungen_setzen({"telegram": chats[1]["id"]})
        self.assertEqual(m._telegram_ziel(), 222)
        with self.assertRaises(m.MitteilungFehler):
            m.einstellungen_setzen({"telegram": "unbekannt"})

    def test_senden_wirft_nie(self):
        with mock.patch.object(push_notify, "send_all", side_effect=RuntimeError("x")):
            self.assertEqual(m.senden("logo", "a", "b")["sent"], 0)
        self.assertEqual(m.senden("gibtsnicht", "a", "b")["sent"], 0)

    # --- quiet hours
    def test_ruhezeit_ueber_mitternacht(self):
        m.einstellungen_setzen({"ruhezeit": {"aktiv": True, "von": "22:00", "bis": "07:00"}})
        ruhig = [h for h in range(24) if m.ist_ruhe(datetime(2026, 1, 1, h))]
        self.assertEqual(ruhig, [0, 1, 2, 3, 4, 5, 6, 22, 23])
        with self.assertRaises(m.MitteilungFehler):
            m.einstellungen_setzen({"ruhezeit": {"aktiv": True, "von": "25:00", "bis": "07:00"}})

    def test_ruhezeit_haelt_zurueck_und_liefert_nach(self):
        with mock.patch.object(m, "ist_ruhe", lambda *_: True):
            m.senden("logo", "alt", "x", tag="a")
            m.senden("logo", "neu", "x", tag="a")                 # same matter: newest state only
            self.assertFalse(m.weg_offen("nachrichten", "app"))
            self.assertEqual((self.gesendet, m.nachholen()), ([], 0))
            m.senden("alarme", "Ausfall", "x", kanaele=["voice"])  # comes through at night
            self.assertEqual(self.wege(), ["voice"])
        self.gesendet.clear()
        self.assertEqual((m.nachholen(), m.nachholen()), (1, 0))
        self.assertEqual([g[1] for g in self.gesendet], ["neu", "neu"])

    # --- alarms keep their own ways
    def test_alarm_wege(self):
        roh = {"id": "w1", "typ": "ressource", "titel": "Speicher", "schwelle": 90, "parameter": {"messwert": "platte", "ziel": "/"}}
        w = alarme_manager.validiere_waechter(roh)
        alarme_manager.waechter_speichern([w])
        self.assertEqual(m.dienst_setzen("alarm:w1", kanaele=["telegram", IPHONE])["kanaele"], ["telegram", IPHONE])
        alarme_manager._melden(alarme_manager.konfig_laden()["waechter"][0], "voll", None)
        self.assertEqual([(g[0], g[-1]) for g in self.gesendet], [("telegram", "voll"), ("push", "iPho")])
        self.assertFalse(m.dienst_setzen("alarm:w1", kanaele=[])["aktiv"])
        with self.assertRaises(m.MitteilungFehler):
            m.dienst_setzen("alarm:weg", aktiv=True)

    def test_uebersicht_verraet_keine_ziele(self):
        m.einstellungen_setzen({"imessage": "+49 170 1234567", "telegram": m._telegram_chats()[1]["id"]})
        roh = json.dumps(m.uebersicht())
        for geheim in ("1234567", "push.example", '222'):
            self.assertNotIn(geheim, roh)
        self.assertEqual([g["titel"] for g in m.uebersicht()["geraete"]], ["iPhone", "iPad"])


class WartungTest(unittest.TestCase):
    """What breaks silently is reported once, and again only when it happens anew (ADR-0231)."""

    def ereignisse(self, tage=None, aktiv=None, seen=()):
        with tempfile.TemporaryDirectory() as ordner:
            login, db = Path(ordner) / "login.json", Path(ordner) / "chat.db"
            if tage is not None:
                login.write_text(json.dumps({"claudeAiOauth": {"refreshTokenExpiresAt": (self.jetzt + tage * 86400) * 1000}}))
            if aktiv is not None:
                with sqlite3.connect(db) as c:
                    c.execute("create table function (id text, is_active int, updated_at int)")
                    c.execute("insert into function values (?, ?, 7)", (push_notify.CHAT_FILTER, aktiv))
            with mock.patch.object(push_notify, "CLAUDE_LOGIN_FILE", login), mock.patch.object(push_notify, "CHAT_DB", db):
                return push_notify._wartung_events(dict(seen))

    jetzt = time.time()

    def test_nur_wenn_etwas_ist(self):
        self.assertEqual(self.ereignisse(), [])                       # neither Claude nor Open WebUI on this server
        self.assertEqual(self.ereignisse(tage=20, aktiv=1), [])
        self.assertEqual([k for k, _ in self.ereignisse(tage=2, aktiv=0)], ["wartung:claude", "wartung:chat"])
        self.assertEqual([k for k, _ in self.ereignisse(tage=-1)], ["wartung:claude-weg"])

    def test_einmal(self):
        erste = self.ereignisse(tage=2, aktiv=0)
        self.assertEqual(self.ereignisse(tage=2, aktiv=0, seen=[(k, e["mark"]) for k, e in erste]), [])


if __name__ == "__main__":
    unittest.main()
