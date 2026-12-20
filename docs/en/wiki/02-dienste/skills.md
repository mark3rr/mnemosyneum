# Skills: install extensions

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/skills.md)

With **`mnemo skill`** you install a small extension ("skill") from a Git repo
(or a local folder) into Mnemosyneum -- without a foreign marketplace. Two kinds
exist for now:

- **`dashboard-tile`** – an extra **tile** on the dashboard (a link).
- **`openwebui-tool`** – a **tool for Open WebUI** (a Python file).

Important: third-party code is untrusted. A skill is first only fetched into a
**quarantine** (nothing is executed), and becomes active **only after you have
reviewed and enabled it**.

## Flow

```
mnemo skill add <git-url|folder> [ref]   # fetch (review only, nothing active)
mnemo skill show <name>                  # inspect description and files
mnemo skill enable <name>                # activate
mnemo skill list                         # all skills and their state
mnemo skill disable <name>               # switch off
mnemo skill remove <name>                # remove (delete the quarantine)
```

- A **tile** appears after `enable` the next time the dashboard opens (no
  restart needed).
- An **Open WebUI tool** stays in the quarantine; `enable` shows you the path to
  paste into Open WebUI (Admin → Werkzeuge) and enable there. That way
  third-party code runs only inside the already sandboxed Open WebUI.

## The `skill.json`

Every skill describes itself in a `skill.json` at its root:

```json
{
  "name": "wetter",
  "version": "0.1.0",
  "kind": "dashboard-tile",
  "title": "Wetter",
  "title_en": "Weather",
  "description": "Aktuelles Wetter",
  "description_en": "Current weather",
  "author": "Name",
  "license": "MIT",
  "tile": { "url": "https://wetter.example.com", "icon": "🌦" }
}
```

For an Open WebUI tool instead:

```json
{
  "name": "pdf-werkzeug",
  "version": "0.1.0",
  "kind": "openwebui-tool",
  "title": "PDF-Werkzeug",
  "entry": "tool.py",
  "requirements": ["pypdf"],
  "network": ["api.example.com"]
}
```

- `name` – short name (lowercase letters, digits, dashes), unique.
- `kind` – `dashboard-tile` or `openwebui-tool`.
- `tile.url` – `http(s)` only (a tile is a link).
- `entry` – the `.py` file to paste (relative path, without `..`).
- `requirements`/`network` – what the tool needs; shown to you on review but
  **not** installed or granted automatically.

## Security

- `add` executes **nothing** and drops the repo's `.git`; the clone lives only
  in `generated/mnemo-skills/` (not in Git, the package, backups or logs).
- Nothing becomes active without your `enable`.
- Tile texts are rendered safely (no JavaScript injection).
- Tool code is never copied into the tracked tree.

Design and rationale: ADR-0189.
