# Teil 1 von 3: `ipv4.js`

Lies ZUERST `abnahme/VERTRAG.md` (Abschnitt `ipv4.js`, Fallen) und die Fälle „IPv4:“ in
`abnahme/abnahme.test.mjs` – dort steht auch das Python-Orakel, das die Sollwerte rechnet.

ZIEL: neue Datei `ipv4.js` mit `analysiere(eingabe)` und `teile(eingabe, neuesPraefix)`:

    node --test --test-name-pattern="IPv4" abnahme/abnahme.test.mjs

Vorgehen in kleinen Schritten, nach jedem testen:
1. Hilfsfunktionen: Adresse → Zahl (jede Zahl 0…255 prüfen), Zahl → Adresse, Präfix → Maske
   (Sonderfall 0), Maske → Präfix (nur zusammenhängende Einsen gültig). Immer `>>> 0`.
2. `analysiere` für `a.b.c.d/n`, dann für `a.b.c.d m.m.m.m`, dann /31 und /32.
3. `teile`. Sollwerte zum Vergleichen: `python3 -c 'import ipaddress;print(list(ipaddress.ip_network("10.0.0.0/24").subnets(new_prefix=26)))'`.
