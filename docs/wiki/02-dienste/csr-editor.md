# CSR-Editor

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/csr-editor.md)

Einen `openssl req`-Befehl, wie du ihn in die Kommandozeile schreiben würdest, im
Browser zerlegen, die Felder bearbeiten und den CSR als PEM (Base64) und optional den
privaten Schlüssel herunterladen – ohne Server: der Schlüssel verlässt dein Gerät nie.

---

## Ziel

Nach diesem Artikel machst du aus einem openssl-Befehl einen fertigen CSR, auch wenn du
vorher Namen, alternative Namen oder den Schlüsseltyp änderst.

---

## Voraussetzungen

- Du bist im Heimnetz oder per VPN verbunden.
- Ein `openssl req`-Befehl, z. B.

  ```bash
  openssl req -new -newkey rsa:2048 -nodes -keyout server.key -out server.csr \
    -subj "/C=DE/ST=Sachsen/L=Dresden/O=Firma GmbH/OU=IT/CN=www.example.de/emailAddress=admin@example.de" \
    -addext "subjectAltName=DNS:www.example.de,DNS:example.de,IP:192.0.2.10"
  ```

- Für einen vorhandenen Schlüssel (`-key datei.key`): den Schlüssel als PKCS#8-PEM
  (`BEGIN PRIVATE KEY`). Ältere Formate wandelt
  `openssl pkcs8 -topk8 -nocrypt -in alt.key -out neu.key` um.

---

## Schritt-für-Schritt-Anleitung

1. Im Dashboard die Kachel **„CSR-Editor“** öffnen (Gruppe System) oder
   `https://mnemosyneum.fritz.box:1443/csr-editor/` aufrufen.
2. Den Befehl in das obere Feld einfügen – auch mehrzeilig mit `\` – und
   **„Zerlegen“** klicken. Die Felder C, ST, L, O, OU, CN, E-Mail, die alternativen
   Namen und der Schlüsseltyp werden ausgefüllt.
3. Felder ändern: leere Felder fallen weg, mehrere OU mit Komma trennen. Alternative
   Namen mit **„SAN hinzufügen“** bzw. **„Entfernen“** pflegen. Den Schlüsseltyp kannst
   du umstellen (RSA 2048/3072/4096, EC P-256/P-384).
4. Bei `-key` ist **„Vorhandener Schlüssel“** gewählt: den Schlüssel einfügen.
5. **„CSR erzeugen“** – der CSR steht unter „Ergebnis“. **„CSR herunterladen“** speichert
   ihn unter dem Namen aus `-out`, **„Schlüssel herunterladen“** den neuen Schlüssel unter
   dem Namen aus `-keyout`.

---

## Erfolgskontrolle

```bash
openssl req -in server.csr -noout -verify -subject
openssl req -in server.csr -noout -pubkey | diff - <(openssl pkey -in server.key -pubout) && echo passt
```

meldet `verify OK`, dein Subjekt und `passt`.

---

## Typische Fehler

- **„Der Befehl muss mit openssl req beginnen“** o. ä.: Es wurde z. B. ein
  `openssl x509`-Befehl eingefügt.
- **Meldung mit einem Optionsnamen, z. B. `-config`:** Diese Option wird nicht
  unterstützt. Unterstützt sind `-new -newkey -pkeyopt -key -keyout -out -subj -addext
  -nodes -noenc -sha256/384/512 -utf8 -batch`.
- **Meldung „Es fehlt -newkey oder -key“:** Der Schlüsselteil fehlt im Befehl.
- **Meldung „Es fehlt eine Identität …“:** Der Befehl hat weder `-subj` noch einen
  `-addext "subjectAltName=…"`. Ein Befehl **nur mit SAN** (ohne `-subj`) ist dagegen
  gültig und wird unterstützt – das Subjekt bleibt dann leer.
- **Andere `-addext`-Werte** (z. B. `keyUsage`) werden nicht übernommen; signiert wird
  immer mit SHA-256.
- **„Schlüssel ungültig“:** Der eingefügte Schlüssel ist nicht PKCS#8 – erst umwandeln.
- **Der heruntergeladene Schlüssel ist unverschlüsselt.** Sicher ablegen, nicht mailen.

---

## Rückgängig machen

Entfällt, weil die Seite nichts auf dem Server speichert. Heruntergeladene Dateien
einfach löschen.

---

## Herunterladen

Unten auf der Seite gibt es zwei Download-Links:

- **Einzeldatei** (`/csr-editor/csr-editor-standalone.html`): eine HTML-Datei mit allem
  drin, die **per Doppelklick** läuft – offline, ohne Server, ohne Python.
- **Quellpaket** (ZIP, `/csr-editor/csr-editor.zip`): eine Datei je Funktion zum
  Selbst-Hosten; enthält auch die Einzeldatei. Muss ausgeliefert werden
  (`python3 -m http.server`), da ES-Module nicht über `file://` laden.

---

## Weiterführende Artikel

- [Lokaler Agent](../06-mnemo/lokaler-agent.md) — die Seite wurde vom lokalen
  Coding-Agenten gegen eine feste Abnahme gebaut
- Technisch: `services/system/mnemo-tools/csr-editor/LIESMICH.md`, ADR-0141
