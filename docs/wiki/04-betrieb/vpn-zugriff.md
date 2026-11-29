# Von unterwegs auf Mnemosyneum zugreifen (VPN)

Wie du mit dem Handy von unterwegs (z. B. über Mobilfunk oder ein
fremdes WLAN) auf Mnemosyneum-Dienste zugreifst, die nur im Heimnetz
erreichbar sind -- allen voran Vaultwarden, aber auch alle anderen
`mnemo-*.local`-Dienste.

**Tatsächlich eingerichtet und genutzt:** die **native iOS-IPsec-VPN-
Verbindung** (Einstellungen → VPN, manuell mit den von der FRITZ!Box
erzeugten Zugangsdaten eingetragen) -- **nicht** WireGuard. Grund:
WireGuard wird in manchen restriktiven Netzen (z. B. eduroam an
Hochschulen/Arbeitsplätzen) aktiv blockiert, während das ältere,
weiter verbreitete IPsec-Protokoll dort in der Regel durchkommt.

---

## Ziel

Nach diesem Artikel weißt du, wie die bestehende VPN-Verbindung
funktioniert, wie du optional ein Konfigurationsprofil baust --
am einfachsten direkt über eine Weboberfläche vom iPhone aus --,
damit sie sich automatisch verbindet statt jedes Mal manuell
eingeschaltet werden zu müssen, und wie du die gewohnten
`mnemo-*`-Kurznamen (Wiki, Open WebUI, …) auch über VPN erreichst
(dafür gilt eine andere Endung als im WLAN, siehe „Kurznamen über
VPN" unten).

---

## Voraussetzungen

- Die VPN-Verbindung ist bereits eingerichtet (siehe „Hintergrund:
  wie das technisch funktioniert" unten für die Ersteinrichtung, falls
  sie neu aufgesetzt werden muss)
- Für Mnemosyneum-Dienste ohne Sicherheitswarnung zusätzlich: das
  Mnemosyneum-Root-Zertifikat installiert (siehe
  [Zertifikat auf iPhone/iPad installieren](zertifikat-iphone-ipad.md))

---

## Schritt-für-Schritt-Anleitung (manuelle Nutzung, wie aktuell eingerichtet)

1. **Einstellungen → Allgemein → VPN und Geräteverwaltung → VPN**
2. Die vorhandene Verbindung antippen → **Verbinden**
3. Danach normal `https://mnemosyneum.fritz.box:6443` (oder jede
   andere Mnemosyneum-Adresse) im Browser aufrufen -- funktioniert wie
   im Heimnetz

**Wichtige Einschränkung:** Eine **manuell** eingetragene VPN-
Verbindung (wie diese) kann iOS **nicht** automatisch verbinden -- das
"Auf Anfrage/On-Demand"-Verhalten funktioniert laut Apple nur bei
Verbindungen, die über ein **Konfigurationsprofil** installiert wurden,
nicht bei manuell eingegebenen. Siehe nächster Abschnitt, falls das
gewünscht ist.

---

## Automatisches Verbinden einrichten (Konfigurationsprofil mit On-Demand)

Aufwändiger als die manuelle Nutzung oben, aber einmalig und danach
dauerhaft automatisch. Zwei gleichwertige Wege, dasselbe Profil zu
bauen -- der erste ist der empfohlene.

### Variante A: über die Weboberfläche (empfohlen, direkt vom iPhone)

> **Neu (2026-11-12):** Der Generator kann jetzt auch **„immer, außer im
> Heim-WLAN“** (praktisch Always-on), fragt DNS-Server und WLAN-Namen ab
> (keine festen Adressen mehr) und enthält die Anleitung für WireGuard und
> iOS-Automationen. Ausführlich: [VPN immer an (Always-on) und iOS-Automationen](vpn-always-on.md).

```
https://mnemosyneum.fritz.box/vpn-profil/
```

Baut dasselbe `.mobileconfig`-Profil wie Variante B unten, aber
**komplett im Browser per JavaScript** -- kein Mac, kein Terminal
nötig, funktioniert direkt vom iPhone. Für das allererste Einrichten
muss das iPhone noch im Heimnetz sein (die Seite liegt hinter
Mnemosyneums Reverse-Proxy); danach übernimmt das fertige Profil die
automatische Verbindung von überall.

1. Verbindungsdaten von der FRITZ!Box holen -- siehe Schritt 1 unter
   Variante B
2. Seite öffnen, **Server**, **Benutzername**, **Shared Secret** und
   optional die On-Demand-Domain eintragen
3. Optional: Haken bei **„Verbindung immer erzwingen"** setzen (siehe
   „Volles Tunneling erzwingen" unten -- nur nötig, wenn das normale
   Profil in bestimmten Netzen wie eduroam nicht zuverlässig
   funktioniert)
4. **Profil erzeugen** antippen → **Profil herunterladen /
   installieren** antippen → wie in Variante B Schritt 5 weiter
   (Einstellungen → Profil installieren)

**Sicherheitsvorteil gegenüber Variante B:** Das Shared Secret wird
nie irgendwohin übertragen -- die Seite baut die Datei direkt im
Browser-Speicher (per `Blob`/`crypto.randomUUID()`) und bietet sie
lokal zum Download an. Es gibt keinen Zwischenschritt über einen
lokalen Webserver und keine Zwischendatei, die aufgeräumt werden
müsste.

### Variante B: komplett per Terminal (Alternative, z. B. ohne Mnemosyneum-Zugriff)

Baut dasselbe Profil, aber **komplett per Terminal** (Mac) -- kein
Texteditor, kein Apple Configurator nötig. Sinnvoll als Rückfalloption,
falls Mnemosyneum selbst nicht erreichbar ist.

### 1. Verbindungsdaten von der FRITZ!Box holen

`http://fritz.box` → **Internet → Freigaben → VPN** → bestehende
Verbindung öffnen/bearbeiten -- dort stehen **Servername/-adresse**,
**Shared Secret** und **Benutzername** (bei FRITZ!Box sind Gruppenname
und Benutzername identisch). Diese drei Werte brauchst du gleich.

### 2. Profil-Bauskript anlegen

Im Terminal (Mac), in ein beliebiges Arbeitsverzeichnis wechseln und
folgendes Skript als Datei speichern:

```bash
cat > build-vpn-profile.sh << 'SCRIPT_EOF'
#!/bin/bash
# Baut ein .mobileconfig-Profil fuer die Mnemosyneum/FRITZ!Box-IPsec-VPN
# mit On-Demand (automatischer Verbindungsaufbau). Fragt die Werte
# interaktiv ab -- das Shared Secret wird dabei NICHT am Bildschirm
# angezeigt und landet nicht in der Shell-History.
set -euo pipefail

echo "FRITZ!Box-Serveradresse (z.B. deinname.myfritz.net):"
read -r VPN_SERVER

echo "Benutzername (bei FRITZ!Box: Gruppenname = Benutzername):"
read -r VPN_USERNAME

echo -n "Shared Secret (wird nicht angezeigt): "
read -rs VPN_SECRET
echo

echo "Verbindung immer erzwingen -- kompletter Datenverkehr dauerhaft"
echo "ueber VPN, nicht nur bei Zugriff auf fritz.box (fuer Netze wie"
echo "eduroam, die DNS-Anfragen selbst abfangen)? [j/N]:"
read -r VPN_FORCE_ALWAYS

SECRET_B64=$(printf '%s' "$VPN_SECRET" | base64)
UUID1=$(uuidgen)
UUID2=$(uuidgen)
OUTFILE="$HOME/Desktop/mnemosyneum-vpn.mobileconfig"

if [[ "$VPN_FORCE_ALWAYS" =~ ^[jJ] ]]; then
    ONDEMAND_BLOCK='                <key>OnDemandRules</key>
                <array>
                    <dict>
                        <key>Action</key>
                        <string>Connect</string>
                    </dict>
                </array>'
    PAYLOAD_DESC="Mnemosyneum-VPN, immer verbunden (voller Tunnel)"
else
    ONDEMAND_BLOCK='                <key>OnDemandMatchDomainsAlways</key>
                <array>
                    <string>fritz.box</string>
                </array>'
    PAYLOAD_DESC="Mnemosyneum-VPN mit automatischem Verbindungsaufbau"
fi

cat > "$OUTFILE" << PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>PayloadContent</key>
    <array>
        <dict>
            <key>IPSec</key>
            <dict>
                <key>AuthenticationMethod</key>
                <string>SharedSecret</string>
                <key>LocalIdentifier</key>
                <string>${VPN_USERNAME}</string>
                <key>LocalIdentifierType</key>
                <string>KeyID</string>
                <key>RemoteAddress</key>
                <string>${VPN_SERVER}</string>
                <key>SharedSecret</key>
                <data>${SECRET_B64}</data>
                <key>XAuthEnabled</key>
                <integer>1</integer>
                <key>XAuthName</key>
                <string>${VPN_USERNAME}</string>
                <key>OnDemandEnabled</key>
                <integer>1</integer>
${ONDEMAND_BLOCK}
            </dict>
            <key>IPv4</key>
            <dict>
                <key>OverridePrimary</key>
                <integer>1</integer>
            </dict>
            <key>DNS</key>
            <dict>
                <key>ServerAddresses</key>
                <array>
                    <string>192.168.178.2</string>
                    <string>192.168.178.3</string>
                </array>
            </dict>
            <key>PayloadDescription</key>
            <string>${PAYLOAD_DESC}</string>
            <key>PayloadDisplayName</key>
            <string>Mnemosyneum VPN</string>
            <key>PayloadIdentifier</key>
            <string>box.fritz.vpn.${UUID1}</string>
            <key>PayloadType</key>
            <string>com.apple.vpn.managed</string>
            <key>PayloadUUID</key>
            <string>${UUID1}</string>
            <key>PayloadVersion</key>
            <real>1</real>
            <key>Proxies</key>
            <dict/>
            <key>UserDefinedName</key>
            <string>Mnemosyneum VPN</string>
            <key>VPNType</key>
            <string>IPSec</string>
        </dict>
    </array>
    <key>PayloadDisplayName</key>
    <string>Mnemosyneum VPN (On-Demand)</string>
    <key>PayloadIdentifier</key>
    <string>local.mnemosyneum.vpnprofile.${UUID2}</string>
    <key>PayloadRemovalDisallowed</key>
    <false/>
    <key>PayloadType</key>
    <string>Configuration</string>
    <key>PayloadUUID</key>
    <string>${UUID2}</string>
    <key>PayloadVersion</key>
    <integer>1</integer>
</dict>
</plist>
PLIST_EOF

echo "Fertig: $OUTFILE"
SCRIPT_EOF
chmod +x build-vpn-profile.sh
```

**Bewusst kein `XAuthPassword`-Feld** im Profil -- sonst stünde ein
zweites Zugangsdaten-Geheimnis im Klartext darin. Falls die
FRITZ!Box-Verbindung eins verlangt, fragt iOS beim ersten
Verbindungsaufbau einmalig danach.

**Die `DNS`-Payload mit den beiden Pi-hole-Adressen ist notwendig**,
nicht optional -- ohne sie bekommt die VPN-Verbindung die FRITZ!Box
selbst als DNS-Server, die die `mnemo-*`-Kurznamen nicht kennt (siehe
„Kurznamen über VPN" unten). Die beiden IPs (`192.168.178.2`,
`192.168.178.3`) sind die beiden redundanten Pi-hole-Instanzen --
ändern sich diese IPs, muss das Profil neu erzeugt werden.

### 3. Skript ausführen

```bash
./build-vpn-profile.sh
```

Nacheinander eingeben: Serveradresse, Benutzername, Shared Secret
(Eingabe bleibt unsichtbar, auch keine Sternchen -- das ist normales
Verhalten von `read -s`, nicht hängengeblieben), danach `j`/`N` für
„Verbindung immer erzwingen" (siehe „Volles Tunneling erzwingen"
unten -- im Zweifel `N`/Enter, also die normale On-Demand-Variante).
Ergebnis: `~/Desktop/mnemosyneum-vpn.mobileconfig`.

### 4. Profil per Terminal aufs iPhone übertragen

Kein AirDrop/E-Mail nötig -- ein kurzlebiger lokaler Webserver reicht,
solange Mac und iPhone im selben WLAN sind:

```bash
cd ~/Desktop
python3 -m http.server 8787
```

Dann die eigene Mac-IP herausfinden (in einem zweiten Terminal-Tab,
während der Server läuft):

```bash
ipconfig getifaddr en0
```

Auf dem iPhone in Safari aufrufen: `http://<ausgegebene-IP>:8787/mnemosyneum-vpn.mobileconfig`
(Port `8787`, Pfad exakt wie angezeigt). Safari bietet den Download an.

**Danach sofort aufräumen:**
```bash
# Im ersten Terminal-Tab: Server stoppen
Strg+C

# Datei lokal löschen -- sie enthält das Shared Secret im Klartext (nur base64-kodiert)
rm ~/Desktop/mnemosyneum-vpn.mobileconfig
```

### 5. Profil auf dem iPhone installieren

1. Nach dem Download: **Einstellungen** öffnen → oben erscheint
   **„Profil geladen"**
2. Antippen → **Installieren** (Code/Face ID bestätigen)
3. Warnung „Nicht verifiziert" erscheint, da das Profil nicht von einer
   bekannten Zertifizierungsstelle signiert ist -- bei einem selbst
   erstellten Profil für die eigene FRITZ!Box normal und unbedenklich,
   bestätigen

### 6. Alte manuelle Verbindung entfernen (optional)

Um Verwirrung zu vermeiden: die alte, manuell eingetragene VPN-
Verbindung (siehe „Schritt-für-Schritt-Anleitung" oben) kann jetzt
entfernt werden -- **Einstellungen → VPN** → Verbindung antippen →
**VPN löschen**. Das neue Profil übernimmt dieselbe Funktion, nur mit
automatischem Verbindungsaufbau.

---

## Kurznamen (`mnemo-chat`, `mnemo-wiki`, …) auch über VPN nutzen

Die acht `mnemo-*.local`-Kurznamen (Open WebUI, Wiki, Immich,
Navidrome, Jellyfin, Vaultwarden, Ask API, n8n) funktionieren im
Heimnetz-WLAN über mDNS/Bonjour. **Über VPN funktioniert das
grundsätzlich nicht** -- mDNS ist reines lokales Multicast und
überquert keinen gerouteten Tunnel, und iOS fragt für `.local`-Namen
ohnehin nie einen regulären DNS-Server. Das lässt sich nicht durch
irgendeine DNS-Konfiguration reparieren, nur umgehen.

Deshalb gibt es seit diesem Fix dieselben acht Namen zusätzlich mit
der Endung `.fritz.box`, aufgelöst über die beiden Pi-holes (nicht
über mDNS) -- **das** funktioniert über VPN, weil das Profil oben
(Variante A **und** B) die Pi-holes als DNS-Server für die
VPN-Verbindung einträgt:

| Dienst | Im WLAN | Über VPN |
|---|---|---|
| **Dashboard (alle Dienste auf einen Blick)** | <https://mnemo-start.local/> | <https://mnemo-start.fritz.box/> |
| Open WebUI | <https://mnemo-chat.local/> | <https://mnemo-chat.fritz.box/> |
| Wiki | <https://mnemo-wiki.local/> | <https://mnemo-wiki.fritz.box/> |
| Immich | <https://mnemo-fotos.local/> | <https://mnemo-fotos.fritz.box/> |
| Navidrome | <https://mnemo-musik.local/> | <https://mnemo-musik.fritz.box/> |
| Jellyfin | <https://mnemo-video.local/> | <https://mnemo-video.fritz.box/> |
| Vaultwarden | <https://mnemo-vault.local/> | <https://mnemo-vault.fritz.box/> |
| Ask API | <https://mnemo-ask.local/> | <https://mnemo-ask.fritz.box/> |
| n8n | <https://mnemo-n8n.local/> | <https://mnemo-n8n.fritz.box/> |
| Job API (Sprint/Task) | <https://mnemo-jobs.local/> | <https://mnemo-jobs.fritz.box/> |
| Wissen per URL hinzufügen | <https://mnemo-knowledge.local/> | <https://mnemo-knowledge.fritz.box/> |

**Kein einzelner Name funktioniert in beiden Situationen** -- einfach
merken: `.local` im WLAN, `.fritz.box` über VPN. Die alten,
nummerierten Port-Adressen (z. B. `mnemosyneum.fritz.box:6443` für
Vaultwarden) funktionieren weiterhin zusätzlich, in beiden Fällen.

**Am einfachsten zu merken: nur `mnemo-start.local`/`mnemo-start.fritz.box`**
-- eine Startseite mit Kacheln zu allen Diensten oben, erkennt selbst,
über welchen der beiden Wege sie aufgerufen wurde, und verlinkt jede
Kachel passend dazu.

**Wichtig:** ein **vor diesem Fix erzeugtes** VPN-Profil hat die
DNS-Einstellung noch nicht und löst die `.fritz.box`-Namen nicht auf
-- altes Profil entfernen (Einstellungen → Allgemein → VPN und
Geräteverwaltung → Profil entfernen) und über Variante A/B neu
erzeugen.

---

## Wenn über VPN „Server nicht gefunden" kommt: Portadressen

**Real beobachtet am 2026-11-04** (iPhone, Mobilfunk, neues Profil):
Der Tunnel steht, aber kein `mnemo-*.fritz.box`-Name löst auf --
`https://mnemosyneum.fritz.box:9443/` dagegen schon. Ursache: iOS
benutzt bei dieser IPSec-Verbindung die **FRITZ!Box** als DNS-Server
statt der beiden Pi-holes aus dem Profil, und die FRITZ!Box kennt nur
ihre eigenen Gerätenamen (`mnemosyneum.fritz.box`), keinen einzigen
`mnemo-*`-Namen und auch keine Unternamen.

**Lösung, funktioniert mit jedem DNS:** Einstieg über die Startseite
mit Portadresse

> **<https://mnemosyneum.fritz.box:1443/>**

Sie erkennt das und verlinkt alle Karten automatisch als Portadressen
auf diesem einen Namen:

| Dienst | Portadresse |
|---|---|
| Startseite | `https://mnemosyneum.fritz.box:1443/` |
| Open WebUI | `https://mnemosyneum.fritz.box/` |
| Wiki | `https://mnemosyneum.fritz.box:8443/` |
| n8n | `https://mnemosyneum.fritz.box:3443/` |
| Immich | `https://mnemosyneum.fritz.box:2443/` |
| Navidrome | `https://mnemosyneum.fritz.box:4443/` |
| Vaultwarden | `https://mnemosyneum.fritz.box:6443/` |
| Jellyfin | `https://mnemosyneum.fritz.box:7443/` |
| Jobs / Wissen / Chat-Import / Backup / iCloud | `https://mnemosyneum.fritz.box:9443/` (`/wissen`, `/import`, `/backup`, `/icloud`) |
| iCloud-Fotos-Anmeldung | `https://mnemosyneum.fritz.box:10443/` |

Tipp: die Startseite per „Zum Home-Bildschirm" ablegen. Nachteil der
Portadressen: Passwort-Manager speichern Zugangsdaten je Hostname+Port
-- dort ggf. einmal zusätzlich speichern. Dauerhafte Lösung (Pi-hole-DNS
im VPN erzwingen, z. B. per WireGuard) steht in `docs/TODO.md`.

**Hinweis:** Die FRITZ!Box muss den Namen des Servers selbst richtig
auflösen. Hatte der Server einmal eine zweite IP-Adresse (Alias) auf
seiner Netzwerkkarte, kann die FRITZ!Box den Namen verlieren
(`mnemosyneum.fritz.box` → „gibt es nicht", App und Web-App offline;
passiert am 29.11.2026). `networkctl renew <schnittstelle>` auf dem
Server meldet den Namen per DHCP neu an.

## Volles Tunneling erzwingen (für restriktive Netze wie eduroam)

Das Standardprofil oben verbindet sich automatisch **erst, wenn** iOS
tatsächlich einen `*.fritz.box`-Namen aufzulösen versucht
(`OnDemandMatchDomainsAlways`). In manchen Netzen reicht das nicht:
eduroam (und ähnliche Hochschul-/Firmennetze) greifen DNS-Anfragen auf
Netzwerkebene selbst ab, bevor die VPN-Verbindung überhaupt steht --
ein **neu** hinzugekommener `mnemo-*.fritz.box`-Name (noch nicht im
lokalen DNS-Cache des Geräts) scheitert dadurch, während **ältere**
Namen, die auf diesem Gerät schon einmal (z. B. im Heimnetz-WLAN)
erfolgreich aufgelöst und seitdem im DNS-Cache des Geräts liegen,
weiterhin zu funktionieren scheinen -- verwirrend, aber kein
Mnemosyneum-seitiger Fehler.

Beide Varianten oben bieten deshalb eine zweite Option: statt der
domänenbasierten On-Demand-Regel wird `OnDemandRules` mit einer
bedingungslosen `Connect`-Regel gesetzt -- die VPN-Verbindung steht
dann **in jedem Netz sofort und dauerhaft**, nicht erst bei Bedarf.
Damit laufen auch alle DNS-Anfragen immer über den Tunnel (zu den
beiden Pi-holes), eduroam bekommt sie nie zu Gesicht.

- **Variante A:** Haken bei „Verbindung immer erzwingen" setzen.
- **Variante B:** die Skript-Frage danach mit `j` beantworten.

**Nachteil, deshalb nicht die Standardeinstellung:** der gesamte
Mobilfunk-/WLAN-Datenverkehr des Geräts läuft dann *permanent* über
die heimische FRITZ!Box-Internetleitung, nicht nur der Zugriff auf
Mnemosyneum -- normales Surfen/Streaming wird durch deren
Upload-Bandbreite begrenzt, und der ständig aktive Tunnel verbraucht
mehr Akku. Sinnvoll gezielt für Netze wie eduroam, nicht als
dauerhafte Grundeinstellung für überall.

Ein bereits installiertes Profil kann nicht nachträglich umgeschaltet
werden -- altes Profil entfernen (siehe „Rückgängig machen" unten) und
mit gesetztem Haken/`j` neu erzeugen.

---

## Erfolgskontrolle

Mobilfunk/fremdes WLAN nutzen, `https://mnemosyneum.fritz.box:6443`
aufrufen, ohne die VPN-Verbindung vorher manuell einzuschalten -- lädt
die Seite normal, hat sich iOS im Hintergrund automatisch verbunden
(in den VPN-Einstellungen als „Verbunden" sichtbar). Zusätzlich:
`https://mnemo-wiki.fritz.box/` bzw. `https://mnemo-chat.fritz.box/`
aufrufen -- funktioniert nur mit einem Profil, das die DNS-Einstellung
aus diesem Fix enthält (siehe oben).

---

## Typische Fehler

- **Sicherheitswarnung trotz VPN:** Das Mnemosyneum-Root-Zertifikat
  muss zusätzlich und unabhängig von der VPN-Einrichtung einmalig
  installiert werden (siehe Voraussetzungen) -- eine VPN-Verbindung
  ersetzt das nicht.
- **`mnemo-*.local`-Adressen funktionieren über VPN nicht:** Diese
  Adressen basieren auf mDNS/Bonjour, einem rein lokalen
  Netzwerkprotokoll, das nicht durch einen VPN-Tunnel geroutet wird,
  und wird von iOS für `.local`-Namen ohnehin exklusiv genutzt (nie ein
  regulärer DNS-Server) -- strukturell, nicht reparierbar. Über VPN
  stattdessen `mnemo-*.fritz.box` verwenden (siehe „Kurznamen über VPN"
  oben, braucht ein Profil mit der DNS-Einstellung aus diesem Fix) oder
  weiterhin `mnemosyneum.fritz.box` mit dem jeweiligen nummerierten
  Port (z. B. `:6443` für Vaultwarden, `:8090` fürs Wiki).
- **`mnemo-*.fritz.box`-Adressen funktionieren über VPN trotzdem
  nicht / „Server nicht gefunden":** Entweder ist das installierte
  VPN-Profil noch das alte, ohne die DNS-Einstellung (siehe
  „Kurznamen über VPN" oben, Profil neu erzeugen) -- oder eine der
  beiden Pi-hole-Instanzen ist down (beide sind redundant, prüfen über
  [Pi-hole](../01-systemueberblick/pihole-dns.md)).
- **Ältere `mnemo-*.fritz.box`-Namen funktionieren über VPN, ein
  gerade erst neu hinzugekommener Name aber nicht, in einem bestimmten
  Netz (z. B. eduroam):** kein defektes Profil -- siehe „Volles
  Tunneling erzwingen" oben, das Netz fängt DNS-Anfragen ab, bevor die
  On-Demand-Verbindung steht, nur bereits zwischengespeicherte Namen
  überleben das.
- **Profil installiert, verbindet aber nicht automatisch:**
  `OnDemandMatchDomainsAlways` funktioniert laut Apple nur mit
  Domainnamen, nicht mit IP-Adressen -- sicherstellen, dass
  tatsächlich eine `*.fritz.box`-Adresse aufgerufen wird, wenn getestet
  wird.
- **`mnemo-start.fritz.box` lädt, dahinter verlinkte Seiten (Wiki,
  Chat) laden aber endlos / brechen ab, selbst mit erzwungenem
  Voll-Tunnel-Profil und trotz korrekt angezeigter `.fritz.box`-Adresse:**
  anderes Problem als die beiden DNS-Fälle oben (DNS funktioniert hier
  ja bereits) -- deutet auf ein MTU-/Fragmentierungsproblem im fremden
  Netz hin, das größere HTTPS-Antworten im Tunnel verwirft, kleine wie
  das Dashboard selbst aber durchlässt (reproduziert in eduroam, über
  Mobilfunk tritt es nicht auf). Nicht von Mnemosyneum-Seite aus
  reparierbar, da das fremde Netz die Ursache ist. Workaround: kurz auf
  Mobilfunk/Hotspot wechseln. Das Dashboard (`mnemo-start`) erkennt dieses
  Muster seit Sprint 037 selbst -- es prüft beim Laden über VPN im
  Hintergrund kurz, ob der erste konfigurierte VPN-Dienst antwortet, und
  zeigt bei einem Timeout direkt einen Hinweisbanner mit diesem
  Workaround, statt dass man erst gegen eine hängende Seite läuft.
- **WireGuard funktioniert an bestimmten Orten nicht** (z. B. eduroam):
  bekanntes, erwartetes Verhalten -- manche Netze blockieren
  WireGuards charakteristischen Datenverkehr aktiv. Die FRITZ!Box bietet
  WireGuard zwar ebenfalls an, aber die hier dokumentierte
  IPsec-Verbindung ist deshalb bewusst die primär genutzte Methode.
- **Google zeigt „Bist du ein Mensch?"-Captchas über VPN:** nicht
  VPN-spezifisch, siehe [Pi-hole](../01-systemueberblick/pihole-dns.md),
  Abschnitt „Typische Fehler" (iCloud Private Relay bzw.
  Verbindungshilfe/Connectivity Assist).
- **`/vpn-profil/`-Seite lädt nicht / Zertifikatswarnung:** dieselbe
  Voraussetzung wie für jede andere Mnemosyneum-Adresse -- im Heimnetz
  oder per VPN verbunden und das Root-Zertifikat installiert (siehe
  Voraussetzungen oben).
- **Download-Button auf der `/vpn-profil/`-Seite tut nichts:** Safari
  blockiert in seltenen Fällen den automatischen Download-Link --
  einmal lang auf den Button drücken und „Link herunterladen" wählen,
  statt kurz zu tippen.

---

## Rückgängig machen

Profil entfernen: **Einstellungen → Allgemein → VPN und
Geräteverwaltung** → das Profil auswählen → **Profil entfernen**.
Zugang vollständig entziehen: zusätzlich die VPN-Freigabe in der
FRITZ!Box unter **Internet → Freigaben → VPN** löschen.

---

## Hintergrund: wie das technisch funktioniert

Die FRITZ!Box bietet eine eingebaute VPN-Gegenstelle für IPsec
(Shared-Secret-/XAuth-Authentifizierung) **und** WireGuard an -- beide
ohne zusätzlichen Dienst auf Mnemosyneum, einfach vorhandene
Router-Hardware genutzt. IPsec ist das hier genutzte, ältere,
weiter verbreitete Protokoll, das von restriktiven Netzen seltener
blockiert wird als WireGuard. Sobald die VPN-Verbindung aktiv ist,
verhält sich das Handy netzwerktechnisch so, als wäre es im Heimnetz --
alle LAN-only erreichbaren Dienste (Vaultwarden, MediaWiki, die
eigenständigen Heimnetz-Geräte, siehe
[Extra-Projekte](../11-extra-projekte/uebersicht.md)) werden dadurch
ohne Portfreigabe ins öffentliche Internet erreichbar.

Ein Konfigurationsprofil (`.mobileconfig`) ist technisch nichts anderes
als eine XML-Property-List mit denselben Einstellungen, die man sonst
manuell in den iOS-Einstellungen einträgt -- der einzige Unterschied
ist, dass iOS bei profilbasierten Verbindungen zusätzliche
Automatisierungs-Optionen (On-Demand) freischaltet, die bei manueller
Eingabe nicht verfügbar sind.

Die Weboberfläche unter `/vpn-profil/` (Variante A oben) baut exakt
dieselbe XML-Struktur wie das Terminal-Skript (Variante B) -- nur
eben per clientseitigem JavaScript. Es ist eine eigenständige
statische Seite (nicht Teil der [Job API](../01-systemueberblick/job-api.md)),
die auf dem Archive-Datenträger liegt und von `mnemo-proxy` unter
`/vpn-profil/*` ausgeliefert wird (siehe
`services/system/proxy/Caddyfile`). Beide Varianten erzeugen bewusst
**kein** `XAuthPassword`-Feld (siehe Variante B, Schritt 2) und
verzichten auf jede Server-Übertragung des Secrets -- bei der
Weboberfläche sogar vollständig, da hier nicht einmal ein kurzlebiger
lokaler Webserver nötig ist.

**Warum die VPN-Verbindung einen eigenen DNS-Server braucht:** ohne
die `DNS`-Payload im Profil bekommt ein VPN-Client von der FRITZ!Box
automatisch die FRITZ!Box selbst als DNS-Server zugewiesen. Die
FRITZ!Box kennt aber nur ihre eigenen, automatisch aus Gerätenamen
abgeleiteten Adressen (z. B. `mnemosyneum.fritz.box`) -- die acht
`mnemo-*`-Kurznamen wurden nie bei ihr registriert, sondern immer nur
per mDNS im LAN bekanntgegeben (siehe „Kurznamen über VPN" oben). Das
Profil trägt deshalb explizit beide [Pi-hole](../01-systemueberblick/pihole-dns.md)-Instanzen
als DNS-Server ein, die zusätzlich zum normalen Werbe-Blocking auch
die acht `mnemo-*.fritz.box`-Namen auf Mnemosyneums LAN-IP auflösen --
ein lokaler DNS-Eintrag, unabhängig von und zusätzlich zur
FRITZ!Box-eigenen Namensauflösung. Nebeneffekt: Pi-holes Werbe-/
Tracker-Blocking gilt dadurch jetzt auch für die gesamte VPN-Sitzung,
vorher lief jede DNS-Anfrage über VPN am Pi-hole komplett vorbei.

---

## Weiterführende Artikel

- [Zertifikat auf iPhone/iPad installieren](zertifikat-iphone-ipad.md)
  — notwendige Ergänzung, damit Mnemosyneum-Adressen ohne
  Sicherheitswarnung laden
- [Vaultwarden](../02-dienste/vaultwarden.md) — der Hauptgrund, warum
  dieser VPN-Zugang eingerichtet wurde
- [Pi-hole](../01-systemueberblick/pihole-dns.md) — insbesondere
  „Typische Fehler" für Themen, die bei mobilem Zugriff oft verwechselt
  werden (Private Relay, Connectivity Assist)
