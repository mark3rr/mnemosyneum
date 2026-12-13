# Abnahme „openssl-req“ – Vertrag

Diese Datei und `abnahme.test.mjs` kommen vom Auftraggeber. Du kannst sie lesen, aber
nicht ändern: geprüft wird die Originalfassung außerhalb deines Ordners.

**Der Wunsch:** Einen `openssl req …`-Befehl, wie man ihn in die Kommandozeile schreibt,
in die Seite einfügen. Die Seite zerlegt ihn in die einzelnen Felder, man kann sie
bearbeiten, und am Ende kommt der CSR als PEM (Base64, `BEGIN CERTIFICATE REQUEST`)
heraus und optional der private Schlüssel. Alles im Browser, kein Server.

Ausgeführt wird (Arbeitsverzeichnis = Projektordner):

    node --experimental-global-webcrypto --test abnahme/abnahme.test.mjs

## Was schon fertig ist (nicht ändern)

`csr.js` mit `lesen.js`, `schreiben.js`, `schluessel.js` – geprüft, alle Fälle grün:

| Export | Ergebnis |
|---|---|
| `generateKeyPair(spec)` | `spec` = `{type:"RSA", bits:2048\|3072\|4096}` oder `{type:"EC", curve:"P-256"\|"P-384"}` |
| `createCsr(daten, keyPair)` | CSR als PEM, `daten` = `{ subject: {C,ST,L,O,OU:[],CN,emailAddress}, sans: [{type,value}] }`; leere Felder fallen weg |
| `exportPrivateKeyPem(privateKey)` | PKCS#8-PEM |
| `importPrivateKey(pem)` | `CryptoKeyPair` aus PKCS#8-PEM (RSA oder EC) |
| `parseCsr(pem)` | liest einen CSR (wird hier nicht gebraucht) |

## Neu: `befehl.js`

`export function zerlegeBefehl(text)` – synchron, kein DOM, kein Netz. Ergebnis:

```js
{
  subject: { C: "", ST: "", L: "", O: "", OU: [], CN: "", emailAddress: "" },  // alle Schlüssel immer da
  sans: [ { type: "dns" | "ip" | "email", value: "..." } ],                    // Reihenfolge wie im Befehl
  schluessel: { art: "neu", type: "RSA", bits: 2048 }
            | { art: "neu", type: "EC", curve: "P-256" | "P-384" }
            | { art: "vorhanden", datei: "bestand.key" },
  hash: "sha256" | "sha384" | "sha512",   // ohne Angabe "sha256"
  ohnePasswort: true | false,             // -nodes oder -noenc
  keyout: "server.key" | "",              // Wert von -keyout
  out: "server.csr" | "",                 // Wert von -out
  weitere: [ "keyUsage=digitalSignature" ] // andere -addext-Werte, werden nicht angewendet
}
```

Regeln:
- **Zerlegen wie die Shell:** Fortsetzung mit `\` am Zeilenende, Wörter in `"…"` oder
  `'…'`, in doppelten Anführungszeichen `\"` und `\\`. Mehrfache Leerzeichen egal.
- Der Befehl beginnt mit `openssl req` (Groß-/Kleinschreibung von `openssl` egal).
- **Erlaubte Optionen:** `-new -utf8 -batch -nodes -noenc -sha256 -sha384 -sha512`,
  `-newkey <arg>`, `-pkeyopt <arg>`, `-key <datei>`, `-keyout <datei>`, `-out <datei>`,
  `-subj <arg>`, `-addext <arg>` (mehrfach).
- `-newkey rsa:<bits>` mit 2048, 3072 oder 4096; `-newkey rsa` allein = 2048.
  `-newkey ec` braucht `-pkeyopt ec_paramgen_curve:<name>`; Namen `P-256`,
  `prime256v1`, `secp256r1` → `"P-256"`; `P-384`, `secp384r1` → `"P-384"`.
- `-subj "/C=DE/ST=…/OU=A/OU=B/CN=…/emailAddress=…"`: Felder C, ST, L, O, OU (mehrfach),
  CN, emailAddress. Umlaute bleiben unverändert.
- `-addext "subjectAltName=DNS:a,IP:1.2.3.4,email:x@y"` (Leerzeichen um `=` und nach
  Kommas erlaubt, Typen unabhängig von Groß-/Kleinschreibung) → `sans`.
- **Fehler** (`throw new Error(text)`, `text` enthält das Genannte):
  - kein `openssl req` am Anfang → Text enthält `openssl req`
  - unbekannte Option, z. B. `-config` → Text enthält den Optionsnamen
  - RSA-Länge nicht 2048/3072/4096 → Text enthält die Zahl
  - unbekannte Kurve → Text enthält den Kurvennamen
  - weder `-newkey` noch `-key` → Text enthält `-newkey`
  - kein `-subj` → Text enthält `-subj`

## Die Webseite (Abschnitt Oberfläche)

`index.html` lädt `ui.js` als Modul; `ui.js` benutzt `./befehl.js` und `./csr.js`.
Relative Pfade, kein CDN, keine `alert()`-Dialoge, keine JavaScript-Fehler.

| Element | Bedeutung |
|---|---|
| `textarea#befehl-eingabe` | Hier wird der `openssl req …`-Befehl eingefügt (auch mehrzeilig mit `\`). |
| `button#zerlegen` | Ruft `zerlegeBefehl` auf und füllt die Felder; vorherige Werte werden ersetzt. Fehler → Text in `#fehler`. |
| `input#feld-C`, `#feld-ST`, `#feld-L`, `#feld-O`, `#feld-CN`, `#feld-emailAddress` | Bearbeitbare Subjekt-Felder; leer = kommt nicht in den CSR. |
| `input#feld-OU` | Mehrere OU mit Komma und Leerzeichen, z. B. `IT, Web`. |
| `#sans` mit einer `.san`-Zeile je SAN | je Zeile `select.san-typ` (`dns`, `ip`, `email`), `input.san-wert`, `button.san-entfernen` |
| `button#san-hinzufuegen` | hängt eine leere `.san`-Zeile an |
| `input[name=modus][value=neu]` / `[value=vorhanden]` | Nach dem Zerlegen ausgewählt: `vorhanden` bei `-key`, sonst `neu`. |
| `select#schluessel-typ` | Werte `RSA-2048`, `RSA-3072`, `RSA-4096`, `EC-P-256`, `EC-P-384`; nach dem Zerlegen passend zum Befehl gesetzt. |
| `textarea#schluessel-eingabe` | PKCS#8-Schlüssel für Modus `vorhanden` |
| `#schluessel-status` | Modus `vorhanden` nach „Erzeugen“: z. B. `RSA 2048 geladen`; bei unlesbarem Schlüssel ein Text mit `ungültig` |
| `button#erzeugen` | Erzeugt den CSR aus den aktuellen Feldern; PEM nach `#ergebnis` |
| `#ergebnis` | `textarea` oder `pre` mit dem CSR (PEM) |
| `#download-csr` | lädt den CSR herunter (Dateiname aus `-out`, sonst `request.csr`) |
| `#download-key` | Modus `neu`: lädt den neuen Schlüssel (PKCS#8) herunter (Name aus `-keyout`, sonst `private.key`) |
| `#fehler` | Fehlermeldungen; bei Erfolg leer |

## Fallen

- `-subj` hat einen führenden `/`; leere Teile ignorieren.
- In `"…"` bleiben einfache Anführungszeichen erhalten und umgekehrt.
- Zeilenfortsetzung: `\` direkt vor dem Zeilenumbruch verbindet die Zeilen.
- `createCsr` erwartet `OU` als Array und lässt leere Felder weg; es signiert immer mit
  SHA-256 (`hash` aus dem Befehl wird nur gemeldet, nicht angewendet).
