"""Plain-language names for push messages: what failed, what it means, what to do (ADR-0160).

Imported by scripts/jobs/alarme_manager.py (watcher "systemd_fehler"), and by
other push senders that name a service.

Why: the owner got "Dienstfehler -- 1 fehlgeschlagene Dienste:
mnemosyneum-tls-warmup.service" on the lock screen (2026-12-06) and had to ask
what it was. A push must say, in words a non-admin understands, WHAT is
affected, whether anything in daily use is broken, and what to do -- the unit
name is only useful for the admin, at the end.

Pushes are sent from background jobs, so the texts are German (sprache.t()
only switches inside an English request).

Unknown units fall back to their systemd description (cleaned of sprint/ADR
references) -- never to a bare unit name if anything better exists.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

# unit (without .service) -> (plain name, what it means for daily use)
DIENSTE = {
    "mnemosyneum-tls-warmup": ("Zertifikatsprüfung", "Die stündliche Prüfung der HTTPS-Zugänge hat einen Fehler "
                               "gefunden. Dashboard und App laufen meist trotzdem."),
    "mnemo-job-api": ("App-Seiten (Job-API)", "Seiten wie Logo, Backup, Jobs und Wissen funktionieren gerade nicht."),
    "mnemo-ask-api": ("Wissens-Antworten", "Sprachassistent, Nemo und Alexa bekommen keine Antworten aus dem Wissen."),
    "mnemo-bild-bridge": ("Bilderzeugung", "Bilder, Logos und SVG lassen sich gerade nicht erzeugen."),
    "mnemo-tts-bridge": ("Vorlesen im Chat", "Antworten werden im Chat nicht vorgelesen."),
    "mnemo-transkript": ("Transkription", "Audio- und Videodateien werden gerade nicht in Text umgewandelt."),
    "mnemo-dienst-worker": ("Dienst-Website (Aufträge)", "Aufträge über die Dienst-Website werden nicht bearbeitet."),
    "mnemo-download-melder": ("Download-Melder", "Downloads der Projektseite werden nicht gemeldet."),
    "mnemo-alexa-bruecke": ("Alexa-Anbindung", "Alexa erreicht Mnemosyneum gerade nicht."),
    "mnemo-alexa-tunnel": ("Alexa-Tunnel", "Alexa erreicht Mnemosyneum gerade nicht."),
    "mnemo-rc": ("Fernzugriff für Claude", "Die Fernsteuerungs-Sitzung ist beendet."),
    "mnemosyneum-alarme": ("Alarm-Wächter", "Preis- und Störungsalarme werden gerade nicht geprüft."),
    "mnemosyneum-backup-scheduler": ("Backup-Zeitplan", "Geplante Sicherungen starten gerade nicht."),
    "mnemosyneum-backup-cleanup": ("Aufräumen alter Backups", "Alte Sicherungen werden nicht gelöscht; der Platz wird knapper."),
    "mnemosyneum-btrfs-scrub": ("Plattenprüfung", "Die regelmäßige Prüfung der Datenplatten ist fehlgeschlagen -- Platten ansehen."),
    "mnemosyneum-media-snapshot": ("Medien-Schnappschuss", "Der Sicherungs-Schnappschuss der Medien wurde nicht angelegt."),
    "mnemosyneum-health-sync": ("Gesundheitsdaten-Abgleich", "Neue Strava-/Health-Daten kommen gerade nicht an."),
    "mnemosyneum-icloud-drive-sync": ("iCloud-Abgleich", "iCloud-Dateien werden gerade nicht abgeglichen."),
    "mnemosyneum-kalenderdruck": ("Kalenderdruck", "Der Kalender wurde nicht gedruckt."),
    "mnemosyneum-mdns-publish": ("Namen im WLAN", "Adressen wie mnemo-chat.local funktionieren im WLAN gerade nicht."),
    "mnemosyneum-nachtschicht": ("Nachtschicht", "Die nächtliche Pflege des Wissens ist ausgefallen."),
    "mnemosyneum-post-reboot-check": ("Prüfung nach dem Neustart", "Nach dem letzten Neustart lief etwas nicht an."),
    "mnemosyneum-wakeword-recorder": ("Weckwort-Aufnahme", "Die Seite zum Einsprechen des Weckworts geht gerade nicht."),
    "mnemosyneum-webflyer-aufraeumen": ("Webflyer-Aufräumen", "Alte Kundendaten des Webflyers werden nicht fristgerecht gelöscht."),
    "mnemosyneum-zigbee-reconnect": ("Zigbee-Wiederverbindung", "Zigbee-Geräte (Lampen, Sensoren) reagieren evtl. nicht."),
    "mnemosyneum-gpu-fan": ("Lüftersteuerung der Grafikkarte", "Die Grafikkarte wird nicht wie vorgesehen gekühlt."),
    "mnemosyneum-gpu-persistence": ("Grafikkarten-Bereitschaft", "KI-Antworten starten evtl. langsamer."),
    "mnemosyneum-cpu-power": ("Stromsparmodus des Prozessors", "Der Server verbraucht evtl. mehr Strom."),
    "mnemosyneum-leds-off": ("LEDs aus", "Die Gehäuse-LEDs sind evtl. an."),
}
_NACH = "Antippen für Details."
BACKUP_JOBS = Path(__file__).resolve().parents[2] / "config" / "mnemo" / "backup" / "jobs.json"
MAX_GRUND = 110          # characters of the error reason that still fit on a lock screen


def _beschreibung(unit: str) -> str:
    """systemd Description, without "(Sprint 023/030)", "(ADR-…)" or a "Mnemosyneum:" prefix."""
    try:
        r = subprocess.run(["systemctl", "show", "-p", "Description", "--value", unit],
                           capture_output=True, text=True, timeout=5)
        text = (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        text = ""
    text = re.sub(r"\s*\((?:Sprint|ADR)[^)]*\)", "", text)
    return re.sub(r"^Mnemosyneum[:\s-]*", "", text).strip()


def dienst(unit: str) -> tuple[str, str]:
    """(plain name, meaning) for a systemd unit or container name."""
    kurz = unit.removesuffix(".service")
    if kurz in DIENSTE:
        return DIENSTE[kurz]
    beschreibung = _beschreibung(unit)
    # systemd repeats the unit name as "description" for units it doesn't know
    return (beschreibung if beschreibung and beschreibung.removesuffix(".service") != kurz else kurz), ""


def backup(job_id: str, fehler: str) -> tuple[str, str]:
    """(title, text) for a failed backup job: its name from the job list, a short reason."""
    name = job_id
    try:
        jobs = json.loads(BACKUP_JOBS.read_text())
        name = (jobs.get(job_id) or {}).get("name") or job_id
    except (OSError, ValueError, AttributeError):
        pass
    grund = " ".join(str(fehler or "").split())
    grund = (grund[:MAX_GRUND] + "…") if len(grund) > MAX_GRUND else grund
    return (f"Backup fehlgeschlagen: {name}",
            f"Die Sicherung hat nicht geklappt{': ' + grund if grund else ''}. Die letzte erfolgreiche bleibt erhalten. "
            f"{_NACH}")


def ausgefallene_dienste(units: list[str]) -> tuple[str, str]:
    """(title, text) of a push for failed services -- readable on the lock screen."""
    if len(units) == 1:
        name, folge = dienst(units[0])
        return (f"Störung: {name}",
                " ".join(x for x in (folge, f"{_NACH} ({units[0].removesuffix('.service')})") if x))
    namen = [dienst(u)[0] for u in units]
    mehr = f" und {len(namen) - 3} weitere" if len(namen) > 3 else ""
    return (f"{len(units)} Störungen", f"Ausgefallen: {', '.join(namen[:3])}{mehr}. {_NACH}")
