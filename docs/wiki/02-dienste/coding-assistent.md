# Coding-Assistent (lokal): Mnemo-Coder

## Ziel

Code erklären, schreiben und prüfen lassen -- **lokal auf dem Mnemosyneum**,
ohne Cloud: im Chat (Open WebUI) und direkt im Editor (VS Code), inklusive
Autovervollständigung beim Tippen.

## Was dahintersteckt

| Modell | Größe | Wofür |
|---|---|---|
| `qwen2.5-coder:7b` → **Mnemo-Coder** (Grafikkarte mit 6 GB) | ~4,7 GB | Chat: erklären, schreiben, Fehler finden |
| `qwen3-coder:30b` → **Mnemo-Coder** (Grafikkarte mit 24 GB) | ~18 GB | dasselbe, deutlich besser, Kontext 32.768 Tokens |
| `qwen2.5-coder:1.5b` | ~1 GB | Autovervollständigung im Editor (sehr schnell) |

Welches Modell hinter „Mnemo-Coder“ steckt, steht zentral in
`config/mnemo/ki-modelle.json` (Eintrag `coder`, Vorlage:
`ki-modelle.example.json`). Nach einer Änderung:
`scripts/openwebui_seed_config.py --force`. „Mnemo-Coder“ ist ein eigenes
Modell in Open WebUI mit fester Anweisung: Deutsch, sauberer Code mit
Kommentaren, nachfragen statt raten (eingerichtet von
`scripts/openwebui_seed_config.py`, Installer-Phase `ai`).

Für große Umbauten bleibt der Cloud-Agent (Sprint/Task) die stärkere
Wahl; der lokale Assistent ist für schnelle Fragen, Schnipsel und
Autovervollständigung gedacht -- offline und privat.

## Im Chat benutzen

1. Dashboard → Kachel **„Coding-Assistent“** (öffnet Open WebUI mit
   Mnemo-Coder vorgewählt), oder in Open WebUI oben das Modell
   „Mnemo-Coder“ wählen.
2. Frage stellen oder Code einfügen.

## In VS Code benutzen (Continue)

Die Ollama-API ist nicht mehr offen im Heimnetz, sondern nur über den
Proxy **mit Schlüssel** erreichbar: `https://mnemo-start.fritz.box/ollama/`
(über VPN/Port-Modus: `https://mnemosyneum.fritz.box:1443/ollama/`).

1. **Schlüssel holen** (auf dem Server, nur root):
   `sudo grep MNEMO_OLLAMA_KEY /Mnemosyneum/config/mnemo/proxy.env`
   -- am besten in Vaultwarden ablegen.
2. **Zertifikat** des Mnemosyneums auf den Mac laden:
   `https://<server-ip>/downloads/root.crt` → z. B. als
   `~/mnemosyneum-root.crt` speichern (VS Code-Erweiterungen nutzen nicht
   den Schlüsselbund, daher die Datei).
3. In VS Code die Erweiterung **Continue** installieren.
4. Continue → Einstellungen → `config.yaml` öffnen und eintragen:

```yaml
name: Mnemosyneum
version: 1.0.0
schema: v1
models:
  - name: Mnemo-Coder
    provider: ollama
    model: qwen2.5-coder:7b   # bzw. das Modell aus ki-modelle.json, z. B. qwen3-coder:30b
    apiBase: https://mnemo-start.fritz.box/ollama
    roles: [chat, edit, apply]
    requestOptions:
      headers:
        Authorization: Bearer <DEIN-SCHLÜSSEL>
      caBundlePath: /Users/<du>/mnemosyneum-root.crt
  - name: Mnemo-Autocomplete
    provider: ollama
    model: qwen2.5-coder:1.5b
    apiBase: https://mnemo-start.fritz.box/ollama
    roles: [autocomplete]
    requestOptions:
      headers:
        Authorization: Bearer <DEIN-SCHLÜSSEL>
      caBundlePath: /Users/<du>/mnemosyneum-root.crt
```

## Erfolgskontrolle

- Im Chat antwortet „Mnemo-Coder“; unten im Dashboard steht unter „KI“
  das geladene Modell.
- In VS Code: Continue-Chat antwortet, beim Tippen erscheinen graue
  Vorschläge.
- Ohne Schlüssel liefert `/ollama/` „401 Schlüssel fehlt oder ist falsch“.

## Typische Fehler

- **401:** Schlüssel falsch oder `Bearer ` vergessen.
- **Zertifikatsfehler in VS Code:** `caBundlePath` prüfen (Datei aus
  Schritt 2).
- **Langsam:** Chat-Modell und Mnemo-Coder teilen sich die GPU; wechselt
  man zwischen ihnen, wird das jeweils andere ausgeladen (wenige Sekunden).

## Technischer Hintergrund

- Ollama ist seit 2026-11-12 nur noch an `127.0.0.1:11434` gebunden
  (`compose/ki/ollama.yml`); Host-Werkzeuge und Container erreichen es wie
  bisher.
- Der Proxy prüft den Schlüssel (`MNEMO_OLLAMA_KEY` aus
  `config/mnemo/proxy.env`, nicht in Git; Caddyfile, Snippet `dashboard`).
