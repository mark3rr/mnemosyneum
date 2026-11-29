# n8n

Das Automatisierungs-Programm, das im Hintergrund neues Wissen
verarbeitet.

---

## Ziel

Nach diesem Artikel weißt du, was n8n tut, kannst die Oberfläche öffnen
und siehst, wie du eine Verarbeitung manuell anstoßen kannst.

---

## Voraussetzungen

Der Server ist erreichbar (siehe [Erste Schritte](../00-einstieg/erste-schritte.md)).

---

## Schritt-für-Schritt-Anleitung

1. **Was n8n ist, in einem Satz:** n8n führt automatisierte Abläufe
   ("Workflows") aus — beim Mnemosyneum vor allem: neue Wissensquellen
   entdecken, mit der KI aufbereiten und als geprüftes Wissensobjekt
   speichern (siehe [Curatoren](../03-wissenssystem/curatoren.md)). Du
   musst n8n normalerweise nicht direkt bedienen — es läuft im
   Hintergrund.
2. Öffne im Browser: `https://<Server-IP>:3443/` (oder `https://mnemo-n8n.local/`)
3. Nach dem Anmelden siehst du eine Liste von Workflows, u. a.
   `Knowledge-Pipeline-Controller` — das ist der zentrale Ablauf, der
   entscheidet, welche Wissensquelle als Nächstes verarbeitet wird (siehe
   [Curatoren](../03-wissenssystem/curatoren.md)).
4. **Eine Verarbeitung manuell anstoßen** (normalerweise nicht nötig, aber
   z. B. nützlich, um sofort zu testen, ob eine neu hinzugefügte
   Wissensquelle erkannt wird): den Workflow `Knowledge-Pipeline-Controller`
   öffnen und oben rechts auf "Execute Workflow" klicken. **Seit
   November 2026 verarbeitet ein Lauf höchstens 20 Quellen** (ADR-0082) --
   für alles Offene stattdessen auf dem Server
   `scripts/knowledge-pipeline-run.sh` starten (läuft Paket für Paket,
   aktualisiert danach jeweils die Suche). Ein Chat oder Dokument, bei
   dem das KI-Modell kein gültiges Ergebnis liefert, wird übersprungen
   und beim nächsten Lauf erneut versucht.
5. **Den Ablauf eines Laufs nachvollziehen:** links im Menü auf
   "Executions" — jede Ausführung ist dort mit Zeitstempel und
   Erfolg/Fehler aufgelistet, mit Klick auf einen Eintrag siehst du jeden
   einzelnen Verarbeitungsschritt.

---

## Erfolgskontrolle

Die n8n-Oberfläche lässt sich öffnen, und ein manuell gestarteter Lauf
von `Knowledge-Pipeline-Controller` erscheint als neuer Eintrag unter
"Executions" mit dem Status "Success".

---

## Typische Fehler

- **Seite lädt nicht:** siehe [Systemübersicht](../01-systemueberblick/systemuebersicht.md).
- **Ein Workflow-Lauf schlägt fehl ("Error"):** Auf den fehlgeschlagenen
  Eintrag unter "Executions" klicken — der rot markierte Schritt zeigt
  die genaue Fehlermeldung. Häufigster Grund: eine neu angelegte
  Wissensquelle oder ein neues Thema hat einen Tippfehler oder ein
  fehlendes Pflichtfeld, siehe
  [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md),
  Abschnitt "Typische Fehler".
- **Ein Workflow lässt sich nicht manuell starten und meldet "Workflow is
  not active":** Der Workflow ist zwar gespeichert, aber nicht
  "veröffentlicht". Das ist ein technischer Zwischenschritt, der einer
  Entwicklerin/einem Entwickler vorbehalten bleiben sollte — siehe
  `developer-kit/N8N.md`.

---

## Rückgängig machen

Ein manuell gestarteter Lauf lässt sich nicht "rückgängig machen", da er
bereits abgeschlossen ist, bevor du das siehst. Falls ein Lauf ein
falsches Wissensobjekt erzeugt hat: siehe
[Wissensobjekte](../03-wissenssystem/wissensobjekte.md), Abschnitt
"Rückgängig machen".

---

## Dienst-Referenz

### Zweck

Automatisierungs-Engine im Hintergrund — verarbeitet neue
Wissensquellen automatisch zu Wissensobjekten (Curator-Workflows).

### Architektur und Einordnung

Ein Container, eigene SQLite-Datenbank, liest `docs/`/`knowledge/`
read-only und schreibt nach `generated/`. Volle Architektur:
`developer-kit/N8N.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | `https://mnemo-n8n.local/` bzw. `https://<Server-IP>:3443/` (TLS) — die alte Klartext-Adresse `http://<Server-IP>:5678/` gibt es seit ADR-0110 nicht mehr |
| Ports | `127.0.0.1:5678` (nur auf dem Server selbst) und über `mnemo-proxy` unter `mnemo-n8n.local:443` / `:3443` (TLS) |
| Compose-Datei | `compose/ki/ollama.yml` (gemeinsame Datei) |
| Containername | `n8n` |
| Image | `n8nio/n8n` (Digest-gepinnt) |
| Netzwerke | `ai-network` |
| Datenverzeichnisse | `services/ki/n8n/data` |
| Bind Mounts / Volumes | `docs/` (read-only), `knowledge/` (read-write), `generated/` (read-write) |

### Backup und Wiederherstellung

`services/ki/n8n/data` (Workflows, Zugangsdaten für n8n-eigene
Integrationen) liegt auf dem System-Datenträger, nicht im
Btrfs-Snapshot-Bereich — siehe [Backups](../04-betrieb/backups.md) für
den genauen Abdeckungsstand.

### Benutzerverwaltung

Eigenes n8n-Konto, selbst über die Web-UI angelegt.

### Passwortverwaltung

Über das eigene Konto verwaltet, künftig auch über
[Vaultwarden](vaultwarden.md) referenzierbar.

### API-Keys

Innerhalb von n8n hinterlegte Zugangsdaten (z. B. für externe
Integrationen) — Verweis auf `developer-kit/SECRETS.md`, niemals der
Wert selbst.

### Reverse-Proxy- und TLS-Konfiguration

**Seit Sprint 025 zusätzlich hinter `mnemo-proxy`**
(`mnemo-n8n.local`, TLS, `tls internal { on_demand }`, siehe
`docs/architecture/URL_DNS_ARCHITECTURE.md`). Der alte Weg -- direkt
auf `0.0.0.0:5678`, kein TLS -- ist seit ADR-0110 (Installer-Probelauf)
geschlossen: Port 5678 hört nur noch auf 127.0.0.1. Keiner der
mitgelieferten Abläufe nutzt Webhooks; wer eigene Webhooks von außen
aufruft, nimmt die TLS-Adresse über den Proxy.

### Abhängigkeiten

[Ollama](ollama.md) für KI-gestützte Workflow-Schritte.

### Healthcheck

Docker-Healthcheck aktiv (`/healthz`,
`docker ps --filter name=n8n`).

### Updateprozess

```bash
docker compose -p ki -f compose/ki/ollama.yml pull n8n
docker compose -p ki -f compose/ki/ollama.yml up -d n8n
```

### Wartungsaufgaben

Workflows müssen "veröffentlicht" sein, um automatisch zu laufen
(s. o.) — Entwickler-Aufgabe, siehe `developer-kit/N8N.md`.

### Troubleshooting

Bekannter, vorbestehender Fehler: `Knowledge-Pipeline-Controller`
meldet beim Start einen Aktivierungsfehler (fehlender aktiver
Trigger) — siehe `docs/TODO.md`, Sprint-022-Abschnitt, nicht durch
einen bestimmten Sprint verursacht.

### Bekannte Einschränkungen

`Knowledge-Pipeline-Controller`-Trigger-Warnung (s. o.). Der frühere
direkte Klartext-Zugang auf Port 5678 ist geschlossen (nur noch
127.0.0.1, Zugriff über den Proxy mit TLS).

---

## Weiterführende Artikel

- [Curatoren](../03-wissenssystem/curatoren.md) — was n8n hier eigentlich
  automatisiert
- [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md)
- [Glossar](../05-referenz/glossar.md) — Begriff "Workflow"
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
