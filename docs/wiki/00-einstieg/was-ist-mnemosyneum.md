# Was ist das Mnemosyneum?

Eine kurze, nicht-technische Erklärung, was dieses System eigentlich ist
und sein soll.

---

## Ziel

Nach diesem Artikel kannst du in eigenen Worten erklären, was das
Mnemosyneum ist und was es (bewusst) nicht ist.

---

## Voraussetzungen

Keine besonderen Voraussetzungen.

---

## Schritt-für-Schritt-Anleitung

Kein technischer Ablauf — stattdessen die Kernidee in vier Punkten:

1. **Das Mnemosyneum ist ein eigener kleiner Server** (ein Computer, der
   dauerhaft zu Hause läuft), der Wissen sammelt, ordnet und dauerhaft
   aufbewahrt — Dokumente, Notizen, Entscheidungen, technische
   Zusammenhänge.
2. **Es läuft komplett lokal.** Nichts von deinem Wissen wird zu einer
   Firma im Internet geschickt, um es zu verarbeiten. Die
   KI-Modelle, die Datenbank, die Automatisierung — alles läuft auf dem
   eigenen Server. Das ist ein bewusster Grundsatz des Projekts ("Local
   First"), keine Einschränkung aus Versehen.
3. **Es soll Fragen beantworten können — aus echtem, eigenem Wissen.**
   Das Ziel ist z. B.: "Warum haben wir uns damals für Zigbee2MQTT
   entschieden?" zu fragen und eine Antwort zu bekommen, die auf
   tatsächlich gespeichertem Projektwissen beruht — nicht auf einer
   allgemeinen Vermutung der KI.
4. **Es ist zusätzlich eine Haussteuerung.** Über Home Assistant werden
   auch smarte Geräte zu Hause gesteuert (siehe
   [Home Assistant](../02-dienste/home-assistant.md)) — das Mnemosyneum
   ist also nicht nur ein Wissensspeicher, sondern auch die technische
   Basis für das Smart Home.

---

## Erfolgskontrolle

Du könntest jemand anderem in zwei, drei Sätzen erklären, was das
Mnemosyneum ist, ohne die Wörter "Docker", "Container" oder "Workflow" zu
benutzen.

---

## Typische Fehler

- **Verwechslung mit einem gewöhnlichen Cloud-Chatbot.** Das Mnemosyneum
  läuft lokal und kennt nur, was tatsächlich eingespeist wurde — es "weiß"
  nicht automatisch alles, was im Internet steht.
- **Annahme, es sei fertig.** Das Mnemosyneum wird fortlaufend in
  einzelnen Etappen ("Sprints") weiterentwickelt — siehe
  [Projektübersicht](projektuebersicht.md).

---

## Rückgängig machen

Entfällt — dieser Artikel beschreibt nur die Idee, er verändert nichts.

---

## Weiterführende Artikel

- [Projektübersicht](projektuebersicht.md) — welche Teile es konkret gibt
- [Systemübersicht](../01-systemueberblick/systemuebersicht.md) — welche
  Programme dafür laufen
- [Wissensobjekte](../03-wissenssystem/wissensobjekte.md) — wie
  gespeichertes Wissen konkret aussieht
