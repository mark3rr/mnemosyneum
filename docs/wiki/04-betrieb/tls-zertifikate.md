# TLS/HTTPS und Zertifikate

Warum jeder Mnemosyneum-Dienst über `https://` läuft, warum dein Gerät
dabei einmalig etwas einrichten muss, und was zu tun ist, wenn eine
Adresse plötzlich nicht mehr geht.

---

## Ziel

Nach diesem Artikel verstehst du, warum die Zertifikatswarnung passiert
(und wann nicht), wo du bei Problemen nachsiehst, und dass "geht nicht"
zwei ganz unterschiedliche Ursachen haben kann.

---

## Kurzfassung

Mnemosyneum hat keine öffentliche Internet-Adresse, deshalb stellt der
Server sich seine HTTPS-Zertifikate selbst aus (über den internen
Reverse-Proxy `mnemo-proxy`, Software "Caddy"). Damit dein Gerät das
akzeptiert, musst du **einmal pro Gerät** der Mnemosyneum-eigenen
Zertifizierungsstelle vertrauen — wähle deine Plattform:

- [Zertifikat auf iPhone/iPad installieren](zertifikat-iphone-ipad.md)
- [Zertifikat auf macOS installieren](zertifikat-macos.md)
- [Zertifikat auf Windows installieren](zertifikat-windows.md)
- **Firefox** (jedes System) nutzt eine eigene Liste: Einstellungen →
  Datenschutz & Sicherheit → Zertifikate anzeigen → Zertifizierungsstellen
  → Importieren, Haken „Websites identifizieren".
- **Chrome/Edge unter Linux:** `chrome://settings/certificates` →
  Zertifizierungsstellen → Importieren.

Alle Anleitungen setzen bei null an — kein Vorwissen nötig.

---

## Root-Zertifikat direkt herunterladen

Der Server liefert sein Root-Zertifikat live unter einer festen
Adresse aus — kein Versand per AirDrop/E-Mail/Nachricht nötig, und
falls sich das Zertifikat künftig einmal ändert, liefert dieselbe
Adresse automatisch die dann aktuelle Datei:

**`https://mnemo-chat.local/downloads/root.crt`**
(gleichwertig, falls `mnemo-chat.local` bei dir nicht auflöst:
`https://192.168.178.10/downloads/root.crt`)

Diese Adresse funktioniert unabhängig davon, welchen Mnemosyneum-Dienst
du eigentlich benutzen willst — das Root-Zertifikat ist für alle
Dienste identisch.

---

## SHA-256-Fingerabdruck

Um zu prüfen, dass du wirklich das Zertifikat **deines eigenen**
Mnemosyneum-Servers installierst (nicht das eines fremden Geräts im
selben Netz), vergleiche den Fingerabdruck mit dem, was dein
Betriebssystem beim Installieren anzeigt. **Jede Installation hat ihre
eigene Zertifizierungsstelle** -- den Wert liest du auf dem Server aus:

```
docker exec mnemo-proxy sh -c 'apk add -q openssl >/dev/null 2>&1; \
  openssl x509 -noout -fingerprint -sha256 -in /data/caddy/pki/authorities/local/root.crt'
```


**Vorsicht bei der eigenen Nachprüfung:** Ein einfacher Datei-Hash
(z. B. `sha256sum root.crt` oder Windows' `certutil -hashfile`) auf
die heruntergeladene Datei liefert **nicht** denselben Wert wie oben —
die Datei ist Base64-Text (PEM-Format), der obige Fingerabdruck bezieht
sich auf das darin codierte Zertifikat selbst. Die jeweilige
Plattform-Anleitung (oben verlinkt) zeigt den korrekten Weg je
Betriebssystem.

---

## Die HTTPS-Adressen

Seit Sprint 025 hat jeder Dienst zusätzlich einen eigenen Namen
(empfohlen, siehe [Reverse Proxy](../01-systemueberblick/reverse-proxy.md));
alle brauchen dasselbe einmalige Zertifikat-Vertrauen (Abschnitt
unten), egal ob per Name oder per IP:Port aufgerufen.

| Adresse | Neuer Name (seit Sprint 025) | Dienst |
|---|---|---|
| `https://<Server-IP>/` | `https://mnemo-chat.local/` | Open WebUI |
| `https://<Server-IP>:1443/` | `https://mnemo-start.local/` | Dashboard |
| `https://<Server-IP>:2443/` | `https://mnemo-fotos.local/` | Immich (Fotos) |
| `https://<Server-IP>:4443/` | `https://mnemo-musik.local/` | Navidrome (Musik) |
| `https://<Server-IP>:5443/` | `https://mnemo-ask.local/` | Ask API (technisch, Apple Watch/Alexa) |
| `https://<Server-IP>:6443/` | `https://mnemo-vault.local/` | Vaultwarden (Passwörter) |
| `https://<Server-IP>:7443/` | `https://mnemo-video.local/` | Jellyfin (Videos) |
| `http://<Server-IP>:8090/` (kein TLS) | `https://mnemo-wiki.local/` | MediaWiki |
| `https://<Server-IP>:3443/` (alter Klartext-Port 5678 seit ADR-0110 geschlossen) | `https://mnemo-n8n.local/` | n8n |

**Aufruf per IP-Adresse:** Browser schicken bei IP-Adressen keinen
Servernamen (SNI) mit. Das Mnemosyneum nennt dem Proxy deshalb die
Server-IP (`MNEMO_HOST_IP` in `config/mnemo/proxy.env`, globale Option
`default_sni` im Caddyfile, ADR-0128), damit `https://<Server-IP>:1443/`
ein passendes Zertifikat bekommt. Ohne das stellte der Proxy ein
Zertifikat für seine interne Docker-Adresse aus, dem kein Gerät vertrauen
konnte. Pakete vor dem 29.11.2026: `sudo scripts/install/mnemosyneum-install.sh
--phase secrets` und den Proxy neu erstellen.

---

## Automatische Zertifikatserneuerung

Alle Zertifikate erneuern sich von selbst — ohne dass du oder eine
Administratorin manuell eingreifen müsst, auch nicht während der
aktuellen Hardware-Pause (siehe `docs/architecture/
SPRINT-029-REVISIONSBERICHT.md`). Zwei unabhängige Mechanismen
arbeiten hier zusammen:

**1. Die Zertifizierungsstelle selbst (Root/Intermediate) erneuert
sich vollautomatisch.** Das ist keine Vermutung, sondern in Sprint 030
direkt in den Server-Protokollen nachgewiesen: seit dem letzten
Neustart des Reverse-Proxys hat sich die "Intermediate"-Stufe der
internen Zertifizierungsstelle bereits **vier Mal von selbst erneuert**
— jeweils rund anderthalb Tage bevor die alte abgelaufen wäre, ganz
ohne dass jemand etwas tun musste. Das passiert einfach dadurch, dass
der Proxy-Dienst durchgehend läuft.

**2. Die einzelnen Zertifikate pro Dienst** (die du im Browser siehst,
z. B. für `mnemo-chat.local`) erneuern sich, sobald irgendjemand die
jeweilige Adresse aufruft — der Server "berührt" deshalb automatisch
**jede Stunde** alle 14 Adressen selbst, damit das nie vom Zufall
abhängt, ob gerade jemand da war oder nicht. Das übernimmt ein
automatischer Zeitplan (`mnemosyneum-tls-warmup.timer`), der seit
Sprint 023 läuft, seit Sprint 030 zusätzlich nach jedem Durchlauf
prüft und protokolliert: sind wirklich alle 14 Adressen erreichbar,
und ist wirklich kein Zertifikat abgelaufen?

**3. Aufruf per IP-Adresse (`https://192.168.x.y:<Port>/`, ADR-0159).** Für
die reine IP-Adresse legt `scripts/proxy-ip-zertifikat.py` ein eigenes
Zertifikat mit 90 Tagen Laufzeit an (von derselben Root-CA signiert, also auf
deinen Geräten schon vertraut). Der stündliche Lauf erneuert es bei 45 Tagen
Restlaufzeit und startet den Proxy dafür einmal kurz neu. Früher gab der Proxy
der IP ein 12-Stunden-Zertifikat und erneuerte es mitten in einer Verbindung.
Danach hingen Aufrufe per IP jedes Mal ein bis zwei Minuten, und es kam die
Push-Meldung „Dienstfehler … tls-warmup“. Aufrufe über Namen (Dashboard, App)
waren davon nie betroffen. Die Prüfung wiederholt eine nicht erreichbare
Adresse außerdem dreimal, bevor sie Alarm schlägt.

**4. Nur eigene Namen (ADR-0166).** Zertifikate auf Abruf stellt der Proxy nur
noch für `localhost`, IP-Adressen aus dem Heim- oder VPN-Netz und Namen aus,
die mit `mnemo` beginnen. Vorher bekam jeder Name eines, den ein Gerät
anfragte. Dazu gehörten auch Tracking-Adressen, die der Pi-hole auf den Server
umleitet: Allein eine Datadog-Adresse wurde 95-mal pro Woche erneuert, jedes
Mal mitten in einer Verbindung. Fremde Namen bekommen jetzt einen TLS-Fehler,
und der Speicher füllt sich nicht mehr mit fremden Zertifikaten.

### Wie ein Administrator das überprüft

Für alle, die auf den Server direkt zugreifen können (SSH/Konsole):

```
systemctl status mnemosyneum-tls-warmup.timer   # läuft der Zeitplan?
systemctl status mnemosyneum-tls-warmup.service # letzter Lauf erfolgreich?
journalctl -u mnemosyneum-tls-warmup.service -n 50  # Protokoll lesen
```

Ein sofortiger, manueller Check aller Adressen und Ablaufdaten (kein
Warten auf die nächste Stunde nötig):

```
bash /Mnemosyneum/scripts/tls-check.sh
```

Das Ergebnis ist eine Zeile pro Adresse (`OK`, `WARN` oder `FAIL`) plus
eine Zusammenfassung am Ende. `WARN`/`FAIL` bedeuten ein echtes,
prüfenswertes Problem — nicht die normale rote Browser-Warnung aus dem
nächsten Abschnitt, die etwas völlig anderes ist.

### Wenn doch einmal etwas schiefgeht

Steht in `docs/architecture/TLS_ARCHITECTURE.md`, Abschnitt 14.5
("Notfall-Erneuerung") die vollständige Schritt-für-Schritt-Anleitung
für Administratoren — von "einmal die Adresse im Browser aufrufen"
(löst die Erneuerung meist sofort aus) bis zur letzten Notlösung
(Zertifizierungsstelle komplett neu erzeugen, dann muss jedes Gerät
einmalig neu vertrauen, siehe oben).

---

## Zwei verschiedene Fehlerbilder — nicht verwechseln

- **Rote Zertifikatswarnung im Browser** ("Verbindung ist nicht
  privat" o. Ä.): dein Gerät vertraut der Mnemosyneum-CA noch nicht —
  einmaliger Einrichtungsschritt fehlt, siehe oben. Kein Bug, kein
  Serverproblem.
- **Seite lädt gar nicht, Timeout, "Server nicht erreichbar":** das ist
  ein echtes technisches Problem (Dienst steht, Netzwerkproblem,
  abgelaufenes Zertifikat ohne rechtzeitige Erneuerung — siehe
  Sprint-023-Vorfall, `docs/architecture/TLS_ARCHITECTURE.md`,
  Abschnitt 8). Melde in diesem Fall möglichst genau, welche Adresse,
  welche Fehlermeldung (Screenshot hilft) und über welches Gerät.

---

## Typische Fehler

- **Zertifikatswarnung trotz vorheriger Einrichtung:** kann nach einem
  Zertifikatswechsel (siehe `docs/architecture/TLS_ARCHITECTURE.md`,
  Abschnitt 10) passieren — dann muss der Vertrauensschritt einmalig
  wiederholt werden.
- **Ein Dienst ist erreichbar, ein anderer nicht:** ungewöhnlich, da
  alle Dienste dieselbe Zertifikatskette teilen — konkretes Beispiel und
  Untersuchung: `docs/architecture/TLS_ARCHITECTURE.md`, Abschnitt 8.
- **Chrome/Edge zeigen `NET::ERR_CERT_AUTHORITY_INVALID`:** Das
  Root-Zertifikat ist auf diesem Gerät noch nicht vertraut — folge der
  Anleitung für deine Plattform oben. Ein Klick auf "Erweitert" →
  "Trotzdem fortfahren" umgeht die Warnung nur für diesen einen
  Aufruf, nicht dauerhaft, und ist **kein** Ersatz für die einmalige
  Einrichtung.
- **Firefox zeigt weiterhin eine Warnung, obwohl Safari/Chrome/Edge
  bereits funktionieren:** Firefox verwendet auf macOS **und** Windows
  standardmäßig einen **eigenen** Zertifikatsspeicher, nicht den des
  Betriebssystems — siehe den Firefox-Abschnitt in der jeweiligen
  Plattform-Anleitung (oben verlinkt).
- **Nach der Installation funktioniert es immer noch nicht:** Hast du
  den Browser danach **komplett neu gestartet** (nicht nur das Fenster
  geschlossen)? Manche Browser cachen die Zertifikatsprüfung für die
  laufende Sitzung.
- **Ein Gerät (z. B. ein Smart-TV, eine ältere App) kann kein eigenes
  Root-Zertifikat installieren:** Diese Geräte können Mnemosyneum-Dienste
  grundsätzlich nicht ohne Sicherheitswarnung erreichen — das ist eine
  technische Grenze von `tls internal` (keine öffentlich anerkannte
  Zertifizierungsstelle), kein behebbarer Konfigurationsfehler.

---

## Dienst-Referenz

### Zweck

Verschlüsselung (HTTPS) für alle browserbasierten Dienste über
eine selbst gehostete, lokale Zertifizierungsstelle (CA) — nötig, da
dieser Server keine öffentliche Internet-Domain hat.

### Architektur und Einordnung

Zwei-stufige lokale PKI (Root- + Intermediate-CA), von
[Reverse Proxy](../01-systemueberblick/reverse-proxy.md) (Caddy)
selbst verwaltet, On-Demand-Ausstellung je Hostname. Volle Architektur:
`docs/architecture/TLS_ARCHITECTURE.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | Betrifft alle Proxy-Adressen (IP:Port und `mnemo-*.local`), siehe [Reverse Proxy](../01-systemueberblick/reverse-proxy.md) |
| Ports | `:443`, `:2443`, `:4443`, `:5443`, `:6443`, `:7443` sowie acht `mnemo-*.local`-Hostnamen auf `:443` (seit Sprint 025) |
| Compose-Datei | `compose/system/proxy.yml` (Teil des Proxy-Containers, kein eigener Dienst) |
| Containername | `mnemo-proxy` (kein eigener Container für TLS) |
| Image | `caddy:2` |
| Netzwerke | Wie Reverse Proxy |
| Datenverzeichnisse | `services/system/proxy/data/caddy/pki/` (CA-Schlüssel), `.../certificates/` (Leaf-Zertifikate) |
| Bind Mounts / Volumes | Wie Reverse Proxy |

### Backup und Wiederherstellung

**Keine Backup-Abdeckung** für die CA-Schlüssel (weder Git noch
Btrfs-Snapshot) — bewusst akzeptierte Konsequenz, siehe
`docs/architecture/TLS_ARCHITECTURE.md`, Abschnitte 3 und 11. Bei
Verlust: automatische Neu-Erzeugung beim nächsten Start, jedes
Client-Gerät muss dann neu vertrauen.

### Benutzerverwaltung

Entfällt — TLS betrifft die Verbindung, nicht Benutzerkonten.

### Passwortverwaltung

Entfällt.

### API-Keys

Entfällt.

### Reverse-Proxy- und TLS-Konfiguration

Ist selbst dieses Thema — siehe oben und
`docs/architecture/TLS_ARCHITECTURE.md` in voller Tiefe.

### Abhängigkeiten

[Reverse Proxy](../01-systemueberblick/reverse-proxy.md) (derselbe
Container).

### Healthcheck

Kein eigener — Teil des Proxy-Healthchecks.

### Updateprozess

Kein separater Prozess — Teil des Caddy-Images.

### Wartungsaufgaben

`mnemosyneum-tls-warmup.timer` (stündlich,
`scripts/tls-warmup.sh`) hält alle Zertifikate frisch — installiert
und aktiviert seit Sprint 023 (ADR-0060), nachdem Zertifikate zuvor
über zwei Tage abgelaufen waren, ohne dass Caddy sie im Hintergrund
erneuert hätte. Seit Sprint 030 (ADR-0070) prüft direkt im Anschluss
`scripts/tls-check.sh` (zweite `ExecStart=`-Zeile derselben Unit) alle
14 Endpunkte und beide CA-Zertifikate und protokolliert das Ergebnis —
siehe Abschnitt "Automatische Zertifikatserneuerung" oben.

### Troubleshooting

`docs/architecture/TLS_ARCHITECTURE.md`, Abschnitt 12 — vollständige
Fehlersuche-Reihenfolge. Abschnitt 14.5 für die Notfall-Erneuerung,
falls `tls-check.sh` ein echtes Problem meldet.

### Bekannte Einschränkungen

Kein `ask`-Schutz für On-Demand-TLS (Caddy meldet das selbst als
Abuse-Risiko) — akzeptiertes Risiko, da nur im LAN erreichbar. Ein
Architekturwechsel (weg von On-Demand-TLS) wurde in Sprint 023
versucht und verursachte einen Totalausfall — verworfen, offener Punkt
für einen künftigen Sprint mit Offline-Testaufbau.

---

## Weiterführende Artikel

- `docs/architecture/TLS_ARCHITECTURE.md` — vollständige technische
  Dokumentation (Zertifikate, Speicherorte, Erneuerung, Sicherheit,
  Troubleshooting)
- [Reverse Proxy](../01-systemueberblick/reverse-proxy.md)
- [Zertifikat auf iPhone/iPad installieren](zertifikat-iphone-ipad.md)
- [Zertifikat auf macOS installieren](zertifikat-macos.md)
- [Zertifikat auf Windows installieren](zertifikat-windows.md)
- [Sprache auf dem iPhone](../07-sprache-ueberall/sprache-iphone.md) —
  was du **nach** dem Zertifikat-Vertrauen mit Sprache/Mikrofon machen
  kannst
- [Wiederherstellung](wiederherstellung.md)
- ADR-0042, ADR-0060, ADR-0064, ADR-0070
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
