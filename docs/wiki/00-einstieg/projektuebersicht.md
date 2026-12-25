# Projektübersicht

🇬🇧 [English](../../en/wiki/00-einstieg/projektuebersicht.md) · 🇩🇪 **Deutsch**

Welche großen Bausteine das Mnemosyneum hat und wie sie zusammenhängen.

---

## Ziel

Nach diesem Artikel kennst du die vier großen Bausteine des Mnemosyneum
und weißt, wo du zu jedem mehr erfährst.

---

## Voraussetzungen

[Was ist das Mnemosyneum?](was-ist-mnemosyneum.md) gelesen zu haben hilft,
ist aber nicht zwingend nötig.

---

## Schritt-für-Schritt-Anleitung

Die vier Bausteine, die zusammen "das Mnemosyneum" ergeben:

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
4. **Die Werkstatt & das Studio.** Werkzeuge zum Selbermachen, alle im
   Browser und lokal: [Forma CAD und der Slicer](../02-dienste/forma-cad.md)
   zum **Konstruieren von 3D-Teilen** und Vorbereiten für den 3D-Drucker,
   [Fritzing](../02-dienste/fritzing.md) für **Elektronik-Schaltpläne und
   Platinen** und [Live-Coding-Musik](../02-dienste/tidalcycles.md) zum
   **Musikmachen im Browser**. Hier ist Mnemosyneum nicht nur Nachschlagewerk,
   sondern CAD- und Maker-Werkzeug.

Die Dienste teilen sich einen Server. Viele laufen in eigenen
Docker-Containern. Das Wissenssystem nutzt zum Beispiel die KI-Plattform,
um Fragen zu deinen Dokumenten zu beantworten.

## So entsteht Mnemosyneum

Der Entwickler arbeitet mit **Claude Code (Anthropic)** und **Codex (OpenAI)**
an Code, Tests und Dokumentation. Beim *Vibe-Coding* beschreibt er, was sich
ändern soll, trifft die Entscheidungen und erprobt das Ergebnis im Alltag.
Zu jedem Arbeitsschritt („Sprint“) gehört auch die Aktualisierung der
betroffenen Wiki-Artikel.

Für den Betrieb der lokalen Dienste brauchst du bei keinem der beiden
KI-Anbieter ein Konto.

---

## Erfolgskontrolle

Du kannst die vier Bausteine (Wissenssystem, KI-Plattform, Haussteuerung,
Werkstatt & Studio) benennen und jeweils ein Programm nennen, das
dazugehört.

---

## Typische Fehler

- **Die vier Bausteine für getrennte Systeme halten.** Sie laufen auf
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

- [Mnemosyneum installieren](installation.md)
- [Erste Schritte](erste-schritte.md)
- [Wissensquellen hinzufügen](../03-wissenssystem/wissensquellen-hinzufuegen.md)
