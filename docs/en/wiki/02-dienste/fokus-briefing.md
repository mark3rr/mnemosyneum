# Focus briefing

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/fokus-briefing.md)

**In short:** Once a day, *one* short message with everything waiting for you —
instead of many separate alerts. It leads with the most important thing, reads in
seconds, and nothing gets lost. **Off** by default.

## Turn it on

1. Copy the template and enable it:

   ```
   cp config/mnemo/briefing.example.json config/mnemo/zugaenge/briefing.json
   chmod 600 config/mnemo/zugaenge/briefing.json
   # in it: "enabled": true
   ```
2. Enable the timer (or on the next `mnemo update`/installer run):
   `sudo systemctl enable --now mnemo-briefing.timer`
3. Done. The briefing arrives daily at **08:00** as a push. Choose other ways under
   [Notifications](mitteilungen.md).

## Adjust

- **Change the time:** `sudo systemctl edit mnemo-briefing.timer` and override
  `OnCalendar` (e.g. `OnCalendar=*-*-* 07:15:00`).
- **Test now:** `sudo systemctl start mnemo-briefing.service` (or
  `python3 scripts/jobs/briefing.py`).

## Good to know

- **Bundled:** one push a day, no constant interruptions; a new briefing replaces
  the old one.
- **Forgiving:** if the server was off at the time, the briefing is delivered on
  the next boot (nothing expires).
- **Needs push:** it uses the existing Web Push (iPhone/Watch, ADR-0105). Without
  push set up nothing breaks — it simply sends nothing.

Design and rationale: ADR-0194.
