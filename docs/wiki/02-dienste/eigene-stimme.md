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

1. Öffne im Dashboard die Seite **Eigene Stimme** (`/stimme.html`).
2. Schreib den **Satz**, den du vorliest, ins Textfeld (OmniVoice braucht den
   gesprochenen Text, um die Stimme zu klonen).
3. **Nimm 5–20 Sekunden auf** (ruhiger Raum) — oder lade eine Aufnahme hoch, in
   der genau dieser Satz gesprochen wird.
4. Gib der Stimme einen **Namen** und klicke **Stimme anlegen**. Die
   Stimm-Engine lädt dabei kurz neu.
5. In der Liste **„Wählen"** — ab dann antwortet Mnemosyneum (Terminal, Sprache,
   Mac) in dieser Stimme.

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
- **Klingt unsauber:** kürzere, ruhige Aufnahme ohne Nebengeräusche nehmen; der
  eingegebene Text muss dem Gesprochenen entsprechen.

---

## Rückgängig machen

Auf der Seite **„Wählen"** bei einer anderen Stimme (oder die eigene **löschen**)
— dann fällt die Antwortstimme auf die Standard-Assist-Stimme zurück. Aufnahmen
bleiben nur auf deinem Server (nicht in Git/Paket, nicht im Web).

---

## Weiterführende Artikel

- [Ollama](ollama.md) — das Sprachmodell hinter den Antworten
- [Home Assistant](home-assistant.md) — die Sprachsteuerung
