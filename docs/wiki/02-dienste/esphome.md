# ESPHome

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/esphome.md)

ESP32- und ESP8266-Geräte mit ESPHome flashen. Den Auftrag kann der lokale
Agent vorbereiten, geflasht wird aber erst nach deiner Freigabe (ADR-0144).

---

## Ziel

Nach diesem Artikel kannst du eine Flash-Anfrage prüfen, freigeben oder
ablehnen und weißt, warum der Agent nicht selbst flashen kann.

---

## Voraussetzungen

- Installer ist gelaufen (legt `/var/lib/mnemo-esphome` an, lädt das
  ESPHome-Image und legt die Secrets-Datei an).
- In `/etc/mnemosyneum/esphome-secrets.yaml` stehen deine WLAN-Daten
  (`wifi_ssid`, `wifi_password`). Die Datei gehört root und ist nicht in Git.
- Ziel ist eines von beiden:
  - **per WLAN (OTA):** das Gerät läuft schon mit ESPHome. Ziel ist dann
    seine IP-Adresse.
  - **per USB-Kabel:** erstes Flashen. Das Gerät hängt am Server, Ziel ist
    `usb:<Name>` (Liste: `mnemo esp geraete`).

---

## Schritt-für-Schritt-Anleitung

1. **Anfrage entsteht.** Entweder vom lokalen Agenten, z. B.
   `MNEMO_AGENT_STUFE=netz MNEMO_AGENT=lokal mnemo task "Finde meinen ESP32
   und schreib eine ESPHome-Konfiguration mit Temperatursensor, dann flashen"`,
   oder von Hand: `sudo scripts/esphome/flash.py neu geraet.yaml 192.168.178.50`.
2. **Du bekommst eine Push-Nachricht** „ESP flashen?“.
3. **Öffne die Seite „ESP flashen“** (Kachel im Dashboard, Adresse `/esphome`)
   oder nutze `mnemo esp liste`.
4. **Lies die Konfiguration** und tippe auf **Prüfen**: ESPHome prüft sie,
   Passwörter werden in der Ausgabe ausgeblendet
   (Terminal: `mnemo esp zeigen <id>`).
5. **Freigeben und flashen** (Terminal: `mnemo esp freigeben <id>`).
   Das erste Kompilieren dauert etwa 1 Minute, danach geht es schneller.
   Am Ende kommt eine Push-Nachricht „ESP geflasht“ oder „Flashen
   fehlgeschlagen“.
6. Passt die Anfrage nicht: **Ablehnen** (`mnemo esp ablehnen <id>`). Die
   Anfrage wird gelöscht.

---

## Erfolgskontrolle

Die Anfrage steht auf „geflasht“. Das Gerät meldet sich danach im WLAN und
taucht in Home Assistant unter *Geräte & Dienste* als ESPHome-Gerät auf.

---

## Typische Fehler

- **„wird von einem anderen Dienst benutzt (Zigbee) – gesperrt“:** Das ist
  der Zigbee-Stick. Er hängt ebenfalls an einem USB-Seriell-Anschluss und wird
  nie geflasht. Das ESP-Board an einen anderen USB-Port stecken und den
  richtigen Namen aus `mnemo esp geraete` nehmen.
- **„Failed to upload“ bei einer IP-Adresse:** Das Gerät ist nicht erreichbar
  oder läuft noch nicht mit ESPHome. Dann einmal per USB flashen.
- **Konfiguration fehlerhaft, „secret … not defined“:** In der
  Secrets-Datei fehlt der Eintrag.
- **Der Agent schreibt WLAN-Passwörter in die Datei:** Das Werkzeug lehnt das
  ab. Erlaubt ist nur `!secret wifi_ssid` / `!secret wifi_password`.

---

## Rückgängig machen

Ein geflashtes Gerät lässt sich nur durch erneutes Flashen ändern (andere
Konfiguration als neue Anfrage). Erledigte Anfragen werden nach 30 Tagen
automatisch entfernt, offene bleiben, bis du entscheidest.

---

## Dienst-Referenz

### Zweck

Firmware für Eigenbau-Geräte (Sensoren, Schalter) bauen und aufspielen,
vorbereitet durch den lokalen Agenten, ausgelöst nur durch dich.

### Architektur und Einordnung

- **Agent** (`scripts/agents/lokal_agent.py`, Werkzeug `flash_anfordern`):
  legt in der Sandbox nur eine Anfrage ab (YAML + Ziel). Er hat weder Docker
  noch USB noch die WLAN-Daten.
- **`scripts/agents/lokal.sh`** reicht die Anfrage nach dem Lauf an
  `scripts/esphome/flash.py einreihen` weiter.
- **`scripts/esphome/flash.py`** (nur root): Warteschlange unter
  `/var/lib/mnemo-esphome/anfragen`, Prüfung des Ziels, Push-Nachricht,
  Kompilieren und Flashen im ESPHome-Container.
- **Seite `/esphome`** der Job API und **`mnemo esp`** für die Freigabe.

### Steckbrief

| | |
|---|---|
| Image | `ghcr.io/esphome/esphome` 2026.11.2, per Digest gepinnt |
| Läuft | nur während einer Prüfung oder eines Flashvorgangs (`docker run --rm`) |
| Netzwerk | Host (OTA im Heimnetz, einmaliger Toolchain-Download) |
| Daten | `/var/lib/mnemo-esphome` (Anfragen, Build-Cache ~1–2 GB) |
| Secrets | `/etc/mnemosyneum/esphome-secrets.yaml` (root, 0600) |
| Seite | `/esphome` (nur Verwalter) |

### Backup und Wiederherstellung

Nicht nötig: Anfragen sind kurzlebig, der Build-Cache entsteht neu. Die
Secrets-Datei ist privat und gehört nicht ins Repository.

### Benutzerverwaltung / Passwortverwaltung / API-Keys

Die Seite verlangt einen Job-API-Schlüssel mit Verwalterrechten. Die
WLAN-Daten liegen nur in der Secrets-Datei und existieren im Build-Ordner
nur während eines Laufs.

### Reverse-Proxy- und TLS-Konfiguration

`/esphome` steht im `@jobapi`-Matcher von `services/system/proxy/Caddyfile`.

### Abhängigkeiten

Docker, [Lokaler Agent](../06-mnemo/lokaler-agent.md) (optional, für
Anfragen), Push (optional), [Home Assistant](home-assistant.md) für die
spätere Einbindung der Geräte.

### Healthcheck

Kein Dauerdienst. Funktionstest: `mnemo esp geraete` und eine Anfrage mit
**Prüfen**.

### Updateprozess

Neue ESPHome-Version: `ESPHOME_IMAGE` in `scripts/esphome/flash.py` auf den
neuen Digest setzen, einmal mit **Prüfen** testen, committen.

### Wartungsaufgaben

Keine. Der Build-Cache unter `/var/lib/mnemo-esphome/build` kann bei
Platzmangel gelöscht werden.

### Troubleshooting

Protokoll eines Flashvorgangs: `/var/lib/mnemo-esphome/anfragen/<id>/flash.log`
(auch auf der Seite unten zu sehen).

### Bekannte Einschränkungen

- Kein ESPHome-Dashboard. Konfigurationen schreibt der Agent oder du selbst.
- USB-Gesperrt-Liste: der Port aus der Zigbee2MQTT-Konfiguration und alles,
  was sich als Zigbee-/Thread-Funkstick ausgibt.

---

## Weiterführende Artikel

- [Lokaler Agent](../06-mnemo/lokaler-agent.md) – bereitet Anfragen vor
- [Home Assistant](home-assistant.md) – bindet die Geräte ein
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
