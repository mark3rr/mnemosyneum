# Fokus-Briefing

🇬🇧 [English](../../en/wiki/02-dienste/fokus-briefing.md) · 🇩🇪 **Deutsch**

**Kurz:** Einmal am Tag *eine* kurze Nachricht mit allem, was auf dich wartet —
statt vieler einzelner Hinweise. Führt mit dem Wichtigsten, ist in Sekunden
gelesen, und nichts geht verloren. Standardmäßig **aus**.

## Einschalten

1. Vorlage kopieren und einschalten:

   ```
   cp config/mnemo/briefing.example.json config/mnemo/zugaenge/briefing.json
   chmod 600 config/mnemo/zugaenge/briefing.json
   # darin: "enabled": true
   ```
2. Timer aktivieren (oder beim nächsten `mnemo update`/Installer-Lauf):
   `sudo systemctl enable --now mnemo-briefing.timer`
3. Fertig. Das Briefing kommt täglich um **08:00** als Push. Andere Wege wählst du unter
   [Mitteilungen](mitteilungen.md).

## Anpassen

- **Uhrzeit ändern:** `sudo systemctl edit mnemo-briefing.timer` und `OnCalendar`
  überschreiben (z. B. `OnCalendar=*-*-* 07:15:00`).
- **Sofort testen:** `sudo systemctl start mnemo-briefing.service` (oder
  `python3 scripts/jobs/briefing.py`).

## Gut zu wissen

- **Gebündelt:** ein Push pro Tag, kein Dauerfeuer; ein neues Briefing ersetzt
  das alte.
- **Vergebend:** War der Server zur Zeit aus, kommt das Briefing beim nächsten
  Start nach (nichts verfällt).
- **Push nötig:** Es nutzt den vorhandenen Web-Push (iPhone/Watch, ADR-0105). Ohne
  eingerichteten Push passiert nichts Schlimmes — es sendet dann einfach nichts.

Technik und Entscheidung: ADR-0194.
