# Teil 2 von 3: `kontrast.js`

Lies ZUERST `abnahme/VERTRAG.md` (Abschnitt `kontrast.js`, Fallen) und die Fälle „Kontrast:“ in
`abnahme/abnahme.test.mjs` (Orakel: `kanal`, `lum`, `kontrast`). `farbe.js` gehört zu einem
anderen Teil – NICHT importieren, nicht anlegen, nicht ändern.

ZIEL: neue Datei `kontrast.js` mit `luminanz(hex)` und `kontrast(text, hintergrund)`:

    node --experimental-global-webcrypto --test --test-name-pattern="^Kontrast:" abnahme/abnahme.test.mjs

Vorgehen in kleinen Schritten, nach jedem testen:
1. Eigener HEX-Leser: `trim()`, verankert `^#([0-9a-f]{3}|[0-9a-f]{6})$` (Flag `i`), kurz → Ziffern
   verdoppeln; sonst `throw new Error(…)` mit der getrimmten Eingabe im Text.
2. `luminanz`: Kanal-Formel aus dem Vertrag (`Math.pow(…, 2.4)`), gewichtete Summe.
3. `kontrast`: helle/dunkle Leuchtdichte mit `Math.max`/`Math.min`, `q` ausrechnen.
4. `verhaeltnis = Math.round(q * 100) / 100`, `anzeige = String(verhaeltnis) + ":1"`.
5. Die vier Stufen mit dem UNGERUNDETEN `q` (≥ 4.5 / ≥ 3 / ≥ 7 / ≥ 4.5).
   Gegenprobe: `kontrast("#ffffff", "#000000").anzeige` muss `"21:1"` sein.
