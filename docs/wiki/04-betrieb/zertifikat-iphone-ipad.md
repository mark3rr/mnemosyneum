# Mnemosyneum-Zertifikat auf iPhone/iPad installieren

Wie du deinem iPhone oder iPad einmalig beibringst, dem
Mnemosyneum-Server zu vertrauen — Voraussetzung für Mikrofonzugriff in
Safari und für eine Verbindung ganz ohne Sicherheitswarnung.

---

## Ziel

Nach diesem Artikel zeigt Safari auf deinem iPhone/iPad keine
Sicherheitswarnung mehr, wenn du eine Mnemosyneum-Adresse (z. B.
`https://mnemo-chat.local/`) aufrufst.

---

## Voraussetzungen

- Das iPhone/iPad ist im selben Heimnetzwerk (WLAN) wie der
  Mnemosyneum-Server.
- Du kennst eine Adresse des Servers, z. B. `https://mnemo-chat.local/`
  oder `https://192.168.178.10/` — siehe
  [Reverse Proxy](../01-systemueberblick/reverse-proxy.md) für alle
  Adressen.
- Dieser Schritt ist **einmal pro Gerät** nötig, nicht pro Dienst — ist
  das Zertifikat einmal vertraut, funktionieren alle
  Mnemosyneum-Adressen ohne erneute Einrichtung.

**Warum das nötig ist:** Mnemosyneum hat keine öffentliche
Internet-Adresse und kann deshalb kein Zertifikat von einer bekannten,
öffentlichen Zertifizierungsstelle (wie bei einer normalen Webseite im
Internet) bekommen. Der Server stellt sich sein Zertifikat stattdessen
selbst aus. Damit dein Gerät das akzeptiert, muss es dieser
selbst gehosteten Zertifizierungsstelle (CA) einmalig vertrauen.
Vollständiger Hintergrund: [TLS/HTTPS und Zertifikate](tls-zertifikate.md).

---

## Schritt-für-Schritt-Anleitung

1. Öffne auf dem iPhone/iPad in **Safari**:
   `https://mnemo-chat.local/` (oder eine beliebige andere
   Mnemosyneum-Adresse).
2. Du bekommst eine Warnung, dass die Verbindung nicht privat/sicher
   ist ("Diese Verbindung ist nicht privat"). Das ist normal — es
   bedeutet nur, dass die Zertifizierungsstelle noch nicht vertraut
   ist, nicht dass etwas kaputt ist.
3. Öffne in Safari die feste Download-Adresse des Root-Zertifikats:
   **`https://mnemo-chat.local/downloads/root.crt`**
   (gleichwertig: `https://192.168.178.10/downloads/root.crt`). Der
   Server liefert die Datei live aus — es muss dir niemand etwas per
   AirDrop, E-Mail oder Nachricht schicken, und falls sich das
   Root-Zertifikat künftig einmal ändert, liefert dieselbe Adresse
   automatisch die dann aktuelle Datei.
4. Safari fragt, ob das heruntergeladene Profil installiert werden
   soll ("Profil geladen"). Tippe auf **Schließen**, öffne dann
   **Einstellungen** — dort erscheint oben ein neuer Eintrag
   **Profil geladen**.
5. Tippe auf **Profil geladen** → **Installieren** (mehrfach
   bestätigen, Code/Face ID eingeben).
6. **Wichtiger zweiter Schritt, den viele vergessen:** Gehe zu
   **Einstellungen → Allgemein → Info → Zertifikatsvertrauens­einstellungen**
   und aktiviere den vollen Vertrauensstatus für das neu installierte
   Zertifikat (**"Caddy Local Authority ..."**). Nur installiert zu
   haben reicht **nicht** — dieser zusätzliche Schalter ist ein
   separater, von Apple bewusst verlangter Bestätigungsschritt.
7. Lade `https://mnemo-chat.local/` in Safari neu — die Warnung
   verschwindet.

---

## (Optional) Fingerabdruck prüfen

Wenn du sichergehen willst, dass du wirklich das Zertifikat **deines
eigenen** Mnemosyneum-Servers installierst (z. B. bei mehreren
Geräten im Haushalt): Tippe in Schritt 5 auf das Zertifikat, um Details
anzuzeigen, und vergleiche den SHA-256-Fingerabdruck mit dem in
[TLS/HTTPS und Zertifikate](tls-zertifikate.md#sha-256-fingerabdruck)
dokumentierten Wert.

---

## Erfolgskontrolle

`https://mnemo-chat.local/` (oder jede andere Mnemosyneum-Adresse) lädt
ohne Sicherheitswarnung, mit geschlossenem Schloss-Symbol in der
Adressleiste.

---

## Typische Fehler

- **Die Warnung bleibt nach Schritt 7 bestehen:** Prüfe, ob in Schritt
  6 wirklich der **volle** Vertrauensstatus aktiviert wurde — "installiert"
  und "vertraut" sind zwei getrennte Schritte auf iOS/iPadOS.
- **`.../downloads/root.crt` liefert eine Fehlerseite statt der
  Zertifikatsdatei:** Der Mnemosyneum-Proxy (`mnemo-proxy`) läuft
  nicht oder wurde gerade erst neu gestartet — siehe
  [Docker](../01-systemueberblick/docker.md). Sobald der Proxy wieder
  läuft, funktioniert dieselbe Adresse wieder ohne weiteres Zutun.
- **Kein "Profil geladen"-Eintrag in den Einstellungen:** Safari hat
  die Datei evtl. nur angezeigt statt zum Download angeboten — prüfe,
  ob du wirklich die `/downloads/root.crt`-Adresse (nicht die
  normale Startseite) geöffnet hast.
- **Das Zertifikat ändert sich nach ein paar Stunden erneut:** Normal —
  Caddy erneuert das eigentliche (kurzlebige) Zertifikat automatisch im
  Hintergrund; das einmal vertraute **Root**-Zertifikat bleibt davon
  unberührt, kein erneuter Vertrauens-Schritt nötig. Nur bei einem
  echten **Root**-Zertifikatswechsel (sehr selten, ~alle 10 Jahre oder
  nach einem Datenverlust auf dem Server) müsste dieser Ablauf
  wiederholt werden.

---

## Rückgängig machen

Das installierte Zertifikatsprofil kannst du unter
**Einstellungen → Allgemein → VPN & Geräteverwaltung** auswählen und
entfernen. Danach zeigt Safari die ursprüngliche Sicherheitswarnung
wieder an.

---

## Weiterführende Artikel

- [TLS/HTTPS und Zertifikate](tls-zertifikate.md) — vollständiger
  Hintergrund, Fingerabdruck, Fehlerbilder
- [Zertifikat auf macOS installieren](zertifikat-macos.md)
- [Sprache auf dem iPhone und iPad](../07-sprache-ueberall/sprache-iphone.md) —
  was du **nach** diesem Schritt mit Mikrofon/Sprache machen kannst
- [Reverse Proxy](../01-systemueberblick/reverse-proxy.md)
