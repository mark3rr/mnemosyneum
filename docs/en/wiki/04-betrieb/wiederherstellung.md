# Restore

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/wiederherstellung.md)

What to do when something broke or was accidentally overwritten.

---

## Goal

After this article you know how to get back an accidentally changed or deleted
file and how to get a running server again after a total failure.

---

## Requirements

- For single files: access to the server and a basic understanding of
  [Backups](backups.md) (what is backed up in Git at all).
- For a total failure: a copy of the Git repository outside the server (see
  [Backups](backups.md)).

---

## Step by step

### Restoring a single file (e.g. an accidentally overwritten knowledge object)

1. Check what changed:
   ```
   git status
   git diff -- <path-to-file>
   ```
2. Reset the file to the last committed state:
   ```
   git checkout HEAD -- <path-to-file>
   ```
   **Caution:** this irreversibly discards every change to this file since the
   last commit. When unsure, look at `git diff` carefully first.

### The whole server failed (hardware defect, accidentally deleted directory)

Short version:

1. Prepare new hardware/installation (Debian 12 or 13, optionally OpenMediaVault).
2. Get the Git repository from the external copy into the same place:
   `/Mnemosyneum`.
   **Easiest from here:** use the installer – it does steps 3 to 4a and more (see
   [Installing Mnemosyneum](../00-einstieg/installation.md)). Copy back the backed-up
   `.env` and key files first so the installer doesn't generate new passwords.
3. Start all service groups in this order:
   ```
   docker compose -f compose/ki/ollama.yml -p ki up -d
   docker compose -f compose/smarthome/homeassistant.yml -p smarthome up -d
   docker compose -f compose/smarthome/zigbee2mqtt.yml -p smarthome up -d
   docker compose -f compose/smarthome/mosquitto.yml -p smarthome up -d
   docker compose -f compose/wiki/mediawiki.yml -p wiki up -d
   docker compose -f compose/medien/immich.yml -p medien up -d
   docker compose -f compose/medien/navidrome.yml -p medien up -d
   docker compose -f compose/medien/jellyfin.yml -p medien up -d
   docker compose -f compose/security/vaultwarden.yml -p security up -d
   docker compose -f compose/system/proxy.yml -p system up -d
   ```
4. Download the AI models again (they weren't part of the Git backup, see
   [Backups](backups.md)):
   ```
   docker exec ollama ollama pull qwen3:8b
   docker exec ollama ollama pull bge-m3
   ```
4a. Seed the Open WebUI configuration (German default model, prompt suggestions,
   RAG filter) – `services/ki/openwebui/data/webui.db` is not part of the Git
   backup either:
   ```
   python3 scripts/openwebui_seed_config.py
   ```
   Safe to run repeatedly (idempotent).
5. Credentials that weren't in Git (Home Assistant `secrets.yaml`,
   `compose/wiki/.env`, n8n credentials, Open WebUI account, the Ask API keys under
   `config/mnemo/`) must be recreated or restored from your own separate note – the
   full list with how to create/restore each is in `developer-kit/SECRETS.md`.
6. Host-side setup that isn't in Git: link the `mnemo` command
   (`ln -sfn /Mnemosyneum/scripts/mnemo /usr/local/bin/mnemo`; the installer's
   `services` phase does this) and, if voice control/command centre are to be used,
   install and log in to the Claude Code CLI.
7. Check whether everything runs again: `mnemo doctor` or
   `sudo scripts/install/mnemosyneum-install.sh --phase verify`.

---

## Verification

- Single file: `git diff -- <path>` shows no difference any more.
- Whole server: `docker ps` shows all programs with status `Up`, and Home Assistant
  and Open WebUI open in the browser.

---

## Common problems

- **`git checkout HEAD -- <file>` applied to the wrong file:** always check
  `git diff` first – this step itself can't be undone if you continued working in
  between.
- **AI models or credentials missing after the restore:** expected, see steps 4/5 –
  not a restore error but the known gap in the [Backups](backups.md).
- **"permission denied" on `knowledge/` files after a rebuild:** the file owner
  doesn't match the user n8n uses internally:
  ```
  chown -R 1000:1000 knowledge/
  ```

---

## Undo

`git checkout HEAD -- <file>` itself can't be undone directly – if the file was
committed before, find the previous state via `git log -- <file>` and go back to a
specific earlier commit.

---

## Further reading

- [Backups](backups.md) – what can be restored at all
- [Knowledge objects](../03-wissenssystem/wissensobjekte.md) – the name collision
  case that prompted the first section above
