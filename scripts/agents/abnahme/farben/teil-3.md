# Teil 3 von 3: die Webseite (`index.html`, `ui.js`, `style.css`)

`farbe.js` und `kontrast.js` sind fertig – nicht ändern. Lies in `abnahme/VERTRAG.md` den
Abschnitt „Die Webseite“ (alle IDs) und die Fälle „Oberfläche:“.

ZIEL:

    node --experimental-global-webcrypto --test --test-name-pattern="^Oberfläche:" abnahme/abnahme.test.mjs

- `index.html`: zwei Karten „Farbwerte umrechnen“ und „Kontrast prüfen“ mit allen Elementen aus
  dem Vertrag (Eingaben `type="text"`, Platzhalter z. B. `#1e90ff`, `rgb(30, 144, 255)`),
  `<script type="module" src="./ui.js">`, `<meta name="viewport" content="width=device-width, initial-scale=1">`.
- `ui.js`: `import { umrechnen } from "./farbe.js"` und `import { kontrast } from "./kontrast.js"`.
  „Umrechnen“: `try` → `#hex`/`#rgb`/`#hsl` füllen, `#vorschau.style.backgroundColor = e.hex`,
  `#fehler-farbe` leeren; `catch (err)` → `#fehler-farbe` = `err.message`, die drei Werte leeren.
  „Prüfen“: genauso mit `#verhaeltnis`, den vier Stufen (`ja`/`nein`), `#kontrast-vorschau`
  (`style.color` = Textfarbe, `style.backgroundColor` = Hintergrund, Feldwerte getrimmt) und
  `#fehler-kontrast`. Jedes Werkzeug fasst nur seine eigene Fehlerzeile an. Kein `alert()`.
- `style.css` im Mnemosyneum-Stil: Hintergrund `#060912`, Karten `rgba(16,24,44,.72)` mit
  Linie `rgba(120,160,255,.18)` und Radius 14px, Text `#e6ecff`, gedämpft `#8593b8`, Akzent
  `#48e0ff`, Violett `#9b7bff`, Fehler `#fb7185`; Werte in Monospace; Überschrift mit
  Farbverlauf; Ergebnisse als zweispaltiges Raster (Bezeichnung / Wert), unter 600px untereinander;
  `#vorschau` als sichtbare Fläche (z. B. 100% × 64px, Radius 10px).
