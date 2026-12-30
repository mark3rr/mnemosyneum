# Mnemo-Terminal (Cardputer)

🇬🇧 [English](../../en/wiki/11-extra-projekte/mnemo-terminal.md) · 🇩🇪 **Deutsch**

Ein M5 Cardputer (ESP32-S3 mit Tastatur und kleinem Display) als getipptes und
gesprochenes Terminal für das Mnemosyneum: Fragen stellen, Server-Status sehen,
die Einkaufsliste lesen und **als Vorschlag** ergänzen. **Extra-Projekt** (siehe
Extra-Projekte – Übersicht), **aktiv in Entwicklung**.

---

## Ziel

Nach diesem Artikel weißt du, was das Terminal kann, wie du es zu Hause und
**unterwegs** (über den Webspace) benutzt und wo der Quellcode liegt.

---

## Voraussetzungen

- Für die Bedienung zu Hause: das Terminal im Heim-WLAN.
- Für unterwegs: einen der beiden Wege unten einrichten (Webspace-Relais
  **oder** Portfreigabe + DynDNS). Beide stehen zur Wahl.

---

## Schritt-für-Schritt-Anleitung

1. **Fragen (tippen):** Frage eintippen, Enter. Die Antwort kommt aus Home
   Assistant (Wetter, Zeit, Hausbefehle) oder aus der Wissensbasis.
2. **Fragen (sprechen):** Push-to-talk — Taste halten, sprechen, loslassen. Die
   Aufnahme geht an den Server (`/v1/terminal/sprache`), wird dort erkannt
   (Whisper auf der Grafikkarte) und beantwortet; auf Wunsch spricht das Terminal
   die Antwort mit der Voice-Assist-Stimme zurück.
3. **Server-Status:** CPU, RAM, Dienste, Nachtschicht (wie das Dashboard).
4. **Einkaufsliste:** die offenen Einträge lesen und neue **vorschlagen** — der
   Vorschlag landet in der iPhone-App und wird dort wie gewohnt bestätigt; das
   Terminal schreibt nichts direkt.

5. **Kalender, Notizen, Listen, Wecker, Podcasts** (ab Firmware 1.1.0): siehe
   [Mnemo-Terminal bedienen](mnemo-terminal-bedienung.md) und das
   [Handbuch mit Bildern](https://github.com/Mark3rr/mnemosyneum/blob/main/apps/mnemo-terminal/docs/handbuch.de.md).
   Kalender, Notizübertragung und iCloud-Listen brauchen einen Server mit ADR-0229.

---

## Unterwegs benutzen — zwei Wege (beide stehen zur Wahl)

Zu Hause erreicht das Terminal den Server direkt. Unterwegs (z. B. über den
iPhone-Hotspot) gibt es **zwei Wege**. Ist ein Relais eingetragen, nimmt das
Terminal dieses, sonst die Portfreigabe.

### Weg A — Webspace-Relais (empfohlen, ohne Portfreigabe/DynDNS, ADR-0209)

1. Das Terminal schickt die Frage **verschlüsselt** an den eigenen Webspace
   (die eigene Domain, öffentlich immer erreichbar).
2. Der Heim-Server holt offene Fragen beim Webspace ab (nur **ausgehend**),
   beantwortet sie wie zu Hause und legt die **verschlüsselte** Antwort dort ab.
3. Das Terminal holt die Antwort ab.

**Alle Terminal-Daten** laufen über diesen Weg — Fragen, Einkaufsliste (lesen
und vorschlagen), Server-Status und auch **Sprache** (Aufnahme hoch, Transkript
+ Antwort + Antwort-Stimme zurück), jeweils als eigener Job.

**Zero-Knowledge:** Inhalt ist Ende-zu-Ende verschlüsselt (AES-256-GCM); Terminal
und Heim-Server teilen den Schlüssel, der **Webspace sieht nur Chiffrat** (nur
der Operationsname ist sichtbar, nie der Inhalt). Vorteile: kein offener Port
nach Hause, funktioniert im IPv6-first-Hotspot. Nachteil: Abhol-Verzögerung von
ein, zwei Sekunden (Polling).

### Weg B — Portfreigabe + DynDNS (direkt, ADR-0207)

1. **Portfreigabe im Router:** ein eigener Caddy-Zugang auf **Port 13443**, der
   ausschließlich `/v1/terminal/*` durchlässt (alles andere 403). Im Router
   extern **13443** → Server:13443 (FRITZ!Box: *Internet → Freigaben*). Schutz:
   der auf die Terminal-Routen beschränkte Schlüssel plus Rate-Limit.
2. **IPv4-tauglicher DynDNS-Name:** Das Terminal braucht einen Namen, der von
   außen auf die **IPv4**-Adresse zeigt. Der MyFRITZ-Name liefert IPv4 **und**
   IPv6; im Hotspot wählt der ESP32 IPv6 und scheitert. Abhilfe: ein reiner
   IPv4-Name, z. B. über [DuckDNS](https://www.duckdns.org) — Subdomain + Token
   anlegen und auf dem Server einen kleinen Aktualisierer einrichten (`curl -4`
   an die Update-URL, leeres IP-Feld = nur A-Eintrag). **Stand: offen**, bis
   Subdomain und Token vorliegen.

Vorteil: direkte Verbindung, keine Verzögerung. Nachteil: offener Port am Router,
IPv4-Name nötig.

### Warum nicht über das VPN

Das iPhone leitet Hotspot-Geräte **nicht** durch sein VPN (weder IPSec noch
WireGuard), und der ESP32 kann IPSec praktisch nicht. Für das Terminal kommt das
VPN daher nicht in Frage — darum die beiden Wege oben.

---

## Privates Wissen am Terminal

Als privat markiertes Wissen beantwortet das Terminal nur, wenn du es auf der Seite
[Datenschutz](../04-betrieb/datenschutz.md) erlaubst. Das gilt nur für das Terminal, jedes andere Gerät hat dort seinen
eigenen Schalter.

- **Setze ein Passwort am Gerät** (Seite SETUP, Taste s). Ohne Passwort kann jeder fragen, der es in der Hand hat.
- **SD-Karte:** Bis Firmware 1.0.57 speichert das Terminal gesprochene Fragen mit Antwort und Ton lesbar im Ordner
  `antworten`. Das Passwort schützt die Karte nicht. Ab 1.0.58 (im Simulator geprüft) bleibt davon nur, was
  der Server als nicht privat kennzeichnet. Älteres löschst du auf SETUP mit der Taste **x** und **ja**. Gelöschtes
  lässt sich mit Spezialprogrammen teils wiederherstellen; gib die Karte deshalb nicht aus der Hand.

---

## Terminal verloren? Sperren

1. Öffne im Dashboard die Kachel **Mnemo-Terminal** (`/terminal.html`).
2. Tippe auf **Terminal sperren**. Das wirkt sofort und auf jedem Weg: zu Hause, über den
   Webspace und über die Portfreigabe.
3. **Letzter Kontakt** zeigt, wann sich das Gerät zuletzt gemeldet hat. Über den Webspace
   gilt das auch, während es gesperrt ist.

Wieder da? **Terminal entsperren**. Was in der Zwischenzeit gefragt wurde, wird nicht
nachgeholt. Bleibt es weg, lass es gesperrt. Vor einem neuen Gerät müssen alle drei
Schlüssel neu erzeugt werden (API-Schlüssel, Geräte-Token, AES-Schlüssel), denn die alten
lassen sich aus dem Speicher des Geräts auslesen.

**Schutz vor Wiederholung:** Der Server führt jede Anfrage über den Webspace nur einmal aus.
Eine abgefangene und noch einmal eingereichte Anfrage, etwa „Licht an“, bewirkt nichts.

---

## Erfolgskontrolle

- Zu Hause: eine getippte Frage bekommt eine Antwort; der Server-Status zeigt
  ein Datenalter von wenigen Sekunden.
- Unterwegs: eine Frage wird nach ein, zwei Sekunden beantwortet, obwohl am
  Router nichts geöffnet ist.

---

## Typische Fehler

| Anzeige | Bedeutung | Abhilfe |
|---|---|---|
| Unterwegs keine Antwort (Weg A) | Relais-Dienst am Heim-Server aus oder Webspace nicht erreichbar | `mnemo-terminal-relay.service` prüfen; Webspace-URL im Gerät prüfen. |
| „Server nicht erreichbar" (Weg B) | Name zeigt auf IPv6, Hotspot ohne IPv6-Route | IPv4-DynDNS-Namen verwenden — oder Weg A (Webspace) nehmen. |
| „nicht berechtigt" / 401 | Token fehlt/falsch | Token per USB neu eintragen. |
| Antwort kommt verspätet (Weg A) | normal (Abhol-Takt ~1–2 s) | — |
| Sprachbefehl verhört | Spracherkennung | Deutlicher sprechen; betroffene Wörter melden (siehe [Ollama](../02-dienste/ollama.md)). |

---

## Rückgängig machen

- **Weg A:** den Relais-Dienst stoppen (`mnemo-terminal-relay.service`); der
  Relais-Ordner auf dem Webspace leert sich ohnehin nach 5 Minuten je Eintrag.
- **Weg B:** die Portfreigabe im Router entfernen, dann ist :13443 von außen zu.

Zu Hause bleibt das Terminal in beiden Fällen normal nutzbar.

---

## Dienst-Referenz

### Architektur und Einordnung

**Läuft nicht auf Mnemosyneum**, eigenständiger ESP32-S3. Zu Hause spricht es
direkt HTTPS mit dem Server (gegen dessen Root-CA), eigener API-Client
`terminal` mit Scope `terminal` — nur `/v1/terminal/*`, sonst 403 (ADR-0207):

- `POST /v1/terminal/frage` {text} — Frage tippen; Antwort aus HA oder RAG.
- `POST /v1/terminal/sprache` (WAV) — Sprachaufnahme; Erkennung + Antwort.
- `GET /v1/terminal/einkaufen` — Einkaufsliste lesen.
- `POST /v1/terminal/einkaufen` {titel} — Eintrag **vorschlagen**.
- `GET /v1/terminal/termine` — Termine der nächsten Tage aus Home Assistant (ADR-0229). Kalender und Zeitraum:
  `config/mnemo/terminal-kalender.json`, ohne Datei `calendar.familie` und 14 Tage.
- `POST /v1/terminal/notiz` {id, text} — Notiz **vorschlagen**; nach dem Ja in der App legt der Mac sie in Apple Notizen an.
- `GET /v1/terminal/listen` — offene Einträge der freigegebenen Erinnerungslisten.
- `POST /v1/terminal/liste` {id, liste, titel, aktion} — Eintrag oder Haken **vorschlagen**. Listen, die der Mac selbst
  abgleicht, sind nur zum Lesen. Abhaken erlaubst du dort einzeln in `config/mnemo/terminal-listen.json`:
  `{"abhaken_ohne_ja": ["Einkaufen"]}`. Der Mac übernimmt den Haken dann ohne Rückfrage.
- `GET /api/stats` — Server-Zustand (wie das Dashboard, ohne Schlüssel).

### Fernzugriff (Zusammenfassung)

Zwei Wege, beide dokumentiert und nutzbar:

- **Weg A (ADR-0209):** verschlüsseltes Relais auf dem Webspace
  (`services/website/app/TerminalRelay.php`, Route `api/terminal/*`): Gerät legt
  die Frage ab (Geräte-Token), der Heim-Server holt sie ab und legt die Antwort
  zurück (Worker-Token). Inhalt immer AES-256-GCM-Chiffrat (der Webspace
  entschlüsselt nie). Heim-Seite: `scripts/jobs/terminal_relay_poller.py` als
  `mnemo-terminal-relay.service` — nur ausgehend, beantwortet über die lokale
  Terminal-Route.
- **Weg B (ADR-0207):** Caddy-Zugang **:13443** (`compose/system/proxy.yml`),
  der nur `/v1/terminal/*` durchlässt, plus Router-Portfreigabe und IPv4-DynDNS.

### Benutzerverwaltung / API-Keys

- Lokaler Client `terminal` (Scope `terminal`) in `job-api-clients.json`.
- Sperren und entsperren: `GET/POST /v1/geraete/terminal` (nur Verwalter, ADR-0217);
  schaltet den Client `terminal` ab.
- Schon beantwortete Anfragen: `config/mnemo/terminal-gesehen.txt`, nicht löschen.
- Relais: Geräte-Token (Bearer) auf dem Gerät; der Hash steht in der
  Webspace-`config.php`. Der AES-Schlüssel liegt nur auf Gerät und Heim-Server
  (`config/mnemo/service-webspace.json`), **nie** auf dem Webspace. Alles
  gitignored, nie in Dateien/Git.

### Bekannte Einschränkungen

- **Weg A:** Abhol-Verzögerung (Polling, ~1–2 s).
- **Weg B:** offener Port am Router; braucht einen IPv4-DynDNS-Namen (offen).
- **Beide Wege eingerichtet:** Unterwegs nimmt die Firmware dann das Relais
  (Weg A). Die Portfreigabe (Weg B) nutzt sie nur, wenn kein Relais eingetragen ist.

---

## Quellcode & optionales Passwort

Der Quellcode der Terminal-Firmware liegt im Projekt unter
[`apps/mnemo-terminal`](https://github.com/Mark3rr/mnemosyneum/tree/main/apps/mnemo-terminal)
(Quellcode und fertige Firmware **1.2.1**, läuft am Gerät mit eigenem Server; getrennte Dienste sind dort noch nicht erprobt). Gebaut wird
mit PlatformIO. Server, Dienste, Schlüssel und Name kommen erst auf dem Gerät dazu, siehe
[Mnemo-Terminal selbst bauen und anpassen](mnemo-terminal-eigenes.md). Fest einbauen lassen sich Adresse und
Stammzertifikat mit `src/site.h` (Vorlage `src/site.example.h`), die Datei liegt **nicht** in Git.

Das Terminal kann **optional ein Passwort** verlangen: Ist eins gesetzt, sperrt
es sich beim Start und mit Fn + L, auf Wunsch auch bei dunklem Display (SETUP, „Sperren, wenn es dunkel wird“).

1. Mit **Tab** bis zur Seite **SETUP** blättern.
2. Taste **s** drücken (steht in der Zeile „Passwort“, bis 1.0.45 unten als „Sperre“).
3. Neues Passwort eintippen, mindestens 4 Zeichen, dann **Enter**. Es ist beim
   Tippen sichtbar.
4. In der Zeile „Passwort“ steht jetzt **„an“**. Sofort sperren: **Fn + L**.

**Ändern:** wieder **s**, zuerst das bisherige Passwort. **Ausschalten:** das neue
Passwort leer lassen und **Enter**. **Vergessen:** per USB zurücksetzen
(`terminal-zuruecksetzen ja`, löscht auch Schlüssel und WLANs).

Ohne Passwort startet das Terminal direkt — der Schutz nach außen ist ohnehin der gerätegebundene
Schlüssel (und unterwegs das verschlüsselte Relais).

---

## Weiterführende Artikel

- [Mnemo-Terminal bedienen](mnemo-terminal-bedienung.md): alle Tasten am Cardputer ADV
- [Mnemo-Terminal selbst bauen und anpassen](mnemo-terminal-eigenes.md): für eigene Geräte, auch ohne Mnemosyneum-Server
- [Mnemo-Band](mnemo-band.md): gleiches Prinzip am Handgelenk
- [Ollama](../02-dienste/ollama.md): das Sprachmodell hinter den Antworten
