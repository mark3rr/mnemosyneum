# Sprachpakete – weitere Sprachen

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/07-sprache-ueberall/sprachpakete.md)

Mnemosyneum versteht, schreibt und spricht neben Deutsch weitere Sprachen.
Welche, wählst du selbst und installierst sie bei Bedarf nach (ADR-0157).

---

## Ziel

Nach diesem Artikel kannst du eine Sprache nachinstallieren, sie in Home
Assistant und im Chat nutzen und wieder entfernen.

---

## Voraussetzungen

- Job-API-Schlüssel mit Verwalterrechten.
- Für Home Assistant: ein Langzeit-Token in
  `config/mnemo/zugaenge/ha-sprachen.secret` (sonst wird der Token der
  Kamera-Kachel `ha-kameras.secret` benutzt).

---

## Schritt-für-Schritt-Anleitung

1. **Kachel „Sprachen“** öffnen (Adresse `/sprachen`).
2. Unter **Sprache hinzufügen** suchen (z. B. „Französisch“, „Türkçe“, „es“),
   bei mehreren Stimmen eine wählen und **Installieren** antippen. Die
   Stimme (60–120 MB) wird geladen und anhand ihrer Prüfsumme kontrolliert.
3. **Hörprobe** spielt einen Beispielsatz.
4. Nutzen:
   - **Home Assistant:** Es gibt jetzt die Assist-Pipeline „Mnemosyneum
     (Français)“. In der HA-App beim Sprachassistenten diese Pipeline wählen
     oder einem Satelliten zuweisen. Wissensfragen, Hausbefehle und feste
     Antworten kommen dann in dieser Sprache.
   - **iPhone- und Watch-App:** Einstellungen → „Sprache der Antworten“
     (Standard: Gerätesprache). „Fragen“ antwortet dann in dieser Sprache.
   - **Chat (Open WebUI):** Frag einfach in der Sprache. Mnemosyneum antwortet
     in der Sprache der Frage, und „Vorlesen“ nimmt automatisch die Stimme
     dieser Sprache.
5. **Entfernen** löscht Stimme und Pipeline. Deutsch ist die Grundsprache und
   bleibt.

---

## Erfolgskontrolle

In HA unter *Einstellungen → Sprachassistenten* steht die neue Pipeline. Im
Chat liest „Vorlesen“ eine französische Antwort mit französischer Stimme.

---

## Typische Fehler

- **„Home-Assistant-Pipeline nicht angelegt“:** Token fehlt oder ist
  abgelaufen. Token-Datei anlegen und die Sprache erneut installieren.
- **Vorlesen nutzt die deutsche Stimme:** Der Satz ist zu kurz, um die Sprache
  zu erkennen, oder die Sprache ist nicht installiert.
- **Antwort kommt auf Deutsch:** Im Chat in der gewünschten Sprache fragen. In
  HA die Pipeline der Sprache wählen.

---

## Rückgängig machen

**Entfernen** auf der Seite oder
`python3 scripts/sprachen/sprachpakete.py entfernen <code>`.

---

## Dienst-Referenz

### Zweck

Mehrsprachigkeit ohne Cloud: Verstehen (Whisper medium, ~100 Sprachen),
Schreiben (Chat-Modell qwen3) und Sprechen (Piper-Stimmen, etwa 60 Sprachen)
laufen alle lokal.

### Architektur und Einordnung

- `scripts/sprachen/sprachpakete.py`: Katalog (Piper `voices.json`, wöchentlich
  aktualisiert), Installieren und Entfernen, Assist-Pipelines über die
  Websocket-API von HA und die Spracherkennung für das Vorlesen.
- Seite `/sprachen` der Job API (`scripts/jobs/static/sprachen_ui.html`).
- Der HA-Agent „Mnemosyneum“ nimmt alle Sprachen an und gibt die Sprache der
  Pipeline an die Ask API weiter. Die Ask API verlangt dann die Antwort in
  dieser Sprache.
- TTS-Brücke (`scripts/rag/tts_server.py`): Sie erkennt die Sprache einer
  Antwort und nimmt die Stimme der installierten Sprache. Deutsch behält die
  zentrale Stimme.

### Steckbrief

| | |
|---|---|
| Stimmen | `services/voice/piper-voices/` (nicht in Git, nach Neuinstallation `sprachpakete.py nachladen`, der Installer macht das) |
| Zustand | `config/mnemo/sprachen.json` |
| HA | eine Pipeline je Sprache, Name „Mnemosyneum (<Sprache>)“ |
| Seite | `/sprachen` (nur Verwalter) |

### Bekannte Einschränkungen

- Die Oberflächen der Mnemosyneum-Seiten gibt es auf Deutsch und Englisch.
- Die Spracherkennung fürs Vorlesen ist einfach (Schriftzeichen und häufige
  Wörter); sehr kurze Sätze bleiben bei der gewählten Stimme.
- Die Qualität der Antworten hängt von der Sprache ab; gängige Sprachen
  klappen gut.

---
