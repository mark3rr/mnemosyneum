# Abnahme „farben“ – Vertrag

Statische Webseite mit zwei unabhängigen Werkzeugen: (1) einen Farbwert (HEX, RGB oder HSL)
in alle drei Schreibweisen umrechnen, (2) den Kontrast zweier HEX-Farben nach WCAG 2.x prüfen.
Alles im Browser, kein Server, keine Bibliothek. Geprüft wird gegen Python (exakte Brüche mit
`fractions`, gegengeprüft mit `colorsys`) als Orakel, mit Zufallswerten je Lauf:

    node --experimental-global-webcrypto --test abnahme/abnahme.test.mjs   (Arbeitsverzeichnis = Projektordner)

## `farbe.js`

`export function umrechnen(eingabe)` – synchron. Leerzeichen am Rand egal, Groß-/Kleinschreibung
egal (`#1E90FF`, `RGB(…)`, `HSL(…)`). Erlaubte Eingaben:

| Form | Beispiel | Regeln |
|---|---|---|
| HEX lang | `#1e90ff` | `#` Pflicht, genau 6 Hex-Ziffern |
| HEX kurz | `#1e9` | `#` Pflicht, genau 3 Hex-Ziffern; jede Ziffer verdoppelt → `#11ee99` |
| RGB | `rgb(30, 144, 255)` | drei **ganze** Zahlen 0…255, Kommas, Leerzeichen um Zahlen/Klammern/Kommas beliebig |
| HSL | `hsl(210, 100%, 56%)` | ganze Zahlen: Farbton 0…360 (360 = 0), Sättigung und Helligkeit 0…100 **mit** `%` direkt hinter der Zahl; Leerzeichen wie bei RGB |

Ergebnis (genau diese neun Felder):

```js
{ hex: "#1e90ff", rgb: "rgb(30, 144, 255)", hsl: "hsl(210, 100%, 56%)",
  r: 30, g: 144, b: 255, h: 210, s: 100, l: 56 }
```

- `hex`: immer lang, Kleinbuchstaben. `rgb`/`hsl`: genau dieses Format (Komma + EIN Leerzeichen).
- RGB → HSL (alle Werte zwischen 0 und 1 rechnen, `max`/`min` der drei Kanäle, `d = max − min`):
  `l = (max+min)/2`; bei `d = 0`: `h = 0`, `s = 0`; sonst `s = d / (1 − |2l − 1|)` und
  `h = 60 · ((g−b)/d mod 6)` falls max = r, `60 · ((b−r)/d + 2)` falls max = g, sonst `60 · ((r−g)/d + 4)`.
  Dann `h`, `s·100`, `l·100` auf ganze Zahlen runden (`Math.round`); ein gerundeter Farbton 360 wird 0.
- HSL-Eingabe → RGB: `C = (1 − |2L − 1|) · S`, `X = C · (1 − |(H/60) mod 2 − 1|)`, `m = L − C/2`
  (H in Grad, S und L als 0…1), Sechstel des Farbkreises wählen, jeden Kanal `(…+m)·255` runden.
  **`hsl` im Ergebnis wird danach aus dem gerundeten RGB neu berechnet** (kann von der Eingabe
  um 1 abweichen – das ist so gewollt).
- Fehler (`throw new Error(text)`): alles, was nicht exakt einer der vier Formen entspricht –
  z. B. leer, `blau`, `#12345`, `#1e90`, `#ggg`, `1e90ff` (ohne `#`), `rgb(256, 0, 0)`,
  `rgb(-1, 0, 0)`, `rgb(1.5, 2, 3)`, `rgb(1, 2)`, `hsl(361, 50%, 50%)`, `hsl(200, 50, 50%)`
  (fehlendes `%`), `hsl(200, 101%, 50%)`. Der Text **enthält die Eingabe** (ohne Randleerzeichen),
  z. B. `Ungültige Farbe: „#12345“ (erlaubt: #rgb, #rrggbb, rgb(…), hsl(…))`.

## `kontrast.js`

Eigenständig: **importiert `farbe.js` NICHT** (eigener kleiner HEX-Leser), damit beide Teile
unabhängig gebaut werden können. Farben nur als HEX (`#rgb` oder `#rrggbb`, Groß/klein egal,
Leerzeichen am Rand egal).

`export function luminanz(hex)` – relative Leuchtdichte nach WCAG 2.x, Zahl 0…1:
je Kanal `c = wert/255`; `c ≤ 0.04045 ? c/12.92 : ((c+0.055)/1.055)^2.4`;
`L = 0.2126·R + 0.7152·G + 0.0722·B`. (`#ffffff` → 1, `#000000` → 0.)

`export function kontrast(text, hintergrund)` – Ergebnis:

```js
{ verhaeltnis: 4.54, anzeige: "4.54:1",
  aaNormal: true, aaGross: true, aaaNormal: false, aaaGross: true }
```

- `q = (L_hell + 0.05) / (L_dunkel + 0.05)` – die hellere Farbe steht oben, die Reihenfolge der
  Argumente ist also egal.
- `verhaeltnis`: `Math.round(q · 100) / 100` (Zahl). `anzeige`: dieselbe Zahl als Text ohne
  überflüssige Nullen + `:1`: `"21:1"`, `"4.5:1"`, `"4.54:1"`, `"1:1"`.
- Stufen mit dem **ungerundeten** `q`: `aaNormal` = q ≥ 4.5, `aaGross` = q ≥ 3,
  `aaaNormal` = q ≥ 7, `aaaGross` = q ≥ 4.5.
- Fehler (`throw new Error(text)`): ungültige Farbe (auch `rgb(…)`, `blau`, `#12345`); der Text
  enthält die ungültige Eingabe (ohne Randleerzeichen). Gilt auch für `luminanz`.

## Die Webseite (Abschnitt Oberfläche)

`index.html` lädt `ui.js` als Modul; `ui.js` benutzt `./farbe.js` und `./kontrast.js`.
Relative Pfade, kein CDN, keine `alert()`, keine JavaScript-Fehler. Eingabefelder sind
`<input type="text">` (nicht `type="color"` – dort ginge `#1e9` oder `rgb(…)` nicht).

| Element | Bedeutung |
|---|---|
| `input#farbe` + `button#umrechnen` | Werkzeug 1: `umrechnen(wert)` |
| `#hex`, `#rgb`, `#hsl` | die Felder `hex`, `rgb`, `hsl` als Text; bei Fehler leer |
| `#vorschau` | Fläche, deren `style.backgroundColor` = `hex` des Ergebnisses |
| `#fehler-farbe` | Fehlermeldung (`error.message`) von Werkzeug 1; bei Erfolg leer |
| `input#text-farbe`, `input#hintergrund-farbe` + `button#pruefen` | Werkzeug 2: `kontrast(text, hintergrund)` |
| `#verhaeltnis` | `anzeige`, z. B. `21:1`; bei Fehler leer |
| `#aa-normal`, `#aa-gross`, `#aaa-normal`, `#aaa-gross` | `ja` / `nein`; bei Fehler leer |
| `#kontrast-vorschau` | Beispieltext: `style.color` = Textfarbe, `style.backgroundColor` = Hintergrund |
| `#fehler-kontrast` | Fehlermeldung von Werkzeug 2; bei Erfolg leer |

Die beiden Werkzeuge stören sich nicht: ein Fehler in einem lässt die Fehlerzeile des anderen leer.

## Fallen

- AA/AAA **nie** mit dem gerundeten Wert prüfen: `q = 4.497` zeigt `4.5:1`, ist aber NICHT AA.
- Anzeige: nicht `toFixed(2)` direkt (ergibt `21.00`), sondern `String(Math.round(q*100)/100)`.
- Farbton: `(g−b)/d` kann negativ sein – JavaScripts `%` liefert dann einen negativen Rest
  (`((x % 6) + 6) % 6`). Gerundeter Farbton 360 → 0 (z. B. `rgb(255, 0, 2)` → `hsl(0, 100%, 50%)`).
- Graue Farben (`d = 0`): `h = 0`, `s = 0` – sonst Division durch 0 (`NaN`).
- Regulärer Ausdruck mit `^…$` verankern, sonst gilt `#1e90ff0` oder `rgb(1, 2, 3, 4)` als gültig.
- `Number("")` ist 0 und `parseInt("1.5")` ist 1 – Zahlen mit `/^\d+$/` prüfen.
- WCAG 2.x schreibt teils `0.03928` statt `0.04045`; bei 8-Bit-Farben ist das Ergebnis gleich.
