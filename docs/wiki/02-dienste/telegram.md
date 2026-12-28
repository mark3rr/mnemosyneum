# Telegram: mit Mnemosyneum chatten

🇬🇧 [English](../../en/wiki/02-dienste/telegram.md) · 🇩🇪 **Deutsch**

Du kannst Mnemosyneum über **Telegram** fragen. Deine Nachricht geht an die
lokale Wissensbasis, die Antwort kommt mit Quellen zurück. Es antworten nur
**freigeschaltete** Chats; der Dienst ist standardmäßig **aus**, bis du ihn
einrichtest.

## Einrichten

1. **Bot anlegen:** Schreibe in Telegram an **@BotFather**, sende `/newbot` und
   folge den Schritten. Du bekommst einen **Bot-Token**.
2. **Chat-ID herausfinden:** Starte deinen neuen Bot und schreibe ihm irgendetwas.
   Solange du noch nicht freigeschaltet bist, antwortet er mit deiner **Chat-ID**.
3. **Schlüssel für die Wissensbasis:** Trage in `config/mnemo/api-clients.json`
   einen Eintrag `"telegram-bridge"` mit einem eigenen `key` und
   `"nur_fragen": true` ein (wie die anderen Clients). Damit beantwortet der Bot nur
   Fragen: keine eigenen Sprachbefehle, keine Listen, nichts Privates. Diesen Schlüssel brauchst du gleich.
4. **Konfiguration anlegen** (`config/mnemo/zugaenge/telegram.json`, Rechte 0600):

   ```json
   {
     "enabled": true,
     "token": "<Bot-Token von @BotFather>",
     "allowlist": [123456789],
     "ask_key": "<key aus api-clients.json>"
   }
   ```

   Trage unter `allowlist` deine Chat-ID aus Schritt 2 ein (mehrere möglich).
5. **Dienst starten:** `sudo systemctl enable --now mnemo-telegram`. Danach
   beantwortet der Bot deine Fragen.

## Sicherheit

- Der Token liegt nur lokal (0600, nicht in Git oder im Paket) und verlässt den
  Server nur zu `api.telegram.org` – das muss die Netzrichtlinie erlauben.
- Nur Chat-IDs in der Zulassungsliste werden beantwortet; alle anderen bekommen
  nur ihre Chat-ID genannt, nichts wird weitergeleitet.
- Der Bot liest und antwortet nur – er ändert nichts.

Technik und Entscheidung: ADR-0187.
