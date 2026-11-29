# Sprache auf dem iPhone und iPad (Safari)

Wie du Open WebUI mit Sprache auf dem iPhone oder iPad benutzt —
inklusive dem einmaligen Einrichtungsschritt, den Safari dafür verlangt
(eigene, ausführliche Anleitung: [Zertifikat auf iPhone/iPad
installieren](../04-betrieb/zertifikat-iphone-ipad.md)). Der Ablauf ist
auf iPhone und iPad identisch; ein Hinweis für den Mac steht am Ende
dieses Artikels.

> **Neu seit 15.11.2026 (ADR-0115): Sprache ans Zuhause und an die
> Wissensbasis ohne Browser und ohne Cloud** – über Assist in der
> Home-Assistant-App (Sprechblasen-Symbol → Mikrofon), siehe [Sprache über
> Home Assistant](sprache-home-assistant.md). Dieser Artikel beschreibt
> weiterhin die Sprachfunktion von Open WebUI im Browser (Chat mit
> Verlauf).

---

## Ziel

Nach diesem Artikel kannst du in Safari auf dem iPhone oder iPad eine
Frage per Mikrofon an Mnemosyneum stellen.

---

## Voraussetzungen

- Das iPhone/iPad ist im selben Heimnetzwerk (WLAN) wie der
  Mnemosyneum-Server.
- Du kennst die Adresse des Servers (IP oder Name), z. B. `192.168.178.10`
  oder — seit Sprint 025 empfohlen, funktioniert automatisch ohne
  Einrichtung dank Bonjour — `mnemo-chat.local` (siehe
  [Reverse Proxy](../01-systemueberblick/reverse-proxy.md) für die
  Namen aller Dienste). Beides erreicht denselben Server; das
  Zertifikat-Vertrauen unten muss nur einmalig eingerichtet werden,
  unabhängig davon, welche Adresse du verwendest.

**Wichtig:** Safari erlaubt Mikrofonzugriff grundsätzlich nur über eine
gesicherte Verbindung (`https://`). Da dieser Server kein Zertifikat
von einer öffentlichen Stelle (wie bei einer normalen Webseite im
Internet) hat, muss dein iPhone dem Server einmalig vertrauen — das ist
der Hauptteil dieser Anleitung.

---

## Schritt-für-Schritt-Anleitung

### Einmalige Einrichtung: dem Server-Zertifikat vertrauen

**Dieser Schritt hat jetzt eine eigene, ausführliche Anleitung:**
[Zertifikat auf iPhone/iPad installieren](../04-betrieb/zertifikat-iphone-ipad.md)
(inkl. Download-Link, Fingerabdruck-Prüfung und Troubleshooting). Führe
sie einmal komplett durch, bevor du hier weitermachst.

### Mnemosyneum per Sprache benutzen

1. Öffne `https://mnemo-chat.local/` (oder `https://<Server-Adresse>/`)
   in Safari.
2. Folge [Sprache in Open WebUI](sprache-open-webui.md) — Mikrofon-
   Symbol antippen, Berechtigung erlauben, sprechen.

---

## Erfolgskontrolle

`https://<Server-Adresse>/` lädt ohne Warnung, das Mikrofon-Symbol
lässt sich antippen, Safari fragt nach Mikrofonberechtigung und lässt
sie sich erteilen.

---

## Typische Fehler

**Probleme mit dem Zertifikat selbst** (Warnung bleibt bestehen,
`root.crt` lässt sich nicht herunterladen, o. Ä.): siehe
[Zertifikat auf iPhone/iPad installieren](../04-betrieb/zertifikat-iphone-ipad.md#typische-fehler)
— die folgenden Punkte betreffen nur das Mikrofon/die Sprachfunktion
selbst, nachdem das Zertifikat bereits vertraut ist.

- **Kein Mikrofon-Symbol/kein Berechtigungs-Popup, obwohl das
  Zertifikat vertraut ist:** iPhone neu starten oder Safari komplett
  schließen und neu öffnen — iOS cached Berechtigungsentscheidungen pro
  Website-Sitzung.
- **"Zugriff auf Mediengeräte verweigert" / "Zugriff auf Mikrofon
  verweigert":** Diese Fehlermeldung von Open WebUI erscheint für zwei
  völlig verschiedene Ursachen, ohne dass der Text selbst zwischen
  ihnen unterscheidet — siehe die
  [Entscheidungshilfe unten](#entscheidungshilfe-woran-liegt-es-wirklich).

### Entscheidungshilfe: woran liegt es wirklich?

1. **Zuerst die Adressleiste prüfen.** Steht dort wirklich `https://`
   mit Schloss-Symbol, ohne `:3000` oder eine andere Port-Nummer am
   Ende der Adresse? Falls nicht (z. B. `http://192.168.178.10:3000/`
   aus einem alten Lesezeichen oder dem Safari-Verlauf): das ist die
   Ursache. Ohne gesicherte Verbindung stellt der Browser das Mikrofon
   gar nicht erst zur Verfügung — Safari zeigt dabei exakt dieselbe
   Fehlermeldung wie bei einer echten Berechtigungsverweigerung, obwohl
   die eigentliche Ursache eine andere ist. Öffne stattdessen
   `https://<Server-Adresse>/` (ohne Port-Angabe).
2. **Adresse ist korrekt (`https://`, kein Port) und die Meldung
   erscheint trotzdem:** Jetzt handelt es sich um eine echte
   iOS-Berechtigung. Prüfe der Reihe nach:
   - **Einstellungen → Safari → Mikrofon** (globale Voreinstellung für
     alle Websites) — steht dort "Verweigern", fragt Safari erst gar
     nicht nach, sondern lehnt sofort ab. Auf "Fragen" oder "Erlauben"
     stellen.
   - **Einstellungen → Bildschirmzeit → Inhalte & Datenschutz →
     Datenschutz → Mikrofon** — falls Bildschirmzeit aktiv ist, kann
     hier der Mikrofonzugriff für Safari komplett gesperrt sein,
     unabhängig von der Safari-eigenen Einstellung oben.
   - **Bereits einmal für diese Adresse abgelehnt:** Einstellungen →
     Safari → nach unten scrollen zu den Website-spezifischen
     Einstellungen (oder in Safari selbst: "aA"-Menü in der
     Adressleiste → Website-Einstellungen) → Mikrofon-Berechtigung für
     diese Adresse zurücksetzen/auf "Erlauben" stellen.
3. **Alle drei Punkte in Ordnung und es klappt immer noch nicht:**
   iPhone neu starten (siehe oben) und erneut versuchen.

**Zusatzhinweis:** Steht in der Fehlermeldung genau "Zugriff auf
**Mediengeräte** verweigert" (nicht "Zugriff auf **Mikrofon**
verweigert")? Dann kam sie vom Telefon-/Kopfhörer-Symbol für den
Freisprech-Sprachdialog ("Call"), nicht vom gewöhnlichen Mikrofon-
Symbol im Textfeld ("Dictate"). Beide Wege führen bei einem echten
Berechtigungsproblem zur selben Grundursache, aber die Call-Funktion
liefert (Stand heute, Open-WebUI-Entwicklungsversion) keine weiteren
Details zur Fehlermeldung dazu — die Schritte 1–3 oben bleiben in
diesem Fall der einzige Weg, die Ursache einzugrenzen.

---

## Sprache am Mac

Willst du Safari auf dem Mac für Sprache am Mnemosyneum benutzen: das
Zertifikat-Vertrauen läuft dort anders als auf iOS (Schlüsselbund statt
Zertifikatsprofil) — eigene Anleitung:
[Zertifikat auf macOS installieren](../04-betrieb/zertifikat-macos.md).
Danach genau wie oben: Adresse öffnen, Mikrofon-Symbol antippen.

---

## Rückgängig machen

Das installierte Zertifikat wieder entfernen: siehe „Rückgängig
machen" in
[Zertifikat auf iPhone/iPad installieren](../04-betrieb/zertifikat-iphone-ipad.md)
bzw. [Zertifikat auf macOS installieren](../04-betrieb/zertifikat-macos.md).

---

## Weiterführende Artikel

- [Zertifikat auf iPhone/iPad installieren](../04-betrieb/zertifikat-iphone-ipad.md)
- [Zertifikat auf macOS installieren](../04-betrieb/zertifikat-macos.md)
- [TLS/HTTPS und Zertifikate](../04-betrieb/tls-zertifikate.md)
- [Sprache in Open WebUI](sprache-open-webui.md)
- [Open WebUI](../02-dienste/open-webui.md)
- [Sprache auf der Apple Watch](sprache-apple-watch.md)
