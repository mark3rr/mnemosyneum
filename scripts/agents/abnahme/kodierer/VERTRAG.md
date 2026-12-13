# Abnahme „kodierer“ – Vertrag

Statische Webseite: Text eingeben (auch mit Umlauten und Emojis), Verfahren wählen
(Base64, Base64URL, Hex, URL-Kodierung), „Kodieren“ oder „Dekodieren“. Text ist immer
UTF-8. Alles im Browser, kein Server, keine Bibliothek. Geprüft wird gegen Pythons
`base64`, `bytes.hex()` und `urllib.parse.quote` als Orakel, mit Zufallstexten je Lauf:

    node --experimental-global-webcrypto --test abnahme/abnahme.test.mjs   (Arbeitsverzeichnis = Projektordner)

## `kodierer.js`

Ein ES-Modul, das im Browser UND in Node 18 läuft. Nur Bordmittel, die es in beiden gibt:
`TextEncoder`, `TextDecoder`, `btoa`, `atob`, `encodeURIComponent`, `decodeURIComponent`,
`Uint8Array`. **Kein** `Buffer` (das Wort darf in der Datei gar nicht vorkommen, auch nicht
im Kommentar), kein `require`, kein `import … from "node:…"`.

Verfahren (erster Parameter, genau diese Schreibweise) und ihr Name in Fehlermeldungen:

| Verfahren | Name in Meldungen | Kodieren |
|---|---|---|
| `"base64"` | `Base64` | Standard-Alphabet `A–Z a–z 0–9 + /`, mit `=` auf Vielfache von 4 aufgefüllt |
| `"base64url"` | `Base64URL` | Alphabet mit `-` statt `+` und `_` statt `/`, **ohne** `=` |
| `"hex"` | `Hex` | zwei Kleinbuchstaben-Hexziffern je Byte, ohne Trennzeichen |
| `"url"` | `URL-Kodierung` | genau wie `encodeURIComponent` |

### `export function kodiere(verfahren, text)` – synchron, gibt einen String zurück

- `text` wird als UTF-8 kodiert (`new TextEncoder().encode(text)`) und **unverändert**
  benutzt: kein Trimmen, Leerzeichen/Zeilenumbrüche am Rand gehören zum Text.
- Leerer Text → `""` bei jedem Verfahren.
- Beispiel „Grüße“: `base64` → `R3LDvMOfZQ==`, `base64url` → `R3LDvMOfZQ`,
  `hex` → `4772c3bcc39f65`, `url` → `Gr%C3%BC%C3%9Fe`.

### `export function dekodiere(verfahren, eingabe)` – synchron, gibt den Text zurück

- Leerraum (Leerzeichen, Tab, Zeilenumbruch) **am Rand** von `eingabe` wird ignoriert
  (`trim()`); Leerraum **innen** ist ungültig.
- Leere Eingabe (nach `trim()`) → `""`.
- `base64`: nur Alphabet `A–Z a–z 0–9 + /`; Länge Vielfaches von 4; `=` nur am Ende,
  höchstens zwei.
- `base64url`: nur Alphabet `A–Z a–z 0–9 - _`; **kein** `=`; Länge geteilt durch 4 darf
  nicht Rest 1 lassen.
- `hex`: Groß- und Kleinbuchstaben erlaubt; nur `0–9 a–f A–F`; Länge gerade.
- `url`: wie `decodeURIComponent` (`+` bleibt `+`, unkodierte Zeichen wie `ü` bleiben stehen).
- Die Bytes werden streng als UTF-8 gelesen
  (`new TextDecoder("utf-8", { fatal: true })`); sind sie kein gültiges UTF-8 → Fehler.

### Fehler (beide Funktionen): `throw new Error(text)`

| Fall | Meldung enthält |
|---|---|
| unbekanntes Verfahren (z. B. `"rot13"`) | den übergebenen Namen, z. B. `rot13` |
| ungültige Eingabe beim Dekodieren | das Wort `ungültig` (Groß/klein egal) **und** den Namen aus der Tabelle, z. B. `Ungültiges Base64: Länge ist kein Vielfaches von 4` |
| Hex mit ungerader Länge | zusätzlich das Wort `ungerade`, z. B. `Ungültiges Hex: ungerade Anzahl von Zeichen` |
| Bytes sind kein gültiges UTF-8 (`base64`, `base64url`, `hex`) | `ungültig` **und** `UTF-8` (genau so geschrieben), z. B. `Ungültiges UTF-8 in den dekodierten Bytes` |
| `url`: `decodeURIComponent` scheitert (z. B. `%`, `%ZZ`, `%FF`) | `ungültig` und `URL-Kodierung` |

Fremde Fehler (`URIError: URI malformed`, `TypeError` von `TextDecoder`, `atob`-Fehler)
dürfen **nicht** durchgereicht werden – abfangen und eigene Meldung werfen.

## Die Webseite (Abschnitt Oberfläche)

`index.html` lädt `ui.js` als Modul (`<script type="module" src="./ui.js">`); `ui.js`
benutzt `./kodierer.js`. Relative Pfade, kein CDN, keine `alert()`, keine JavaScript-Fehler.

| Element | Bedeutung |
|---|---|
| `textarea#eingabe` | der Text bzw. die kodierte Eingabe |
| `select#verfahren` | vier `<option>` mit `value` genau `base64`, `base64url`, `hex`, `url` (Beschriftung: Base64, Base64URL, Hex, URL-Kodierung) |
| `button#kodieren` | `kodiere(verfahren, eingabe.value)` – Wert **ungetrimmt** übergeben |
| `button#dekodieren` | `dekodiere(verfahren, eingabe.value)` |
| `textarea#ausgabe` | (`readonly`) Ergebnis als `value`; bei einem Fehler leer (`""`) |
| `#fehler` | `error.message` als Text; bei Erfolg leer |

`#eingabe` bleibt nach dem Klick unverändert.

## Fallen

- `btoa`/`atob` arbeiten mit „Binär-Strings“ (ein Zeichen je Byte 0…255), nicht mit Text:
  `btoa("😀")` wirft. Erst `TextEncoder` → Bytes → `String.fromCharCode(...)` je Byte → `btoa`.
  Rückweg: `atob` → `charCodeAt` je Zeichen → `Uint8Array` → `TextDecoder`.
- `atob` ist nachsichtig (nimmt fehlende `=` und Leerzeichen innen hin): vorher selbst prüfen.
- Base64URL dekodieren: `-`→`+`, `_`→`/`, mit `=` auf Vielfache von 4 auffüllen, dann wie Base64.
- `TextDecoder` ohne `{ fatal: true }` ersetzt kaputte Bytes still durch `�` – das ist falsch.
- Hex immer zweistellig: `b.toString(16).padStart(2, "0")`.
- Beim Kodieren nichts trimmen; beim Dekodieren nur am Rand.
- `kodiere`/`dekodiere` sind für jedes Verfahren getrennt zu prüfen – kein gemeinsames
  „try everything“.
