# Teil 3 von 3: die Webseite (`index.html`, `ui.js`, `style.css`)

`ipv4.js` und `ipv6.js` sind fertig – nicht ändern. Lies in `abnahme/VERTRAG.md` den
Abschnitt „Die Webseite“ (alle IDs) und die Fälle „Oberfläche:“.

ZIEL:

    node --test --test-name-pattern="Oberfläche" abnahme/abnahme.test.mjs

- `index.html` mit allen Elementen aus dem Vertrag und `<script type="module" src="./ui.js">`,
  `<meta name="viewport" content="width=device-width, initial-scale=1">`.
- `ui.js`: „Berechnen“ (Eingabe enthält `:` → `analysiere6`, sonst `analysiere`), Felder
  füllen (IPv6: `#maske`, `#wildcard`, `#broadcast`, `#privat` = `–`), Fehler als
  `error.message` in `#fehler`, sonst `#fehler` leeren. „Teilen“: Liste `.subnetz` ersetzen.
- `style.css` im Mnemosyneum-Stil: Hintergrund `#060912`, Karten `rgba(16,24,44,.72)` mit
  Linie `rgba(120,160,255,.18)` und Radius 14px, Text `#e6ecff`, gedämpft `#8593b8`, Akzent
  `#48e0ff`, Violett `#9b7bff`, Fehler `#fb7185`; Werte in Monospace; Überschrift mit
  Farbverlauf; Ergebnisse als zweispaltiges Raster (Bezeichnung / Wert), unter 600px untereinander.
