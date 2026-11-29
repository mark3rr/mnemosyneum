# Themen (Topics) hinzufügen

Wie du ein neues Thema anlegst, um Wissen inhaltlich einzuordnen.

---

## Ziel

Nach diesem Artikel kannst du ein neues Thema anlegen und weißt, wofür es
gebraucht wird.

---

## Voraussetzungen

Zugang zum Server, um Dateien anzulegen.

---

## Schritt-für-Schritt-Anleitung

1. **Was ein Thema ist, in einem Satz:** Jede Wissensquelle und jedes
   Wissensobjekt gehört zu mindestens einem Thema — das Thema bestimmt
   u. a., in welcher Datenbank-Sammlung (siehe [Qdrant](../02-dienste/qdrant.md))
   es landet und welches KI-Modell für die Aufbereitung verwendet wird.
   Themen können hierarchisch sein (ein Thema kann ein "Überthema"
   haben, z. B. gehört `architecture` zum Überthema `technology`).
2. **Lege eine neue Datei an** unter `knowledge/topics/<eigene-id>.json`,
   z. B. `knowledge/topics/haushalt.json`. Als Vorlage dient ein
   bestehender Eintrag, z. B. `knowledge/topics/architecture.json`:
   ```json
   {
     "id": "haushalt",
     "name": "Haushalt",
     "description": "Alltägliches rund um Haushaltsgeräte und -anleitungen.",
     "category": "Domain",
     "parent_topic": null,
     "child_topics": [],
     "active": true,
     "tags": ["haushalt"],
     "priority": "low",
     "version": 1,
     "created": "2026-07-15T00:00:00.000Z",
     "modified": "2026-07-15T00:00:00.000Z",
     "owner": "admin",
     "default_sammlung": "general",
     "default_embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
     "default_prompt": null,
     "default_llm_model": null
   }
   ```
   Wichtig: `default_sammlung` muss einer der neun festen Werte sein
   (siehe [Qdrant](../02-dienste/qdrant.md)) — `general` ist die richtige
   Wahl, wenn kein anderer Wert thematisch besser passt. `child_topics`
   trägst du **nicht** selbst ein — das übernimmt ein Prüf-Werkzeug
   automatisch (Schritt 3). `parent_topic` ist `null`, wenn das neue Thema
   kein Überthema hat, sonst die id des Überthemas.
3. **Prüfe die Themen-Struktur auf Konsistenz:**
   ```
   python3 scripts/topic-relations.py
   ```
   Das Werkzeug berechnet u. a. `child_topics` neu und meldet, falls z. B.
   ein `parent_topic` auf ein nicht-existierendes Thema verweist.
4. **Stelle sicher, dass die Datei dem richtigen Benutzer gehört:**
   ```
   chown -R 1000:1000 knowledge/topics/haushalt.json
   ```

---

## Erfolgskontrolle

`python3 scripts/topic-relations.py` läuft ohne Fehlermeldung durch und
zeigt das neue Thema in seinem Bericht.

---

## Typische Fehler

- **"references unknown topic":** ein `parent_topic` verweist auf eine
  id, die es nicht gibt — Tippfehler prüfen.
- **"sammlung not in allowed set":** `default_sammlung` enthält einen
  Wert, der keine der neun festen Sammlungen ist (siehe
  [Qdrant](../02-dienste/qdrant.md)) — genau einen dieser Werte
  eintragen.
- **Ein neues Wissensobjekt landet in der falschen Sammlung:** Das
  zugewiesene Thema hat ein falsches `default_sammlung` — dort
  korrigieren, nicht am Wissensobjekt selbst.

---

## Rückgängig machen

Ein Thema vorübergehend deaktivieren: `active` auf `false` setzen —
Quellen, die darauf verweisen, schlagen dann bei der Verarbeitung fehl
(mit klarer Fehlermeldung), statt fälschlich weiterzulaufen. Ein Thema
vollständig entfernen: erst prüfen, ob es noch von einer Wissensquelle
referenziert wird (`python3 scripts/topic-relations.py` zeigt das an),
dann die Datei unter `knowledge/topics/` löschen.

---

## Weiterführende Artikel

- [Wissensquellen hinzufügen](wissensquellen-hinzufuegen.md) — wo ein
  Thema referenziert wird
- [Qdrant](../02-dienste/qdrant.md) — was eine "Sammlung" ist
- [Glossar](../05-referenz/glossar.md) — Begriffe "Thema", "Sammlung"
