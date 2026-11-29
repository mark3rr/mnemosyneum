"""Mnemosyneum Alexa Skill -- Lambda handler (ADR-0046, Sprint 013).

This is a bridge, not an implementation: it receives an Alexa intent,
extracts the spoken question, and forwards it to the Mnemosyneum
Ask View running inside Home Assistant
(`custom_components/mnemosyneum_conversation/http_view.py`,
`/api/mnemosyneum/ask`), then speaks back whatever answer that view
returns. No retrieval, embedding, or LLM logic exists here -- "die
Intelligenz befindet sich ausschliesslich im Mnemosyneum," this Lambda
is purely an input/output adapter, exactly like the Home Assistant
conversation agent and the Apple Watch Shortcut.

REQUIRED VALUES (must be filled in before deployment -- see
docs/architecture/ALEXA-DEPLOYMENT.md for exactly where each one comes
from and how to obtain it):

  HA_BASE_URL           -- Home Assistant's own internet-reachable
                           address (Nabu Casa Cloud URL, or your own
                           reverse-proxy/DDNS address). NOT this
                           server's LAN IP -- AWS Lambda runs in
                           Amazon's cloud and cannot reach a private
                           LAN address directly.
  HA_LONG_LIVED_TOKEN   -- a Home Assistant Long-Lived Access Token
                           (Profile -> Security -> Long-Lived Access
                           Tokens in the Home Assistant UI). Store this
                           as a Lambda environment variable
                           (HA_LONG_LIVED_TOKEN), never hardcoded here.

Uses only Python's standard library (urllib) -- avoids requiring a
Lambda deployment package with third-party dependencies (requests
would need to be vendored into the zip); Alexa Skill Lambdas are
latency-sensitive and a smaller package means a faster cold start.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

HA_BASE_URL = os.environ.get("HA_BASE_URL", "")  # REQUIRED -- see module docstring
HA_LONG_LIVED_TOKEN = os.environ.get("HA_LONG_LIVED_TOKEN", "")  # REQUIRED -- see module docstring
ASK_VIEW_PATH = "/api/mnemosyneum/ask"
REQUEST_TIMEOUT_SECONDS = 9  # Alexa's own request timeout is ~8s; fail before Alexa does


def _call_mnemosyneum(question: str) -> dict:
    if not HA_BASE_URL or not HA_LONG_LIVED_TOKEN:
        return {"answer": "Mnemosyneum ist noch nicht vollstaendig eingerichtet -- der Lambda-Funktion fehlen HA_BASE_URL oder HA_LONG_LIVED_TOKEN."}

    url = HA_BASE_URL.rstrip("/") + ASK_VIEW_PATH
    body = json.dumps({"question": question, "spoken": True}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {HA_LONG_LIVED_TOKEN}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as exc:
        return {"answer": f"Mnemosyneum ist gerade nicht erreichbar: {exc}"}
    except TimeoutError:
        return {"answer": "Mnemosyneum hat nicht rechtzeitig geantwortet."}


def _speech_response(text: str, should_end_session: bool = True) -> dict:
    return {
        "version": "1.0",
        "response": {
            "outputSpeech": {"type": "PlainText", "text": text},
            "shouldEndSession": should_end_session,
        },
    }


def lambda_handler(event: dict, context) -> dict:
    request = event.get("request", {})
    request_type = request.get("type")

    if request_type == "LaunchRequest":
        return _speech_response(
            "Willkommen bei Mnemosyneum. Stelle mir eine Frage, zum Beispiel: "
            "was ist Mnemosyneum."
        )

    if request_type == "IntentRequest":
        intent = request.get("intent", {})
        intent_name = intent.get("name")

        if intent_name == "AskMnemosyneumIntent":
            slots = intent.get("slots", {})
            question = slots.get("question", {}).get("value", "")
            if not question:
                return _speech_response("Ich habe deine Frage nicht verstanden. Bitte wiederhole sie.")
            result = _call_mnemosyneum(question)
            return _speech_response(result.get("answer", "Ich habe keine Antwort erhalten."))

        if intent_name in ("AMAZON.HelpIntent",):
            return _speech_response(
                "Du kannst mich alles fragen, was in deiner Mnemosyneum-Wissensbasis "
                "steht, zum Beispiel: was ist Mnemosyneum, oder: welche Container laufen."
            )

        if intent_name in ("AMAZON.StopIntent", "AMAZON.CancelIntent"):
            return _speech_response("Auf Wiedersehen.")

    return _speech_response("Das habe ich nicht verstanden.")
