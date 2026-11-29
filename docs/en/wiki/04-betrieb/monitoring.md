# Monitoring

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/monitoring.md)

**Not implemented as a separate service.** This article documents the current
state – no Grafana/Prometheus installation or similar.

---

## Goal

After this article you know how the system state is actually checked today, even
without a dedicated monitoring dashboard.

---

## Requirements

Access to the server.

---

## How the system state is checked today

The **dashboard** (start page, `https://<server-ip>:1443/` or
`https://mnemo-start.local`) shows live every 2 seconds: CPU/GPU/RAM/video memory
with temperatures, a history of the last 3 minutes, disk usage, the number of
healthy containers, loaded AI models, running knowledge pipelines and the iCloud
status. It's not long-term monitoring (no Grafana, no Prometheus). In addition:

1. **Docker health checks** – `docker ps` shows `healthy`/`unhealthy` per
   container where a health check is defined (most, but not all services have
   one).
2. **Logs** – `docker logs <container-name>` per service.
3. **Systemd timer status** – `systemctl list-timers` for the background tasks
   (snapshots, TLS warm-up).
4. **Manual spot checks** – check all HTTPS endpoints with `curl`; after a reboot
   `sudo scripts/post-reboot-check.sh` does this automatically.

---

## Common problems

Not applicable – there's no service that could fail.

---

## Undo

Not applicable.

---

## Service reference

### Purpose (not implemented)

Central, automated monitoring of system state, resource usage and availability
over time – currently not available.

### Architecture, fact sheet, backup, users, proxy, dependencies, updates

Not applicable – no running service.

### Troubleshooting

See "How the system state is checked today" above.

### Known limitations

No long-term monitoring (history over days/weeks) – the dashboard only shows the
last minutes. Notifications exist only for specific cases: push notifications for
failed jobs and backups (see [Mnemosyneum app](../00-einstieg/mnemosyneum-app.md))
and self-defined [alarms](alarme.md). A failed service without such a rule is only
noticed when someone checks or uses it.

---

## Further reading

- [Alarms](alarme.md) – watch conditions and notify via push
- [Updates](updates.md) – reboot with automatic check
