# Mnemosyneum-Zertifikat auf Windows installieren

Wie du deinem Windows-PC einmalig beibringst, dem Mnemosyneum-Server
zu vertrauen — Voraussetzung für eine Verbindung ganz ohne
Sicherheitswarnung.

---

## Ziel

Nach diesem Artikel zeigen Edge und Chrome auf deinem Windows-PC keine
Sicherheitswarnung mehr, wenn du eine Mnemosyneum-Adresse aufrufst.

---

## Voraussetzungen

- Der PC ist im selben Heimnetzwerk (WLAN/Kabel) wie der
  Mnemosyneum-Server.
- Du kennst eine Adresse des Servers, z. B. `https://mnemo-chat.local/`
  oder `https://192.168.178.10/` — siehe
  [Reverse Proxy](../01-systemueberblick/reverse-proxy.md) für alle
  Adressen.
- Administratorrechte auf dem PC (für die Installation in den
  **lokalen Computer**-Zertifikatspeicher unten — empfohlen, damit
  alle Benutzerkonten und alle Browser dem Zertifikat vertrauen).
- Dieser Schritt ist **einmal pro PC** nötig, nicht pro Dienst.

**Warum das nötig ist:** Mnemosyneum hat keine öffentliche
Internet-Adresse und stellt sich sein HTTPS-Zertifikat deshalb selbst
aus, statt es von einer öffentlich bekannten Zertifizierungsstelle zu
bekommen. Damit dein PC das akzeptiert, muss er dieser selbst
gehosteten Zertifizierungsstelle (CA) einmalig vertrauen. Vollständiger
Hintergrund: [TLS/HTTPS und Zertifikate](tls-zertifikate.md).

**Hinweis zu `mnemo-*.local`-Adressen:** Windows löst `.local`-Namen
nicht immer automatisch auf wie iPhone/Mac (kein natives Bonjour) —
funktioniert es bei dir nicht, verwende ersatzweise die IP-Adresse
(`https://192.168.178.10/` usw., siehe
[Reverse Proxy](../01-systemueberblick/reverse-proxy.md)). Das
Zertifikat-Vertrauen selbst ist davon unabhängig und funktioniert für
beide Adressformen gleich.

---

## Schritt-für-Schritt-Anleitung (empfohlener Weg: Doppelklick-Assistent)

1. Öffne in Edge oder Chrome:
   `https://192.168.178.10/downloads/root.crt` (oder die
   `mnemo-chat.local`-Adresse, falls sie bei dir auflöst). Die Datei
   `root.crt` landet im Downloads-Ordner.
2. Öffne den Downloads-Ordner, **Rechtsklick** auf `root.crt` →
   **Zertifikat installieren...** (bei manchen Windows-Versionen:
   Doppelklick auf die Datei, dann im sich öffnenden Fenster auf
   **Zertifikat installieren...** klicken).
3. Der **Zertifikatimport-Assistent** öffnet sich. Wähle
   **Lokaler Computer** (nicht "Aktueller Benutzer") — das erfordert
   eine Bestätigung der Benutzerkontensteuerung (UAC) und stellt
   sicher, dass jedes Benutzerkonto auf diesem PC dem Zertifikat
   vertraut, nicht nur deins.
4. Wähle **Alle Zertifikate in folgendem Speicher speichern** →
   **Durchsuchen...** → **Vertrauenswürdige Stammzertifizierungsstellen**
   → OK → Weiter → Fertig stellen.
5. Windows zeigt eine Sicherheitswarnung ("Möchten Sie dieses
   Zertifikat installieren?") mit dem Fingerabdruck des Zertifikats —
   **hier lohnt sich ein Blick** (siehe „Fingerabdruck prüfen" unten),
   bevor du mit **Ja** bestätigst.
6. Starte Edge/Chrome komplett neu (nicht nur das Fenster schließen)
   und lade `https://mnemo-chat.local/` bzw. `https://192.168.178.10/`
   neu — die Sicherheitswarnung verschwindet.

---

## Alternativer Weg: PowerShell/Eingabeaufforderung (für Administratoren)

Als Alternative zum Assistenten, z. B. für eine automatisierte
Einrichtung mehrerer PCs, in einer **elevierten** (als Administrator
ausgeführten) Eingabeaufforderung:

```cmd
certutil -addstore -f "ROOT" %USERPROFILE%\Downloads\root.crt
```

Entfernen (falls nötig):

```cmd
certutil -delstore "ROOT" "Caddy Local Authority - 2026 ECC Root"
```

---

## Fingerabdruck prüfen

Um sicherzugehen, dass du wirklich das Zertifikat **deines eigenen**
Mnemosyneum-Servers installierst, vergleiche den SHA-256-Fingerabdruck
mit dem in
[TLS/HTTPS und Zertifikate](tls-zertifikate.md#sha-256-fingerabdruck)
dokumentierten Wert.

**Wichtiger Hinweis, bevor du das versuchst:** Die heruntergeladene
`root.crt`-Datei ist **Base64-Text** (PEM-Format), keine reine
Binärdatei. `certutil -hashfile root.crt SHA256` (oder ein
allgemeines Datei-Hash-Werkzeug) berechnet den Hash **der Textdatei
selbst**, nicht des darin enthaltenen Zertifikats — das Ergebnis
stimmt **nicht** mit dem in diesem Wiki dokumentierten Fingerabdruck
überein, obwohl beides "richtig" ist (unterschiedliche Dinge werden
gehasht). Kein Grund zur Sorge, aber ein häufiger Verwechslungspunkt.

**Korrekter Weg** — in PowerShell (parst das Zertifikat tatsächlich,
bevor der Hash berechnet wird):

```powershell
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2("$env:USERPROFILE\Downloads\root.crt")
$cert.GetCertHashString("SHA256")
```

Das Ergebnis sollte exakt (ohne Doppelpunkte, in Großbuchstaben) dem
in [TLS/HTTPS und Zertifikate](tls-zertifikate.md#sha-256-fingerabdruck)
dokumentierten Fingerabdruck entsprechen.

---

## Erfolgskontrolle

`https://mnemo-chat.local/` bzw. `https://192.168.178.10/` lädt in
Edge/Chrome ohne Sicherheitswarnung, mit geschlossenem Schloss-Symbol
in der Adressleiste.

---

## Typische Fehler

- **Die Warnung bleibt bestehen, obwohl das Zertifikat installiert
  wurde:** Prüfe, ob es wirklich unter **Lokaler Computer** (nicht nur
  "Aktueller Benutzer") und im Speicher
  **Vertrauenswürdige Stammzertifizierungsstellen** gelandet ist —
  öffne dazu `certmgr.msc` (aktueller Benutzer) bzw. `certlm.msc`
  (lokaler Computer, erfordert Administratorrechte) und suche nach
  "Caddy Local Authority ...".
- **Firefox zeigt weiterhin eine Warnung, Edge/Chrome nicht:** Firefox
  verwendet standardmäßig **nicht** den Windows-Zertifikatspeicher,
  sondern einen eigenen. Firefox → Einstellungen → Datenschutz &
  Sicherheit → **Zertifikate → Zertifikate anzeigen** →
  Zertifizierungsstellen → **Importieren** → `root.crt` auswählen →
  "Dieser CA vertrauen, um Websites zu identifizieren" ankreuzen.
- **`mnemo-chat.local` (oder ein anderer `.local`-Name) lässt sich gar
  nicht erst öffnen ("Server nicht gefunden"):** Windows löst
  `.local`-mDNS-Namen nicht immer ohne Weiteres auf — verwende
  stattdessen die IP-Adresse (`https://192.168.178.10/`, siehe
  [Reverse Proxy](../01-systemueberblick/reverse-proxy.md)). Das
  betrifft nur die Namensauflösung, nicht das Zertifikat-Vertrauen
  selbst.
- **`.../downloads/root.crt` liefert eine Fehlerseite statt der
  Zertifikatsdatei:** Der Mnemosyneum-Proxy (`mnemo-proxy`) läuft
  nicht oder wurde gerade erst neu gestartet — siehe
  [Docker](../01-systemueberblick/docker.md).
- **Der berechnete Fingerabdruck stimmt nicht überein:** Siehe den
  Hinweis unter „Fingerabdruck prüfen" oben zum Unterschied zwischen
  Datei-Hash und Zertifikats-Fingerabdruck, bevor du von einem echten
  Problem ausgehst.

---

## Rückgängig machen

`certmgr.msc` (aktueller Benutzer) bzw. `certlm.msc` (lokaler
Computer, Administratorrechte nötig) öffnen → **Vertrauenswürdige
Stammzertifizierungsstellen → Zertifikate** → "Caddy Local
Authority ..." suchen → Rechtsklick → **Löschen**. Für Firefox:
Zertifikate anzeigen → Zertifizierungsstellen → Zertifikat auswählen →
Löschen.

---

## Weiterführende Artikel

- [TLS/HTTPS und Zertifikate](tls-zertifikate.md) — vollständiger
  Hintergrund, Fingerabdruck, Fehlerbilder
- [Zertifikat auf iPhone/iPad installieren](zertifikat-iphone-ipad.md)
- [Zertifikat auf macOS installieren](zertifikat-macos.md)
- [Reverse Proxy](../01-systemueberblick/reverse-proxy.md)
