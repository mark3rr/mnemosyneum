# Monitoring

**Nicht als eigener Dienst umgesetzt.** Dieser Artikel dokumentiert den
aktuellen Stand — keine Grafana-/Prometheus-Installation oder
Ähnliches vorhanden.

---

## Ziel

Nach diesem Artikel weißt du, wie der Systemzustand heute tatsächlich
geprüft wird, auch ohne dediziertes Monitoring-Dashboard.

---

## Voraussetzungen

Zugang zum Server.

---

## Wie der Systemzustand heute geprüft wird

Seit November 2026 zeigt das **Dashboard** (Startseite,
`https://mnemosyneum.fritz.box:1443/` bzw. `https://mnemo-start.local`)
live alle 2 Sekunden: CPU/GPU/RAM/Videospeicher mit Temperaturen,
Verlauf der letzten 3 Minuten, Datenträgerbelegung, Zahl der gesunden
Container, geladene KI-Modelle, laufende Wissens-Pipelines und den
iCloud-Status (ADR-0089). Es ist kein Langzeit-Monitoring (kein Grafana,
kein Prometheus, keine Alarme). Darüber hinaus:

1. **Docker-Healthchecks** — `docker ps` zeigt je Container
   `healthy`/`unhealthy`, sofern ein Healthcheck definiert ist (die
   meisten, aber nicht alle Dienste haben einen, siehe
   [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)).
2. **Logs** — `docker logs <containername>` je Dienst einzeln.
3. **Systemd-Timer-Status** — `systemctl list-timers` für die
   Hintergrundaufgaben (Snapshots, TLS-Warmup).
4. **Manuelle Stichproben** — die in `docs/architecture/
   SPRINT-*-ABSCHLUSSBERICHT.md`-Dokumenten wiederkehrenden
   Integrationstests (alle HTTPS-Endpunkte per `curl` durchprüfen).

---

## Typische Fehler

Entfällt — kein Dienst zum Fehlschlagen vorhanden.

---

## Rückgängig machen

Entfällt.

---

## Dienst-Referenz

### Zweck (nicht umgesetzt)

Zentrale, automatisierte Überwachung von Systemzustand, Ressourcen-
verbrauch und Verfügbarkeit über die Zeit — aktuell nicht vorhanden.

### Architektur und Einordnung

Nicht entworfen.

### Steckbrief

Entfällt vollständig — kein laufender Dienst.

### Backup und Wiederherstellung / Benutzerverwaltung / Passwortverwaltung / API-Keys

Entfällt.

### Reverse-Proxy- und TLS-Konfiguration

Entfällt.

### Abhängigkeiten

Entfällt.

### Healthcheck / Updateprozess / Wartungsaufgaben

Entfällt, solange nicht umgesetzt.

### Troubleshooting

Siehe „Wie der Systemzustand heute geprüft wird" oben.

### Bekannte Einschränkungen

Kein Langzeit-Monitoring (Verläufe über Tage/Wochen) — das Dashboard
zeigt nur die letzten Minuten. Meldungen gibt es nur für einzelne Fälle:
Push-Mitteilungen bei fehlgeschlagenen Aufträgen und Backups (siehe
[Mnemosyneum-App](../00-einstieg/mnemosyneum-app.md)) und selbst
definierte [Alarme](alarme.md). Ein ausgefallener Dienst ohne solche
Regel fällt erst auf, wenn jemand prüft oder ihn nutzt.

---

## Weiterführende Artikel

- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md) —
  Status aller Dienste auf einen Blick
- [Docker](../01-systemueberblick/docker.md) — `docker ps`/`docker logs`
- `docs/TODO.md` — falls Monitoring künftig priorisiert wird, steht der
  Stand hier
