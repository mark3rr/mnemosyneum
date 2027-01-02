# Mitteilungen

🇬🇧 [English](../../en/wiki/02-dienste/mitteilungen.md) · 🇩🇪 **Deutsch**

Auf einer Seite legst du für jeden Dienst fest, ob er dir etwas meldet, auf welchem Weg
und auf welchem Gerät.

---

## Ziel

Nach diesem Artikel meldet sich nur noch, was du hören willst, und zwar dort, wo du es
haben willst.

---

## Voraussetzungen

- Verwalterschlüssel fürs Dashboard
- für Handy und Tablet: die [Mnemosyneum-App](../00-einstieg/mnemosyneum-app.md) auf dem
  Home-Bildschirm, dort einmal für Mitteilungen angemeldet

---

## Schritt-für-Schritt-Anleitung

1. Öffne im Dashboard **Mehr → Mitteilungen** (oder die Kachel, Adresse
   `/mitteilungen.html`).
2. Der Schalter rechts macht einen Dienst an oder aus. Darunter steht, wohin er meldet.
3. Tippe auf den Dienst und wähle die Wege. Leuchtet ein Feld, kommt die Mitteilung dort an.
4. **Probe** schickt eine Testmitteilung und sagt, was geklappt hat.

Alles ist sofort gespeichert. Bei **Alarme** lässt sich jeder Alarm einzeln einstellen.

**Diese Wege gibt es**

| Weg | Was ankommt |
|---|---|
| Handy, Tablet | die ganze Mitteilung, je Gerät wählbar |
| Eigene App | Hinweis der Mnemosyneum-App auf iPhone, Uhr und Mac, nur bei Nachrichten und Vorschlägen |
| Mnemo-Terminal | nur der Name des Dienstes, zwölf Stunden lang; unterwegs reicht Internet |
| Ansage | über einen Lautsprecher oder Sprach-Satelliten aus Home Assistant |
| iPhone laut | ertönt auch bei stummem Handy, sagt aber nie, worum es geht |
| Telegram | über deinen [Telegram-Bot](telegram.md) |
| iMessage | an dich selbst, über den Mac |

Ansage, iPhone laut, Telegram und iMessage erscheinen erst zur Auswahl, wenn sie unter **Wege
einrichten** gesetzt sind. Bei Telegram wählst du den Chat selbst, auch wenn der Bot mehrere
kennt. Ein leeres iMessage-Feld speichern löscht das Ziel. Die Nummer muss auch in der
Freigabeliste der Mac-App stehen.

**iPhone laut:** Dafür brauchst du die Home-Assistant-App auf dem iPhone. Erlaube dort einmal kritische
Mitteilungen: **Einstellungen → Companion App → Mitteilungen**. Voreingestellt ist der Weg nur für **Timer und
Wecker**, dort ertönt er dreimal. Er läuft über Server von Home Assistant, Google und Apple, deshalb steht
darin nur „Die Zeit ist um“ oder der Name des Dienstes.

**Ruhezeit:** Ist sie an, warten Mitteilungen und kommen danach. Mit **Auch nachts** kommt
ein Dienst trotzdem durch. Bei den Alarmen ist das voreingestellt.

**Wartung** meldet, was sonst still ausfällt: Die Claude-Anmeldung läuft in drei Tagen ab oder ist abgelaufen, oder der Chat
hat deine Wissensbasis verloren. In der Mitteilung steht gleich der Befehl, der es behebt. Du kannst ihn in der
[Kommandozeile](../04-betrieb/kommandozeile.md) eingeben.

**Morgenbriefing und Workflows** haben eigene Empfänger. Du stellst sie auf ihren eigenen
Seiten ein, die Ruhezeit gilt für sie nicht.

---

## Erfolgskontrolle

- **Probe** meldet „gesendet“ und die Mitteilung kommt an.
- Unter **Zuletzt gemeldet** stehen die letzten zehn mit Zeit und Weg, ohne Inhalt.

---

## Typische Fehler

- **Der Weg fehlt in der Auswahl:** Er ist noch nicht eingerichtet, siehe oben.
- **Ein Weg klappt gerade nicht:** Erreicht dich kein gewählter Weg, kommt die Mitteilung als
  Push. Ist gar kein Gerät angemeldet, bleibt nur die Seite selbst.
- **Bei Ansage oder Telegram steht nur „Es gibt etwas Neues“:** Das ist Absicht. Privates
  (Nachrichten, Vorschläge, Fokus-Briefing, Wochenbericht) kommt nur im verschlüsselten Push im Wortlaut.
- **iMessage kommt nicht:** „gesendet“ heißt hier nur, dass der Auftrag für den Mac
  bereitliegt. Der Mac muss an sein und die Mnemosyneum-App laufen.

---

## Rückgängig machen

Schalter wieder umlegen. Alles auf Anfang: `config/mnemo/mitteilungen.json` löschen, dann
gelten die Voreinstellungen. Die Wege der einzelnen Alarme bleiben dabei, sie stehen beim Alarm.

---

## Weiterführende Artikel

- [Alarme](../04-betrieb/alarme.md)
- [Mnemo-Terminal bedienen](../11-extra-projekte/mnemo-terminal-bedienung.md)
- Entscheidung: ADR-0216 in `docs/DECISIONS.md`
