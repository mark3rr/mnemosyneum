# Datenschutz an einem Ort

🇬🇧 [English](../../en/wiki/04-betrieb/datenschutz.md) · 🇩🇪 **Deutsch**

Auf einer Seite legst du fest, wer dein privates Wissen sehen darf, was dein Haus verlässt und was
gespeichert wird.

---

## Ziel

Nach diesem Artikel kennst du alle Datenschutz-Schalter und weißt, was sie bewirken.

---

## Voraussetzungen

- Verwalterschlüssel fürs Dashboard

---

## Schritt-für-Schritt-Anleitung

1. Öffne im Dashboard **Mehr → Datenschutz** (oder die Kachel, Adresse `/datenschutz.html`).
2. Ganz oben steht in Worten, was deine Schalter gerade bewirken.
3. Stelle um, was dir nicht passt. Alles gilt sofort und ist gleich gespeichert.

**Wer darf Privates sehen?** Privat ist Wissen mit der Kennzeichnung „privat“ (siehe
[Wissensobjekte](../03-wissenssystem/wissensobjekte.md)). Je Zugang ein Schalter. Alexa, Telegram und die
Werkzeuge für andere KI-Programme lassen sich nicht freigeben, weil ihre Antworten über fremde Server laufen.
Home Assistant antwortet jedem im Raum, deshalb fragt die Seite vorher nach. Im Chat sieht Privates nur das
Konto des Besitzers.

**Was darf das Haus verlassen?**

- **Websuche bei unbekannten Fragen:** Findet das eigene Wissen nichts, geht die Frage an Suchmaschinen, nie dein
  Wissen. Gesundheit, Geld und Ähnliches sind immer ausgenommen. Eigene Wörter, zum Beispiel Namen, ergänzt du
  unter **Wörter, die nie ins Web gehen**.
- **Externes KI-Modell:** nur, wenn du eins [eingerichtet](../02-dienste/externes-llm.md) hast. Privates bekommt es
  nie.

**Was wird gespeichert?** Das [Gedächtnis des Mnemo-Terminals](../02-dienste/erinnern-gedaechtnis.md): an oder aus,
nach 30 Tagen, 90 Tagen oder einem Jahr löschen, oder sofort leeren. Dazu, wie viele Nachrichten und
Auftragsverläufe bleiben.

**Geräte mit Zugang:** Hier sperrst du ein einzelnes Gerät oder einen Dienst, etwa nach einem Verlust.

---

## Erfolgskontrolle

- Der Text ganz oben ändert sich mit deinen Schaltern.
- Nimmst du dem Mnemo-Terminal das Private, beantwortet es solche Fragen ab der nächsten Frage nicht mehr daraus.

---

## Typische Fehler

- **Ein Schalter ist grau:** Der Zugang läuft über fremde Server, oder der Dienst ist nicht eingerichtet.
- **Etwas fehlt hier:** [Mitteilungen](../02-dienste/mitteilungen.md), [iCloud](icloud-sync.md) und
  [Backups](backups.md) haben eigene Seiten. Die Wettervorhersage kommt von Open-Meteo und bekommt nur den Ort.

---

## Rückgängig machen

Schalter wieder umlegen. Gelöschte Gespräche kommen nicht zurück.

---

## Weiterführende Artikel

- [Sicher unterwegs: Mnemo-Terminal sperren](../11-extra-projekte/mnemo-terminal.md)
- Entscheidungen: ADR-0221 und ADR-0106 in `docs/DECISIONS.md`
