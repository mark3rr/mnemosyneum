# Teil 2 von 3: `ipv6.js`

Lies ZUERST `abnahme/VERTRAG.md` (Abschnitt `ipv6.js`) und die Fälle „IPv6:“ in
`abnahme/abnahme.test.mjs`. `ipv4.js` ist fertig – nicht ändern.

ZIEL: neue Datei `ipv6.js` mit `analysiere6(eingabe)`:

    node --test --test-name-pattern="IPv6" abnahme/abnahme.test.mjs

Vorgehen:
1. Adresse → `BigInt`: `::` höchstens einmal, auf 8 Blöcke à 1–4 Hex-Ziffern auffüllen;
   sonst Error mit der Adresse.
2. `BigInt` → kurze Form nach RFC 5952 (Kleinbuchstaben, keine führenden Nullen, längste
   Folge von mindestens ZWEI Null-Blöcken als `::`, bei Gleichstand die erste).
   Vergleich: `python3 -c 'import ipaddress;print(ipaddress.ip_address("2001:0DB8:0:0:1:0:0:1").compressed)'`.
3. Netz = Adresse UND Maske, letzte = Netz ODER (2^(128−n) − 1), anzahl als String.
