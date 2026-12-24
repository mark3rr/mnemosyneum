<!--
  rezepte.md -- Benutzerdoku „Rezepte" (ADR-0206).
  Spiegel: docs/en/wiki/02-dienste/rezepte.md (check-uebersetzungen.py).
  Bausteine: scripts/jobs/rezept_manager.py, job_api.py (/v1/rezept),
  services/system/mnemo-tools/dashboard/rezepte.html, Telegram-Brücke (ADR-0187).
-->
# Rezepte

Schick einen **Link zu einem Rezept** — Mnemosyneum liest das Rezept aus und legt
es als **Notiz im Ordner „Rezepte"** ab: in **Apple Notizen** (synct aufs iPhone)
und in einer **Server-Sammlung** im Dashboard.

> Nur öffentliche Links. Deine Daten bleiben lokal.

## So schickst du ein Rezept

- **Über das Dashboard:** Kachel **„Rezepte"** öffnen (Verwalter-Schlüssel),
  Link einfügen, **Rezept speichern**. Es erscheint sofort in der Sammlung; du
  kannst es öffnen oder löschen.
- **Über Telegram:** Schick den Link einfach an den Mnemosyneum-Bot. Er antwortet
  mit „Rezept gespeichert: …". Es gelten dieselben freigeschalteten Chats wie
  beim Morgenbriefing (Allow-Liste des Bots).

## Was gespeichert wird

Mnemosyneum erkennt strukturierte Rezeptdaten (schema.org) und übernimmt
**Titel, Zutaten, Zubereitung, Portionen und Zeit**. Findet die Seite keine
Rezeptdaten, werden **Titel und ein Kurzauszug** samt Link gespeichert — du
verlierst nichts.

## In Apple Notizen

Jedes Rezept wird zusätzlich als Notiz im Ordner **„Rezepte"** in Apple Notizen
angelegt (über den Mac-Agenten). Dafür muss der Mac laufen und das
Notizen-Werkzeug eingerichtet sein; bis dahin liegt das Rezept in der
Server-Sammlung bereit und wird nachgetragen, sobald der Mac es verarbeitet.

## Erfolgskontrolle

Nach dem Speichern steht das Rezept in der Dashboard-Sammlung und — sobald der
Mac es verarbeitet hat — in Apple Notizen, Ordner „Rezepte".

## Fehlerbehebung

- **„Nur öffentliche Links":** interne Adressen (Heimnetz, `.fritz.box`) sind aus
  Sicherheitsgründen gesperrt.
- **Kein Rezept erkannt:** die Seite liefert keine schema.org-Daten — der Link
  wird trotzdem mit Titel und Auszug gespeichert.
- **Nicht in Apple Notizen:** der Mac war offline oder das Notizen-Werkzeug ist
  noch nicht eingerichtet; die Server-Sammlung hat das Rezept dennoch.
