# Mnemosyneum installieren

🇬🇧 [English](../../en/wiki/00-einstieg/installation.md) · 🇩🇪 **Deutsch**

Wie du das Mnemosyneum auf einem eigenen Rechner einrichtest -- mit dem
Installer, der die Arbeit in überschaubaren Schritten erledigt.

---

## Ziel

Nach diesem Artikel läuft auf deinem Rechner ein vollständiges
Mnemosyneum: Dashboard, KI-Chat mit Wissensdatenbank, Fotos, Musik,
Videos, Passwortverwaltung, Smart Home und dieses Wiki.

---

## Voraussetzungen

- Ein frisch installierter x86-64-Rechner mit **Debian 12 oder 13** und
  Internetzugang. Debian 12 ist das Referenzsystem. Auf Debian 13 hat ein
  Tester die Installation in einer virtuellen Maschine abgeschlossen.
  Für die optionale Plattenverwaltung mit OpenMediaVault ergänze
  `--with-omv` (siehe unten).
- **16 GB Arbeitsspeicher** empfohlen, rund **60 GB frei** auf der
  Systemplatte für Programme und KI-Modelle (gemessen: 47 GB belegt nach
  einer Neuinstallation inkl. OpenMediaVault).
- **Datenplatten** bzw. Ordner für drei Bereiche: *Archive* (Fotos, Musik,
  Videos, App-Daten -- der größte Teil), *Private* (persönliche Dateien),
  *Public* (Freigaben). Sie können auch auf derselben Platte liegen.
- Optional eine **NVIDIA-Grafikkarte** für schnelle KI-Antworten. Ohne
  sie läuft die KI auf dem Prozessor -- funktioniert, ist aber langsamer.
- Zugang als Administrator (root bzw. `sudo`).

**Getestet am 13.11.2026** auf einer frischen Debian-12-VM (6 Kerne,
10 GB RAM, ohne Grafikkarte, mit `--with-omv`): `--all` lief in rund
**47 Minuten** fehlerfrei durch, den größten Teil davon (36 Minuten)
braucht das Laden der Docker-Images; hinzu kommt der Download der
KI-Modelle (rund 12 GB) in der Phase ai. Danach waren alle Dienste
gesund, auch nach einem Neustart (ADR-0110). Mit 10 GB RAM reicht der
Speicher für das Chat-Modell auf dem Prozessor nur, wenn Medien-Dienste
ruhen -- deshalb bleiben 16 GB die Empfehlung.

---

## Downloads

Du kannst das Git-Repository oder das Installationspaket verwenden.
Auf einem bestehenden Server findest du das Paket und die SHA-256-Prüfsumme
unter `/flyer.html` im Dashboard. Vergleiche die Prüfsumme mit der Ausgabe
von `sha256sum` für die heruntergeladene Datei.
Siehe [Installationspaket weitergeben](../04-betrieb/installationspaket.md).

---

## Schritt-für-Schritt-Anleitung

1. **Mnemosyneum holen.** Verwende für Git die Adresse des Projekt-Repositorys.
   Wenn du das Paket schon nach `/Mnemosyneum` entpackt hast, starte bei `cd`.
   ```bash
   sudo apt install -y git
   sudo git clone 'https://github.com/Mark3rr/mnemosyneum' /Mnemosyneum
   cd /Mnemosyneum
   ```
2. **Voraussetzungen prüfen.** Der Installer protokolliert die Prüfung.
   ```bash
   sudo scripts/install/mnemosyneum-install.sh --check
   ```
   Behebe rot markierte Fehler, bevor du fortfährst. Gelb bedeutet Warnung.
3. **Probelauf starten.** Ersetze die drei Pfade unten durch Verzeichnisse auf
   deinen eingebundenen Datenplatten. Nutze je Bereich einen eigenen Ordner.
   Alle drei können auf einer Platte liegen. Wenn du OpenMediaVault installieren
   möchtest, ergänze schon hier `--with-omv`.
   ```bash
   sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
        --archive /srv/disk1/Archive \
        --private /srv/disk2/Private \
        --public  /srv/disk2/Public
   ```
4. **Installieren.** Prüfe die Pfade und die Ausgabe des Probelaufs. Führe
   denselben Befehl ohne `--dry-run` aus. Der Installer
   arbeitet die Phasen nacheinander ab: Grundpakete, Docker, Grafikkarte,
   Speicherorte, Passwörter und Schlüssel, Werkzeuge, Wiki, alle Dienste,
   Hintergrundaufgaben, KI-Modelle, Prüfung.
   - **Bausteine wählen:** Zu Beginn fragt der Installer, welche Teile er
     einrichten soll (Zigbee, Home Assistant, Sprache, Musik, Matter, Wiki,
     Medien, Passwort-Tresor, Websuche, 3D aus Fotos). Nummern eintippen,
     um etwas abzuwählen; Enter = alles. Abgewähltes wird ohne Warnung
     übersprungen und die Auswahl gemerkt. Ohne Rückfrage:
     `--ohne zigbee,medien,3d`.
   - **Später ändern:** `mnemo bausteine` zeigt, was gewählt ist und
     läuft. `mnemo bausteine hinzufuegen medien` richtet einen Baustein
     nach (legt fehlende Passwörter an, startet nur diesen Teil),
     `mnemo bausteine entfernen medien` hält ihn an und wählt ihn ab --
     die Daten (Fotos, Datenbanken) bleiben erhalten.
   - **Lange Schritte** (Images laden, 3D aus Fotos kompilieren) zeigen
     eine laufende Uhr -- der Installer hängt dann nicht, er lädt.
   - **Strg+C** bricht nur den laufenden Schritt ab und macht mit dem
     nächsten weiter; der Installer nennt dabei Container, die nicht
     laufen. **Zweimal Strg+C** beendet ihn. Fortsetzen: denselben Befehl
     noch einmal ausführen.
   **Hinweis:** Wird ein NVIDIA-Treiber neu installiert, verlangt der
   Installer einen **Neustart** -- danach einfach denselben Befehl noch
   einmal ausführen, er macht dort weiter.
5. **Passwörter sichern:** Der Installer erzeugt zufällige Passwörter in
   `compose/wiki/.env`, `compose/security/.env`, `compose/medien/.env`
   und zeigt den **API-Schlüssel** für die Browser-Werkzeuge an. Alles in
   deinen Passwort-Manager übernehmen.
6. **Erste Anmeldungen im Browser:**
   - Dashboard: `https://<server-ip>:1443/`
   - **Zuerst** auf jedem Gerät dem Root-Zertifikat vertrauen (Download:
     `https://<server-ip>/downloads/root.crt`). **Firefox** nutzt eine
     eigene Liste: Einstellungen → Datenschutz & Sicherheit → Zertifikate
     anzeigen → Zertifizierungsstellen → Importieren, Haken „Websites
     identifizieren". Chrome/Edge unter Linux: `chrome://settings/certificates`.
     Anleitungen:
     [Zertifikat auf iPhone/iPad](../04-betrieb/zertifikat-iphone-ipad.md),
     [macOS](../04-betrieb/zertifikat-macos.md),
     [Windows](../04-betrieb/zertifikat-windows.md)
   - Open WebUI öffnen und das erste Konto anlegen, danach:
     `sudo scripts/install/mnemosyneum-install.sh --phase ai`
   - Home Assistant: `http://<server-ip>:8123`
7. **Wiki und Wissensdatenbank befüllen:**
   ```
   mnemo wiki publish
   sudo scripts/install/mnemosyneum-install.sh --phase ai --with-knowledge
   ```
   Der Aufbau der Wissensdatenbank läuft im Hintergrund und kann je nach
   Hardware Stunden dauern.
   `mnemo wiki publish` nach jedem Update erneut ausführen, damit neue oder
   geänderte Artikel auch im Wiki erscheinen – unveränderte Seiten werden
   übersprungen.

**Einzelne Phasen** lassen sich jederzeit gezielt wiederholen, z. B.
`--phase stacks` (alle Dienste starten) oder `--phase verify` (prüfen).
Die gewählten Speicherorte merkt sich der Installer in
`/etc/mnemosyneum/install.conf`.

---

## Erfolgskontrolle

`sudo scripts/install/mnemosyneum-install.sh --phase verify` endet mit
„0 Fehler", und das Dashboard zeigt unter „Laufzeit" alle Container grün.

---

## Typische Fehler

- **„APT-Komponente 'non-free' fehlt":** Für den NVIDIA-Treiber müssen in
  den Paketquellen `non-free` und `non-free-firmware` aktiviert sein
  (`/etc/apt/sources.list`).
- **„Speicherorte fehlen":** `--archive`, `--private` und `--public` mit
  absoluten Pfaden angeben. Auf einem neuen Rechner braucht der Probelauf
  alle drei Angaben. Nur eine interaktive Installation ohne `--yes` fragt
  nach fehlenden Pfaden.
- **Zigbee2MQTT wird übersprungen:** Kein Zigbee-USB-Stick gefunden --
  normal, wenn du keinen hast (nur ein Hinweis, keine Warnung).
- **Zertifikat wird trotz Import nicht vertraut:** Bei Paketen vor dem
  29.11.2026 bekam der Aufruf **per IP-Adresse** ein Zertifikat für eine
  interne Docker-Adresse. Abhilfe: `sudo scripts/install/mnemosyneum-install.sh --phase secrets`
  (trägt `MNEMO_HOST_IP` in `config/mnemo/proxy.env` ein), dann
  `docker compose -p system -f compose/system/proxy.yml up -d --force-recreate proxy`.
  `--phase verify` prüft das Zertifikat danach streng (ADR-0128).
- **Nach `--with-omv` keine SSH-Anmeldung mehr:** OpenMediaVault lässt
  nur Mitglieder der Gruppe `_ssh` herein. Der Installer nimmt den
  Benutzer, der ihn per `sudo` aufruft, automatisch auf; für weitere
  Benutzer: `sudo usermod -aG _ssh <benutzer>` (oder in der
  OMV-Oberfläche unter Benutzer → Gruppen).
- **Ohne Grafikkarte:** `--no-gpu` angeben (wird gemerkt). Ollama und
  Jellyfin rechnen dann auf dem Prozessor (`compose/*/*.cpu.yml`).
- **KI antwortet sehr langsam:** Keine NVIDIA-Grafikkarte oder Treiber
  nicht aktiv; `--phase verify` zeigt, ob die GPU im Ollama-Container
  sichtbar ist.
- **Ollama nicht über Version 0.17.x hinaus aktualisieren**, solange der
  NVIDIA-Treiber älter als 550 ist (siehe [Updates](../04-betrieb/updates.md)).

---

## Rückgängig machen

Um einen Stack anzuhalten, verwende `docker compose down` mit demselben
Projektnamen (`-p`) und denselben Compose-Dateien (`-f`) wie beim Start.
Deine Daten auf den
Datenplatten bleiben dabei erhalten. Systemd-Dienste:
`systemctl disable --now mnemo-ask-api mnemo-job-api mnemo-tts-bridge`
und die `mnemosyneum-*`-Timer.

---

## Weiterführende Artikel

- [Erste Schritte](erste-schritte.md) — was du nach der Installation tun kannst
- [Wiederherstellung](../04-betrieb/wiederherstellung.md) — einzelne Dinge zurückholen
- ADR-0097 (Installer), ADR-0110 (Probelauf in einer frischen VM)

---

## Installer selbst testen (für Entwickler)

`scripts/install/test-in-vm.sh` legt eine Wegwerf-VM mit frischem
Debian 12 an und spielt das Paket ein -- ohne den Host zu verändern
(eigene Platte unter `/var/lib/mnemo-vm-test`, Ports nur auf 127.0.0.1,
begrenzter Arbeitsspeicher):

```
sudo scripts/install/test-in-vm.sh create        # Image laden (geprüft), VM starten
sudo scripts/install/test-in-vm.sh push          # neuestes Paket in die VM
sudo scripts/install/test-in-vm.sh install -- --with-omv   # --check, Probelauf, --all
sudo scripts/install/test-in-vm.sh smoke         # Abnahme inkl. Open WebUI, Phase ai, RAG
sudo scripts/install/test-in-vm.sh reboot-check  # Neustart + post-reboot-check
sudo scripts/install/test-in-vm.sh purge         # VM und Image löschen
```

---

## OpenMediaVault mitinstallieren (optional)

Mit `--with-omv` installiert der Installer **vor** Docker die NAS-Oberfläche
OpenMediaVault nach der offiziellen Anleitung (Debian 12 → OMV 7,
Debian 13 → OMV 8). Ersetze die Beispielpfade und starte den Probelauf.
Zum Installieren wiederholst du den Befehl ohne `--dry-run`.

```
sudo scripts/install/mnemosyneum-install.sh --all --with-omv --dry-run \
     --archive /srv/disk1/Archive \
     --private /srv/disk2/Private \
     --public  /srv/disk2/Public
```

- Die OMV-Oberfläche liegt danach auf **Port 880**
  (`http://<server-ip>:880/`, Benutzer `admin`, Passwort `openmediavault`
  -- sofort ändern). Port 80/443 braucht der Mnemosyneum-Proxy.
- Das Netzwerk bleibt unverändert. Soll OMV es verwalten, zusätzlich
  `--omv-network` angeben -- dann bricht die SSH-Verbindung kurz ab;
  neu verbinden und den Installer erneut starten (bereits Erledigtes wird
  übersprungen).
- Danach in OMV: Datenplatten einbinden, Freigaben (SMB) für Archive,
  Private und Public anlegen, NAS-Benutzer einrichten.
- Ohne OMV läuft das Mnemosyneum genauso; Platten dann über
  `/etc/fstab` einbinden, SMB-Freigaben bei Bedarf selbst einrichten.
