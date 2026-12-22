<!--
  workflow.md -- Benutzerdoku „Workflows / Rezepte" (ADR-0198).
  Spiegelbild: docs/en/wiki/02-dienste/workflow.md (Prüfskript check-uebersetzungen.py).
  Zielgruppe: Nutzer des Dashboards. Technik steht in der SKIZZE und ADR-0198.
-->
# Workflows (Rezepte)

Ein **Workflow** ist ein benanntes **Rezept**: eine kurze Folge sicherer
Schritte, die nacheinander laufen. Jeder Schritt gibt Text aus, den der nächste
weiterverwenden kann. So lassen sich wiederkehrende Abläufe einmal festlegen und
immer gleich ausführen – von Hand oder nach Zeitplan.

## Kachel „Workflows"

Im Dashboard öffnet die Kachel **Workflows** die Übersicht. Einmal den
Verwalter-Schlüssel (Job-API) eingeben und **Laden**. Für jedes Rezept gibt es
eine Karte mit:

- **Titel und Schritten** (als Chips). Ein Rezept, das etwas im Haus steuern
  darf, trägt die Markierung **steuert**.
- **Ausführen (Vorschau)** – Trockenlauf: zeigt, was jeder Schritt liefert und
  was gesendet *würde*, ohne wirklich zu senden.
- **Jetzt senden** – führt das Rezept echt aus (Benachrichtigungen gehen raus).
- **planen** – Haken setzen und Uhrzeit wählen: Das Rezept läuft dann einmal
  täglich automatisch zur gewählten Zeit.

## Schritte

Erlaubt sind nur sichere, freigegebene Schritt-Typen:

- **liste** – Inhalt einer Erinnerungsliste (z. B. „Einkaufen").
- **web_suchen** – Websuche (lokale Suche, ohne Fremdkonten).
- **wissen_fragen** – Frage an die eigene Wissensbasis.
- **termine** – Termine aus dem Kalender.
- **agent** – ein lokales Sprachmodell fasst zusammen, formuliert oder plant
  (der eigentliche Mehrwert gegenüber starren Abläufen).
- **benachrichtigen** – Nachricht per Push oder Telegram. Im Trockenlauf wird
  nichts gesendet.
- **haussteuerung** – ruft eine Aktion in der Haussteuerung auf. Läuft **nur**,
  wenn das Rezept ausdrücklich steuern darf; sonst bleibt der Schritt gesperrt.

Werte aus früheren Schritten setzt man mit `{schritt-id}` ein, Parameter mit
`{name}`. Eigene Rezepte liegen als JSON unter `config/mnemo/workflows/` und
bleiben privat (nicht in Git).

## Auf der Kommandozeile

```
mnemo workflow list                 # Rezepte anzeigen
mnemo workflow show <name>          # ein Rezept ansehen
mnemo workflow run <name>           # Trockenlauf (Vorschau)
mnemo workflow run <name> --senden  # echt ausführen
mnemo workflow enable <name> --zeit 07:00   # täglich um 07:00
mnemo workflow disable <name>
```

Ein Zeitgeber prüft alle zehn Minuten, ob ein geplantes Rezept fällig ist, und
holt verpasste Läufe nach. Ist nichts geplant, passiert nichts.
