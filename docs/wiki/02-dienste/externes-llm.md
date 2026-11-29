# Externes LLM anbinden (optional)

Mnemosyneum rechnet standardmäßig **lokal** (Ollama). Zusätzlich lässt sich ein
**externes, OpenAI-kompatibles** Modell per API-Key anbinden – z. B. ein
stärkeres Modell für kniffligere Fragen. **Lokal bleibt immer der Standard**;
das externe Modell wird nur genutzt, wenn du es einschaltest, und bei einem
Fehler (Netz/Key/Anbieter) fällt alles automatisch auf lokal zurück.

---

## Was geht

- **Generisch OpenAI-kompatibel:** ein Feld für **Base-URL** (mit `/v1`),
  **Modellname** und **API-Key**. Deckt OpenAI, OpenRouter, Mistral, Groq,
  Together, eigene Proxys u. v. m. ab.
- **Zwei Einsatzorte**, einzeln zuschaltbar:
  - **Wissens-Chat & Nemo** (die Ask-API) – wirkt **sofort** nach dem Speichern.
  - **Open WebUI** (das Chat-Fenster) – der externe Anbieter kommt dort als
    zusätzliche Modellauswahl hinzu; Open WebUI wird dafür einmal neu gestartet.

---

## Einrichten

1. Dashboard-Kachel **„Externes LLM"** öffnen (oder `…/externes-llm`).
2. Oben den **Mnemosyneum-API-Schlüssel** eingeben (wie bei den anderen
   Werkzeug-Seiten; nur Administratoren dürfen speichern).
3. **Base-URL**, **Modell** und **API-Key** des Anbieters eintragen,
   auswählen, wofür es gelten soll (Wissen/Nemo und/oder Open WebUI),
   **„Aktiv"** einschalten.
4. **„Verbindung testen"** prüft den Anbieter, **„Speichern"** übernimmt.

Fertig. Für Nemo einfach weiter sprechen – die Antworten kommen dann vom
externen Modell (sonst wie gehabt lokal).

---

## Sicherheit (wichtig)

- Der **API-Key ist ein Geheimnis.** Er liegt mit Rechten `0600` unter
  `config/mnemo/zugaenge/externes-llm.json` – dieser Ordner ist komplett aus
  Git und dem Installationspaket ausgeschlossen.
- Die Oberfläche zeigt einen gesetzten Key **nur maskiert** („••••" + letzte 4
  Zeichen); der Klartext wird nie an den Browser zurückgegeben. Lässt du das
  Key-Feld beim Speichern leer, bleibt der gespeicherte Key erhalten.
- Für Open WebUI wird der Key in `generated/externes-llm.env` geschrieben
  (ebenfalls `0600`, nicht im Paket) und von der Compose eingebunden.

> Hinweis: Mit einem externen Anbieter verlassen die **Fragen** (und der aus der
> Wissensbasis mitgegebene Kontext) dein Haus Richtung Anbieter. Wenn alles
> lokal bleiben soll, lass das externe Modell einfach aus – Mnemosyneum
> funktioniert vollständig mit Ollama.

---

## Teile im Überblick

| Was | Wo |
|---|---|
| Einstellungen (Secret) | `config/mnemo/zugaenge/externes-llm.json` (0600, nicht im Paket) |
| Vorlage (im Paket) | `config/mnemo/externes-llm.example.json` |
| Anbindung Ask-API | `scripts/rag/externes_llm.py` (+ `core.py`, mit Fallback) |
| Oberfläche + Endpunkte | `scripts/jobs/static/externes_llm_ui.html`, `scripts/jobs/job_api.py` |
| Open-WebUI-Anwenden | `scripts/ki/externes-llm-anwenden.sh` → `generated/externes-llm.env` |

---

## Weiterführende Artikel

- [Ollama](ollama.md) – das lokale Standard-Modell
- [Open WebUI](open-webui.md) – das Chat-Fenster
