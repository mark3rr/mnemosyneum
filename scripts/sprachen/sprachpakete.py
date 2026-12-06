#!/usr/bin/env python3
# =============================================================================
# Mnemosyneum -- language packs: understand, write and speak more languages (ADR-0157)
# -----------------------------------------------------------------------------
# File     : scripts/sprachen/sprachpakete.py
# Called by: scripts/jobs/job_api.py (page /sprachen, tile "Sprachen"),
#            scripts/rag/tts_server.py (voice per answer language),
#            by hand:  python3 scripts/sprachen/sprachpakete.py liste|installieren fr|entfernen fr|nachladen
#            installer (nachladen: voices of the installed packs after a reinstall)
# Needs    : Python standard library + "websockets" (installer, also used by
#            scripts/sprache-einrichten.py) for Home Assistant's Assist pipelines.
#
# What a language pack is -- per language, three abilities:
#   understand  Whisper (medium) knows ~100 languages already; the pack gives
#               Home Assistant an Assist pipeline that passes the language on.
#   write       the chat model (qwen3, 119 languages) answers in the language
#               of the question (rule in scripts/rag/openwebui_filter.py).
#   speak       a Piper voice of that language (downloaded here, checksum
#               verified) -- for the Assist pipeline, for "Vorlesen" in the chat
#               (the TTS bridge picks the voice matching the answer language,
#               see stimme_fuer_text) and for voice satellites.
# German is the base language and cannot be removed. The interface of the
# Mnemosyneum pages stays German/English (ADR-0136).
#
# Files: services/voice/piper-voices/<voice>.onnx(.json)  (gitignored, read by
#        rag/voice.py, wyoming-piper and the TTS bridge)
#        config/mnemo/sprachen.json  {"installiert": {"fr": "fr_FR-siwis-medium"}}
#        services/voice/piper-voices/.katalog.json  cached Piper voice catalogue
# =============================================================================
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STIMMEN_DIR = REPO / "services" / "voice" / "piper-voices"
ZUSTAND = REPO / "config" / "mnemo" / "sprachen.json"
KATALOG_CACHE = STIMMEN_DIR / ".katalog.json"
KATALOG_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json"
DATEI_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
KATALOG_ALTER_S = 7 * 86400            # refresh the catalogue weekly
BASIS = "de"                            # base language, always there
HA_URL = "http://127.0.0.1:8123"
# Token for Home Assistant: an own file if present, else the one the
# installer already stores for the camera tile (HA tokens carry the full rights
# of their user either way).
HA_TOKEN_DATEIEN = [REPO / "config" / "mnemo" / "zugaenge" / n for n in ("ha-sprachen.secret", "ha-kameras.secret")]

# Preferred voice per language (natural sound, tested in Piper's samples);
# languages not listed get their first "medium" voice.
BEVORZUGT = {
    "de": "de_DE-thorsten-medium", "en": "en_US-lessac-medium", "fr": "fr_FR-siwis-medium",
    "es": "es_ES-davefx-medium", "it": "it_IT-paola-medium", "nl": "nl_NL-mls-medium",
    "pl": "pl_PL-gosia-medium", "pt": "pt_BR-faber-medium", "tr": "tr_TR-dfki-medium",
    "ru": "ru_RU-irina-medium", "uk": "uk_UA-ukrainian_tts-medium", "ar": "ar_JO-kareem-medium",
    "zh": "zh_CN-huayan-medium", "cs": "cs_CZ-jirka-medium", "sv": "sv_SE-nst-medium",
    "da": "da_DK-talesyntese-medium", "no": "no_NO-talesyntese-medium", "fi": "fi_FI-harri-medium",
    "el": "el_GR-rapunzelina-medium", "hu": "hu_HU-anna-medium", "ro": "ro_RO-mihai-medium",
}
# Sample sentence for "Hörprobe" per language (English if missing).
PROBE = {
    "de": "Hallo, ich bin Mnemosyneum.", "en": "Hello, I am Mnemosyneum.", "fr": "Bonjour, je suis Mnemosyneum.",
    "es": "Hola, soy Mnemosyneum.", "it": "Ciao, sono Mnemosyneum.", "nl": "Hallo, ik ben Mnemosyneum.",
    "pl": "Cześć, jestem Mnemosyneum.", "pt": "Olá, eu sou o Mnemosyneum.", "tr": "Merhaba, ben Mnemosyneum.",
    "ru": "Привет, я Мнемосинеум.", "uk": "Привіт, я Мнемосинеум.", "ar": "مرحبا، أنا منيموسينيوم.",
    "zh": "你好，我是记忆宫殿。", "cs": "Ahoj, jsem Mnemosyneum.", "sv": "Hej, jag är Mnemosyneum.",
}


class SprachFehler(Exception):
    pass


# --- Catalogue and state --------------------------------------------------------
def _katalog_roh() -> dict:
    """Piper's voices.json (cached; stale cache is better than none when offline)."""
    if KATALOG_CACHE.exists() and time.time() - KATALOG_CACHE.stat().st_mtime < KATALOG_ALTER_S:
        return json.loads(KATALOG_CACHE.read_text())
    try:
        with urllib.request.urlopen(KATALOG_URL, timeout=30) as r:
            daten = r.read()
        json.loads(daten)                          # only cache valid JSON
        STIMMEN_DIR.mkdir(parents=True, exist_ok=True)
        KATALOG_CACHE.write_bytes(daten)
        return json.loads(daten)
    except Exception as exc:  # noqa: BLE001
        if KATALOG_CACHE.exists():
            return json.loads(KATALOG_CACHE.read_text())
        raise SprachFehler(f"Stimmenkatalog nicht erreichbar: {exc}") from exc


def zustand() -> dict:
    try:
        installiert = json.loads(ZUSTAND.read_text()).get("installiert") or {}
    except (OSError, json.JSONDecodeError):
        installiert = {}
    installiert.setdefault(BASIS, BEVORZUGT[BASIS])
    return installiert


def _zustand_schreiben(installiert: dict) -> None:
    ZUSTAND.parent.mkdir(parents=True, exist_ok=True)
    tmp = ZUSTAND.with_suffix(".tmp")
    tmp.write_text(json.dumps({"installiert": installiert}, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(ZUSTAND)


def katalog() -> list[dict]:
    """All languages Piper can speak, with their voices and what is installed."""
    roh, installiert = _katalog_roh(), zustand()
    sprachen: dict[str, dict] = {}
    for key, v in roh.items():
        if v.get("quality") not in ("medium", "high"):
            continue                               # "low"/"x_low" sound poor
        fam = v["language"]["family"]
        s = sprachen.setdefault(fam, {"code": fam, "name": v["language"]["name_native"],
                                      "name_en": v["language"]["name_english"], "stimmen": []})
        s["stimmen"].append(key)
    ergebnis = []
    for fam, s in sprachen.items():
        s["stimmen"].sort()
        s["standard"] = BEVORZUGT.get(fam) if BEVORZUGT.get(fam) in s["stimmen"] else \
            next((k for k in s["stimmen"] if k.endswith("-medium")), s["stimmen"][0])
        s["installiert"] = fam in installiert
        s["stimme"] = installiert.get(fam)
        s["basis"] = fam == BASIS
        ergebnis.append(s)
    return sorted(ergebnis, key=lambda s: (not s["installiert"], s["name_en"]))


# --- Voice files ---------------------------------------------------------------------
def _stimme_laden(key: str) -> None:
    """Download <key>.onnx and .onnx.json, checking Piper's MD5 sums."""
    eintrag = _katalog_roh().get(key)
    if not eintrag:
        raise SprachFehler(f"Unbekannte Stimme: {key}")
    STIMMEN_DIR.mkdir(parents=True, exist_ok=True)
    for pfad, info in eintrag["files"].items():
        name = Path(pfad).name
        if not name.endswith((".onnx", ".onnx.json")):
            continue                               # MODEL_CARD etc. are not needed
        ziel = STIMMEN_DIR / name
        if ziel.exists() and hashlib.md5(ziel.read_bytes()).hexdigest() == info["md5_digest"]:
            continue
        tmp = ziel.with_suffix(ziel.suffix + ".laden")
        with urllib.request.urlopen(DATEI_URL + urllib.parse.quote(pfad), timeout=120) as r, tmp.open("wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        if hashlib.md5(tmp.read_bytes()).hexdigest() != info["md5_digest"]:
            tmp.unlink(missing_ok=True)
            raise SprachFehler(f"Prüfsumme von {name} stimmt nicht -- Download verworfen.")
        tmp.replace(ziel)


def _stimme_loeschen(key: str) -> None:
    if key == BEVORZUGT[BASIS]:
        return                                     # the base voice stays
    for endung in (".onnx", ".onnx.json"):
        (STIMMEN_DIR / f"{key}{endung}").unlink(missing_ok=True)


# --- Home Assistant: one Assist pipeline per language --------------------------------------
def _ha_token() -> str:
    for datei in HA_TOKEN_DATEIEN:
        if datei.exists():
            return datei.read_text().strip()
    return ""


def _pipeline_name(sprache: dict) -> str:
    return f"Mnemosyneum ({sprache['name']})"


async def _ha_befehle(befehle) -> list:
    """Run Home Assistant websocket commands in order; returns their results."""
    import websockets   # imported here: the catalogue works without it
    token = _ha_token()
    if not token:
        raise SprachFehler("Kein Home-Assistant-Token (config/mnemo/zugaenge/ha-sprachen.secret).")
    async with websockets.connect(HA_URL.replace("http", "ws") + "/api/websocket", max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(await ws.recv()).get("type") != "auth_ok":
            raise SprachFehler("Home Assistant hat den Token abgelehnt.")
        ergebnisse, nr = [], 0
        for befehl in befehle:
            if callable(befehl):                   # needs earlier results (e.g. the pipeline id)
                befehl = befehl(ergebnisse)
                if befehl is None:
                    ergebnisse.append(None)
                    continue
            nr += 1
            await ws.send(json.dumps({"id": nr, **befehl}))
            while True:
                antwort = json.loads(await ws.recv())
                if antwort.get("id") == nr:
                    break
            if not antwort.get("success"):
                raise SprachFehler(f"Home Assistant: {antwort.get('error', {}).get('message', antwort)}")
            ergebnisse.append(antwort.get("result"))
        return ergebnisse


def _pipeline_setzen(sprache: dict, stimme: str) -> None:
    code = sprache["code"]
    region = stimme.split("-")[0]                  # "fr_FR"
    ziel = {"name": _pipeline_name(sprache), "language": code,
            "conversation_engine": "conversation.mnemosyneum", "conversation_language": code,
            "stt_engine": "stt.faster_whisper", "stt_language": code,
            "tts_engine": "tts.piper", "tts_language": region, "tts_voice": stimme,
            "wake_word_entity": None, "wake_word_id": None, "prefer_local_intents": False}

    def anlegen_oder_aendern(erg):
        vorhanden = next((p for p in erg[0]["pipelines"] if p["name"] == ziel["name"]), None)
        return {"type": "assist_pipeline/pipeline/update", "pipeline_id": vorhanden["id"], **ziel} if vorhanden \
            else {"type": "assist_pipeline/pipeline/create", **ziel}
    asyncio.run(_ha_befehle([{"type": "assist_pipeline/pipeline/list"}, anlegen_oder_aendern]))


def _pipeline_loeschen(sprache: dict) -> None:
    def loeschen(erg):
        vorhanden = next((p for p in erg[0]["pipelines"] if p["name"] == _pipeline_name(sprache)), None)
        return {"type": "assist_pipeline/pipeline/delete", "pipeline_id": vorhanden["id"]} if vorhanden else None
    asyncio.run(_ha_befehle([{"type": "assist_pipeline/pipeline/list"}, loeschen]))


# --- Install / remove ---------------------------------------------------------------
def installieren(code: str, stimme: str | None = None) -> dict:
    sprache = next((s for s in katalog() if s["code"] == code), None)
    if not sprache:
        raise SprachFehler(f"Unbekannte Sprache: {code}")
    stimme = stimme if stimme in sprache["stimmen"] else sprache["standard"]
    _stimme_laden(stimme)
    alte = zustand().get(code)
    installiert = {**zustand(), code: stimme}
    _zustand_schreiben(installiert)
    if alte and alte != stimme:
        _stimme_loeschen(alte)
    hinweis = ""
    if code != BASIS:   # the base pipeline "Mnemosyneum" belongs to scripts/sprache-einrichten.py
        try:
            _pipeline_setzen(sprache, stimme)
        except Exception as exc:  # noqa: BLE001 -- voice works in the chat even without HA
            hinweis = f"Stimme installiert, Home-Assistant-Pipeline nicht angelegt: {exc}"
    return {"code": code, "stimme": stimme, "hinweis": hinweis}


def entfernen(code: str) -> dict:
    if code == BASIS:
        raise SprachFehler("Deutsch ist die Grundsprache und bleibt.")
    installiert = zustand()
    stimme = installiert.pop(code, None)
    if not stimme:
        raise SprachFehler(f"Sprache {code} ist nicht installiert.")
    _stimme_loeschen(stimme)
    _zustand_schreiben(installiert)
    hinweis = ""
    try:
        _pipeline_loeschen(next(s for s in katalog() if s["code"] == code))
    except Exception as exc:  # noqa: BLE001
        hinweis = f"Pipeline in Home Assistant bitte von Hand löschen: {exc}"
    return {"code": code, "entfernt": stimme, "hinweis": hinweis}


# --- Voice for an answer (TTS bridge) ---------------------------------------------------
# Small, dependency-free language guess: script first (Cyrillic, Arabic, CJK ...),
# then frequent words. Good enough to pick a voice for a chat answer; it only
# chooses among INSTALLED languages and falls back to the requested voice.
_SCHRIFTEN = [
    (r"[Ѐ-ӿ]", ("ru", "uk", "bg", "sr", "kk")), (r"[؀-ۿ]", ("ar", "fa", "ur")),
    (r"[぀-ヿ]", ("ja",)), (r"[一-鿿]", ("zh", "ja")), (r"[가-힯]", ("ko",)),
    (r"[Ͱ-Ͽ]", ("el",)), (r"[֐-׿]", ("he",)), (r"[ऀ-ॿ]", ("hi", "mr", "ne")),
    (r"[฀-๿]", ("th",)), (r"[Ⴀ-ჿ]", ("ka",)), (r"[԰-֏]", ("hy",)),
]
_WOERTER = {
    "de": "der die das und ist nicht ich du sie es ein eine mit auf für von zu den dem",
    "en": "the and is are you not it of to in that this with for on was have",
    "fr": "le la les et est vous je il elle pas des une un que qui pour dans avec",
    "es": "el la los las y es que de en un una no por con para está muy",
    "it": "il lo la gli le e è che di un una non per con sono molto",
    "nl": "de het een en is niet ik je van dat met voor op zijn ook",
    "pt": "o a os as e é que de em um uma não para com você muito",
    "pl": "i w nie się na jest to że z do jak tak ale",
    "tr": "ve bir bu için ile değil da de çok ne mi ben sen",
    "sv": "och är att det som en på jag inte med för har",
    # Danish and Norwegian share their frequent words; a tie goes to the language
    # listed first. Harmless: both voices understand each other's spelling.
    "da": "og er at det som en på jeg ikke med for har",
    "no": "og er at det som en på jeg ikke med for har",
    "cs": "a je to že se na v ne jsem jak ale",
    "ru": "и в не на я что он с как это", "uk": "і в не на я що він з як це",
}


def sprache_erraten(text: str) -> str | None:
    kandidaten = None
    for muster, sprachen in _SCHRIFTEN:
        if len(re.findall(muster, text)) > 3:
            kandidaten = sprachen
            break
    woerter = re.findall(r"\w+", text.lower())
    punkte = {}
    for code, liste in _WOERTER.items():
        if kandidaten and code not in kandidaten:
            continue
        menge = set(liste.split())
        punkte[code] = sum(1 for w in woerter if w in menge)
    if kandidaten and not any(punkte.get(k) for k in kandidaten):
        return kandidaten[0]
    if not punkte or max(punkte.values()) < 2:
        return None
    return max(punkte, key=punkte.get)


def stimme_fuer_text(text: str, gewuenscht: str | None) -> str | None:
    """Voice for `text`: the requested one, unless the text is clearly in another
    INSTALLED language -- then that language's voice. Only switches between Piper
    voices; an OmniVoice voice chosen on purpose stays."""
    if gewuenscht and gewuenscht.startswith("omnivoice-"):
        return gewuenscht
    sprache = sprache_erraten(text)
    installiert = zustand()
    if not sprache or sprache == BASIS or sprache not in installiert:
        return gewuenscht                          # German keeps the central voice (may be OmniVoice)
    if gewuenscht and gewuenscht.split("_")[0] == sprache:
        return gewuenscht                          # already a voice of that language
    return installiert[sprache]


def probe_text(code: str) -> str:
    return PROBE.get(code, PROBE["en"])


# --- CLI -----------------------------------------------------------------------------
def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("liste", "installieren", "entfernen", "nachladen"):
        print("liste | installieren <code> [stimme] | entfernen <code> | nachladen")
        return 2
    try:
        if argv[0] == "liste":
            for s in katalog():
                print(f"{'*' if s['installiert'] else ' '} {s['code']:3} {s['name_en']:<22} {s['stimme'] or s['standard']}")
        elif argv[0] == "nachladen":
            # Installer (ADR-0157): voice files of all installed packs again, e.g. after
            # a reinstall -- config/mnemo/sprachen.json survives, the voices don't.
            for code, stimme in zustand().items():
                _stimme_laden(stimme)
                print(f"{code}: {stimme}")
        elif argv[0] == "installieren":
            print(json.dumps(installieren(argv[1], argv[2] if len(argv) > 2 else None), ensure_ascii=False))
        else:
            print(json.dumps(entfernen(argv[1]), ensure_ascii=False))
    except SprachFehler as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
