# Erinnern und Gedächtnis

🇬🇧 [English](../../en/wiki/02-dienste/erinnern-gedaechtnis.md) · 🇩🇪 **Deutsch**

Mnemosyneum erinnert dich zur richtigen Zeit an etwas. Das Mnemo-Terminal weiß außerdem, worüber
ihr früher gesprochen habt.

---

## Ziel

Nach diesem Artikel stellst du Erinnerungen mit einem Satz und fragst nach früheren Gesprächen.

---

## Voraussetzungen

- für Mitteilungen aufs Handy: die [Mnemosyneum-App](../00-einstieg/mnemosyneum-app.md) mit
  eingeschalteten Mitteilungen
- für das Gedächtnis: ein [Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md)

---

## Schritt-für-Schritt-Anleitung

### An etwas erinnern lassen

1. Tippe oder sag einen Satz mit **Zeit** und **Anlass**, zum Beispiel:
   - „Erinnere mich in 20 Minuten an den Ofen“
   - „Erinnere mich morgen um 9 an den Anruf“
   - „Erinnere mich am 3. Februar um 14 Uhr an die Steuer“
   - „Erinnere mich jeden Donnerstag um 19 Uhr an die Tonne“
2. Die Antwort nennt Tag und Uhrzeit. Stimmt etwas nicht, lösche die Erinnerung und sag es neu.
3. Zur Zeit kommt eine Mitteilung. Wohin, wählst du unter [Mitteilungen](mitteilungen.md) bei
   **Erinnerungen mit Uhrzeit**. Sie kommt auch während der Ruhezeit.

Fehlt die Zeit, fragt Mnemosyneum nach: „Wann?“ Ohne Uhrzeit gilt 9 Uhr, „morgen früh“ heißt
8 Uhr und „heute Abend“ 19 Uhr.

**Ansehen und löschen:** „Welche Erinnerungen habe ich?“ und „Lösch die Erinnerung an den Ofen“.
Oder im Dashboard auf der Kachel **Erinnerungen**.

**Wo das geht:** am Mnemo-Terminal, im Chat, mit Home Assistant und seinen Sprachgeräten, in der
Mac-App und auf der Dashboard-Seite.

### Timer

- **Stellen:** „Timer 10 Minuten“ oder „Timer 8 Minuten für die Nudeln“. Mehrere gleichzeitig gehen.
- **Nachfragen:** „Wie lange läuft der Timer noch?“
- **Stoppen:** „Stopp den Timer“ oder „Stopp alle Timer“.

Das geht am Mnemo-Terminal und im Chat. Ist die Zeit um, kommt sofort eine Mitteilung. Soll zusätzlich
ein Lautsprecher zu Hause Bescheid sagen, wähle unter [Mitteilungen](mitteilungen.md) bei **Timer und Wecker** auch
**Ansage**. Mit der Home-Assistant-App auf dem iPhone ertönt es dort dreimal laut, auch wenn es stumm ist
([so erlaubst du das](mitteilungen.md)). Am Sprachgerät von Home Assistant stellst du Timer direkt, es klingelt dann selbst.

### Wenn sich das Terminal verhört

Gesprochenes wird vor dem Beantworten korrigiert, zum Beispiel „Teil mal acht Minuten“ zu „Timer acht
Minuten“. Oben auf dem Bildschirm steht, was verstanden wurde. Stimmt es nicht, sag oder tippe
**„Nein, ich meinte …“** und den richtigen Satz. Dann wird neu geantwortet, und derselbe Fehler wird beim
nächsten Mal von selbst behoben. **Alle Gespräche löschen** im Dashboard löscht auch diese gelernten Paare.

### Wecker und Timer auf dem iPhone

Noch nicht am iPhone geprüft. Die App „Mnemo“ zeigt auf dem Dashboard die Karte **Timer und Wecker**. Ab iOS 26
klingelt sie wie der Wecker von Apple, auch bei stummem iPhone oder eingeschaltetem Fokus.

1. Tippe auf **5**, **10** oder **15 min**, oder schreibe „Weck mich um 7“.
2. Erlaube beim ersten Mal die Wecker.
3. Prüfe die Glocke am Eintrag: Ist sie gefüllt, hat iOS den Wecker angenommen.

Ein **woanders** gestellter Timer (Mnemo-Terminal, Chat) klingelt am iPhone nur, wenn die App ihn vorher
abgeholt hat. Im Hintergrund entscheidet iOS, wann das geschieht; bei kurzen Timern reicht es oft nicht. Öffne
im Zweifel kurz die App und achte auf die Glocke. In der App Kurzbefehle heißt die Aktion **Mnemo-Timer stellen**.

### Nach früheren Gesprächen fragen

Am Mnemo-Terminal, getippt oder gesprochen:

- „Was habe ich dich gestern gefragt?“
- „Worüber haben wir letzte Woche gesprochen?“
- „Weißt du noch, welches Buch du mir empfohlen hast?“

**Etwas merken lassen:** „Merk dir, dass mein Auto auf Platz 14 steht.“ Später reicht „Wo steht
mein Auto?“.

**Vergessen lassen:** „Vergiss das“ löscht das Letzte, „Vergiss alles über das Auto“ alles, worin
das Wort vorkommt. Im Dashboard kannst du das Gedächtnis ausschalten oder ganz leeren.

---

## Was gespeichert wird

- Fragen und Antworten am Mnemo-Terminal, höchstens ein Jahr. Notizen mit „Merk dir“ bleiben, bis
  du sie löschst.
- Schaltbefehle wie „Licht an“ werden nicht gemerkt.
- Alles bleibt auf diesem Server und wird nur vom lokalen Modell gelesen. Es kommt nicht in die
  Wissensbasis und nicht in Protokolle.
- Wer das entsperrte Terminal in der Hand hat, kann danach fragen. Setze ein Passwort und
  [sperre das Terminal](../11-extra-projekte/mnemo-terminal.md), wenn es verloren geht.

---

## Erfolgskontrolle

- „Erinnere mich in einer Minute an den Test“: Die Mitteilung kommt innerhalb von etwa 20 Sekunden
  nach der Zeit.
- „Was habe ich dich heute gefragt?“ nennt deine Fragen von heute.

---

## Typische Fehler

- **Das Handy klingelt nicht:** Ohne die Karte **Timer und Wecker** in der App, vor iOS 26 oder ohne Erlaubnis
  kommt nur eine Mitteilung, und ein stummes Handy bleibt stumm.
- **Das Mnemo-Terminal klingelt nicht:** Timer und „Weck mich um 7“ klingeln dort ab Firmware 1.0.57 (im
  Simulator geprüft), auch dunkel und gesperrt, aber nicht ausgeschaltet. Einen Timer aus dem Chat kennt es
  erst, wenn es danach wach und entsperrt war. Andere Erinnerungen stehen dort nur bei den Meldungen (Fn + M).
- **War der Server aus,** kommt die Erinnerung beim Start, mit dem Hinweis, wann sie fällig war.
- **„Daran erinnere ich mich nicht“:** Gemerkt wird erst seit Einführung am 28. Dezember 2026 und nur, was
  am Terminal gefragt wurde. Gespräche aus dem Chat gehören nicht dazu.
- **Nicht in Apple Erinnerungen:** Diese Erinnerungen stehen nur auf dem Server. Für geteilte
  Listen siehe [Geteilte Erinnerungen](erinnerungen.md).

---

## Rückgängig machen

Erinnerung löschen wie oben. Gedächtnis: im Dashboard unter **Erinnerungen** ausschalten und
**Alle Gespräche löschen**.

---

## Weiterführende Artikel

- [Mitteilungen](mitteilungen.md)
- Entscheidungen: ADR-0218 und ADR-0219 in `docs/DECISIONS.md`
