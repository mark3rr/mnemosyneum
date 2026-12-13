# Teil 1 von 3: `farbe.js`

Lies ZUERST `abnahme/VERTRAG.md` (Abschnitt `farbe.js`, Fallen) und die Fälle „Umrechnen:“ in
`abnahme/abnahme.test.mjs` – dort steht auch das Python-Orakel (`aus_rgb`, `aus_hsl`), das die
Sollwerte rechnet. `kontrast.js` gehört zu einem anderen Teil – nicht anlegen, nicht ändern.

ZIEL: neue Datei `farbe.js` mit `export function umrechnen(eingabe)`:

    node --experimental-global-webcrypto --test --test-name-pattern="^Umrechnen:" abnahme/abnahme.test.mjs

Vorgehen in kleinen Schritten, nach jedem testen:
1. `eingabe.trim()`, dann drei verankerte reguläre Ausdrücke (Flag `i`): HEX `^#([0-9a-f]{3}|[0-9a-f]{6})$`,
   RGB `^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$`, HSL entsprechend mit `%` direkt hinter s und l.
   Nichts passt oder Zahl außerhalb des Bereichs → `throw new Error(…)` mit der getrimmten Eingabe im Text.
2. HEX → r, g, b (kurz: jede Ziffer verdoppeln).
3. Funktion `hslAusRgb(r, g, b)` nach der Formel im Vertrag; grau (d = 0) gesondert; negativen Rest
   bei `% 6` abfangen; runden mit `Math.round`; Farbton 360 → 0.
4. Funktion `rgbAusHsl(h, s, l)` (h = 360 wie 0), jeden Kanal runden; danach HSL aus diesem RGB neu rechnen.
5. Ergebnis mit genau den neun Feldern bauen; `hex` klein mit `padStart(2, "0")` je Kanal.
   Vergleich: `python3 -c 'import colorsys;print(colorsys.rgb_to_hls(30/255,144/255,255/255))'` (Reihenfolge h, l, s).
