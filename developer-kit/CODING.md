# Coding Conventions

Mnemosyneum is infrastructure-as-code more than it is application code: most
"code" here is Docker Compose YAML, shell scripts, and configuration. These
conventions cover that reality.

---

# Readable, Commented Code (rule since 2026-11-12)

The owner's explicit standing rule: **every piece of code is written cleanly
and commented well** -- shell, Python, JavaScript, HTML/CSS, YAML, n8n
expressions, and the public website (flyer) alike.

- **File header:** every file starts with a comment block: what it is, where
  it runs/is served, how it is called, what it depends on, which ADR it
  belongs to.
- **Sections:** longer files are split into visible sections
  (`# --- Abschnitt ---`, `/* --- Abschnitt --- */`) in the order a reader
  needs them.
- **Explain the why, not the what:** comments state intent, non-obvious
  decisions, real failures that led to the code ("found via ...") and
  constraints (ports, permissions, external quirks) -- not a paraphrase of the
  next line.
- **Clean code:** meaningful names, small functions, no dead or
  commented-out code, consistent formatting within a file, no magic numbers
  without a comment.
- **Language:** comments in the language of the surrounding file (most new
  code: German); user-facing text German.
- **SVG/XML comments:** never write `--` inside `<!-- ... -->` (invalid XML;
  browsers then refuse the file as `<img>`/favicon). Use a comma or dash `–`.
  Happened twice on 2026-11-12/13 (favicon, website logo).
- **Touching old code:** when changing a file, leave it better commented
  than you found it (at least the parts you touched).
- **Proving a comment-only change:** a pure cleanup pass must not change
  behaviour, and that is checked, not assumed: Python -- compare
  `ast.dump()` of `git show HEAD:<file>` and the working copy (comments do
  not appear in the AST); Caddyfile -- `caddy adapt` of the old and the new
  file yields the same JSON; shell/HTML/JS -- the file without comment and
  blank lines is identical to HEAD, plus `bash -n` / `node --check`. Used
  for the code-care pass of 2026-11-12. Existing banner-style section
  blocks (`scripts/mnemo`, the installer) count as visible sections too;
  new markers use the short `# --- Abschnitt ---` form.

---

# Shell Scripts (`scripts/`)

- `#!/usr/bin/env bash` and `set -euo pipefail` at the top. Fail loudly, not
  silently.
- Force a stable locale for anything that formats numbers
  (`export LC_NUMERIC=C`) — a German-locale host will otherwise print
  `3,14` where a script or downstream `jq`/JSON consumer expects `3.14`
  (found and fixed in `scripts/benchmark.sh`).
- A header comment block stating the script's purpose and usage. Every
  script in `scripts/` requires this (see `REPOSITORY.md`).
- Prefer explicit, readable commands over clever one-liners. This is
  infrastructure tooling read under pressure at 2am, not a code-golf entry.
- Scripts that measure or verify something should be re-runnable and
  produce comparable output on every run (see `scripts/benchmark.sh` for
  the pattern: fixed prompt, fixed methodology, timestamped JSON output).

---

# Docker Compose YAML

See `DOCKER.md` for the full convention. In short: relative bind-mount
paths (`../../services/<domain>/...`), one compose file per logical stack,
no named Docker volumes for anything that should be reproducible from the
repository.

---

# Naming

- Directories under `compose/` and `services/` use the same domain name
  (`compose/ki/` ↔ `services/ki/`, `compose/smarthome/` ↔
  `services/smarthome/`). A file under `compose/<domain>/` bind-mounts only
  from `services/<domain>/`.
- Domain names are the short, established ones already in use: `ki`,
  `smarthome`, `system`, `medien`. Don't introduce a new top-level domain
  without an ADR (`REPOSITORY.md`: "Changing the repository structure is an
  architectural decision").
- Container names match the service name in the compose file
  (`container_name: ollama` for the `ollama:` service). Don't let them
  diverge — Compose project reconciliation and `docker inspect` both rely
  on this staying consistent.

---

# What Not To Do

- No backward-compatibility shims, no `_unused` renames, no commented-out
  "removed" code. If something is unused, delete it.
- No speculative configuration (env vars, volumes, options) for
  functionality nothing currently uses. Add it when the feature that needs
  it is actually being built.
- No secrets, tokens, or credentials in any tracked file — see
  `GIT.md` and the `.gitignore` patterns already established for
  `secrets.yaml`, `.storage/`, n8n's `data/`, Open WebUI's `data/`.
