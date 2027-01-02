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

**Passwort fürs Dashboard:** Ohne Passwort kann jeder in deinem Netz die Seiten öffnen. So schützt du sie:

1. Gib unter **Passwort fürs Dashboard** zweimal ein Passwort mit mindestens 8 Zeichen ein.
2. Tippe auf **Passwort setzen**. Dieser Browser bleibt angemeldet, jeder andere fragt ab jetzt danach. Erst mit Passwort öffnet
   sich auch die [Kommandozeile](kommandozeile.md).
3. Melde dich auf deinen anderen Geräten einmal an. **Auf diesem Gerät angemeldet bleiben** gilt 90 Tage nach der
   letzten Nutzung. Ohne den Haken sperrt sich die Seite nach 15 Minuten Pause von selbst.

Abmelden kannst du unter **Mehr → Abmelden**. Fremde oder vergessene Browser beendest du unter **Angemeldete
Browser**. Nach falschen Versuchen wird die Wartezeit immer länger. iPhone-App, Uhr, Mnemo-Terminal und Sprachgeräte haben
eigene Schlüssel. Nur das Dashboard-Fenster der Mac-App fragt wie ein Browser einmal nach dem Passwort. Die iPhone-App
meldet sich selbst an, siehe unten. Geschützt sind auch Fritzing und die kleinen Werkzeuge des Dashboards. Dienste wie
Immich oder Home Assistant haben ihre eigene Anmeldung. Offen bleiben die Auslastungswerte und die Namen der Kacheln,
weil Terminal und Apps sie ohne Schlüssel lesen.

**iPhone-App mit Face ID** (Fassung vom 2. Januar 2027 oder neuer): Die App öffnet sich erst nach Face ID, ersatzweise mit dem Gerätecode, und sperrt
sich, sobald du sie verlässt. Ist unter **Mehr → Verbindungen** der Verwalterschlüssel eingetragen, meldet sie sich damit am Dashboard an.
Sonst fragt sie **einmal** nach dem Dashboard-Passwort und legt es hinter Face ID in den Schlüsselbund dieses iPhones. Änderst du das
Passwort, fragt sie noch einmal. Nachrichten, Wissenskarte und Ankunftsmeldungen brauchen immer den Verwalterschlüssel. Abschalten
kannst du die Sperre unter **Mehr → Verbindungen → Face ID beim Öffnen**.

**Wer darf Privates sehen?** Privat ist Wissen mit der Kennzeichnung „privat“ (siehe
[Wissensobjekte](../03-wissenssystem/wissensobjekte.md)). **Alle Geräte können alles**: Haus, Wetter, Timer und allgemeines Wissen.
Hier wählst du nur, wer auch aus privatem Wissen antworten darf, für jedes Gerät einzeln. Sprachgeräte und Handys aus
Home Assistant erscheinen von selbst; neue gelten zuerst wie **Andere Geräte in Home Assistant**. Bei Alexa, Telegram
und den Werkzeugen für andere KI-Programme warnt die Seite, weil die Antworten über fremde Server laufen.
Ein Sprachgerät antwortet jedem im Raum, deshalb fragt die Seite vorher nach. Ist der Schalter aus, beantworten
Sprachgeräte weiter Wetter, allgemeines Wissen und Hausbefehle, nur nichts Privates. Im Chat sieht Privates nur das
Konto des Besitzers.
**Mnemo-Voice unterwegs** ist das selbst gebaute [Sprachgerät](../07-sprache-ueberall/voice-waveshare.md), wenn es ohne Home
Assistant über das Relais fragt. Es nutzt dann den Zugang des Mnemo-Terminals, hat aber einen eigenen Schalter und liest
dessen Gedächtnis nie. Die Zeile erscheint, sobald das Relais eingerichtet ist.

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

- **Passwort vergessen:** Auf der Anmeldeseite **Passwort vergessen?** antippen und mit dem Verwalterschlüssel ein neues
  setzen. Er steht auf dem Server in `config/mnemo/job-api-clients.json`.
- **Das Dashboard ist gar nicht erreichbar:** Antwortet die Job API nicht, bleibt es zu. Prüfen:
  `systemctl status mnemo-job-api`.
- **Ein Schalter ist grau:** Der Dienst ist nicht eingerichtet.
- **Der Telegram-Bot führt keine Befehle aus:** Voreingestellt beantwortet er nur Fragen, weil mehrere Personen
  freigegeben sein können. **Telegram: auch Befehle und Listen** schaltet mehr frei.
- **Etwas fehlt hier:** [Mitteilungen](../02-dienste/mitteilungen.md), [iCloud](icloud-sync.md) und
  [Backups](backups.md) haben eigene Seiten. Die Wettervorhersage kommt von Open-Meteo und bekommt nur den Ort.

---

## Rückgängig machen

Schalter wieder umlegen. Gelöschte Gespräche kommen nicht zurück.

---

## Weiterführende Artikel

- [Sicher unterwegs: Mnemo-Terminal sperren](../11-extra-projekte/mnemo-terminal.md)
- Entscheidungen: ADR-0221 und ADR-0106 in `docs/DECISIONS.md`
