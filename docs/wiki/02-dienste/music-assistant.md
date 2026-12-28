# Music Assistant

Music Assistant spielt deine Musik aus [Navidrome](navidrome.md) auf
Lautsprechern im ganzen Haus ab und macht sie in
[Home Assistant](home-assistant.md) steuerbar – über das Dashboard, in
Automationen und per Sprache. Alles läuft auf dem eigenen Server.

---

## Zweck

- **Eine Steuerung für alle Lautsprecher:** Fernseher, Chromecast-,
  AirPlay- und DLNA-Geräte, später die Sprach-Satelliten, dazu der
  Browser als Abspielgerät.
- **Deine Musik bleibt in Navidrome:** Music Assistant liest die
  Bibliothek nur, mit einem eigenen Navidrome-Benutzer ohne
  Administratorrechte.
- **In Home Assistant** erscheint jeder Lautsprecher als „Media Player“
  – damit gehen Automationen („morgens leise Musik im Bad“) und
  Sprachbefehle.
- **Optional Spotify:** Music Assistant kann zusätzlich Spotify einbinden
  (nur mit Spotify Premium). Ohne Spotify bleibt alles lokal.

## Architektur und Einordnung

```
Navidrome (Bibliothek, Port 4533)
   ↓ Subsonic-Schnittstelle, eigener Lesebenutzer
Music Assistant (Port 8095 Oberfläche/API, 8097 Audiostrom)
   ↓ Integration „Music Assistant“         ↓ Audiostrom im Heimnetz
Home Assistant (Media Player)            Lautsprecher (DLNA, AirPlay, Chromecast …)
```

Music Assistant läuft im **Host-Netz** des Servers, wie Home Assistant:
Es findet Lautsprecher per Netzwerkerkennung, und die Lautsprecher holen
den Audiostrom selbst vom Server ab. Begründung: ADR-0116 in
`docs/DECISIONS.md`.

## Steckbrief

| Feld | Wert |
|---|---|
| URL | `https://<server>:11443/` (über den Proxy, verschlüsselt); intern `http://127.0.0.1:8095` |
| Ports | 8095 (Oberfläche/API), 8097 (Audiostrom an die Lautsprecher) |
| Compose-Datei | `compose/smarthome/musik.yml` (Projekt `smarthome`) |
| Containername | `music-assistant` |
| Image | `ghcr.io/music-assistant/server` (Version und Digest in der Compose-Datei) |
| Netzwerke | Host-Netz |
| Datenverzeichnisse | `services/smarthome/music-assistant/` (Einstellungen, Bibliotheks-Datenbank, Cover) |
| Bind Mounts / Volumes | `services/smarthome/music-assistant` → `/data` |
| Einrichtung | `scripts/musik-einrichten.py` |

## Einrichtung

Der Installer startet Music Assistant und erledigt sofort die
**Ersteinrichtung**: Er legt den Administrator `admin` mit einem
Zufallspasswort an und schaltet Zusatzdienste ab, die Künstler- und
Albumnamen an fremde Server schicken würden (Apple, TheAudioDB,
fanart.tv, Last.fm, Wikipedia). Die freien Dienste MusicBrainz, Cover Art
Archive und LRCLIB (Liedtexte) bleiben an.

**Achtung:** Bis zur Ersteinrichtung könnte jedes Gerät im Heimnetz den
Administrator anlegen. Startest du Music Assistant von Hand, führe
danach sofort `sudo python3 scripts/musik-einrichten.py` aus.

Danach einmalig:

1. **Navidrome-Benutzer anlegen:** In Navidrome als Administrator
   anmelden → oben rechts Profil → **Benutzer** → **+**. Name z. B.
   `music-assistant`, ein langes Zufallspasswort, **kein** Administrator.
2. Das Passwort in eine Datei legen, die nur root lesen darf, z. B.
   `config/mnemo/zugaenge/navidrome-music-assistant.secret` (`chmod 600`).
3. Für Home Assistant einen **langlebigen Zugangs-Token** erzeugen (Profil
   → Sicherheit → „Langlebige Zugangs-Token“) und ebenso in eine Datei
   legen.
4. Einrichten:
   ```
   sudo python3 scripts/musik-einrichten.py \
     --navidrome-benutzer music-assistant \
     --navidrome-passwort-datei config/mnemo/zugaenge/navidrome-music-assistant.secret \
     --ha-token-datei <token-datei>
   ```
   Mehrfach ausführbar; erst testen mit `--probelauf`.

## Benutzen

- **Weboberfläche:** Dashboard → Kachel **Music Assistant** (oder
  `https://<server>:11443/`). Anmelden mit dem Administrator-Zugang.
  Unten wählst du den Lautsprecher, oben suchst du Musik.
- **Home Assistant:** Jeder Lautsprecher ist ein Media Player. In einer
  Automation: Aktion `music_assistant.play_media` mit Lautsprecher und
  z. B. Album oder Playlist.
- **Lautsprecher** erscheinen von selbst, sobald sie eingeschaltet und
  im selben Netz sind. Was nicht auftaucht: Weboberfläche →
  Einstellungen → Lautsprecher-Anbieter prüfen (DLNA, AirPlay,
  Chromecast sind an).

## Musik per Sprache

Geht am Sprachgerät, in der Home-Assistant-App und am Mnemo-Terminal mit dem Assistenten „Mnemosyneum“:

| Du sagst | Es passiert |
|---|---|
| „Spiel ABBA“, „Spiel Musik von ABBA“ | Musik des Künstlers |
| „Spiel Dancing Queen von ABBA“, „Spiel das Album …“, „Spiel die Playlist …“ | genau das |
| „Spiel Musik“ | Lieblingssongs von Spotify oder eine Mischung aus deiner Bibliothek |
| „… im Wohnzimmer“, „… auf dem Fernseher“ | auf dem Lautsprecher dort |
| „Pause“, „Weiter“, „Nächstes Lied“, „Musik aus“ | steuert, was gerade läuft |
| „Lauter“, „Leiser“, „Musik auf 30 Prozent“ | Lautstärke des Lautsprechers |
| „Was läuft gerade?“ | Titel und Künstler |

Ohne Ort spielt das Gerät, das du fragst. Hat es keinen eigenen Lautsprecher in Music Assistant, etwa das Handy, spielt
ein anderer Lautsprecher, bevorzugt ein Sprachgerät. Die Antwort nennt ihn dann.

Gesucht wird zuerst in der eigenen Sammlung, das geht sofort. Erst danach fragt Mnemosyneum Spotify. Ein Satz, der mit
„Spiel“ beginnt, meint immer Musik, auch bei Titeln wie „Weck mich auf“.

## Sprachgerät als Lautsprecher

Die Voice PE erscheint von selbst. Ein anderes ESPHome-Sprachgerät kommt über Home Assistant dazu:

```
sudo python3 scripts/musik-einrichten.py --ha-token-datei <token-datei> \
  --ha-lautsprecher media_player.mnemo_voice
```

Nach einem Neustart von Home Assistant fehlt so ein Lautsprecher rund zwei Minuten, dann verbindet er sich von selbst.

## Spotify hinzufügen

Nötig ist Spotify Premium. In Music Assistant unter **Einstellungen → Musikquellen** **Spotify** wählen und:

1. mit dem Spotify-Konto anmelden,
2. **librespot** wählen. Laut Music Assistant klappt das vor allem mit Konten von vor Dezember 2024; sonst
   **Spotify Soloist** nehmen (braucht einen eigenen Schlüssel von Spotify),
3. in der Spotify-App ein Lied starten, auf das Lautsprecher-Symbol tippen und **Music Assistant Pairing** wählen,
4. am Ende auf **Fertig** drücken. Erst dann ist Spotify gespeichert.

**Geprüft am 28.12.2026:** Mit librespot verweigerte Spotify hier jedes Lied. Mit **Spotify Soloist** spielt es, ab
Music Assistant 2.11: 6 von 6 Liedwechseln gelangen. Bis 2.10.12 blieb nach einem Wechsel oft alles stehen.

- **Soloist** braucht einen Schlüssel von `developer.spotify.com/dashboard/soloist`. Music Assistant weist darauf hin,
  dass diese Nutzung gegen die Spotify-Bedingungen verstoßen kann.
- **Eigener Entwickler-Schlüssel, empfohlen:** Ohne ihn teilen sich alle Nutzer von Music Assistant einen Schlüssel, den
  Spotify stark bremst. Eine Suche dauert dann rund 8 Sekunden oder scheitert, mit eigenem Schlüssel unter 1 Sekunde.
  Playlists sucht Music Assistant trotzdem über den gemeinsamen Schlüssel, das dauert rund 5 Sekunden. Auf `developer.spotify.com/dashboard` eine
  App mit der Adresse `https://music-assistant.io/callback` anlegen und ihre Client ID bei der Einrichtung eintragen.
- **Später ändern:** beim vorhandenen Spotify **Neu konfigurieren** wählen, nicht noch einmal hinzufügen.
- **Ein Konto spielt nur ein Lied gleichzeitig**, auch auf mehreren Lautsprechern.

## Backup und Wiederherstellung

Die Bibliothek selbst liegt in Navidrome (siehe dort). In
`services/smarthome/music-assistant/` stehen nur Einstellungen und ein
Zwischenspeicher; nach einem Verlust einfach neu einrichten
(`musik-einrichten.py`), die Bibliothek wird neu eingelesen.

## Benutzerverwaltung

Eigene Benutzer in Music Assistant (Weboberfläche → Einstellungen →
Benutzer). Der Administrator legt sie an. Home Assistant meldet sich mit
einem eigenen Token an.

## Passwortverwaltung

Der Administrator-Zugang liegt in
`config/mnemo/zugaenge/music-assistant.json` (nur root lesbar, nicht in
Git, nicht im Installationspaket). Zusätzlich in
[Vaultwarden](vaultwarden.md) ablegen.

## API-Keys

Home Assistant nutzt einen langlebigen Music-Assistant-Token, gespeichert
in der Integration selbst. **Er läuft nach einem Jahr ab.** Danach meldet
Home Assistant „Neu authentifizieren“: Meldung bestätigen und anmelden,
oder `musik-einrichten.py --ha-token-datei …` erneut ausführen, nachdem
die alte Integration gelöscht wurde.

## Reverse-Proxy- und TLS-Konfiguration

Caddy-Block `:11443` in `services/system/proxy/Caddyfile` →
`host.docker.internal:8095`. Der Audiostrom (Port 8097) geht direkt vom
Server an die Lautsprecher, unverschlüsselt im Heimnetz – die meisten
Lautsprecher können kein TLS mit der eigenen Zertifizierungsstelle.

## Abhängigkeiten

- [Navidrome](navidrome.md) als Musikquelle (`127.0.0.1:4533`)
- [Home Assistant](home-assistant.md) für Steuerung und Automationen

## Healthcheck

```
curl -s http://127.0.0.1:8095/info     # "status": "running"
docker ps --filter name=music-assistant  # (healthy)
```

## Updateprozess

Version und Digest in `compose/smarthome/musik.yml` anpassen, vorher die
Release-Notes lesen und das neue Image mit Trivy prüfen, dann
`docker compose -p smarthome -f compose/smarthome/musik.yml up -d`.

## Wartungsaufgaben

- Einmal im Jahr: Token von Home Assistant erneuern (siehe API-Keys).
- Der [Sicherheitscheck](../04-betrieb/sicherheitschecks.md) prüft das
  Image automatisch mit Trivy.

## Troubleshooting

| Beobachtung | Ursache | Lösung |
|---|---|---|
| Lautsprecher fehlt | ausgeschaltet, anderes Netz, oder Anbieter aus | Gerät einschalten; Einstellungen → Anbieter prüfen |
| Musik startet nicht auf einem Lautsprecher | Lautsprecher erreicht Port 8097 des Servers nicht | Firewall/Gastnetz prüfen; Server und Lautsprecher müssen im selben Netz sein |
| Home Assistant meldet „Neu authentifizieren“ | Token nach einem Jahr abgelaufen | siehe API-Keys |
| Navidrome-Musik fehlt | Musikquelle nicht angelegt oder falsches Passwort | `musik-einrichten.py` mit `--navidrome-…` erneut ausführen |
| Spotify fehlt in der Liste | Einrichtung vor dem letzten Schritt beendet | Spotify noch einmal hinzufügen, bis **Fertig** |
| Spotify findet Lieder, spielt sie aber nicht („audio key“ im Protokoll) | Spotify lehnt librespot für das Konto ab | auf Spotify Soloist umstellen |
| Lied steht in der Bibliothek, liegt aber nicht auf dem Server | Es ist ein Lieblingssong von Spotify. In den Angaben zum Lied steht dessen Quelle | – |
| Gekaufte oder geladene iTunes-Lieder fehlen | Dateien mit der Endung `.m4p` sind kopiergeschützt, Navidrome liest sie nicht ein | gekaufte Lieder [neu laden lassen](gekaufte-musik.md), andere über Spotify abspielen |
| „Die Musiksuche ist gerade zu langsam“ | Spotify bremst den gemeinsamen Schlüssel | eigenen Entwickler-Schlüssel eintragen |
| Fehler „Smart Fades“ im Protokoll | Zusatzfunktion lädt ein KI-Modell aus dem Netz | abgeschaltet lassen (macht `musik-einrichten.py`) |

## Bekannte Einschränkungen

- **Echo-Geräte:** Music Assistant hat zwar einen Anschluss „Alexa“, der
  ist aber als experimentell markiert und braucht dein Amazon-Konto
  (inoffizielle Anmeldung), einen zusätzlichen, aus dem Internet
  erreichbaren Hilfsdienst und einen Alexa-Skill – der Audiostrom ginge
  über Amazon. Bewusst nicht eingerichtet (Ziel: weg von der Cloud). Ersatz
  sind die geplanten Sprach-Satelliten.
- Ohne Spotify Premium keine Spotify-Anbindung.


## Weiterführende Artikel

- [Navidrome](navidrome.md) – die Musikbibliothek
- [Home Assistant](home-assistant.md)
- [Sprache über Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md)
- Architekturentscheidung: ADR-0116 und ADR-0223 in `docs/DECISIONS.md`
