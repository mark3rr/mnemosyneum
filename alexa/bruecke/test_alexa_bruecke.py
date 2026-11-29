#!/usr/bin/env python3
"""Tests of the Alexa bridge (ADR-0114): authenticity check and conversation flow.

Usage:   python3 -m unittest alexa/bruecke/test_alexa_bruecke.py
Without network and without language model: the certificate chain (download from Amazon)
is replaced by a self-generated certificate, the answer function
by a dummy. It checks that only unmodified, fresh, signed
requests from our own skill are accepted -- and that long answers
can be fetched via "weiter".
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import sys
import time
import unittest
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alexa_bruecke as A  # noqa: E402

SKILL = "amzn1.ask.skill.test"
SCHLUESSEL = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_NAME = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
ZERT = (x509.CertificateBuilder().subject_name(_NAME).issuer_name(_NAME).public_key(SCHLUESSEL.public_key())
        .serial_number(1).not_valid_before(dt.datetime.utcnow())
        .not_valid_after(dt.datetime.utcnow() + dt.timedelta(days=1)).sign(SCHLUESSEL, hashes.SHA256()))


def anfrage(art="LaunchRequest", skill=SKILL, alter_s=0, intent=None, sitzung="s1") -> dict:
    stempel = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=alter_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
    req = {"type": art, "timestamp": stempel}
    if intent:
        req["intent"] = intent
    return {"version": "1.0", "session": {"sessionId": sitzung, "application": {"applicationId": skill}},
            "context": {"System": {"application": {"applicationId": skill}}}, "request": req}


def signieren(daten: dict) -> tuple[bytes, dict]:
    roh = json.dumps(daten).encode()
    sig = base64.b64encode(SCHLUESSEL.sign(roh, padding.PKCS1v15(), hashes.SHA256())).decode()
    return roh, {"signaturecertchainurl": "https://s3.amazonaws.com/echo.api/test.pem", "signature-256": sig}


class Echtheit(unittest.TestCase):
    def setUp(self):
        self._alt = A._zertifikat
        A._zertifikat = lambda url: ZERT        # chain checked separately (real Amazon URL)

    def tearDown(self):
        A._zertifikat = self._alt

    def pruefe(self, roh, kopf, daten):
        A.echtheit_pruefen(kopf, roh, daten, SKILL)

    def test_echte_anfrage(self):
        d = anfrage(); self.pruefe(*signieren(d), d)

    def test_manipulierter_rumpf(self):
        d = anfrage(); roh, kopf = signieren(d)
        with self.assertRaises(A.Ungueltig):
            self.pruefe(roh.replace(b"LaunchRequest", b"IntentRequest"), kopf, d)

    def test_fremder_skill(self):
        d = anfrage(skill="amzn1.ask.skill.fremd")
        with self.assertRaises(A.Ungueltig):
            self.pruefe(*signieren(d), d)

    def test_alte_anfrage(self):
        d = anfrage(alter_s=300)
        with self.assertRaises(A.Ungueltig):
            self.pruefe(*signieren(d), d)

    def test_ohne_signatur(self):
        d = anfrage()
        with self.assertRaises(A.Ungueltig):
            self.pruefe(json.dumps(d).encode(), {}, d)

    def test_ohne_skill_id_nichts_annehmen(self):
        d = anfrage(); roh, kopf = signieren(d)
        with self.assertRaises(A.Ungueltig):
            A.echtheit_pruefen(kopf, roh, d, "")


class ZertifikatsAdresse(unittest.TestCase):
    def test_nur_amazon_s3_echo_api(self):
        for url in ["http://s3.amazonaws.com/echo.api/x.pem", "https://evil.com/echo.api/x.pem",
                    "https://s3.amazonaws.com/echo.api/../evil.pem", "https://s3.amazonaws.com:8443/echo.api/x.pem"]:
            with self.assertRaises(A.Ungueltig, msg=url):
                A._url_pruefen(url)
        A._url_pruefen("https://s3.amazonaws.com/echo.api/echo-api-cert.pem")


class ZertifikatsAbruf(unittest.TestCase):
    """Gefälschte Anfragen dürfen den Server keine beliebigen Dateien laden lassen."""

    def test_nur_pem_dateinamen(self):
        self.assertTrue(A.ZERT_PFAD_MUSTER.match("/echo.api/echo-api-cert-12.pem"))
        self.assertFalse(A.ZERT_PFAD_MUSTER.match("/echo.api/sub/x.pem"))
        self.assertFalse(A.ZERT_PFAD_MUSTER.match("/echo.api/riesig.bin"))

    def test_fehlschlag_wird_gemerkt(self):
        url = "https://s3.amazonaws.com/echo.api/gibt-es-nicht-test.pem"
        A._fehlgeschlagene_adressen[url] = time.time() + 60
        try:
            with self.assertRaises(A.Ungueltig):
                A._zertifikat(url)          # no network fetch: rejected immediately
        finally:
            A._fehlgeschlagene_adressen.pop(url, None)


class Gespraech(unittest.TestCase):
    CFG = {"privat": False, "zeitbudget_s": 0.2}

    def setUp(self):
        self._alt = A._frage_beantworten

    def tearDown(self):
        A._frage_beantworten = self._alt
        A._offene_antworten.clear()

    @staticmethod
    def text(antwort):
        return antwort["response"]["outputSpeech"]["text"]

    def test_frage_wird_zusammengesetzt(self):
        gestellt = []
        A._frage_beantworten = lambda f, p: gestellt.append(f) or "Antwort."
        intent = {"name": "Frage_was", "slots": {"frage": {"value": "ist mnemosyneum"}}}
        self.assertIn("Antwort.", self.text(A.verarbeiten(anfrage("IntentRequest", intent=intent), self.CFG)))
        self.assertEqual(gestellt, ["was ist mnemosyneum"])

    def test_lange_antwort_ueber_weiter(self):
        def langsam(f, p):
            time.sleep(0.5); return "Späte Antwort."
        A._frage_beantworten = langsam
        intent = {"name": "Frage_wie", "slots": {"frage": {"value": "lade ich fotos hoch"}}}
        erste = A.verarbeiten(anfrage("IntentRequest", intent=intent), self.CFG)
        self.assertIn("weiter", self.text(erste))
        self.assertFalse(erste["response"]["shouldEndSession"])
        time.sleep(0.5)
        zweite = A.verarbeiten(anfrage("IntentRequest", intent={"name": "WeiterIntent"}), self.CFG)
        self.assertIn("Späte Antwort.", self.text(zweite))

    def test_hausfrage_erkennen(self):
        bereiche = ["badezimmer", "küche"]
        self.assertTrue(A.ist_hausfrage("schalte das gerät ein", "schalte", bereiche))      # command word
        self.assertTrue(A.ist_hausfrage("wie ist es in der küche", "wie", bereiche))        # room name
        self.assertTrue(A.ist_hausfrage("welche lichter sind an", "welche", bereiche))      # device word
        self.assertFalse(A.ist_hausfrage("wer ist albert einstein", "wer", bereiche))
        self.assertFalse(A.ist_hausfrage("was ist das mnemosyneum", "was", bereiche))

    def test_weiche_haus_oder_wissen(self):
        """House questions are answered by Home Assistant (even "nothing found"),
        knowledge questions by the knowledge base -- Home Assistant isn't even asked for those."""
        cfg = {"privat": False, "home_assistant": {"url": "x", "token": "y"}}
        alt_ha, alt_bereiche = A._home_assistant_fragen, A._bereiche
        gefragt = []
        A._frage_beantworten = lambda f, p: "Wissen."
        A._bereiche = lambda ha: ["schlafzimmer"]
        try:
            A._home_assistant_fragen = lambda f, ha: gefragt.append(f) or ("action_done", "Kein Sensor gefunden.")
            self.assertEqual(A._beantworten("wie warm ist es im schlafzimmer", "wie", cfg), "Kein Sensor gefunden.")
            self.assertEqual(A._beantworten("wer ist albert einstein", "wer", cfg), "Wissen.")
            self.assertEqual(gefragt, ["wie warm ist es im schlafzimmer"])
            A._home_assistant_fragen = lambda f, ha: None          # HA not reachable
            self.assertIn("nicht erreichbar", A._beantworten("schalte das licht ein", "schalte", cfg))
        finally:
            A._home_assistant_fragen, A._bereiche = alt_ha, alt_bereiche

    def test_fuellwoerter_fuer_assist(self):
        self.assertEqual(A.fuer_assist("frage nach der luftfeuchtigkeit im bad"), "nach der luftfeuchtigkeit im bad")
        self.assertEqual(A.fuer_assist("sag mir bitte wie warm es ist"), "wie warm es ist")
        self.assertEqual(A.fuer_assist("schalte das licht ein"), "schalte das licht ein")

    def test_ganze_saetze(self):
        self.assertEqual(A.ganze_saetze("Erster Satz. Zweiter Satz. Im Gegensatz zu"),
                         "Erster Satz. Zweiter Satz.")
        self.assertEqual(A.ganze_saetze("Fertig."), "Fertig.")
        self.assertEqual(A.ganze_saetze("ohne Satzende"), "ohne Satzende")

    def test_stopp_beendet(self):
        a = A.verarbeiten(anfrage("IntentRequest", intent={"name": "AMAZON.StopIntent"}), self.CFG)
        self.assertTrue(a["response"]["shouldEndSession"])


if __name__ == "__main__":
    unittest.main()
