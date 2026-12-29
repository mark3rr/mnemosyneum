# Morgenbriefing

🇬🇧 [English](../../en/wiki/02-dienste/morgenbriefing.md) · 🇩🇪 **Deutsch**

**Kurz:** Jede Person bekommt morgens *eine* kurze Nachricht mit dem, was sie
wissen will — zur gewählten Zeit, über den gewählten Weg. Konfiguriert wird alles
über die Dashboard-Kachel **„Morgenbriefing"**.

## Einrichten

1. Dashboard → Kachel **„Morgenbriefing"** öffnen.
2. Oben den **Verwalter-Schlüssel** (Job-API) eingeben → **Laden**.
3. **+ Person**, dann je Person wählen:
   - **Uhrzeit** und **Aktiv**.
   - **Kanäle:** Push (an alle Geräte) und/oder Telegram (mit `chat_id`).
   - **Inhalte:** Erinnerungslisten und/oder Kalender-Termine.
4. **Speichern**. Mit **Testen** schickst du einer Person sofort ein Briefing.
5. Den Timer aktiviert der Installer, sobald eine Konfig existiert
   (oder: `sudo systemctl enable --now mnemo-morgenbriefing.timer`).

## Gut zu wissen

- **Erinnerungslisten** kommen über den Mac-Agenten, siehe [Erinnerungen](erinnerungen.md). Wählst du hier eine Liste, überträgt der Mac sie ab dem
  Speichern mit. Steht im Briefing „noch nicht vom Mac übertragen“, war der Mac seitdem nicht an. Fälligkeiten werden nicht
  mitgeschickt.
- **Termine** nennen den Tag: „Heute 20:30“, „Morgen 05:00“.
- **Gebündelt & einmal am Tag:** Pro Person kommt das Briefing einmal täglich zur
  eingestellten Zeit. Verpasst (Server war aus)? Wird beim nächsten Start
  nachgeholt.
- **Mehrere Personen:** beliebig viele, jede mit eigener Zeit, eigenen Kanälen und
  Inhalten.
- **Telegram** braucht den Bot (Wiki „Telegram") und die `chat_id` der Person.
  **Push** nutzt den vorhandenen Web-Push (iPhone/Watch).
  - **Volltext lesen:** Sobald du die Web-App nach einem Briefing siehst, zeigt sie oben
    eine Karte „… – Tippen zum Lesen“; ein Tipp öffnet den ganzen Text (Seite
    `nachricht.html`, der Text bleibt auf dem Gerät). Das hängt bewusst nicht am Antippen
    der iOS-Mitteilung -- iOS meldet dieses Antippen der Web-App oft nicht. Die Karte
    erscheint einmal pro Briefing und höchstens 12 Stunden lang.
  - **Nach einem Update der Web-App** (neue `sw.js`) **Safari ganz schließen** (in der
    App-Übersicht wegwischen), nicht nur die Web-App: Web-App vom Home-Bildschirm und
    Safari teilen sich den Hintergrunddienst, er wird erst danach neu geladen.
  - **Klappt etwas nicht:** `push-diagnose.html` zeigt, was das Gerät bei den letzten
    Mitteilungen aufgezeichnet hat (empfangen, abgelegt, Karte gezeigt und warum) -- ohne
    Inhalte, nur lokal.
- **iMessage** geht über den Mac: Der Server reiht einen Auftrag für die Mac-App ein,
  die das Briefing über „Nachrichten“ sendet (Ziel: Telefonnummer oder Apple-ID-E-Mail).
  **Der Mac sendet nur an Empfänger, die in der Mac-App freigegeben sind**
  (Einstellungen → iMessage, einer pro Zeile); andere Aufträge lehnt er ab, eine leere
  Liste sendet nichts. Empfänger lassen sich dort auch **aus den Kontakten** übernehmen (Name
  suchen, „Freigeben“) und „Meine Nummer“ zeigt die eigene Karte -- die Kontakte werden
  nur auf dem Mac gelesen und **nie an den Server geschickt**. Beim ersten Versand fragt macOS, ob Mnemosyneum „Nachrichten“
  steuern darf -- das bestätigst du selbst. Ist der Mac aus, wartet der Auftrag.
  **Stand 22.12.2026:** Mac-App gebaut, Freigabeprüfung getestet; ein echter Versand
  ist **noch nicht getestet**.
- **WhatsApp** ist vorgesehen, aber **noch nicht verfügbar** (braucht eine
  Geräte-Brücke); das System meldet dann „noch nicht verfügbar".
- **Privat bleibt privat:** Es geht nur an die Kanäle/Personen, die du einträgst.

Technik und Entscheidung: ADR-0197. Verwandt: Fokus-Briefing (ADR-0194).
