# Wake-Word-Automatik (Paket-Vorlage)

Dieser Ordner ist die **getrackte Quelle** der Wake-Word-Automatik für die
Home Assistant Voice PE („Nemo"). Der Installer rollt die Skripte nach
`generated/wakeword/` aus und richtet dort die Laufzeit ein.

## Trennung Code ↔ private Daten (wichtig)

Hier liegt **nur Code**. Alles Private/Reproduzierbare bleibt unter
`generated/wakeword/` (per `.gitignore` ausgeschlossen) und kommt **nie** ins
Git/Paket:

- `samples_real/`, `samples_real_negativ/` — **echte Stimmaufnahmen** der Familie
  (persönliche Daten),
- `venv/`, geklonte Repos (`microWakeWord`, `piper-sample-generator`),
- Modelle (`*.tflite`), Features, trainierte Zwischenstände, Marker.

## Dateien

| Datei | Zweck |
|---|---|
| `recorder.py` | Aufnahmeseite (Port 5071, über Caddy `/nemo-sammeln/`): Weckwort- **und** Negativ-Beispiele einsprechen. |
| `train_wakeword.py` | Kombiniertes Training (synthetisch + echte Positive + Negative), GPU mit CPU-Fallback. |
| `naechtliche-aktualisierung.sh` | Nachts: bei neuen Aufnahmen neu trainieren → Firmware bauen → OTA. Behält die Erkennungsschwelle. |
| `download_shared.py` | Lädt geteilte Negativ-/Sprachdatensätze (Hugging Face) für das Training. |
| `setup.sh` | Richtet die Trainingsumgebung ein (venv, microWakeWord, piper-sample-generator, Modelle). |

## Voraussetzungen, die der Installer/`setup.sh` NICHT automatisch beschaffen kann

- **OTA-Ziel-IP** der Voice PE: in `config/mnemo/zugaenge/voice-pe-nemo.json`
  das Feld `geraet_ip` setzen (nicht im Paket, weil LAN-Adresse = privat).
- **Deutsche Piper-Stimmen** unter
  `generated/wakeword/piper-sample-generator/models/de/*.onnx` — erzeugen die
  synthetischen Positiv-Beispiele. Ohne sie trainiert `train_wakeword.py` nur
  aus echten Aufnahmen. Von den Piper-Releases laden und dort ablegen.

Hintergrund und Bedienung: siehe
`docs/wiki/07-sprache-ueberall/voice-pe-nemo.md`.
