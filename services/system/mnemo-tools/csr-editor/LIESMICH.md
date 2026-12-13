# CSR-Editor

Statische Webseite: eine Zertifikatsanfrage (CSR, PEM) einfügen, aufteilen und prüfen
(Signatur, Schlüsseltyp, Algorithmus), Subjekt und SANs bearbeiten und neu erzeugen –
mit neuem Schlüssel (RSA 2048/3072/4096, ECDSA P-256/P-384) oder einem vorhandenen
PKCS#8-Schlüssel, der vorher auf Übereinstimmung geprüft wird. Download als PEM.

- **Alles im Browser:** WebCrypto + PKI.js 3.2.4/asn1js 3.0.5 (`vendor/`, Lizenzen in
  `vendor/LICENSES/`). Kein Backend, nichts wird gesendet oder gespeichert.
- **Aufruf:** Dashboard-Kachel „CSR-Editor“ bzw. `https://<server>:1443/csr-editor/`
  (oder `https://<server>/csr-editor/`). Nur Heimnetz/VPN wie alle Seiten.
- **Dateien:** `index.html`, `ui.js` (Oberfläche), `csr.js` (öffentliche API, nur
  Re-Exporte), `lesen.js` (parseCsr), `schreiben.js` (Schlüssel, createCsr, PKCS#8),
  `schluessel.js` (vorhandener Schlüssel), `style.css`.

## Herkunft

Gebaut am 12./13.12.2026 vom lokalen Coding-Agenten (qwen3-coder:30b,
`scripts/agents/lokal.sh`, Projektmodus) gegen die Abnahme
`scripts/agents/abnahme/csr-editor/` (21 Fälle, davon 6 im Browser, alle gegen
openssl geprüft). Ablauf und Lehren: `docs/DECISIONS.md`, ADR-0141 (Nachträge).

## Aktualisieren

Nach einem neuen grünen Agentenlauf (`MNEMO_AGENT_PROJEKT=csr-editor`) liegt der
geprüfte Stand in `/srv/mnemo-ki/veroeffentlicht/csr-editor/`. Übernehmen:

    cd /Mnemosyneum/services/system/mnemo-tools/csr-editor
    for f in index.html style.css ui.js csr.js lesen.js schreiben.js schluessel.js; do
      cp /srv/mnemo-ki/veroeffentlicht/csr-editor/$f .; done

Den Kopfkommentar in `index.html` danach wieder einsetzen; vorher die Abnahme laufen
lassen (`node --experimental-global-webcrypto --test` mit dem Projekt als
Arbeitsverzeichnis, siehe `scripts/agents/abnahme/csr-editor/VERTRAG.md`).
