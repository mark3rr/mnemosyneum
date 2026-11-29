# Status überwachen

Wie du nachsiehst, wie weit ein Sprint oder eine Task ist — auch lange,
nachdem du die Sitzung geschlossen hast.

---

## Ziel

Nach diesem Artikel kannst du den Status eines bestimmten Auftrags und
die Liste aller Aufträge abrufen, und einen laufenden Auftrag bei Bedarf
abbrechen.

---

## Voraussetzungen

Eine Auftrags-ID, die du beim Start mit `mnemo sprint`/`mnemo task`
erhalten hast (siehe [Sprint erstellen](sprint-erstellen.md)/
[Task erstellen](task-erstellen.md)). Ohne ID hilft `mnemo queue`,
Schritt 2 unten.

---

## Schritt-für-Schritt-Anleitung

1. **Status eines bestimmten Auftrags:**
   ```
   mnemo status <id>
   ```
   Zeigt: Titel, aktuellen Status (siehe Tabelle unten), welcher
   Arbeitsschritt gerade läuft, Start-/Endzeitpunkt und die Orte von Log
   und Bericht.
2. **Alle bisherigen Aufträge auflisten** (falls du die ID nicht mehr
   weißt):
   ```
   mnemo queue
   ```
3. **Einen laufenden Auftrag abbrechen**, falls nötig:
   ```
   mnemo cancel <id>
   ```

## Die möglichen Status-Werte

| Status | Bedeutung |
|---|---|
| `WAITING` | Auftrag ist registriert, wird gerade gestartet |
| `RUNNING` | Auftrag arbeitet gerade |
| `FINISHED` | Auftrag erfolgreich abgeschlossen |
| `FAILED` | Auftrag mit einem Fehler beendet |
| `CANCELLED` | Auftrag wurde abgebrochen (`mnemo cancel`) |

---

## Erfolgskontrolle

`mnemo status <id>` zeigt dir für eine echte, bekannte Auftrags-ID einen
der fünf Status-Werte oben, nicht "unbekannt" oder eine Fehlermeldung.

---

## Typische Fehler

- **"kein Auftrag mit ID ... gefunden":** Tippfehler in der ID, oder du
  hast die ID verwechselt — `mnemo queue` zeigt alle echten IDs.
- **Status bleibt lange auf `RUNNING`:** normal bei größeren Sprints,
  besonders wenn der Agent selbst viel zu tun hat — mit
  [Logs lesen](logs-lesen.md) siehst du, ob tatsächlich noch
  gearbeitet wird.
- **`mnemo cancel` auf einen bereits fertigen Auftrag angewendet:**
  passiert nichts Schädliches — `mnemo` meldet nur, dass der Auftrag
  bereits beendet ist.

---

## Rückgängig machen

`mnemo cancel <id>` ist selbst die "Rückgängig"-Aktion für einen noch
laufenden Auftrag — sie stoppt ihn, macht aber bereits vorgenommene
Änderungen nicht automatisch rückgängig (siehe
[Wiederherstellung](../04-betrieb/wiederherstellung.md) dafür).

---

## Weiterführende Artikel

- [Logs lesen](logs-lesen.md)
- [Reports lesen](reports-lesen.md)
- [Sprint erstellen](sprint-erstellen.md), [Task erstellen](task-erstellen.md)
