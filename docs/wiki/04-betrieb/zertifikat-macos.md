# Mnemosyneum-Zertifikat auf macOS installieren

Wie du deinem Mac einmalig beibringst, dem Mnemosyneum-Server zu
vertrauen — Voraussetzung für Mikrofonzugriff in Safari und für eine
Verbindung ganz ohne Sicherheitswarnung.

---

## Ziel

Nach diesem Artikel zeigt Safari (und andere Browser, die den
System-Schlüsselbund nutzen) auf deinem Mac keine Sicherheitswarnung
mehr, wenn du eine Mnemosyneum-Adresse aufrufst.

---

## Voraussetzungen

- Der Mac ist im selben Heimnetzwerk (WLAN/Kabel) wie der
  Mnemosyneum-Server.
- Du kennst eine Adresse des Servers, z. B. `https://mnemo-chat.local/`
  oder `https://192.168.178.10/` — siehe
  [Reverse Proxy](../01-systemueberblick/reverse-proxy.md) für alle
  Adressen.
- Du hast Administratorrechte auf dem Mac (für den Schlüsselbund-Schritt
  unten nötig).
- Dieser Schritt ist **einmal pro Mac** nötig, nicht pro Dienst.

**Warum das nötig ist:** Mnemosyneum hat keine öffentliche
Internet-Adresse und stellt sich sein HTTPS-Zertifikat deshalb selbst
aus, statt es von einer öffentlich bekannten Zertifizierungsstelle zu
bekommen. Damit dein Mac das akzeptiert, muss er dieser selbst
gehosteten Zertifizierungsstelle (CA) einmalig vertrauen. macOS
verwendet dafür — anders als iOS/iPadOS mit Zertifikatsprofilen — die
**Schlüsselbundverwaltung** (Keychain Access). Vollständiger
Hintergrund: [TLS/HTTPS und Zertifikate](tls-zertifikate.md).

---

## Schritt-für-Schritt-Anleitung

1. Öffne in **Safari** auf dem Mac die feste Download-Adresse des
   Root-Zertifikats: **`https://mnemo-chat.local/downloads/root.crt`**
   (gleichwertig: `https://192.168.178.10/downloads/root.crt`). Die
   Datei `root.crt` landet in deinem Downloads-Ordner.
2. Doppelklicke die heruntergeladene Datei — das öffnet die
   **Schlüsselbundverwaltung** (Keychain Access) mit einer Vorschau des
   Zertifikats (Name: **"Caddy Local Authority ..."**).
3. Ziehe das Zertifikat in den Bund **System** (nicht "Anmeldung",
   sichtbar in der linken Spalte von Keychain Access) — das verlangt
   dein Administrator-Passwort. Nur im System-Bund vertrauen auch
   andere Programme (nicht nur dein eigener Benutzer-Account) dem
   Zertifikat.
4. Doppelklicke das Zertifikat im System-Bund, klappe den Abschnitt
   **Vertrauen** auf und stelle "Beim Verwenden dieses Zertifikats" auf
   **Immer vertrauen**.
5. Schließe das Fenster — macOS fragt erneut nach deinem
   Administrator-Passwort, um die Änderung zu bestätigen.
6. Lade `https://mnemo-chat.local/` in Safari neu — die
   Sicherheitswarnung verschwindet.

---

## (Optional) Fingerabdruck prüfen

Um sicherzugehen, dass du wirklich das Zertifikat **deines eigenen**
Mnemosyneum-Servers installierst: Doppelklicke das Zertifikat in
Keychain Access, klappe **Details** auf und vergleiche den
SHA-256-Fingerabdruck mit dem in
[TLS/HTTPS und Zertifikate](tls-zertifikate.md#sha-256-fingerabdruck)
dokumentierten Wert. Alternativ auf der Kommandozeile (Terminal):

```bash
openssl x509 -in ~/Downloads/root.crt -noout -fingerprint -sha256
```

---

## Erfolgskontrolle

`https://mnemo-chat.local/` (oder jede andere Mnemosyneum-Adresse) lädt
in Safari ohne Sicherheitswarnung, mit geschlossenem Schloss-Symbol.

---

## Typische Fehler

- **Die Warnung bleibt nach Schritt 6 bestehen:** Prüfe, ob das
  Zertifikat wirklich im **System**-Bund liegt (nicht "Anmeldung") und
  ob "Immer vertrauen" (nicht nur "Systemstandard verwenden")
  eingestellt ist.
- **Chrome/Firefox zeigen weiterhin eine Warnung, Safari nicht:**
  Chrome nutzt auf macOS denselben System-Schlüsselbund wie Safari —
  prüfe, ob du den Browser nach der Installation komplett neu
  gestartet hast (nicht nur das Fenster geschlossen). Firefox hat
  standardmäßig einen **eigenen** Zertifikatsspeicher, unabhängig vom
  System — siehe „Firefox: eigener Zertifikatsspeicher" unten.
- **`.../downloads/root.crt` liefert eine Fehlerseite statt der
  Zertifikatsdatei:** Der Mnemosyneum-Proxy (`mnemo-proxy`) läuft
  nicht oder wurde gerade erst neu gestartet — siehe
  [Docker](../01-systemueberblick/docker.md).
- **Das Zertifikat ändert sich nach ein paar Stunden erneut:** Normal —
  nur das kurzlebige, tatsächlich verwendete Zertifikat wird laufend
  erneuert, das einmal vertraute **Root**-Zertifikat bleibt davon
  unberührt.

### Firefox: eigener Zertifikatsspeicher

Firefox verwendet standardmäßig **nicht** den System-Schlüsselbund von
macOS, sondern einen eigenen Zertifikatsspeicher:

1. Firefox → Einstellungen → Datenschutz & Sicherheit → ganz unten
   **Zertifikate → Zertifikate anzeigen**.
2. Reiter **Zertifizierungsstellen** → **Importieren** → die
   heruntergeladene `root.crt` auswählen.
3. Häkchen bei "Dieser CA vertrauen, um Websites zu identifizieren"
   setzen.

---

## Rückgängig machen

Öffne die Schlüsselbundverwaltung, suche das Zertifikat ("Caddy Local
Authority ..."), und lösche es dort (Administrator-Passwort
erforderlich). Für Firefox: Zertifikate anzeigen → Zertifizierungsstellen
→ Zertifikat auswählen → Löschen.

---

## Weiterführende Artikel

- [TLS/HTTPS und Zertifikate](tls-zertifikate.md) — vollständiger
  Hintergrund, Fingerabdruck, Fehlerbilder
- [Zertifikat auf iPhone/iPad installieren](zertifikat-iphone-ipad.md)
- [Zertifikat auf Windows installieren](zertifikat-windows.md)
- [Reverse Proxy](../01-systemueberblick/reverse-proxy.md)
