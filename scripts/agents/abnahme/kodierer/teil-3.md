# Teil 3 von 3: die Webseite (`index.html`, `ui.js`, `style.css`)

`kodierer.js` ist fertig – nicht ändern. Lies in `abnahme/VERTRAG.md` den Abschnitt
„Die Webseite“ (alle IDs) und die Fälle „Oberfläche:“.

ZIEL:

    node --experimental-global-webcrypto --test --test-name-pattern="^Oberfläche:" abnahme/abnahme.test.mjs

- `index.html` (`<meta charset="utf-8">`, `<meta name="viewport" content="width=device-width,
  initial-scale=1">`) mit `textarea#eingabe`, `select#verfahren` (Optionen `base64`,
  `base64url`, `hex`, `url`), `button#kodieren`, `button#dekodieren`,
  `textarea#ausgabe` (`readonly`), `#fehler`, und `<script type="module" src="./ui.js">`.
- `ui.js`: `import { kodiere, dekodiere } from "./kodierer.js"`. Eine Funktion
  `ausfuehren(fn)` für beide Knöpfe: `try` → `ausgabe.value = fn(verfahren.value,
  eingabe.value)`, `fehler.textContent = ""`; `catch (e)` → `ausgabe.value = ""`,
  `fehler.textContent = e.message`. Eingabe NICHT trimmen und nicht verändern.
- `style.css` im Mnemosyneum-Stil: Hintergrund `#060912`, Karten `rgba(16,24,44,.72)` mit
  Linie `rgba(120,160,255,.18)` und Radius 14px, Text `#e6ecff`, gedämpft `#8593b8`, Akzent
  `#48e0ff`, Violett `#9b7bff`, Fehler `#fb7185`; Textfelder in Monospace, volle Breite;
  Überschrift mit Farbverlauf; Knöpfe nebeneinander, unter 600px untereinander.

Fallen: keine `alert()`, keine JavaScript-Fehler in der Konsole; `#ausgabe` ist eine
`textarea` – das Ergebnis gehört in `.value`, nicht in `textContent`.
