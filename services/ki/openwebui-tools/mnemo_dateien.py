"""
title: Mnemosyneum Dateien
description: Search and open the owner's files (private, public, archive, system). Changes only after confirmation.
author: Mnemosyneum
version: 0.1.0
license: MIT
requirements: pypdf

Open WebUI tool (ADR-0173). Paste this file in Open WebUI under Werkzeuge (Admin), enable it for the owner.
Access is the logged-in account of Open WebUI: the owner only, never other users.
Reads: everything under the mounted roots, except the secret list below.
Changes: a two-step flow. aendern_vorschlagen() stores a proposal and shows what will change;
aendern_bestaetigen(id) carries it out. Nothing is written or deleted without that second step.

Mounts (set in compose/ki/ollama.yml, service openwebui):
  /daten/private   -> Private share
  /daten/public    -> Public share
  /daten/archive   -> Archive share
  /daten/mnemo     -> the Mnemosyneum repository and its config (rw)
  /daten/system    -> /etc (read-only)
Standard library only.
"""

import datetime
import fnmatch
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from pydantic import BaseModel, Field

# Roots that may be read (container paths) and that may be changed (subset).
LESE_WURZELN = ["/daten/private", "/daten/public", "/daten/archive", "/daten/mnemo", "/daten/system"]
AENDERUNG_WURZELN = ["/daten/private", "/daten/public", "/daten/archive", "/daten/mnemo"]

# Never readable, not even for the owner: credentials and private keys. Matched on the full path.
GESPERRT = [
    "*/config/mnemo/zugaenge/*",
    "*/config/mnemo/api-clients.json",
    "*/config/mnemo/*.secret",
    "*/zugaenge/*",
    "*.secret",
    "*/.ssh/*",
    "*/id_rsa*", "*/id_ed25519*", "*/*.pem", "*/*.key",
    "*/etc/shadow*", "*/etc/gshadow*",
    "*/.git/config",
]

BESTAETIGUNG_SEKUNDEN = 600          # a proposal expires after 10 minutes
# Files the owner attaches in a chat are stored by Open WebUI here, named "<uuid>_<original name>".
UPLOAD_ORDNER = "/app/backend/data/uploads"

# Home Assistant for calendars and reminders (read only). The token file holds a
# long-lived Home Assistant token with read access (per installation, not in the package);
# it is read here and never returned or shown in a chat.
HA_URL = "http://host.docker.internal:8123"
HA_TOKEN_DATEI = "/daten/mnemo/config/mnemo/zugaenge/ha-lesen.secret"


def _ha(pfad: str, koerper: dict | None = None):
    """One read request to Home Assistant. Returns the parsed JSON, or raises OSError."""
    with open(HA_TOKEN_DATEI, encoding="utf-8") as f:
        token = f.read().strip()
    daten = json.dumps(koerper).encode() if koerper is not None else None
    anfrage = urllib.request.Request(HA_URL + pfad, data=daten, method="POST" if daten else "GET",
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(anfrage, timeout=20) as antwort:
            return json.loads(antwort.read() or b"null")
    except (urllib.error.URLError, ValueError) as exc:
        raise OSError(f"Home Assistant nicht erreichbar: {exc}") from exc
MAX_TEXT = 60000                     # characters returned for one file


# Share names and host paths the model may use (from search hits, sources or the owner's words),
# mapped to the container roots. Found 2026-12-12: the model asked for "Private/<folder>/..." and was refused.
ALIASE = {
    "private": "/daten/private", "public": "/daten/public", "archive": "/daten/archive",
    "mnemosyneum": "/daten/mnemo", "etc": "/daten/system",
}
HOST_PRAEFIXE = {
    "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Private": "/daten/private",
    "/srv/dev-disk-by-uuid-df7d1c6a-7302-4a90-b594-e33f89206066/Public": "/daten/public",
    "/srv/dev-disk-by-uuid-07a3f479-e619-42f6-82a5-a4ead0c088dc/Archive": "/daten/archive",
    "/Mnemosyneum": "/daten/mnemo",
    "/etc": "/daten/system",
}


def _normalisieren(pfad: str) -> str:
    """Turns a share path ("Private/...") or a host path ("/srv/.../Private/...") into the container path."""
    pfad = (pfad or "").strip()
    for host, ziel in HOST_PRAEFIXE.items():
        if pfad == host or pfad.startswith(host + "/"):
            return ziel + pfad[len(host):]
    if pfad.startswith("/daten/"):
        return pfad
    teile = pfad.lstrip("/").split("/", 1)
    wurzel = ALIASE.get(teile[0].lower())
    if wurzel:
        return wurzel + ("/" + teile[1] if len(teile) > 1 else "")
    return pfad


def _gesperrt(pfad: str) -> bool:
    return any(fnmatch.fnmatch(pfad, muster) for muster in GESPERRT)


def _in_wurzeln(pfad: str, wurzeln: list[str]) -> bool:
    real = os.path.realpath(pfad)
    return any(real == w or real.startswith(w + "/") for w in wurzeln)


# Download links for the original file (ADR-0173): a token file the Job API reads, valid 15 minutes.
LINK_ORDNER = "/daten/mnemo/config/mnemo/dateilinks"
LINK_SEKUNDEN = 900


def _download_link(pfad: str, basis: str) -> str:
    """Writes a short-lived token for one file and returns its URL (served by the Job API, /datei/<token>)."""
    os.makedirs(LINK_ORDNER, mode=0o700, exist_ok=True)
    jetzt = time.time()
    for alt in os.listdir(LINK_ORDNER):          # tidy up expired tokens on the way
        try:
            with open(os.path.join(LINK_ORDNER, alt), encoding="utf-8") as f:
                if json.load(f).get("bis", 0) < jetzt:
                    os.remove(os.path.join(LINK_ORDNER, alt))
        except (OSError, ValueError):
            pass
    token = uuid.uuid4().hex + uuid.uuid4().hex[:8]
    ziel = os.path.join(LINK_ORDNER, token + ".json")
    with open(ziel, "w", encoding="utf-8") as f:
        json.dump({"pfad": pfad, "bis": jetzt + LINK_SEKUNDEN}, f)
    os.chmod(ziel, 0o600)
    return basis.rstrip("/") + "/datei/" + token


class Tools:
    class Valves(BaseModel):
        SUCH_LIMIT: int = Field(default=30, description="Hits returned by a search")
        LINK_BASIS: str = Field(default="https://mnemosyneum.fritz.box", description="Address for the original-file links")

    def __init__(self):
        self.valves = self.Valves()
        self._vorschlaege: dict[str, dict] = {}
        self._gefunden: str | None = None

    def suchen(self, suchbegriff: str, ordner: str = "/daten") -> str:
        """
        Search the owner's files by words in the folder or file name (case-insensitive, all words must match).
        :param suchbegriff: one or more words, e.g. "rechnung strom" or "versicherung kfz"
        :param ordner: where to search, e.g. "/daten/private/Dokumente"; default: everything
        :return: a list of matching paths (sensitive credential files are never listed)
        """
        ordner = _normalisieren(ordner) if ordner != "/daten" else ordner
        if not _in_wurzeln(ordner, LESE_WURZELN) and ordner != "/daten":
            return "Dieser Ordner ist nicht freigegeben."
        woerter = [w for w in suchbegriff.lower().replace("_", " ").replace("-", " ").split() if w]
        if not woerter:
            return "Bitte einen Suchbegriff angeben."
        treffer = []
        start = ordner if ordner != "/daten" else None
        wurzeln = LESE_WURZELN if start is None else [start]
        for wurzel in wurzeln:
            if not os.path.isdir(wurzel):
                continue
            for dirpfad, _, dateien in os.walk(wurzel):
                for datei in dateien:
                    voll = os.path.join(dirpfad, datei)
                    # Every word must appear somewhere in the path (folder or file name), any order:
                    # "rechnung strom" finds ".../Strom/2025_Rechnung_Strom.pdf".
                    if all(w in voll.lower() for w in woerter) and not _gesperrt(voll):
                        treffer.append(voll)
                        if len(treffer) >= self.valves.SUCH_LIMIT:
                            return "\n".join(treffer) + "\n… (Limit erreicht, Suche verfeinern)"
        return "\n".join(treffer) if treffer else "Nichts gefunden."

    async def lesen(self, pfad: str, __event_emitter__=None) -> str:
        """
        Read the text of one file (PDF, text, code) and show it in the chat as a document the
        owner can click. Binary files are reported, not dumped.
        :param pfad: path of the file: "/daten/private/...", or a share path like "Private/Dokumente/..." (use suchen() first when unsure)
        :return: the text (up to a limit), or a note why it cannot be shown
        """
        pfad = _normalisieren(pfad)
        text = self._lesen_text(pfad)
        if text.startswith(("Diese Datei ist gesperrt", "Datei nicht gefunden", "PDF nicht lesbar", "Nicht lesbar")):
            return text
        pfad = self._gefunden or pfad
        link = _download_link(pfad, self.valves.LINK_BASIS)
        if __event_emitter__:
            # A citation is Open WebUI's document object: a chip under the answer; a click opens the
            # text, and its link opens the original file (valid 15 minutes).
            await __event_emitter__({"type": "citation", "data": {
                "document": [text[:MAX_TEXT]],
                "metadata": [{"source": link, "name": os.path.basename(pfad)}],
                "source": {"name": os.path.basename(pfad), "url": link},
            }})
        return f"Original öffnen (15 Minuten gültig): {link}\n\n{text}"

    def _lesen_text(self, pfad: str) -> str:
        """The text of one file, or a note why it cannot be read (shared by lesen())."""
        pfad = _normalisieren(pfad)
        self._gefunden = None
        if not os.path.isfile(pfad) and not _gesperrt(pfad):
            # Path slightly off (other share, old folder)? Look the file name up once.
            name = os.path.basename(pfad)
            for wurzel in LESE_WURZELN:
                for dirpfad, _, dateien in os.walk(wurzel):
                    if name in dateien:
                        pfad = os.path.join(dirpfad, name)
                        break
                if os.path.isfile(pfad):
                    self._gefunden = pfad
                    break
        if _gesperrt(pfad) or not _in_wurzeln(pfad, LESE_WURZELN):
            return "Diese Datei ist gesperrt oder liegt nicht in einem freigegebenen Ordner."
        if not os.path.isfile(pfad):
            return "Datei nicht gefunden."
        if pfad.lower().endswith(".pdf"):
            # pypdf is already installed in the Open WebUI image.
            try:
                from pypdf import PdfReader
                seiten = PdfReader(pfad).pages
                text = "\n".join((s.extract_text() or "") for s in seiten)
            except Exception as exc:  # noqa: BLE001 -- a broken PDF should not break the chat
                return f"PDF nicht lesbar: {exc}"
        else:
            try:
                with open(pfad, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read(MAX_TEXT)
            except OSError as exc:
                return f"Nicht lesbar: {exc}"
        return text[:MAX_TEXT] if text.strip() else "Kein lesbarer Text gefunden."

    def kalender(self, kalender: str = "calendar.familie", tage: int = 7) -> str:
        """
        Upcoming appointments of one calendar from Home Assistant (read only).
        :param kalender: entity id, e.g. "calendar.familie", "calendar.privat", "calendar.arbeit", "calendar.buro"
        :param tage: how many days from now (default 7)
        :return: date, time and title of each appointment
        """
        jetzt = datetime.datetime.now().astimezone()
        ende = jetzt + datetime.timedelta(days=max(1, min(int(tage), 60)))
        pfad = f"/api/calendars/{kalender}?start={urllib.parse.quote(jetzt.isoformat())}&end={urllib.parse.quote(ende.isoformat())}"
        try:
            termine = _ha(pfad)
        except OSError as exc:
            return str(exc)
        if not termine:
            return "Keine Termine in diesem Zeitraum."
        zeilen = []
        for termin in termine:
            beginn = termin.get("start", {}).get("dateTime") or termin.get("start", {}).get("date", "")
            zeilen.append(f"{beginn}  {termin.get('summary', '(ohne Titel)')}")
        return "\n".join(zeilen)

    def erinnerungen(self, liste: str = "todo.einkaufsliste") -> str:
        """
        Open items of one reminder or shopping list from Home Assistant (read only).
        :param liste: entity id, e.g. "todo.einkaufsliste", "todo.reminders", "todo.familie"
        :return: the open items, one per line
        """
        if not liste.startswith("todo."):
            return "Nur Listen mit der Kennung todo.* können gelesen werden."
        try:
            antwort = _ha("/api/services/todo/get_items?return_response", {"entity_id": liste, "status": ["needs_action"]})
        except OSError as exc:
            return str(exc)
        eintraege = ((antwort or {}).get("service_response") or {}).get(liste, {}).get("items", [])
        if not eintraege:
            return "Keine offenen Einträge."
        return "\n".join(f"- {e.get('summary', '')}" for e in eintraege)

    def zeit_erinnerung(self, satz: str) -> str:
        """
        Set, list or delete a reminder with a time. Use it whenever the user wants to be reminded of something.
        :param satz: the user's request as one German sentence with time and subject, e.g. "Erinnere mich morgen um 9 Uhr an den Anruf", "Welche Erinnerungen habe ich?", "Lösche die Erinnerung an den Anruf"
        :return: the result with the exact day and time; repeat it to the user unchanged
        """
        import sys
        if "/daten/mnemo/scripts/jobs" not in sys.path:
            sys.path.insert(0, "/daten/mnemo/scripts/jobs")
        import zeit_erinnerungen
        return zeit_erinnerungen.antwort(satz, "chat") or "Das habe ich nicht verstanden. Nenne Uhrzeit und Anlass, z. B. „Erinnere mich um 18 Uhr an den Ofen“."

    def geteilte_liste(self, liste: str = "Einkaufen") -> str:
        """
        Items of a shared reminder list (for example "Einkaufen") as the iPhone app last sent them. Read only.
        :param liste: the list name as the app reports it
        :return: open and done items, or a note when the app has not sent the list yet
        """
        import sys
        if "/daten/mnemo/scripts/jobs" not in sys.path:
            sys.path.insert(0, "/daten/mnemo/scripts/jobs")
        import erinnerungen
        eintrag = erinnerungen.listen().get(liste)
        if not eintrag:
            return f"Die Liste „{liste}“ wurde von der App noch nicht übertragen."
        zeilen = [("[x] " if e["erledigt"] else "- ") + e["titel"] for e in eintrag["eintraege"]]
        return "\n".join(zeilen) if zeilen else "Die Liste ist leer."

    def geteilte_liste_aendern(self, liste: str, titel: str, aktion: str = "hinzufuegen") -> str:
        """
        Propose a change to a shared reminder list ("hinzufuegen" adds an item, "abhaken" marks one done).
        Nothing is changed yet: the owner confirms each proposal on the iPhone app.
        :param liste: the list name, e.g. "Einkaufen"
        :param titel: the item text
        :param aktion: "hinzufuegen" or "abhaken"
        :return: a note that the proposal waits for the owner's yes
        """
        import sys
        if "/daten/mnemo/scripts/jobs" not in sys.path:
            sys.path.insert(0, "/daten/mnemo/scripts/jobs")
        import erinnerungen
        try:
            vorschlag = erinnerungen.vorschlagen(liste, titel, aktion)
        except erinnerungen.ErinnerungFehler as exc:
            return str(exc)
        return f"Vorschlag {vorschlag['id']} für „{liste}“ liegt auf dem iPhone zur Bestätigung."

    def hochgeladen(self) -> str:
        """
        List the files the owner attached in chats (newest first), so they can be analysed or filed.
        :return: original file names with their upload date
        """
        try:
            namen = sorted(os.listdir(UPLOAD_ORDNER), key=lambda n: os.path.getmtime(os.path.join(UPLOAD_ORDNER, n)), reverse=True)
        except OSError:
            return "Keine hochgeladenen Dateien gefunden."
        zeilen = []
        for n in namen[:40]:
            original = n.split("_", 1)[1] if "_" in n else n
            datum = time.strftime("%d.%m.%Y %H:%M", time.localtime(os.path.getmtime(os.path.join(UPLOAD_ORDNER, n))))
            zeilen.append(f"{datum}  {original}")
        return "\n".join(zeilen) if zeilen else "Keine hochgeladenen Dateien gefunden."

    def ablegen_vorschlagen(self, dateiname: str, zielordner: str) -> str:
        """
        Propose to file an attached (uploaded) file into a folder, e.g. "Private/Versicherungen/Auto".
        Nothing is copied yet; the owner confirms with aendern_bestaetigen(id). The upload itself stays.
        :param dateiname: the original name of the attached file (see hochgeladen())
        :param zielordner: target folder, e.g. "Private/Dokumente/Rechnungen" (created if missing)
        :return: a proposal id and what will happen
        """
        try:
            treffer = [n for n in os.listdir(UPLOAD_ORDNER) if n == dateiname or n.split("_", 1)[-1] == dateiname]
        except OSError:
            treffer = []
        if not treffer:
            return f"Keine hochgeladene Datei „{dateiname}“ gefunden."
        quelle = os.path.join(UPLOAD_ORDNER, max(treffer, key=lambda n: os.path.getmtime(os.path.join(UPLOAD_ORDNER, n))))
        ziel_ordner = _normalisieren(zielordner)
        ziel = os.path.join(ziel_ordner, dateiname)
        if _gesperrt(ziel) or not _in_wurzeln(ziel_ordner, AENDERUNG_WURZELN):
            return "Dorthin darf nicht abgelegt werden."
        if os.path.exists(ziel):
            return f"Im Zielordner gibt es schon „{dateiname}“. Bitte einen anderen Ordner oder Namen wählen."
        vorschlag_id = uuid.uuid4().hex[:8]
        self._vorschlaege[vorschlag_id] = {"pfad": ziel, "aktion": "ablegen", "quelle": quelle, "zeit": time.time()}
        return (f"Vorschlag {vorschlag_id}: „{dateiname}“ wird nach {ziel_ordner} kopiert"
                f"{' (Ordner wird angelegt)' if not os.path.isdir(ziel_ordner) else ''}. "
                f"Bestätige mit aendern_bestaetigen('{vorschlag_id}').")

    def aendern_vorschlagen(self, pfad: str, aktion: str, neuer_text: str = "") -> str:
        """
        Propose a change to a file: "schreiben" (replace the content with neuer_text) or "loeschen".
        Nothing is changed yet. The owner must confirm with aendern_bestaetigen(id).
        :param pfad: full container path of the file
        :param aktion: "schreiben" or "loeschen"
        :param neuer_text: the new content (only for "schreiben")
        :return: a proposal id and a description of what will happen
        """
        if aktion not in ("schreiben", "loeschen"):
            return "Aktion unbekannt: schreiben oder loeschen."
        if _gesperrt(pfad) or not _in_wurzeln(pfad, AENDERUNG_WURZELN):
            return "Diese Datei darf nicht geändert werden."
        if aktion == "loeschen" and not os.path.isfile(pfad):
            return "Datei nicht gefunden."
        vorschlag_id = uuid.uuid4().hex[:8]
        self._vorschlaege[vorschlag_id] = {"pfad": pfad, "aktion": aktion, "text": neuer_text, "zeit": time.time()}
        if aktion == "loeschen":
            beschreibung = f"Die Datei wird gelöscht: {pfad}"
        else:
            beschreibung = f"Der Inhalt von {pfad} wird ersetzt ({len(neuer_text)} Zeichen)."
        return f"Vorschlag {vorschlag_id}: {beschreibung} Bestätige mit aendern_bestaetigen('{vorschlag_id}')."

    def aendern_bestaetigen(self, vorschlag_id: str) -> str:
        """
        Carry out a proposal from aendern_vorschlagen(). Only after the owner said yes.
        :param vorschlag_id: the id that aendern_vorschlagen() returned
        :return: what was done, or why it was not
        """
        eintrag = self._vorschlaege.pop(vorschlag_id, None)
        if eintrag is None:
            return "Kein offener Vorschlag mit dieser Nummer."
        if time.time() - eintrag["zeit"] > BESTAETIGUNG_SEKUNDEN:
            return "Der Vorschlag ist abgelaufen. Bitte neu vorschlagen."
        pfad = eintrag["pfad"]
        if _gesperrt(pfad) or not _in_wurzeln(pfad, AENDERUNG_WURZELN):
            return "Diese Datei darf nicht geändert werden."
        try:
            if eintrag["aktion"] == "loeschen":
                os.remove(pfad)
                return f"Gelöscht: {pfad}"
            if eintrag["aktion"] == "ablegen":
                import shutil
                os.makedirs(os.path.dirname(pfad), exist_ok=True)
                shutil.copy2(eintrag["quelle"], pfad)
                return f"Abgelegt: {pfad}"
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(eintrag["text"])
            return f"Geschrieben: {pfad}"
        except OSError as exc:
            return f"Nicht ausgeführt: {exc}"
