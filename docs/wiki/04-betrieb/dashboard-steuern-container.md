# Dashboard: Steuern & Container-Übersicht

Zwei eingebaute Seiten auf dem Dashboard (Caddy `file_server`, Ordner
`services/system/mnemo-tools/dashboard/`), jeweils auch als Kachel.

---

## Steuern (`/steuern.html`, Kachel „Steuern" 🎛️)

Watch-/handschuhfreundliche Bedienseite mit **sehr großen Knöpfen** für
unterwegs und kleine Bildschirme. Sie liest dieselbe `dashboard-config.js` wie
das Dashboard und macht aus **jeder Kachel einen großen Knopf** — bleibt also
automatisch synchron, keine doppelte Pflege. Die Adresse pro Knopf wird nach
Zugangsweg gewählt (relativer `app`-Pfad, sonst `local`/`vpn`/`port`).

---

## Container (`/container.html`, Kachel „Container" 📦)

Zeigt **alle** Container (auch gestoppte) mit Lauf-Status:
🟢 läuft · 🟡 läuft, aber „unhealthy" · 🔴 gestoppt. Aktualisiert sich alle 8 s.

Datenquelle: `GET /api/stats` → `.containers` aus
`scripts/jobs/system_stats.py` (`_containers()`, `docker ps -a`). Kein
API-Schlüssel (gleiche öffentliche Live-Werte wie das Dashboard, keine
Geheimnisse). `total`/`healthy` beziehen sich auf die laufenden, `gesamt` auf
alle; jedes Item hat ein `running`-Flag.

---

## Weiterführende Artikel

- [Eigene Dashboard-Kacheln](eigene-dashboard-kacheln.md)
- [Voice PE mit Wake-Word „Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)
