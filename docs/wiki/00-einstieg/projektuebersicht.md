# Projektübersicht

Welche großen Bausteine das Mnemosyneum hat und wie sie zusammenhängen.

---

## Ziel

Nach diesem Artikel kennst du die drei großen Bausteine des Mnemosyneum
und weißt, wo du zu jedem mehr erfährst.

---

## Voraussetzungen

[Was ist das Mnemosyneum?](was-ist-mnemosyneum.md) gelesen zu haben hilft,
ist aber nicht zwingend nötig.

---

## Schritt-für-Schritt-Anleitung

Die drei Bausteine, die zusammen "das Mnemosyneum" ergeben:

1. **Das Wissenssystem.** Sammelt Dokumente ("Wissensquellen"), lässt sie
   von einer KI aufbereiten ("Curator") und speichert das Ergebnis
   dauerhaft ("Wissensobjekt") in einer durchsuchbaren Datenbank. Siehe
   [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md)
   als Einstieg in dieses Kapitel.
2. **Die KI-Plattform.** Die Programme, die die eigentliche
   "Intelligenz" liefern: ein Chat-Fenster ([Open WebUI](../02-dienste/open-webui.md)),
   die Sprachmodelle selbst ([Ollama](../02-dienste/ollama.md)), die
   Wissens-Datenbank ([Qdrant](../02-dienste/qdrant.md)) und die
   Automatisierung im Hintergrund ([n8n](../02-dienste/n8n.md)).
3. **Die Haussteuerung.** [Home Assistant](../02-dienste/home-assistant.md)
   und die Geräte, die daran angeschlossen sind (Zigbee-Funkgeräte über
   eine Zigbee2MQTT-Bridge).

Alle drei laufen auf demselben Server, als unabhängige Programme
("Container", siehe [Docker](../01-systemueberblick/docker.md)) — fällt
eines aus, laufen die anderen trotzdem weiter.

**Wie das Projekt weiterentwickelt wird:** Änderungen am Mnemosyneum
passieren in klar abgegrenzten Arbeitsschritten ("Sprints"). Jeder Sprint
wird dokumentiert — größere Entscheidungen als "ADR" (Architecture
Decision Record) in `docs/DECISIONS.md`, offene Folgeaufgaben in
`docs/TODO.md`, die langfristige Richtung in `docs/ROADMAP.md`. Das sind
Entwicklerdokumente (siehe [Was ist das Mnemosyneum?](was-ist-mnemosyneum.md)
zur Abgrenzung Wiki/Developer Kit) — für dieses Wiki wichtig ist nur: das
System verändert sich mit der Zeit, und dieses Wiki wird mit jedem Sprint
mit aktualisiert.

---

## Erfolgskontrolle

Du kannst die drei Bausteine (Wissenssystem, KI-Plattform, Haussteuerung)
benennen und jeweils ein Programm nennen, das dazugehört.

---

## Typische Fehler

- **Die drei Bausteine für getrennte Systeme halten.** Sie laufen auf
  demselben Server und nutzen sich teilweise gegenseitig (z. B. kann das
  Wissenssystem später auch Wissen aus Home Assistant aufnehmen).
- **Denken, jede Änderung müsse man selbst nachvollziehen können.** Für
  die reine Bedienung reicht dieses Wiki — die genauen technischen
  Hintergründe stehen im Developer Kit, falls du sie doch einmal brauchst.

---

## Rückgängig machen

Entfällt — dieser Artikel beschreibt nur die Struktur, er verändert
nichts.

---

## Weiterführende Artikel

- [Systemübersicht](../01-systemueberblick/systemuebersicht.md)
- [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md)
- [Glossar](../05-referenz/glossar.md)
