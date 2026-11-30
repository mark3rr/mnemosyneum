# Dashboard: container overview and language

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/dashboard-steuern-container.md)

A built-in page on the dashboard (Caddy `file_server`, folder
`services/system/mnemo-tools/dashboard/`), also available as a tile. The former
"Steuern" page (big buttons) was removed on 2026-11-30 -- it added nothing over
the dashboard and the app.

---

## Containers (`/container.html`, tile "Container")

Shows **all** containers (including stopped ones) with their status: running ·
running but "unhealthy" · stopped. Refreshes every 8 s.

Data source: `GET /api/stats` → `.containers` from `scripts/jobs/system_stats.py`
(`_containers()`, `docker ps -a`). No API key (the same public live values as the
dashboard, no secrets). `total`/`healthy` refer to the running containers,
`gesamt` to all; each item has a `running` flag.

---

## Language: German or English

The dashboard and the app tab bar are available in German and English. Without
a choice of your own, the language follows the browser or iPhone (German ->
German, everything else -> English). To switch: in the tab bar at the bottom
tap **More** -> **Deutsch** or **English**. The choice applies to this device
and is remembered. Pages that don't have English texts yet stay German for
now. Your own tiles can bring `name_en`/`description_en` (see
[Custom dashboard tiles](eigene-dashboard-kacheln.md)).

## Further reading

- [Custom dashboard tiles](eigene-dashboard-kacheln.md)
- [Voice PE with the wake word "Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)
