# CSR-Editor

Einen `openssl req …`-Befehl, wie man ihn in die Kommandozeile schreibt, einfügen und
zerlegen; die Felder (Subjekt, SANs, Schlüsseltyp) bearbeiten; den CSR als PEM (Base64)
und optional den privaten Schlüssel (PKCS#8) erzeugen und herunterladen – mit neuem
Schlüssel (RSA 2048/3072/4096, ECDSA P-256/P-384) oder einem vorhandenen (`-key`).

- **Alles im Browser:** WebCrypto + PKI.js 3.2.4/asn1js 3.0.5 (`vendor/`, Lizenzen in
  `vendor/LICENSES/`). Kein Backend, nichts wird gesendet oder gespeichert.
- **Aufruf:** Dashboard-Kachel „CSR-Editor“ bzw. `https://<server>:1443/csr-editor/`.
- **Dateien:** `index.html`, `ui.js` (Oberfläche), `befehl.js` (zerlegeBefehl: Befehl →
  Felder), `csr.js` (öffentliche API, Re-Exporte), `lesen.js`, `schreiben.js`,
  `schluessel.js` (Schlüssel, CSR schreiben, PKCS#8), `style.css`.
- **Unterstützt:** `-new -newkey rsa:N|ec -pkeyopt ec_paramgen_curve:… -key -keyout -out
  -subj -addext -nodes -noenc -sha256/384/512 -utf8 -batch`, Zeilenfortsetzung mit `\`,
  einfache und doppelte Anführungszeichen. Andere `-addext`-Werte werden angezeigt, aber
  nicht übernommen; signiert wird immer mit SHA-256.

## Herkunft

Gebaut am 13.12.2026 vom lokalen Coding-Agenten (qwen3-coder:30b, `scripts/agents/lokal.sh`,
Projekt `openssl-req`) in Teilaufträgen gegen die Abnahme
`scripts/agents/abnahme/openssl-req/` (13 Fälle, openssl als Orakel, Browser-Tests).
Die Logik-Module stammen aus der ersten Fassung (Abnahme `scripts/agents/abnahme/csr-editor/`),
die einen fertigen CSR statt eines Befehls las. Ablauf und Lehren: ADR-0141 (Nachträge).

## Aktualisieren

Nach einem neuen grünen Lauf (`MNEMO_AGENT_PROJEKT=openssl-req`) liegt der geprüfte Stand in
`/srv/mnemo-ki/veroeffentlicht/openssl-req/`. Dateien von dort übernehmen, dann den
Kopfkommentar und die viewport-Zeile in `index.html` wieder einsetzen.

## Herunterladen

Zwei Varianten, beide als Download-Link unten auf der Seite:

- **Einzeldatei** (`csr-editor-standalone.html`, `/csr-editor/csr-editor-standalone.html`):
  eine einzige HTML-Datei mit allem drin, **läuft per Doppelklick**, komplett offline,
  ohne Server und ohne Python. Erzeugt aus den echten Quelldateien von
  `build-standalone.py`; die bettet jede Moduldatei als Blob-URL ein, weil Browser
  ES-Module nicht per `file://` laden.
- **Quellpaket** (`csr-editor.zip`, `/csr-editor/csr-editor.zip`): eine Datei je Funktion
  zum Selbst-Hosten; enthält auch die Einzeldatei. Muss ausgeliefert werden:
  `cd csr-editor && python3 -m http.server`, dann `http://localhost:8000/`.

Neu bauen nach Änderungen: `./build-zip.sh` (baut zuerst die Einzeldatei, dann das ZIP).
