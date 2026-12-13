# Teil optik: Aussehen im Mnemosyneum-Stil

Die Funktion ist fertig und grün – ändere NUR `style.css` und in `index.html` höchstens
`class`-Attribute, umschließende `<section>`/`<div>` und den `<meta name="viewport">`.
IDs, Namen und Texte der Elemente bleiben unverändert (die Funktionstests prüfen sie weiter).

ZIEL: die Fälle „Optik:“ grün (`abnahme/optik.test.mjs`, feste Regeln):

    node --experimental-global-webcrypto --test --test-name-pattern="^Optik:" abnahme/abnahme.test.mjs

Stil: Hintergrund `#060912`; Abschnitte als Karten (`background: rgba(16,24,44,.72)`,
`border: 1px solid rgba(120,160,255,.18)`, `border-radius: 14px`, `padding: 16px`);
Text `#e6ecff`, gedämpft `#8593b8`; Akzent Cyan `#48e0ff`, Violett `#9b7bff`
(Überschrift mit Farbverlauf und `background-clip: text`, Knöpfe mit Rand/Verlauf in den
Akzentfarben, Radius 8px); Eingabefelder dunkel `#0b1222` mit Linie; Schrift `system-ui,
sans-serif`, Werte in Monospace; Fehler `#fb7185`. Unter 600px alles untereinander, nichts
breiter als der Bildschirm (`max-width: 100%`, `box-sizing: border-box`).
