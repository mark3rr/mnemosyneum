# Ollama

Das Programm, das die KI-Sprachmodelle selbst auf dem Server ausführt.

---

## Ziel

Nach diesem Artikel weißt du, was Ollama tut, kannst nachsehen, welche
Modelle installiert sind, und weißt, wie du prüfst, ob die Grafikkarte
tatsächlich genutzt wird.

---

## Voraussetzungen

Zugang zum Server selbst, um Befehle einzugeben.

---

## Schritt-für-Schritt-Anleitung

1. **Was Ollama ist, in einem Satz:** Ollama lädt KI-Sprachmodelle
   (fertig trainierte "Gehirne" für Text) herunter und stellt sie den
   anderen Programmen (vor allem [Open WebUI](open-webui.md) und
   [n8n](n8n.md)) zur Verfügung. Du benutzt Ollama normalerweise nicht
   direkt, sondern über Open WebUI.
2. **Installierte Modelle auflisten:**
   ```
   docker exec ollama ollama list
   ```
   Zeigt Name, Größe und letzte Nutzung jedes installierten Modells.
3. **Ein neues Modell installieren** (z. B. `qwen3:8b`):
   ```
   docker exec ollama ollama pull qwen3:8b
   ```
4. **Prüfen, ob die Grafikkarte (GPU) tatsächlich genutzt wird** (nicht
   nur erkannt): während eine Anfrage läuft (z. B. im Chat eine Frage
   gestellt),
   ```
   nvidia-smi
   ```
   auf dem Server ausführen — läuft eine Ollama-Anfrage, taucht
   `ollama` kurz in der Prozessliste mit Speichernutzung auf.
   `docker exec ollama ollama ps` zeigt „100% GPU", wenn das Modell
   vollständig auf der Grafikkarte läuft.

---

## Erfolgskontrolle

`docker exec ollama ollama list` zeigt mindestens ein Modell, und dieses
Modell lässt sich in Open WebUI auswählen und tatsächlich befragen.

---

## Typische Fehler

- **Antwort sehr langsam:** Wenn `nvidia-smi` während einer Anfrage keine
  Ollama-Aktivität zeigt, läuft die Berechnung auf dem Prozessor statt der
  Grafikkarte — spürbar langsamer. Das war schon einmal ein reales Problem
  (Fahrer-/Treiberproblem nach einem Update) und wurde behoben, siehe
  `developer-kit/DOCKER.md`, Abschnitt "GPU Access" für Entwickler-Details.
- **"model not found":** Das gewünschte Modell wurde noch nicht
  heruntergeladen — Schritt 3 ausführen.
- **Download bricht ab oder ist sehr langsam:** Modelle sind mehrere
  Gigabyte groß — bei langsamer Internetverbindung dauert das
  entsprechend. Einfach erneut anstoßen, `ollama pull` setzt fort statt
  neu zu beginnen.
- **Grafikspeicher (VRAM) wirkt voll, obwohl nichts passiert:** normal.
  Ollama hält das Modell nach einer Anfrage einige Minuten im
  Grafikspeicher, damit die nächste Antwort sofort kommt.

---

## Rückgängig machen

Ein Modell wieder entfernen (gibt Speicherplatz frei):
```
docker exec ollama ollama rm <modellname>
```
Das betrifft nur dieses eine Modell — andere installierte Modelle und
alle Chats in Open WebUI bleiben unberührt.

---

## Dienst-Referenz

### Zweck

Lokaler Sprachmodell-Server — führt alle KI-Modelle direkt auf der
Server-Hardware aus, keine Cloud-Anbindung nötig.

### Architektur und Einordnung

Ein Container mit GPU-Zugriff (NVIDIA), Modelle liegen als
Binärdaten außerhalb von Git. Volle Architektur:
`developer-kit/DOCKER.md`, Abschnitt "GPU Access".

**Modellwahl (ADR-0138):** Welches Chat- und Coding-Modell mit welchem
Kontextfenster läuft, steht zentral in `config/mnemo/ki-modelle.json`
(Vorlage `ki-modelle.example.json`). Chat, Wissens-Antworten, Open WebUI,
Chat-Import, Alarme und Nachtschicht lesen alle diese Datei.

| Grafikkarte | Chat | Coding | Kontext |
|---|---|---|---|
| 6 GB (Vorlage) | `qwen3:8b` | `qwen2.5-coder:7b` | 8.192 Tokens |
| 24 GB | `qwen3:30b-a3b-instruct-2507-q4_K_M` | `qwen3-coder:30b` | 32.768 Tokens |

Auf einer 24-GB-Karte gemessen: etwa 80 Tokens pro Sekunde, Modell ganz
auf der Grafikkarte (20 GB), Laden etwa 8 Sekunden. Beim Chat-Modell die
**Instruct**-Variante nehmen: Das einfache `qwen3:30b-a3b` ignoriert
„Denken aus“ und schreibt vor jeder Antwort einen langen Denkblock.

Umstellen: Modell laden (`docker exec ollama ollama pull …`), Datei
anpassen, `scripts/openwebui_seed_config.py --force`, dann
`systemctl restart mnemo-ask-api mnemo-job-api mnemo-alexa-bruecke
mnemosyneum-alarme mnemo-transkript`.

- `bge-m3` (Suchmodell für die Wissensdatenbank) läuft bewusst auf dem
  **Prozessor**, damit es dem Chat-Modell keinen Grafikspeicher wegnimmt.
- Flash Attention und 8-Bit-Zwischenspeicher sind eingeschaltet
  (`compose/ki/ollama.yml`). Nur dadurch passt das Kontextfenster ganz auf
  die Karte (ADR-0086).
- Version 0.17.7 ist bewusst festgehalten: neuere Ollama-Versionen
  brauchen NVIDIA-Treiber 550+ und laufen sonst nur auf dem Prozessor
  (ADR-0088). Prüfen: `docker exec ollama ollama ps` → „100% GPU".

### Steckbrief

| Feld | Wert |
|---|---|
| URL | Kein eigenes Web-UI — über [Open WebUI](open-webui.md) genutzt |
| Ports | `127.0.0.1:11434` (nur auf dem Server selbst; Editoren über den Proxy, siehe unten) |
| Compose-Datei | `compose/ki/ollama.yml` |
| Containername | `ollama` |
| Image | `ollama/ollama` (Digest-gepinnt) |
| Netzwerke | `ai-network` |
| Datenverzeichnisse | `services/ki/ollama` (Modell-Dateien) |
| Bind Mounts / Volumes | keine weiteren |

### Backup und Wiederherstellung

Modelle sind große, reproduzierbare Binärdaten (`ollama pull`) — nicht
gesichert, bei Bedarf einfach neu heruntergeladen. Siehe
`docs/architecture/DISASTER-RECOVERY.md`.

### Benutzerverwaltung

Kein eigenes Benutzerkonto — Zugriff nur über Open WebUI (dort mit
Konto) oder direkt über die API (kein Auth).

### Passwortverwaltung

Entfällt, da kein Login-System.

### API-Keys

Die Ollama-API selbst hat keine Anmeldung; sie ist deshalb nur auf
`127.0.0.1` erreichbar. Editoren im Heimnetz (z. B. Continue in VS Code)
nutzen `https://<server>/ollama/` über den Proxy **mit Schlüssel**
(`MNEMO_OLLAMA_KEY` in `config/mnemo/proxy.env`, siehe
[Coding-Assistent](coding-assistent.md)).

### Reverse-Proxy- und TLS-Konfiguration

Der Port ist nur lokal (`127.0.0.1:11434`) offen; Container erreichen
Ollama über das `ai-network`. Von anderen Geräten nur über den Proxy-Pfad
`/ollama/` mit Schlüssel (HTTPS).

### Abhängigkeiten

Host-GPU für beschleunigte Inferenz (läuft auch ohne, dann langsamer
über CPU).

### Healthcheck

Docker-Healthcheck aktiv (`ollama list`,
`docker ps --filter name=ollama`).

### Updateprozess

```bash
docker compose -p ki -f compose/ki/ollama.yml pull ollama
docker compose -p ki -f compose/ki/ollama.yml up -d ollama
```

### Wartungsaufgaben

Nicht mehr benötigte Modelle gelegentlich entfernen (s. u.,
"Rückgängig machen") — Modelldateien sind mehrere GB groß.

### Troubleshooting

Siehe „Typische Fehler" oben.

### Modell dauerhaft geladen

Seit dem 25.12.2026 bleibt das Chat-/Sprachmodell **dauerhaft im Speicher der
Grafikkarte** (`OLLAMA_KEEP_ALIVE=-1`, ADR-0208) und wird nicht mehr nach
Leerlauf entladen. So starten Sprachantworten (Terminal, Home-Assistant-Assist)
**ohne Nachladepause**. Möglich macht das die zweite Grafikkarte: Karte 0 ist
dem Chat-/Sprachmodell gewidmet, Karte 1 trägt das Coder-Modell, die
Spracherkennung und die 3D-aus-Fotos-Jobs. Mit nur einer Karte lässt sich der
Wert in `compose/ki/ollama.yml` wieder auf z. B. `30m` stellen.

### Bekannte Einschränkungen

Die API hat keine eigene Benutzerverwaltung; Schutz über lokale Bindung
und den Proxy-Schlüssel (s. o.).

---

## Weiterführende Artikel

- [Open WebUI](open-webui.md) — wo du die Modelle tatsächlich benutzt
- [n8n](n8n.md) — nutzt Ollama auch automatisiert, ohne Chat-Fenster
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
- [Glossar](../05-referenz/glossar.md) — Begriffe "Modell", "GPU"
