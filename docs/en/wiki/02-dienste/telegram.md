# Telegram: chat with Mnemosyneum

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/telegram.md)

You can ask Mnemosyneum over **Telegram**. Your message goes to the local
knowledge base and the answer comes back with its sources. Only **allow-listed**
chats are answered; the service is **off** by default until you set it up.

## Setup

1. **Create a bot:** in Telegram, message **@BotFather**, send `/newbot` and
   follow the steps. You get a **bot token**.
2. **Find your chat ID:** start your new bot and send it any message. While you
   are not yet allow-listed, it replies with your **chat ID**.
3. **Knowledge-base key:** add a `"telegram-bridge"` entry with its own `key` and
   `"nur_fragen": true` to `config/mnemo/api-clients.json` (like the other clients). The bot
   then only answers questions: no custom commands, no lists, nothing private. You need this key next.
4. **Create the config** (`config/mnemo/zugaenge/telegram.json`, mode 0600):

   ```json
   {
     "enabled": true,
     "token": "<bot token from @BotFather>",
     "allowlist": [123456789],
     "ask_key": "<key from api-clients.json>"
   }
   ```

   Put your chat ID from step 2 into `allowlist` (several are allowed).
5. **Start the service:** `sudo systemctl enable --now mnemo-telegram`. The bot
   then answers your questions.

## Security

- The token stays local (0600, not in git or the package) and leaves the server
  only to `api.telegram.org` – the network policy must allow that.
- Only chat IDs in the allowlist are answered; everyone else is just told their
  chat ID, and nothing is forwarded.
- The bot only reads and replies – it changes nothing.

Design and rationale: ADR-0187.
