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

## Sprache: Deutsch oder Englisch

Dashboard und App-Tab-Leiste gibt es auf Deutsch und Englisch. Ohne eigene
Wahl richtet sich die Sprache nach dem Browser bzw. iPhone (Deutsch -> Deutsch,
alles andere -> Englisch). Umschalten: in der Tab-Leiste unten **Mehr** ->
**English** bzw. **Deutsch**. Die Wahl gilt für dieses Gerät und bleibt
gespeichert. Seiten, die noch keine englischen Texte haben, bleiben vorerst
deutsch. Eigene Kacheln können `name_en`/`description_en` mitbringen (siehe
[Eigene Dashboard-Kacheln](eigene-dashboard-kacheln.md)).

## Weiterführende Artikel

- [Eigene Dashboard-Kacheln](eigene-dashboard-kacheln.md)
- [Voice PE mit Wake-Word „Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)
