# Teil 2 von 3: `kodierer.js` – Dekodieren und Fehlermeldungen

`kodiere` ist fertig – nicht kaputt machen (die Fälle „Kodieren:“ müssen grün bleiben). Lies
in `abnahme/VERTRAG.md` den Abschnitt `dekodiere` und die Fehlertabelle, dann die Fälle
„Dekodieren:“ in `abnahme/abnahme.test.mjs`.

ZIEL: `export function dekodiere(verfahren, eingabe)` in `kodierer.js`:

    node --experimental-global-webcrypto --test --test-name-pattern="^Dekodieren:" abnahme/abnahme.test.mjs

Vorgehen in kleinen Schritten, nach jedem testen:
1. `eingabe = eingabe.trim()`; leer → `""`. Unbekanntes Verfahren → Error mit dem Namen.
2. Hilfsfunktion `bytesZuText(bytes)`: `new TextDecoder("utf-8", { fatal: true }).decode(bytes)`
   in `try/catch`; im `catch` `throw new Error("Ungültiges UTF-8 in den dekodierten Bytes")`.
3. `hex`: zuerst ungerade Länge prüfen (Meldung mit `Ungültiges Hex` und `ungerade`), dann
   `/^[0-9a-fA-F]*$/` (sonst `Ungültiges Hex: …`), dann je zwei Zeichen `parseInt(…, 16)`
   in ein `Uint8Array`, dann `bytesZuText`.
4. `base64`: selbst prüfen mit `/^[A-Za-z0-9+\/]*={0,2}$/` und Länge `% 4 === 0`, sonst
   `Ungültiges Base64: …`. Dann `atob` → `charCodeAt` je Zeichen → `Uint8Array` → `bytesZuText`.
   `atob` allein prüft zu wenig.
5. `base64url`: prüfen mit `/^[A-Za-z0-9_-]*$/` und Länge `% 4 !== 1`, sonst
   `Ungültiges Base64URL: …`. Dann `-`→`+`, `_`→`/`, mit `=` auf Vielfache von 4 auffüllen
   und denselben Weg wie Base64 gehen (aber Fehlermeldungen mit `Base64URL`).
6. `url`: `decodeURIComponent` in `try/catch`; im `catch` `Ungültige URL-Kodierung: …`.

Fallen: Jede Meldung braucht das Wort „ungültig“ UND den Namen aus der Vertragstabelle.
Fremde Fehler (`URIError`, `TypeError`) nie durchreichen. Leerraum innen ist ungültig.
