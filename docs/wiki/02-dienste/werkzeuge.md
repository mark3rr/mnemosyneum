# Gemeinsame Werkzeuge

🇬🇧 [English](../../en/wiki/02-dienste/werkzeuge.md) · 🇩🇪 **Deutsch**

Chat, Sprache/Terminal und der Befehl `mnemo` greifen auf **dieselbe**
Werkzeugliste zu. Lesende Werkzeuge laufen sofort; Werkzeuge, die etwas ändern,
werden erst nach einer **Bestätigung in der App** ausgeführt.

---

## Ziel

Nach diesem Artikel weißt du, welche Werkzeuge es gibt, welche sofort laufen und
welche du in der App bestätigst, bevor etwas passiert.

---

## Voraussetzungen

- Die Job-API läuft (sie führt die Liste und die Bestätigungen).
- Für die verändernden Werkzeuge: die iPhone-App (bestätigt mit Face ID / Touch ID).

---

## Zwei Arten von Werkzeugen

- **Nur lesend** — läuft sofort, ändert nichts: Wissensbasis fragen, im Web
  suchen, Webseite lesen, Systemzustand, Rezepte durchsuchen, Einkaufsliste lesen.
- **Verändernd** — läuft **nie auf Zuruf**: Notiz anlegen, iMessage senden, etwas
  auf die Einkaufsliste setzen. Ein Aufruf legt einen **Vorschlag** an. In der App
  siehst du den Vorschlag und tippst **Ja** oder **Nein**. Erst nach „Ja"
  passiert wirklich etwas.

Das ist bewusst so: Chat und Terminal dürfen etwas **vorschlagen**, anwenden darf
nur ein Verwalter in der App. Ein verlorenes Terminal kann deshalb höchstens einen
Vorschlag hinterlassen, den du ablehnst — es kann nie selbst bestätigen.

---

## Schritt-für-Schritt-Anleitung

1. **Liste ansehen:** im Terminal `mnemo werkzeuge` — sie zeigt je Werkzeug, ob
   es nur liest oder in der App bestätigt wird.
2. **Lesendes Werkzeug nutzen:** einfach im Chat fragen oder am Terminal sprechen
   — die Antwort kommt sofort.
3. **Veränderndes Werkzeug nutzen:** z. B. im Chat „Notier dir …" sagen. Der Chat
   antwortet, dass der Vorschlag in deiner App liegt.
4. **In der App bestätigen:** öffne die App, tippe beim Vorschlag auf **Ja** —
   jetzt wird die Notiz angelegt bzw. die Nachricht gesendet.

---

## Überprüfung

- `mnemo werkzeuge` listet die Werkzeuge gruppiert und markiert die verändernden.
- Ein Vorschlag erscheint in der App und wird erst nach „Ja" ausgeführt; nach
  „Nein" passiert nichts.

---

## Häufige Probleme

- **„Als Vorschlag in deine App gelegt", aber nichts in der App:** die
  App-Oberfläche für allgemeine Vorschläge wird noch ergänzt. Bis dahin wartet der
  Vorschlag; Einkaufslisten-Vorschläge erscheinen schon jetzt wie gewohnt.
- **Der Chat nutzt das Werkzeug nicht von selbst:** das hängt am Chat-Modell; frag
  es ausdrücklich („Leg eine Notiz an: …").

---

## Rückgängig

Einen Vorschlag lehnst du in der App mit **Nein** ab — dann wird er nie
ausgeführt. Bereits ausgeführte Aktionen änderst du dort, wo sie liegen (Apple
Notes, Nachrichten, Einkaufsliste).

---

## Weiterlesen

- [Geteilte Erinnerungen](erinnerungen.md) — das Vorbild „erst nach Ja".
- Entwickler-Hintergrund: ADR-0213 in `docs/DECISIONS.md`.
