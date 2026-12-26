# Gemeinsame Werkzeuge

🇬🇧 [English](../../en/wiki/02-dienste/werkzeuge.md) · 🇩🇪 **Deutsch**

Der Chat kann Werkzeuge benutzen; `mnemo werkzeuge` zeigt die Liste. Lesende Werkzeuge laufen sofort; Werkzeuge, die etwas ändern,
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
- **Verändernd** — läuft **nie auf Zuruf**: Notiz anlegen (nur in den
  Ordnern „Mnemo" und „Rezepte"), iMessage senden, etwas auf die Einkaufsliste setzen. Ein Aufruf legt einen **Vorschlag** an. In der App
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
3. **Veränderndes Werkzeug nutzen:** im Chat auf **+** tippen und das Werkzeug
   **mnemosyneum** einschalten, dann z. B. „Leg eine Notiz an: …". Ohne Angabe
   landet sie im Ordner „Mnemo". Der Chat antwortet, dass der Vorschlag in deiner
   App liegt.
4. **In der App bestätigen:** Nachrichten öffnen, mit Face ID entsperren,
   **Vorschläge** antippen. Dort stehen alle Angaben und der vollständige Text.
   Nach **Ja** meldet die App „Eingereiht"; der Mac führt es aus, sobald er wach
   ist. Vorschläge für die Einkaufsliste stehen unter **Erinnerungen**.

---

## Überprüfung

- `mnemo werkzeuge` listet die Werkzeuge gruppiert und markiert die verändernden.
- Ein Vorschlag erscheint in der App und wird erst nach „Ja" ausgeführt; nach
  „Nein" passiert nichts.

---

## Häufige Probleme

- **Nach „Ja" ist noch keine Notiz da:** „Eingereiht" heißt noch nicht erledigt.
  Wecke den Mac; die Mac-App muss laufen.
- **„Notizen sind nur in diesen Ordnern erlaubt":** Die Mac-App schreibt nur in
  „Mnemo" und „Rezepte". Andere Ordner werden gleich abgelehnt.
- **„Schon beantwortet":** Jeder Vorschlag lässt sich genau einmal beantworten.
- **„Bitte in einer Minute noch einmal versuchen":** zu viele Anfragen in kurzer
  Zeit. Der Vorschlag bleibt offen.
- **Der Chat nutzt das Werkzeug nicht von selbst:** das hängt am Chat-Modell; frag
  es ausdrücklich („Leg eine Notiz an: …").

---

## Was geprüft ist

- **Am iPhone:** Vorschlag anzeigen, Ja, Notiz angelegt (26.12.2026).
- **Nur im Simulator:** Nein, App verlassen und neu entsperren, zu viele Anfragen.
- **Noch nicht geprüft:** iMessage senden und der Aufruf aus dem Chat heraus.

---

## Rückgängig

Einen Vorschlag lehnst du in der App mit **Nein** ab — dann wird er nie
ausgeführt. Bereits ausgeführte Aktionen änderst du dort, wo sie liegen (Apple
Notes, Nachrichten, Einkaufsliste).

---

## Weiterlesen

- [Geteilte Erinnerungen](erinnerungen.md) — das Vorbild „erst nach Ja".
- Entwickler-Hintergrund: ADR-0213 in `docs/DECISIONS.md`.
