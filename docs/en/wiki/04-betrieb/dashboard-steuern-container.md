# Dashboard: controls & container overview

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/dashboard-steuern-container.md)

Two built-in pages on the dashboard (Caddy `file_server`, folder
`services/system/mnemo-tools/dashboard/`), each also available as a tile.

---

## Controls (`/steuern.html`, tile "Steuern")

A watch- and glove-friendly control page with **very large buttons** for on the go
and small screens. It reads the same `dashboard-config.js` as the dashboard and
turns **every tile into a big button** – so it stays in sync automatically, no
double maintenance. The address per button is chosen by access path (relative
`app` path, otherwise `local`/`vpn`/`port`).

---

## Containers (`/container.html`, tile "Container")

Shows **all** containers (including stopped ones) with their status: running ·
running but "unhealthy" · stopped. Refreshes every 8 s.

Data source: `GET /api/stats` → `.containers` from `scripts/jobs/system_stats.py`
(`_containers()`, `docker ps -a`). No API key (the same public live values as the
dashboard, no secrets). `total`/`healthy` refer to the running containers,
`gesamt` to all; each item has a `running` flag.

---

## Further reading

- [Custom dashboard tiles](eigene-dashboard-kacheln.md)
- [Voice PE with the wake word "Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)
