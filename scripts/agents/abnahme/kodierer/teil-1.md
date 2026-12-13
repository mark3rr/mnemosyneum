# Teil 1 von 3: `kodierer.js` – Kodieren

Lies ZUERST `abnahme/VERTRAG.md` (Abschnitt `kodierer.js`, Fallen) und die Fälle „Kodieren:“
in `abnahme/abnahme.test.mjs` – dort steht auch das Python-Orakel, das die Sollwerte rechnet.

ZIEL: neue Datei `kodierer.js` mit `export function kodiere(verfahren, text)` (und schon
einer leeren Hülle `export function dekodiere(verfahren, eingabe)`, die Teil 2 füllt):

    node --experimental-global-webcrypto --test --test-name-pattern="^Kodieren:" abnahme/abnahme.test.mjs

Vorgehen in kleinen Schritten, nach jedem testen:
1. Hilfsfunktion `textZuBytes(text)` mit `new TextEncoder().encode(text)` (kein Trimmen).
2. `hex`: je Byte `toString(16).padStart(2, "0")`, alles aneinander.
3. `base64`: Bytes → Binär-String (`String.fromCharCode` je Byte, in einer Schleife) → `btoa`.
   NICHT `btoa(text)` direkt – das wirft bei Umlauten/Emojis.
4. `base64url`: Ergebnis von `base64`, dann `+`→`-`, `/`→`_`, alle `=` am Ende weg.
5. `url`: `encodeURIComponent(text)`.
6. Unbekanntes Verfahren: `Error` werfen, dessen Meldung den übergebenen Namen enthält
   (z. B. „Unbekanntes Verfahren: rot13“).

Fallen: Das Wort `Buffer` darf in der Datei nicht vorkommen (auch nicht im Kommentar), kein
`require`, nichts aus `node:` – die Datei läuft später im Browser. Sollwerte zum Vergleichen:
`python3 -c 'import base64;print(base64.b64encode("Grüße".encode()))'`.
