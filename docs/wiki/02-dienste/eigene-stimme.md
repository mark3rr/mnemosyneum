# Eigene Stimme

🇬🇧 [English](../../en/wiki/02-dienste/eigene-stimme.md) · 🇩🇪 **Deutsch**

Mnemosyneum kann aus einer kurzen Tonaufnahme eine eigene Stimme erstellen und
dann in dieser Stimme antworten — mit einer festen Stimmfarbe.

---

## Ziel

Nach diesem Artikel hast du eine eigene Stimme aus einer Aufnahme angelegt und
als Antwortstimme gewählt.

---

## Voraussetzungen

- Die Sprachausgabe **OmniVoice** läuft (Baustein/Compose-Profil `omnivoice`).
- Verwalterschlüssel fürs Dashboard, ein Mikrofon oder eine saubere Audiodatei.

---

## Schritt-für-Schritt-Anleitung

**Neue Stimme anlegen**

1. Öffne im Dashboard die Seite **Eigene Stimme** (`/stimme.html`).
2. Wähle bei „Stimme" **Neue Stimme …** und gib ihr einen Namen.
3. Tippe auf **Aufnahme starten** und lies den angezeigten Satz ruhig vor. Gefällt
   er dir nicht, tippe auf **Anderer Satz**.
4. Tippe auf **Aufnahme stoppen**, dann auf **Aufnahme speichern**.
5. Tippe in der Liste auf **Wählen** — ab dann spricht diese Stimme **überall**.

**Stimme verbessern**

1. Wähle bei „Stimme" den Namen mit **verbessern**.
2. Lies einen neuen Satz vor und speichere. Der Server prüft Länge,
   Lautstärke, Hintergrundgeräusche, Übersteuerung und ob der Text passt.
3. Ist die Aufnahme deutlich besser bewertet, steht dort **Vorschlag**. Umgestellt
   wird **nichts von selbst**.
4. Dein Ohr entscheidet: Tippe unter **Aufnahmen** auf **Verwenden**, dann hörst du
   gleich eine Probe. Gefällt sie dir nicht, wählst du genauso die vorige wieder.

---

## Eine Stimme für alles

Die gewählte Stimme spricht auf Deutsch überall: Terminal, Dashboard, Mac, Chat-Fenster,
`mnemo voice`, Alarme und in Home Assistant samt App und Voice PE. Antworten in einer anderen
installierten Sprache behalten deren Stimme. Alexa spricht weiter mit ihrer eigenen.

Antwortet Home Assistant beim Wählen nicht, sagt die Seite das. Wähle die Stimme dann später
noch einmal.

---

## Sprechtempo ändern

Auf derselben Seite unter **Sprechtempo** wählst du normal, etwas schneller, schneller
oder sehr schnell. Es gilt für alle Stimmen und ab der nächsten Antwort, die Tonhöhe bleibt
gleich. In Home Assistant und auf dem Voice PE wirkt das Tempo nicht, dort spricht die Stimme normal. Nach der Auswahl hörst du gleich eine Probe.

---

## Was „verbessern" bedeutet

OmniVoice lernt nicht aus vielen Sätzen, sondern ahmt **eine** kurze Aufnahme nach
(am besten 3 bis 10 Sekunden). Viele Sätze aneinanderzuhängen würde die Stimme
verschlechtern. Mehr Aufnahmen helfen trotzdem: Mit jeder steigt die Chance auf eine
besonders gute Vorlage. Ob die Stimme dir **ähnlich** ist, misst der Server nicht,
das hörst nur du.

Jede Antwort wird außerdem auf dieselbe Lautstärke gebracht, egal welche Stimme spricht.

Alle Aufnahmen bleiben gespeichert (bis zu 30 je Stimme).

---

## Erfolgskontrolle

Die neue Stimme steht in der Liste als „geklont" und als „Antwortstimme"; eine
Sprachantwort klingt danach gleichmäßig in dieser Stimme.

---

## Typische Fehler

- **Pro Satz leicht andere Stimme:** Das ist die eingebaute *beschriebene* Stimme,
  die jedes Mal neu erzeugt wird. Eine **geklonte** Stimme (aus einer Aufnahme)
  behebt das — genau dafür ist diese Seite.
- **Aufnahme im Browser geht nicht:** Mikrofon-Freigabe fehlt oder kein HTTPS —
  dann eine Audiodatei hochladen.
- **„Text und Aufnahme passen nicht zusammen":** genau den angezeigten Satz lesen.
- **„Zu leise":** näher ans Mikrofon gehen. Die Lautstärke gleicht der Server an, feine
  Einzelheiten fehlen einer leisen Aufnahme aber.
- **„Hintergrundgeräusche" oder „übersteuert":** ruhigerer Raum bzw. mehr Abstand
  zum Mikrofon, dann noch einmal aufnehmen.
- **Direkt nach einer Änderung dauert die Probe länger:** Die Stimm-Engine lädt neu,
  meist rund zehn Sekunden.

---

## Rückgängig machen

Auf der Seite **„Wählen"** bei einer anderen Stimme (oder die eigene **löschen**)
— dann fällt die Antwortstimme auf die Standard-Assist-Stimme zurück. Aufnahmen
bleiben nur auf deinem Server (nicht in Git/Paket, nicht im Web).

---

## Weiterführende Artikel

- [Ollama](ollama.md) — das Sprachmodell hinter den Antworten
- [Home Assistant](home-assistant.md) — die Sprachsteuerung
