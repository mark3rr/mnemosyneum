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

Ein Container mit GPU-Zugriff (NVIDIA GTX 1660), Modelle liegen als
Binärdaten außerhalb von Git. Volle Architektur:
`developer-kit/DOCKER.md`, Abschnitt "GPU Access".

**Stand November 2026:**
- Installierte Modelle: `qwen3:8b` (Chat, auf der Grafikkarte, Kontext
  8192 Tokens), `bge-m3` (Suchmodell für die Wissensdatenbank, läuft
  bewusst auf dem **Prozessor**, damit es nicht mit qwen um die 6 GB
  Videospeicher konkurriert), `llama3` (installiert, kein Standard).
- Flash Attention und 8-Bit-Zwischenspeicher sind eingeschaltet
  (`compose/ki/ollama.yml`) -- nur dadurch passt qwen3 mit 8192 Tokens
  ganz auf die Karte (ADR-0086).
- Version 0.17.7 ist bewusst festgehalten: neuere Ollama-Versionen
  brauchen NVIDIA-Treiber 550+ und laufen sonst nur auf dem Prozessor
  (ADR-0088). Prüfen: `docker exec ollama ollama ps` → „100% GPU".

### Steckbrief

| Feld | Wert |
|---|---|
| URL | Kein eigenes Web-UI — über [Open WebUI](open-webui.md) genutzt |
| Ports | `:11434` (extern, direkt exponiert, kein TLS — siehe Einschränkungen) |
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

Kein API-Key — die Ollama-API ist unauthentifiziert, abgesichert nur
durch fehlende Erreichbarkeit von außerhalb des LAN.

### Reverse-Proxy- und TLS-Konfiguration

**Nicht** hinter `mnemo-proxy` — direkt auf `0.0.0.0:11434` exponiert,
kein TLS. Bewusst dokumentierter, nicht automatisch behobener Zustand,
siehe `docs/architecture/SYSTEM_ATLAS.md`, Abschnitt „Sicherheitsstatus",
und `docs/TODO.md`.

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

### Bekannte Einschränkungen

Direkt exponiert ohne TLS (s. o.) — akzeptiertes Risiko, kein
Internet-Exposure des Hosts insgesamt.

---

## Weiterführende Artikel

- [Open WebUI](open-webui.md) — wo du die Modelle tatsächlich benutzt
- [n8n](n8n.md) — nutzt Ollama auch automatisiert, ohne Chat-Fenster
- [Service-Übersicht](../01-systemueberblick/service-uebersicht.md)
- [Glossar](../05-referenz/glossar.md) — Begriffe "Modell", "GPU"
