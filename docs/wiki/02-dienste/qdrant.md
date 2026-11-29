# Qdrant

Die Datenbank, in der aufbereitetes Wissen durchsuchbar gespeichert wird.

---

## Ziel

Nach diesem Artikel weißt du, was Qdrant tut, welche "Sammlungen" es gibt
und wie du grob prüfst, ob Qdrant läuft.

---

## Voraussetzungen

Keine besonderen Voraussetzungen für die reine Prüfung; für tiefere
Einblicke Zugang zum Server.

---

## Schritt-für-Schritt-Anleitung

1. **Was Qdrant ist, in einem Satz:** Qdrant speichert die
   "Bedeutung" von Wissenstexten so, dass eine Suche nach *sinngemäßer*
   Ähnlichkeit möglich ist, nicht nur nach exakten Wörtern. Du benutzt
   Qdrant nie direkt — es arbeitet ausschließlich im Hintergrund für
   [Open WebUI](open-webui.md) und [n8n](n8n.md).
2. **Die neun Sammlungen** ("Collections"), thematisch getrennt, damit
   z. B. eine Frage zu Fahrrädern nicht mit Ergebnissen zur Haussteuerung
   vermischt wird:
   `tech`, `health`, `recipes`, `outdoor`, `bikepacking`, `cycling`, `it`,
   `homeautomation`, `general`.
   Jedes Wissensobjekt landet in genau einer dieser Sammlungen, abhängig
   vom zugewiesenen Thema (siehe
   [Themen hinzufügen](../03-wissenssystem/themen-hinzufuegen.md)).
3. **Prüfen, ob Qdrant läuft:**
   ```
   curl -s localhost:6333/
   ```
   liefert bei funktionierendem Qdrant eine kurze technische Antwort
   (kein Fehler).

---

## Erfolgskontrolle

Der `curl`-Befehl aus Schritt 3 liefert eine Antwort statt einer
Fehlermeldung oder eines Verbindungsabbruchs.

---

## Typische Fehler

- **`curl` liefert nichts:** Qdrant läuft nicht — siehe
  [Systemübersicht](../01-systemueberblick/systemuebersicht.md).
- **Eine Suche im Chat findet ein Wissensobjekt nicht, das eigentlich
  vorhanden sein sollte:** Mögliche Ursachen: das Wissensobjekt wurde noch
  nicht in Qdrant einsortiert (der reguläre Weg dafür ist die
  Knowledge-Pipeline, siehe
  [Wissensobjekte](../03-wissenssystem/wissensobjekte.md)), oder das Thema
  führt in eine andere Sammlung als erwartet.
- **Der Chat findet gar nichts mehr, obwohl vorher alles funktioniert
  hat:** In Sprint 020 wurde ein struktureller Fehler gefunden und
  behoben, durch den Qdrant seine gesamte Sammlungsübersicht bei jedem
  Neustart des KI-Stacks verlieren konnte (siehe `docs/DECISIONS.md`,
  ADR-0056) — seither behoben, aber falls dieses Verhalten erneut
  auftritt (z. B. nach einer künftigen Änderung an
  `compose/ki/ollama.yml`), ist der schnellste Test:
  `curl -s localhost:6333/collections` — liefert eine leere Liste
  (`"collections":[]`) statt der neun erwarteten Sammlungen, ist die
  Wissensbasis tatsächlich leer und muss neu indiziert werden.

---

## Rückgängig machen

Qdrant selbst wird nicht manuell bearbeitet — sein Inhalt entsteht
automatisch aus den Wissensobjekten (siehe
[Wissensobjekte](../03-wissenssystem/wissensobjekte.md)) und lässt sich
bei Bedarf komplett aus ihnen neu aufbauen. Es gibt daher keinen direkten
"Rückgängig"-Schritt hier — Korrekturen passieren an der Quelle
(Wissensquelle oder Wissensobjekt), nicht in Qdrant selbst.

---

## Dienst-Referenz

### Zweck

Vektor-Datenbank für die semantische Suche über die Wissensbasis
(RAG) — das eigentliche "Gedächtnis" hinter Open WebUIs Antworten.

### Architektur und Einordnung

Ein Container, eigene Storage-Engine (kein SQL). Volle Architektur:
`docs/architecture/SYSTEM_ATLAS.md`, Abschnitt KI-Plattform;
Performance-Historie (Persistenz-Bugfix Sprint 020):
`docs/performance/PERFORMANCE_RESULTS.md`.

### Steckbrief

| Feld | Wert |
|---|---|
| URL | Kein eigenes Web-UI im Alltagsgebrauch — REST-API |
| Ports | `127.0.0.1:6333` (nur auf dem Server selbst, seit ADR-0110) |
| Compose-Datei | `compose/ki/ollama.yml` (gemeinsame Datei) |
| Containername | `qdrant` |
| Image | `qdrant/qdrant` (Digest-gepinnt) |
| Netzwerke | `ai-network` |
| Datenverzeichnisse | `services/ki/qdrant/storage` |
| Bind Mounts / Volumes | keine weiteren |

### Backup und Wiederherstellung

Inhalt ist vollständig aus den Wissensobjekten (`docs/`, `knowledge/`)
neu aufbaubar — kein Bedarf an separatem Backup, siehe
`docs/architecture/DISASTER-RECOVERY.md`.

### Benutzerverwaltung

Kein Benutzerkonto — reine API, kein Login-System.

### Passwortverwaltung

Entfällt, da kein Login-System.

### API-Keys

Kein API-Key konfiguriert — abgesichert dadurch, dass Qdrant nur auf
`127.0.0.1` erreichbar ist (siehe unten).

### Reverse-Proxy- und TLS-Konfiguration

**Nicht** hinter `mnemo-proxy` und seit ADR-0110 auch nicht mehr im
Heimnetz erreichbar: Port 6333 hört nur noch auf 127.0.0.1 (vorher
`0.0.0.0` ohne Schlüssel, aufgefallen beim Installer-Probelauf). Die
RAG-Skripte auf dem Server nutzen `localhost:6333`, Container das
`ai-network`.

### Abhängigkeiten

Wird von Open WebUI/den RAG-Skripten (`scripts/rag/`) angesprochen,
nicht umgekehrt.

### Healthcheck

Docker-Healthcheck aktiv (`docker ps --filter name=qdrant`).

### Updateprozess

```bash
docker compose -p ki -f compose/ki/ollama.yml pull qdrant
docker compose -p ki -f compose/ki/ollama.yml up -d qdrant
```

### Wartungsaufgaben

Keine regelmäßigen manuellen Aufgaben.

### Troubleshooting

Bei leeren/unvollständigen Suchergebnissen: prüfen, ob die
Wissensquelle überhaupt verarbeitet wurde, siehe
[Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md).

### Bekannte Einschränkungen

Keine eigene Anmeldung; Schutz allein über die lokale Bindung an
`127.0.0.1` (s. o.).

---

## Weiterführende Artikel

- [Wissensobjekte](../03-wissenssystem/wissensobjekte.md) — was letztlich
  in Qdrant landet
- [Themen hinzufügen](../03-wissenssystem/themen-hinzufuegen.md) — wie
  die Sammlung bestimmt wird
- [Glossar](../05-referenz/glossar.md) — Begriffe "Sammlung", "Embedding"
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
