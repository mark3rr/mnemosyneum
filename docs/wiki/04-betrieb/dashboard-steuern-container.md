# Dashboard: Container-Übersicht und Sprache

Eingebaute Seite auf dem Dashboard (Caddy `file_server`, Ordner
`services/system/mnemo-tools/dashboard/`), auch als Kachel. Die frühere
Seite „Steuern“ (große Knöpfe) wurde am 2026-11-30 entfernt -- sie brachte
gegenüber Dashboard und App keinen Nutzen.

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
