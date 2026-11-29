# Home Assistant

Die Haussteuerung: Geräte anzeigen, steuern und automatisieren.

---

## Ziel

Nach diesem Artikel kannst du Home Assistant öffnen, ein Gerät steuern
und weißt, welche Programme im Hintergrund dazugehören.

---

## Voraussetzungen

Der Server ist im Heimnetzwerk erreichbar (siehe
[Erste Schritte](../00-einstieg/erste-schritte.md)).

---

## Schritt-für-Schritt-Anleitung

1. Öffne im Browser: `http://<Server-IP>:8123`
2. Mit deinem bestehenden Benutzerkonto anmelden (beim allererstem Aufruf:
   ein Konto anlegen).
3. Auf dem Übersichts-Dashboard siehst du die eingebundenen Geräte als
   Kacheln — antippen/anklicken zeigt Details, ein Schieberegler oder
   Schalter steuert das Gerät direkt.
4. **Zwei Hintergrund-Programme gehören dazu, ohne dass du sie direkt
   bedienst:**
   - **Zigbee2MQTT** — verbindet Zigbee-Funkgeräte (Lampen, Sensoren,
     Steckdosen) mit Home Assistant. Eigene Oberfläche unter
     `http://<Server-IP>:8080`, nützlich, um ein neues Zigbee-Gerät
     anzulernen ("Pairing").
   - **Mosquitto** — reine Nachrichtenvermittlung zwischen Zigbee2MQTT und
     Home Assistant, hat keine eigene Oberfläche und muss nie direkt
     bedient werden.

---

## Erfolgskontrolle

Das Dashboard zeigt deine Geräte, und ein Schaltvorgang (z. B. eine Lampe
an-/ausschalten) wirkt sich innerhalb weniger Sekunden am echten Gerät
aus.

---

## Typische Fehler

- **Seite lädt nicht:** siehe [Systemübersicht](../01-systemueberblick/systemuebersicht.md).
- **Ein Gerät reagiert nicht, obwohl es in Home Assistant als "online"
  angezeigt wird:** meist ein Funkproblem (Gerät zu weit weg, Akku leer)
  statt eines Software-Problems — zuerst das Gerät selbst prüfen.
- **Ein neues Zigbee-Gerät lässt sich nicht anlernen:** über
  Zigbee2MQTT (`http://<Server-IP>:8080`) den Anlern-Modus starten,
  bevor das Gerät selbst in den Kopplungsmodus versetzt wird — nicht
  umgekehrt.
- **Nach einem Server-Neustart ist ein Zigbee-Gerät kurzzeitig nicht
  erreichbar:** normal, das Funknetz baut sich nach einem Neustart der
  Zigbee2MQTT-"Bridge" neu auf; nach ein bis zwei Minuten sollte es sich
  von selbst wieder verbinden.

---

## Rückgängig machen

Eine Automatisierung oder Änderung an einem Gerät lässt sich in Home
Assistant selbst über die Verlaufs-/Logbuch-Ansicht (Uhrsymbol im Menü)
nachvollziehen und dort schrittweise zurücksetzen. Für einen kompletten
Zustand vor einer größeren Änderung: siehe
[Wiederherstellung](../04-betrieb/wiederherstellung.md).

---

## Dienst-Referenz

### Zweck

Zentrale Haussteuerung — Geräte, Automatisierungen, Dashboards; spricht
per MQTT mit Zigbee2MQTT und darüber mit den Zigbee-Geräten.

### Architektur und Einordnung

Läuft im Docker-Host-Netzwerk (nicht in einer Bridge), da es für
Geräteerkennung (mDNS/SSDP) direkten Netzwerkzugriff braucht — gleicher
Grund wie bei Mosquitto/Zigbee2MQTT. Volle Architektur:
[Netzwerk](../01-systemueberblick/netzwerk.md).

### Steckbrief

| Feld | Wert |
|---|---|
| URL | `http://192.168.178.10:8123/` (kein TLS, Host-Netzwerk) |
| Ports | `:8123` (Host-Netzwerk, kein separates Docker-Portmapping) |
| Compose-Datei | `compose/smarthome/homeassistant.yml` |
| Containername | `homeassistant` |
| Version | **2026.10.4** (Update 2026-11-09, ADR-0103; vorher 2026.9.0 seit Sprint 031) |
| Image | `ghcr.io/home-assistant/home-assistant:2026.10.4@sha256:23f4dfbb…` — fester Release-Tag **und** Digest (seit Sprint 031, ADR-0071; vorher rollend `:stable`) |
| Netzwerke | Host-Netzwerk (`network_mode: host`) |
| Datenverzeichnisse | `services/smarthome/homeassistant/config` |
| Bind Mounts / Volumes | `/etc/localtime` (read-only), `config/mnemo/api-key.secret` (read-only, für die Mnemosyneum-Sprachintegration) |
| Installationsart | **Home Assistant Container** (bewusst, kein HAOS/Supervisor — siehe „Bekannte Einschränkungen") |

### Backup und Wiederherstellung

`.storage/`-Verzeichnis (Konten, Geräte-Registrierungen, Dashboards),
`secrets.yaml` und die Recorder-Datenbank sind **nicht** aus Git
wiederherstellbar (bewusst ausgeschlossen, ADR-0006). Ein
automatisiertes Backup dafür ist weiterhin offen (`docs/TODO.md`).

**Kalt-Backup vor einer größeren Änderung** (z. B. einem Core-Update) —
das in Sprint 031 verwendete, verlässliche Verfahren:

```bash
docker stop homeassistant
tar czf /root/ha-config-$(date -u +%Y%m%d-%H%M%S).tar.gz \
    -C services/smarthome/homeassistant/config .
docker start homeassistant
```

~15 s Ausfallzeit. **Rollback:** Container stoppen, `config/`-Inhalt aus
dem Tar zurückspielen, `image:` in `compose/smarthome/homeassistant.yml`
auf den vorherigen Digest setzen (das alte Image bleibt nach einem
`docker compose pull` lokal erhalten), `docker compose … up -d`.

Bei einem **Totalverlust ohne Backup**: Neueinrichtung, Konto neu
anlegen, Integrationen neu koppeln (siehe
`docs/architecture/DISASTER-RECOVERY.md`, Phase 6).

### Benutzerverwaltung

Eigenes Home-Assistant-Konto, selbst bei der Ersteinrichtung angelegt.

### Passwortverwaltung

Über das eigene Konto verwaltet, künftig auch über
[Vaultwarden](vaultwarden.md) referenzierbar.

**Passwort zurücksetzen, falls vergessen/überschrieben:**

```bash
docker exec homeassistant python3 -m homeassistant --script auth -c /config list
docker exec homeassistant python3 -m homeassistant --script auth -c /config change_password <benutzername> <neues-passwort>
docker restart homeassistant
```

**Wichtig — Neustart ist zwingend, nicht optional:** Home Assistant
lädt seine Zugangsdaten beim Start einmal in den Arbeitsspeicher und
prüft Anmeldungen gegen diese In-Memory-Kopie, nicht gegen die Datei
auf der Festplatte. `change_password` schreibt die neue Passwort-Hash
zwar sofort korrekt in `.storage/auth_provider.homeassistant`, ein
Login-Versuch schlägt aber bis zum nächsten Neustart weiterhin mit dem
**alten** Passwort fehl (real geprüft: `invalid_auth` trotz erfolgreich
geänderter Datei, behoben erst nach `docker restart homeassistant`).
Vor jeder Änderung `.storage/auth` und `.storage/auth_provider.homeassistant`
sichern (`services/smarthome/homeassistant/config/.storage/`).

### API-Keys

**Token „Alexa-Brücke“** (ADR-0114): langlebiger Zugangs-Token, mit dem die
[Alexa-Brücke](../07-sprache-ueberall/sprache-alexa.md) Hausfragen an Assist
stellt. Abgelegt nur in `config/mnemo/alexa.json` (nicht in Git). Widerrufen:
Profil → Sicherheit → Langlebige Zugangs-Token → „Alexa-Brücke“ löschen.


`config/mnemo/api-key.secret` (read-only eingebunden) für die
Sprachintegration mit Mnemosyneum — Verweis auf
`developer-kit/SECRETS.md`, niemals der Wert selbst.

### Lokale Sprachsteuerung (seit 2026-11-15, ADR-0115)

Spracherkennung (Whisper) und Sprachausgabe (Piper) laufen als eigene
Container (`compose/smarthome/sprache.yml`, nur 127.0.0.1) und sind über
die Integration **Wyoming** eingebunden; die Assist-Pipeline
**„Mnemosyneum“** ist Standard (Agent „Mnemosyneum“ mit Weiche
Zuhause/Wissen). Einrichtung: `scripts/sprache-einrichten.py`, Details:
[Sprache über Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md).

### Eigene Sprachbefehle: Heizung (seit 2026-11-15, ADR-0115)

Assist ordnet „Heizung“ beim Ein-/Ausschalten von Haus aus keinem Gerät
zu, und „auf 22 Grad“ setzt nur den Sollwert (im Modus „nur Lüfter“ heizt
das Gerät dann nicht). Eigene Sätze (`config/custom_sentences/de/mnemo_heizung.yaml`)
und Intents (`config/intent_script.yaml`) bedienen alle Heizungen
(`climate.*`) des genannten Bereichs:

- „(Kannst du) die Heizung im Badezimmer einschalten / anmachen“ → Heizmodus an
- „Schalte die Heizung im Badezimmer aus“ → aus
- „Stelle die Heizung im Badezimmer auf 22 Grad“ → Heizmodus **und** Sollwert
- „Stelle die Heizung im Badezimmer auf Lüften“ / „Schalte den Lüfter im Badezimmer ein“
  → nur Lüfter (Modus „fan_only“); „Schalte den Lüfter im Badezimmer aus“ → aus
- **Lüften auf Zeit:** „Lüfte das Badezimmer für 30 Minuten“, „Stelle die Heizung im
  Badezimmer für 20 Minuten auf Lüften“, „… für eine Stunde“, „Kannst du das Badezimmer
  für zehn Minuten lüften“. Danach ist alles wie vorher (Modus und Sollwert); lüftete
  die Heizung schon vorher dauerhaft, geht sie danach aus. Ein neuer Zeitbefehl
  ersetzt den laufenden. Umsetzung: Skript `script.mnemo_lueften_zeitweise` im Paket
  `config/packages/mnemo_lueften.yaml` (eingebunden über `homeassistant: packages:`).
  Grenzen: Ein Neustart von Home Assistant während der Wartezeit bricht ab (Heizung
  bleibt im Lüftermodus); Handänderungen in der Zeit werden am Ende überschrieben.
- Die Zeitroutinen in `automations.yaml` (z. B. „HeizungBadzimmerMorgensEin“ 5:00,
  „HeizungBadMorgensAus“ 23:00) bleiben unverändert und laufen unabhängig davon.
- Ohne Heizung im Bereich: „… keine Heizung gefunden“, keine Aktion.

Zahlen am besten als Ziffern (Alexa und Whisper liefern sie so); ob
ausgeschriebene Zahlwörter („zweiundzwanzig“) beim Ausführen umgewandelt
werden, ist nicht getestet.

### Eigene Sprachbefehle: Raumklima (seit 2026-11-14, ADR-0114)

Assist beantwortet „Wie warm ist es im …?“ von Haus aus nur mit
Thermostaten. Eigene Sätze in `config/custom_sentences/de/mnemo_raumklima.yaml`
und das Intent `MnemoRaumKlima` in `config/intent_script.yaml` lesen
stattdessen die **Temperatur- und Feuchtesensoren des genannten Bereichs**
(auch über das Gerät zugeordnete Sensoren, mehrere werden gemittelt):

- „Wie warm ist es im Badezimmer?“ → „Im Bereich Badezimmer sind es 21,2 Grad.“
- „Wie ist die Luftfeuchtigkeit im Wohnzimmer?“ → „… liegt bei 46 Prozent.“
- Ohne Sensor bzw. Sensor offline: ehrliche Antwort statt Schätzung.

Voraussetzung: Sensoren sind einem **Bereich** zugeordnet (Gerät →
Bereich). Nach Änderungen an den Dateien: Entwicklerwerkzeuge → YAML →
„Intent-Skripte“ neu laden (die Sätze lädt Assist beim nächsten Neustart).
Die Sätze gelten für alle Sprachwege (Assist, Alexa-Brücke).

### Kalender: iCloud über CalDAV (seit 2026-11-17)

Die Integration **CalDAV** bindet Kalender und Aufgaben eines CalDAV-Servers
als Entitäten ein (`calendar.*`, `todo.*`) – nutzbar in Automationen,
Ansagen über den Sprach-Satelliten und auf dem Dashboard.

Eingerichtet mit **iCloud**: Einstellungen → Geräte & Dienste → Integration
hinzufügen → **CalDAV**:

- **URL:** `https://caldav.icloud.com`
- **Benutzer:** die Apple-ID (E-Mail)
- **Passwort:** ein **app-spezifisches Passwort** (im Apple-Konto unter
  „Anmeldung & Sicherheit“ → „App-spezifische Passwörter“ erzeugen – **nicht**
  das normale Apple-Passwort).
- **Zertifikat prüfen:** an.

Danach erscheinen die iCloud-Kalender (z. B. Privat, Arbeit, Familie) und
die Erinnerungslisten als Entitäten. Das app-spezifische Passwort liegt auf
diesem System zusätzlich in `config/mnemo/zugaenge/caldav.json` (nur root,
nicht in Git/Paket). Andere Anbieter (Nextcloud `…/remote.php/dav`, Posteo,
mailbox.org, selbst gehostet) gehen genauso mit ihrer jeweiligen CalDAV-URL.

### Reverse-Proxy- und TLS-Konfiguration

**Nicht** hinter `mnemo-proxy` — Host-Netzwerk, direkter Zugriff, kein
TLS. Home Assistant erreicht die Mnemosyneum-Sprach-API ebenfalls
direkt über den Host, nie über den Proxy.

### Abhängigkeiten

[MQTT/Mosquitto](mqtt.md) (Gerätekommunikation),
[Zigbee2MQTT](zigbee2mqtt.md) (Zigbee-Bridge).

### Healthcheck

Compose-Healthcheck seit Sprint 029: `curl -f http://localhost:8123/manifest.json`
alle 30 s (`start_period` 120 s wegen Recorder-DB-Replay/HACS-Ladezeit).
Bewusst schwaches, aber ehrliches Signal — „Webserver antwortet", kein
Nachweis, dass alle Integrationen geladen sind.

### Updateprozess

Home Assistant ist auf einen festen Digest gepinnt (ADR-0071), ein
Update ist also immer eine **bewusste** Handlung:

1. Release-Notes der übersprungenen Versionen lesen —
   `https://www.home-assistant.io/blog/` → „Breaking Changes" jedes
   Monats-Releases. Betrifft eine davon eine hier genutzte Integration
   oder ein `custom_component`?
2. **Kalt-Backup** erstellen (siehe „Backup und Wiederherstellung").
3. HACS-Komponenten, die ein Update haben, ggf. zuerst über die
   HACS-Oberfläche aktualisieren und HA einmal neu starten.
4. Zielversion pullen und den Digest ablesen:
   ```bash
   docker pull ghcr.io/home-assistant/home-assistant:<version>
   docker image inspect ghcr.io/home-assistant/home-assistant:<version> \
       --format '{{index .RepoDigests 0}}'
   ```
5. `image:` in `compose/smarthome/homeassistant.yml` auf
   `:<version>@sha256:<digest>` setzen, dann
   ```bash
   docker compose -p smarthome \
       -f compose/smarthome/homeassistant.yml \
       -f compose/smarthome/mosquitto.yml \
       -f compose/smarthome/zigbee2mqtt.yml up -d homeassistant
   ```
6. Startlog beobachten (`docker logs -f homeassistant`) — Recorder-
   Migration, Setup-Fehler. Danach: `docker exec homeassistant python3
   -m homeassistant --script check_config -c /config`, Frontend prüfen,
   Zahl der Entitäten/Config-Entries gegen vorher vergleichen,
   MQTT/Zigbee prüfen.
7. Commit mit gelesenen Breaking Changes + Verifikation im Body.

### Wartungsaufgaben

Siehe „Typische Fehler" oben für die häufigsten Fälle. HA-Core-Update
siehe „Updateprozess".

### Troubleshooting

Siehe „Typische Fehler" oben.

### Bekannte Einschränkungen

- **Home Assistant Container, kein HAOS/Supervisor.** In Sprint 031
  (ADR-0071) wurde HAOS geprüft (bare-metal, KVM-VM, HA Supervised,
  HAOS-One) und verworfen: Mnemosyneum ist kein dediziertes
  HA-Gerät — Home Assistant ist einer von 19 Containern, gleichrangig
  neben Zigbee2MQTT und Mosquitto. Kein Weg zu HAOS ist tragbar, ohne
  die restliche Plattform zu zerstören oder ein fragiles neues Muster
  einzuführen, und **keine hier genutzte Fähigkeit braucht den
  Supervisor** — eigene Integrationen, HACS, Automationen usw. laufen
  alle im Container; „Add-ons" wären nur ein anderer Verwaltungsweg für
  Z2M/Mosquitto/n8n, die bereits als git-getrackte Compose-Dienste
  laufen. Details:
  `docs/architecture/SPRINT-031-REVISIONSBERICHT.md`.
- Kein TLS (Host-Netzwerk, nur im LAN erreichbar).
- Der Mnemosyneum-Sprachagent („Mnemosyneum" als Assist-Konversations-
  agent, ADR-0043) ist derzeit **nicht als Integration eingerichtet** —
  der Code liegt unter `custom_components/mnemosyneum_conversation/`,
  aber es existiert kein Config-Entry. Nachholen: HA → Einstellungen →
  Geräte & Dienste → Integration hinzufügen → „Mnemosyneum" (siehe
  `docs/TODO.md`).

---

## Weiterführende Artikel

- [Systemübersicht](../01-systemueberblick/systemuebersicht.md)
- [Backups](../04-betrieb/backups.md) — was von Home Assistant gesichert
  ist
- [MQTT/Mosquitto](mqtt.md), [Zigbee2MQTT](zigbee2mqtt.md)
- [Music Assistant](music-assistant.md) — Lautsprecher als Media Player, Musik aus Navidrome
- [Glossar](../05-referenz/glossar.md) — Begriffe "Zigbee", "Bridge",
  "MQTT"
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
