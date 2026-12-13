# Abnahme „subnetz“ – Vertrag

Statische Webseite: eine IPv4- oder IPv6-Adresse mit Präfix eingeben, Netzdaten sehen,
ein IPv4-Netz in kleinere Netze aufteilen. Alles im Browser, kein Server, keine Bibliothek
nötig (BigInt für IPv6). Geprüft wird gegen Pythons `ipaddress` als Orakel, mit
Zufallswerten je Lauf:

    node --test abnahme/abnahme.test.mjs        (Arbeitsverzeichnis = Projektordner)

## `ipv4.js`

`export function analysiere(eingabe)` – synchron. `eingabe` ist `"a.b.c.d/n"` (n = 0…32)
oder `"a.b.c.d m.m.m.m"` (Adresse, Leerzeichen, Punktmaske). Leerzeichen am Rand egal.
Ergebnis:

```js
{ adresse: "192.168.1.10", praefix: 24, maske: "255.255.255.0", wildcard: "0.0.0.255",
  netz: "192.168.1.0", broadcast: "192.168.1.255",
  erster: "192.168.1.1", letzter: "192.168.1.254", hosts: 254,
  privat: true }
```

- `hosts`: nutzbare Adressen = Gesamtzahl − 2; bei /31 = 2, bei /32 = 1.
- `erster`/`letzter`: Netz+1 / Broadcast−1; bei /31 Netz und Broadcast; bei /32 die Adresse.
- `privat`: `true` nur in 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 (RFC 1918).
- Fehler (`throw new Error(text)`): ungültige Adresse (Text enthält die Eingabe-Adresse),
  Präfix außerhalb 0…32 (Text enthält die Zahl), ungültige Maske (Text enthält die Maske,
  z. B. `255.0.255.0` ist keine gültige Maske).

`export function teile(eingabe, neuesPraefix)` – Liste der Teilnetze in aufsteigender
Reihenfolge: `[{ netz: "10.0.0.0", praefix: 26, broadcast: "10.0.0.63" }, …]`.
Fehler: `neuesPraefix` kleiner als das Präfix der Eingabe oder größer 32 (Text enthält die
Zahl); mehr als 1024 Teilnetze (Text enthält `1024`).

## `ipv6.js`

`export function analysiere6(eingabe)` – `"<adresse>/n"` (n = 0…128), Adresse in jeder
gültigen Schreibweise (`::`, führende Nullen, Großbuchstaben). Ergebnis, alle Adressen in
der **kurzen Form nach RFC 5952** (Kleinbuchstaben, keine führenden Nullen, die längste
Folge von mindestens zwei Null-Blöcken als `::`, bei Gleichstand die erste):

```js
{ adresse: "2001:db8::1", praefix: 64, netz: "2001:db8::", erster: "2001:db8::",
  letzter: "2001:db8::ffff:ffff:ffff:ffff", anzahl: "18446744073709551616" }
```

- `anzahl`: Zahl der Adressen als Dezimal-String (2^(128−n)).
- `erster` = `netz`, `letzter` = höchste Adresse im Netz.
- Fehler: ungültige Adresse (Text enthält sie), Präfix außerhalb 0…128 (Text enthält die Zahl).

## Die Webseite (Abschnitt Oberfläche)

`index.html` lädt `ui.js` als Modul; `ui.js` benutzt `./ipv4.js` und `./ipv6.js`.
Relative Pfade, kein CDN, keine `alert()`, keine JavaScript-Fehler.

| Element | Bedeutung |
|---|---|
| `input#eingabe` | IPv4 (`/n` oder Punktmaske) oder IPv6 mit `/n` |
| `button#berechnen` | Enthält die Eingabe `:` → IPv6, sonst IPv4. Füllt die Felder unten, Fehler → `#fehler` |
| `#netz`, `#erster`, `#letzter` | Werte aus `analysiere`/`analysiere6` (Text) |
| `#hosts` | IPv4: `hosts` als Zahl; IPv6: `anzahl` |
| `#maske`, `#wildcard`, `#broadcast`, `#privat` | nur IPv4 (`#privat`: `ja`/`nein`); bei IPv6 jeweils `–` |
| `input#teilen-praefix` + `button#teilen` | IPv4 aufteilen mit `teile`; je Teilnetz ein Element `.subnetz` mit dem Text `netz/praefix`, z. B. `10.0.0.64/26`; vorherige Liste wird ersetzt |
| `#fehler` | Fehlermeldung als Text; bei Erfolg leer |

## Fallen

- IPv4-Rechnung mit `>>> 0`, sonst werden Werte ab 128.0.0.0 negativ.
- `/0` ist gültig (Maske `0.0.0.0`); Verschieben um 32 Bit ist in JavaScript ein No-op.
- IPv6 mit `BigInt`; `::` steht für einen oder mehrere Null-Blöcke.
