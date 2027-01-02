# Mnemosyneum – Benutzer-Wiki

🇬🇧 [English](../en/wiki/README.md) · 🇩🇪 **Deutsch** — alle öffentlichen Artikel gibt es auf Deutsch und Englisch.

Willkommen. Dieses Wiki erklärt, **wie** du das Mnemosyneum benutzt,
pflegst und erweiterst — ohne dass du Quellcode lesen oder programmieren
können musst.

Es richtet sich an:

- alle, die später eine Einstellung nachschlagen möchten
- technisch interessierte Anwender ohne Linux-, Docker- oder
  Programmiererfahrung
- zukünftige Administratoren dieses Systems

**Nicht** hier zu finden: Begründungen für Architekturentscheidungen,
Quellcode-Details, interne Abläufe für Entwickler. Das steht im
[Developer Kit](../../developer-kit/) und in den Architekturentscheidungen
(`docs/DECISIONS.md`, "ADRs"). Dieses Wiki beschreibt das **Wie**, das
Developer Kit das **Warum** (siehe ADR-0022).

---

## Womit fange ich an?

Wenn du dieses Wiki zum ersten Mal aufschlägst: lies zuerst
[Erste Schritte](00-einstieg/erste-schritte.md).

---

### 00 – Einstieg

- [Erste Schritte](00-einstieg/erste-schritte.md) — wo du anfängst, egal
  was du vorhast
- [Mnemosyneum installieren](00-einstieg/installation.md) — der Installer, Schritt für Schritt
- [Installationspaket weitergeben](04-betrieb/installationspaket.md) — sauberes Paket ohne persönliche Daten, Flyer und Download
- [Eigener Name](04-betrieb/eigener-name.md) — dein System anders nennen, bei der Installation oder später
- [Dienste finden und Dashboard-Kacheln ordnen](04-betrieb/eigene-dashboard-kacheln.md) — suchen, Gruppen bearbeiten und Geräte hinzufügen
- [Dashboard: Container-Übersicht und Sprache](04-betrieb/dashboard-steuern-container.md) — welche Container laufen, Deutsch/Englisch umschalten
- [VPN immer an (Always-on) und iOS-Automationen](04-betrieb/vpn-always-on.md) — Profil-Generator, WireGuard, Kurzbefehle
- [Coding-Assistent (lokal)](02-dienste/coding-assistent.md) — Mnemo-Coder im Chat und in VS Code
- [Karte](02-dienste/karte.md) — Orte und Routen, Karte/Satellit, Import/Export (GPX, Komoot, Fotos)
- [Netzwerk-Scan](02-dienste/netzwerk-scan.md) — Geräte im eigenen Netz finden und auf Schwachstellen prüfen
- [CSR-Editor](02-dienste/csr-editor.md) — openssl-req-Befehl zerlegen, Felder bearbeiten, CSR und Schlüssel erzeugen
- [Was ist das Mnemosyneum?](00-einstieg/was-ist-mnemosyneum.md) — die
  Idee in einfachen Worten
- [Projektübersicht](00-einstieg/projektuebersicht.md) — welche Teile es
  gibt und wie sie zusammenhängen
- [Funktions-FAQ](00-einstieg/funktionen-faq.md) — was das Mnemosyneum alles
  kann (CAD, 3D-Druck, Elektronik, Musik), in Frage-und-Antwort-Form
- [Mnemosyneum-App auf dem iPhone](00-einstieg/mnemosyneum-app.md) —
  installieren, Tab-Leiste, Mitteilungen bei Jobs und Backup-Fehlern

### 02 – Dienste

- [Home Assistant](02-dienste/home-assistant.md) — Haussteuerung
- [Kameras ansehen](02-dienste/kameras.md) — eigene Kameras als Standbild im Dashboard
- [3D aus Fotos](02-dienste/3d-aus-fotos.md) — aus Fotos eines Gegenstands ein 3D-Modell erzeugen, lokal ohne Cloud
- [Forma CAD und Slicer](02-dienste/forma-cad.md) — ein Bauteil im Browser konstruieren, Schichten prüfen und G-Code herunterladen
- [Fritzing (Test)](02-dienste/fritzing.md) — Elektronik-Design (Desktop im Browser)
- [Rezepte](02-dienste/rezepte.md) — Rezept-Link schicken (Dashboard/Telegram) → Notiz in Apple Notizen und Server-Sammlung
- [Webflyer-Agent](02-dienste/webflyer.md) — aus einem Flyer eine kleine Kundenwebsite mit Impressum, Datenschutz und Karte
- [MQTT/Mosquitto](02-dienste/mqtt.md) — Nachrichtenvermittlung
- [Zigbee2MQTT](02-dienste/zigbee2mqtt.md) — Zigbee-Funkbrücke
- [Matter](02-dienste/matter.md) — Matter-Geräte (z. B. Glühbirnen) ohne Cloud in Home Assistant
- [Smarte Leuchtmittel](02-dienste/smarte-leuchtmittel.md) — welche Glühbirnen lokal in HA gehen (Tapo/Zigbee/Matter) und welche nicht (Amazon Basics)
- [Logo & SVG](02-dienste/logo-svg.md) — Logo beschreiben, lokal zeichnen, als SVG mit Farb- und Detailregler
- [Open WebUI](02-dienste/open-webui.md) — Chat-Oberfläche für die KI
- [Werkzeuge im Chat](02-dienste/chat-werkzeuge.md) — eigene Dateien öffnen, Kalender und Listen, Websuche, Code ausführen, Coding-Modell automatisch wählen
- [Nachrichten](02-dienste/nachrichten.md) — aus iPhone- und Mac-App an Modelle und Geräte schreiben, mit Face ID/Touch ID
- [Geteilte Erinnerungen](02-dienste/erinnerungen.md) — geteilte Listen im Chat abfragen und ergänzen, schreiben nur nach „Ja“
- [Gemeinsame Werkzeuge](02-dienste/werkzeuge.md) — was der Chat tun darf; Veränderndes erst nach Bestätigung in der iPhone-App
- [Ollama](02-dienste/ollama.md) — die KI-Modelle selbst
- [Erinnern und Gedächtnis](02-dienste/erinnern-gedaechtnis.md) — „Erinnere mich um 18 Uhr …“, und das Mnemo-Terminal kennt frühere Gespräche
- [Mitteilungen](02-dienste/mitteilungen.md) — je Dienst festlegen, was gemeldet wird, wie und auf welchem Gerät
- [Eigene Stimme](02-dienste/eigene-stimme.md) — eigene Stimme aus einer Aufnahme (Klon), als Antwortstimme wählbar
- [Externes LLM](02-dienste/externes-llm.md) — optional ein externes, OpenAI-kompatibles Modell per API-Key (lokal bleibt Standard)
- [n8n](02-dienste/n8n.md) — die Automatisierung im Hintergrund
- [Qdrant](02-dienste/qdrant.md) — die Wissens-Datenbank
- [Immich](02-dienste/immich.md) — deine Foto- und Videobibliothek
- [Navidrome](02-dienste/navidrome.md) — dein Musik-Streaming-Server
- [Gekaufte Musik holen](02-dienste/gekaufte-musik.md) — früher bei Apple gekaufte Lieder ohne iTunes über den Mac auf den Server laden
- [Tonbibliothek](02-dienste/tonbibliothek.md) — Töne und Wörter aus Videos, Podcasts und Radio schneiden, sammeln und per Sprache abspielen
- [Spiele und Mnemo-Boy](02-dienste/spiele.md) — Spielesammlung, freie Spiele und das Retro-Design für den Handheld
- [Music Assistant](02-dienste/music-assistant.md) — Musik aus Navidrome auf allen Lautsprechern, steuerbar in Home Assistant
- [TidalCycles (Strudel)](02-dienste/tidalcycles.md) — Live-Coding Musik im Browser, lokal gehostet, mit Beispiel-Tracks
- [Vaultwarden](02-dienste/vaultwarden.md) — deine Passwortverwaltung
- [Jellyfin](02-dienste/jellyfin.md) — dein Video-Mediaserver (Filme/Kurse)

### 03 – Wissenssystem

- [Wissensquellen hinzufügen](03-wissenssystem/wissensquellen-hinzufuegen.md)
  — neue Dokumente ins System aufnehmen
- [Themen hinzufügen](03-wissenssystem/themen-hinzufuegen.md) — Wissen
  thematisch einordnen
- [Curatoren](03-wissenssystem/curatoren.md) — wer Wissen verarbeitet, und
  was ein Curator eigentlich tut
- [Wissensobjekte](03-wissenssystem/wissensobjekte.md) — Ergebnisse finden
  und den Bestand ohne Ausgabe privater Inhalte prüfen
- [Wissenskarte](03-wissenssystem/wissenskarte.md) — alles Wissen als
  interaktive Landkarte; je Objekt Auffrischen & Vergessen

### 04 – Betrieb

- [Kommandozeile im Dashboard](04-betrieb/kommandozeile.md) — Befehle am Server ohne SSH-App, im Browser und in den Apps
- [Datenschutz](04-betrieb/datenschutz.md) — an einem Ort: wer Privates sieht, was das Haus verlässt, was gespeichert wird
- [Backups](04-betrieb/backups.md) — was gesichert ist, und was (noch)
  nicht
- [iCloud-Fotos und iCloud Drive holen](04-betrieb/icloud-sync.md) — automatisch, ohne Mac
- [Wiederherstellung](04-betrieb/wiederherstellung.md) — was tun, wenn
  etwas kaputtgeht
- [Updates](04-betrieb/updates.md) — das System auf einem aktuellen Stand
  halten
- [TLS/Zertifikate](04-betrieb/tls-zertifikate.md) — Verschlüsselung,
  Zertifikate, Download-Link, Fingerabdruck, typische Fehlerbilder
- [Zertifikat auf iPhone/iPad installieren](04-betrieb/zertifikat-iphone-ipad.md)
- [Zertifikat auf macOS installieren](04-betrieb/zertifikat-macos.md)
- [Status auf dem Mac per MCP abfragen](04-betrieb/mac-mcp.md) — Serverauslastung und Alter der letzten Abgleiche
- [Zertifikat auf Windows installieren](04-betrieb/zertifikat-windows.md)
- [Von unterwegs auf Mnemosyneum zugreifen (VPN)](04-betrieb/vpn-zugriff.md)
  — WireGuard über die FRITZ!Box einrichten, automatisches Verbinden
  (On-Demand)
- [GPU-Lüfter nach GPU-Temperatur regeln](04-betrieb/gpu-luefter.md) — für
  passiv gekühlte Karten mit Lüfteraufsatz am Mainboard
- [Monitoring](04-betrieb/monitoring.md) — aktueller Stand (noch kein
  eigener Dienst)
- [Die Sprachausgabe-Stimme wechseln](04-betrieb/tts-stimme-wechseln.md) —
  welche Piper-Stimme aktiv ist, wie sie gewechselt und zurückgesetzt wird
- [TTS-Engines im Vergleich: Piper vs. Chatterbox Multilingual](04-betrieb/tts-engines-evaluierung.md) —
  Testbericht einer möglichen Alternative, kein Produktivwechsel
- [Nachtschicht: Ruhezeiten des Servers nutzen](04-betrieb/nachtschicht.md) —
  Wissen aufwerten, Wochenbericht, Suchqualität, eigene Aufnahmen transkribieren
- [Kreativstudio](04-betrieb/kreativstudio.md) — Titelbilder und einen Hochformatclip aus
  eigenen Videos erstellen, Tonpausen für den Schnitt als CSV exportieren
- [Alarme: Bedingungen überwachen und per Push melden](04-betrieb/alarme.md) —
  generischer Alarm-Agent, Preisalarm (z. B. Grafikkarte), Regeln in eigenen Worten, Grenzen

### 06 – Arbeiten mit mnemo

- [Arbeiten mit mnemo](06-mnemo/arbeiten-mit-mnemo.md) — Aufgaben übergeben und Änderungen prüfen
  über den täglichen Ablauf
- [Sprint erstellen](06-mnemo/sprint-erstellen.md) — eine größere Arbeit
  in Auftrag geben
- [Task erstellen](06-mnemo/task-erstellen.md) — eine kleine, eng
  umrissene Änderung in Auftrag geben
- [Lokaler Agent](06-mnemo/lokaler-agent.md) — Aufträge kostenlos und
  abgeschottet auf der eigenen Grafikkarte erledigen lassen
- [Projektwerkstatt](06-mnemo/projektwerkstatt.md) — Wunsch eingeben: Claude plant,
  das lokale Modell baut, bis alle Tests grün sind
- [Status überwachen](06-mnemo/status-ueberwachen.md) — nachsehen, wie
  weit ein Auftrag ist
- [Logs lesen](06-mnemo/logs-lesen.md) — genau verfolgen, was ein
  Auftrag gerade tut
- [Reports lesen](06-mnemo/reports-lesen.md) — die Zusammenfassung nach
  Abschluss lesen
- [Eine Frage an die Wissensbasis stellen](06-mnemo/frage-stellen.md) —
  eine formulierte Antwort mit Quellenangabe bekommen
- [Wissen durchsuchen](06-mnemo/wissen-durchsuchen.md) — die rohen
  Fundstellen selbst nachlesen
- [Chat führen](06-mnemo/chat-fuehren.md) — ein längeres Gespräch mit
  der Wissensbasis führen
- [Sprachdialog mit der Wissensbasis](06-mnemo/sprachdialog.md) — eine
  gesprochene Frage stellen und eine gesprochene Antwort bekommen

### 07 – Sprache überall

- [Sprachpakete](07-sprache-ueberall/sprachpakete.md) —
  weitere Sprachen nachinstallieren: verstehen, schreiben, sprechen
- [Sprache in Open WebUI](07-sprache-ueberall/sprache-open-webui.md) —
  per Mikrofon fragen, Antwort vorlesen lassen
- [Sprache auf dem iPhone und iPad](07-sprache-ueberall/sprache-iphone.md) —
  Safari-Sprachbedienung inklusive Zertifikat-Einrichtung (iOS/iPadOS
  und macOS)
- [Sprache auf der Apple Watch](07-sprache-ueberall/sprache-apple-watch.md) —
  ein eigener Kurzbefehl für die Uhr
- [Sprache über Home Assistant](07-sprache-ueberall/sprache-home-assistant.md) —
  lokal ohne Cloud: Whisper, Piper, Weiche Zuhause/Wissen; iPhone, Apple Watch, Satelliten
- [Voice PE mit Wake-Word „Nemo"](07-sprache-ueberall/voice-pe-nemo.md) —
  Home-Assistant-Voice-Satellit mit selbst trainiertem Aktivierungswort, eigene Firmware, lokale Pipeline
- [Sprachgerät mit dem Waveshare-Board](07-sprache-ueberall/voice-waveshare.md) —
  Sprach-Satellit zum Selbstbauen: Einrichtungs-WLAN, eigenes Weckwort, Antworten auch unterwegs
- [Sprache über Alexa](07-sprache-ueberall/sprache-alexa.md) —
  mit allen Echo-Geräten direkt mit der Wissensbasis sprechen (eigener Skill, Alexa-Brücke)
- [Mnemo-Terminal](11-extra-projekte/mnemo-terminal.md) —
  Fragen tippen oder sprechen, auch unterwegs nur mit Internet, ohne VPN
- [Sprache im Terminal](07-sprache-ueberall/sprache-terminal.md) —
- [Alexa und Home Assistant](07-sprache-ueberall/alexa-home-assistant.md) — Lampen in beiden steuern (Matterbridge)
  Einordnung neben den anderen Wegen

### 11 – Extra-Projekte

- [Mnemo-Band (Begleiter am Handgelenk)](11-extra-projekte/mnemo-band.md) —
  M5StickC mit Uhr, Server-Zustand, Einkaufsliste und Fokus-Timer, aktiv in
  Entwicklung
- [Mnemo-Terminal (Cardputer)](11-extra-projekte/mnemo-terminal.md) —
  M5 Cardputer zum Tippen/Sprechen; unterwegs über Webspace-Relais oder
  Portfreigabe+DynDNS (beide Wege), aktiv in Entwicklung
- [Mnemo-Terminal bedienen](11-extra-projekte/mnemo-terminal-bedienung.md) — alle Tasten und Tastenkombinationen am Cardputer ADV
- [Mnemo-Terminal selbst bauen und anpassen](11-extra-projekte/mnemo-terminal-eigenes.md) — eigener Server oder getrennte Dienste, eigener Name, Logo und Startton

---

## Wie dieses Wiki aufgebaut ist

Jeder Artikel folgt demselben Schema: Ziel, Voraussetzungen,
Schritt-für-Schritt-Anleitung, Erfolgskontrolle, Typische Fehler,
Rückgängig machen, Weiterführende Artikel. Details und die Vorlage selbst
stehen in [VORLAGE.md](VORLAGE.md) — nützlich, wenn du selbst einen neuen
Artikel schreiben willst.

---

## Dieses Wiki ist selbst Teil des Wissenssystems

Dieses Wiki liegt bewusst unter `docs/wiki/` und nicht in einem eigenen
Verzeichnis außerhalb von `docs/` — nur Inhalte unter `docs/` kann die
Wissens-Pipeline überhaupt lesen (siehe
[Wissensquellen hinzufügen](03-wissenssystem/wissensquellen-hinzufuegen.md)).
Damit kann jeder Artikel hier später ganz genauso wie jedes andere
Dokument als Wissensquelle registriert und automatisch von einem Curator
verarbeitet werden — das Wiki erklärt das System nicht nur, es kann
irgendwann selbst Teil des Wissens werden, das das System über sich
selbst kennt. Siehe ADR-0022.
