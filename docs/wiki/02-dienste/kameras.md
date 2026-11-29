# Kameras ansehen

Die Kachel **Kameras** auf dem Dashboard zeigt deine eigenen, in
[Home Assistant](home-assistant.md) eingebundenen Kameras als Standbild –
nebeneinander, alle paar Sekunden erneuert. Nur im Heimnetz oder über VPN.

---

## Ziel

Du siehst auf einen Blick, was deine Kameras gerade zeigen (Türkamera,
Werkstatt, 3D-Drucker …), ohne jede einzeln in einer App zu öffnen. Für
die Live-Ansicht und die Aufnahmen führt ein Knopf zu Home Assistant.

**Nur eigene Geräte:** Die Seite zeigt ausschließlich Kameras, die in
deinem Home Assistant eingerichtet sind. Es gibt bewusst keinen Weg,
fremde Kameras einzutragen.

---

## Voraussetzungen

- Home Assistant läuft, und die Kameras sind dort eingebunden (Ring,
  OctoPrint, ONVIF/RTSP …). Prüfen: in Home Assistant unter
  Einstellungen → Geräte & Dienste.
- Du bist im Heimnetz oder über [VPN](../04-betrieb/vpn-zugriff.md)
  verbunden.
- Du hast einen **API-Schlüssel** der Job-API (derselbe wie für Aufträge,
  Backup, Wissen). Noch keiner? Siehe
  [Mnemosyneum-App](../00-einstieg/mnemosyneum-app.md).

---

## Schritt-für-Schritt-Anleitung

1. Dashboard öffnen (`https://mnemosyneum.fritz.box:1443/` oder die
   installierte App) und die Kachel **Kameras** antippen.
2. Oben den **API-Schlüssel** eintragen und **Merken** tippen. Der
   Schlüssel bleibt nur in diesem Browser gespeichert.
3. Die Kameras erscheinen als Kacheln mit aktuellem Standbild und der
   Uhrzeit der letzten Erneuerung.
4. **Live** (Knopf) gibt es nur bei Kameras mit echtem Live-Video, z. B.
   der OctoPrint-Kamera am 3D-Drucker. Es läuft nur, solange du zusiehst,
   und stoppt nach 2 Minuten von selbst. **Stopp** beendet sofort.
   Die **Ring**-Türkameras zeigen „nur Standbild“ – sie liefern über Home
   Assistant kein Live-Bild (siehe Hinweis).
5. Mit **automatisch** oben schaltest du die Erneuerung der Standbilder
   alle 5 Sekunden an oder aus; **Standbilder aktualisieren** holt sofort
   frische.

**Hinweis zu Ring:** Die Ring-Kameras liefern über Home Assistant **kein
Live-Video** – Home Assistant meldet für sie ausdrücklich „unterstützt
kein Streaming“. Verfügbar ist nur das **letzte Bewegungsbild** (als
Standbild) und die Aufnahmen (in der Ring-App). Die Kachel zeigt deshalb
bei Ring nur das Standbild, ohne Live-Knopf. Die **OctoPrint**-Kamera am
Drucker ist echt live und hat den Live-Knopf.

---

## Erfolgskontrolle

- Nach dem Eintragen des Schlüssels erscheinen die Kamerabilder innerhalb
  weniger Sekunden.
- Unter jedem Bild steht eine Uhrzeit, die sich (bei „automatisch“)
  regelmäßig erhöht.

---

## Typische Fehler

| Beobachtung | Ursache | Lösung |
|---|---|---|
| „Bitte zuerst den API-Schlüssel eintragen“ | kein Schlüssel hinterlegt | Schlüssel eintragen und „Merken“ tippen |
| „API-Schlüssel ist falsch oder fehlt“ | falscher Schlüssel | richtigen Schlüssel eintragen (derselbe wie für Aufträge/Backup) |
| „kein Bild“ bei einer Kamera | Kamera offline oder liefert gerade kein Standbild | in Home Assistant prüfen; bei Ring kann es kurz dauern |
| Bei Ring kein „Live“-Knopf | Ring liefert über Home Assistant kein Live-Video (nur Standbild/Aufnahmen) | so gewollt; Live gibt es nur bei dafür geeigneten Kameras |
| „Live nicht möglich“ bei einer Live-Kamera | Stream ließ sich nicht aufbauen (Kamera belegt/offline) | kurz warten und erneut auf „Live“ tippen |
| Gar keine Kameras | keine Kamera in Home Assistant eingebunden | Kamera dort einrichten (Einstellungen → Geräte & Dienste) |
| Seite lädt nicht von unterwegs | nicht im Heimnetz/VPN | [VPN](../04-betrieb/vpn-zugriff.md) verbinden |

---

## Rückgängig machen

Die Kachel versteckst du, indem du den Eintrag „Kameras“ aus
`services/system/mnemo-tools/dashboard/dashboard-config.js` entfernst. Der
Dienst selbst ist Teil der Job-API; zum vollständigen Abschalten siehe
ADR-0117 in `docs/DECISIONS.md` (Abschnitt „Rücksetzen“).

---

## Technik (kurz)

Die Seite wird von der Job-API unter `/kameras` ausgeliefert. Standbilder
holt sie über `/v1/kameras/<kamera>/bild`, das Live-Video über
`/v1/kameras/<kamera>/stream` (MJPEG). Die Job-API fragt beides bei Home
Assistant ab und reicht es weiter. Das **Home-Assistant-Token bleibt auf
dem Server** (`config/mnemo/zugaenge/ha-kameras.secret`, nur für root
lesbar, nicht in Git oder im Installationspaket). Weil ein `<img>` keinen
Schlüssel-Header mitschicken kann, holt die Seite vorher mit dem
API-Schlüssel ein **kurzlebiges Ticket** (`/v1/kameras/ticket`) und hängt
es an die Bild-/Stream-Adresse; das Ticket ist nicht der Schlüssel und
läuft nach Minuten ab. Ohne gültiges Ticket oder gültigen Schlüssel
antwortet die Job-API mit „nicht berechtigt“.

---

## Weiterführende Artikel

- [Home Assistant](home-assistant.md) – wo die Kameras eingebunden werden
- [VPN-Zugriff](../04-betrieb/vpn-zugriff.md) – von unterwegs
- [Mnemosyneum-App](../00-einstieg/mnemosyneum-app.md) – API-Schlüssel
- Architekturentscheidung: ADR-0117 in `docs/DECISIONS.md`
