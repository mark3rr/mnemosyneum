# Repository Standard

This document defines the canonical structure of the Mnemosyneum repository.

The repository is the single source of truth.

The runtime system must reflect the repository, not the other way around.

---

# Repository Principles

- Every file has exactly one correct location.
- Structure is more important than convenience.
- No duplicate documentation.
- No undocumented files.
- Generated data must be separated from source files.
- Runtime configuration belongs to the repository whenever possible.

---

# Root Structure

/Mnemosyneum

compose/
Docker Compose files

config/
Non-secret configuration for repository-native tools (not a Docker
service) -- e.g. config/mnemo/ for the Command Center (ADR-0023/ADR-0024).
Secrets belonging to a specific stack still live next to that stack's
compose file (e.g. compose/wiki/.env), not here.

developer-kit/
Developer rules and AI guidelines

docs/
Project documentation

generated/
Temporary generated files

inventory/
Point-in-time facts about the actual host and its accounts (hardware,
network, storage, shares, accounts/services) -- not architecture
decisions (those are ADRs) and not credentials (those live under
`.gitignore`d paths per `developer-kit/SECRETS.md`).

knowledge/
Knowledge objects

scripts/
Maintenance and helper scripts

services/
Service-specific configuration

workflows/
Version controlled n8n workflows

backups/
Manual backups

---

# compose/

Contains only Docker Compose definitions.

Examples:

compose/ki/
compose/smarthome/
compose/wiki/

Rules

- No runtime data
- No documentation
- One compose file per logical stack

---

# developer-kit/

Defines how the project is developed.

Contains

PROJECT.md

REPOSITORY.md

DOCUMENTATION.md

DEVELOPMENT.md

CODING.md

GIT.md

DOCKER.md

N8N.md

KNOWLEDGE.md

SECRETS.md

OPERATIONS.md

SESSION.md

CONTEXT.md (shared versioned handoff)

CONTEXT.example.md (clean starter for public installations)

CLAUDE.md

CHATGPT.md

---

# docs/

Documentation only.

No generated files.

Contains

architecture/
ADR decisions

development/
Developer documentation

integrations/
External systems

operations/
Operational procedures

roadmap/
Project roadmap

reference/
Reference documentation

wiki/
User Wiki (ADR-0022) — task-oriented "how", for non-developers. Not
developer documentation; see `DOCUMENTATION.md`, "The User Wiki Is Not
Developer Documentation".

---

# generated/

Temporary output.

May be deleted.

Never manually edited.

Examples

Summaries

Intermediate JSON

Temporary exports

Logs

---

# inventory/

Point-in-time facts about the actual host: what hardware is installed,
how the network/storage/shares are laid out, and which accounts and
service logins exist (`accounts.md`).

Rules

- Facts about the current, actual state -- not decisions or reasoning
  (that's an ADR, `docs/DECISIONS.md`) and not credential values (that's
  forbidden everywhere in this repository, see below, and conceptually
  covered by `developer-kit/SECRETS.md`).
- Keep current -- update in the same piece of work that changes the fact
  it describes (new hardware, a renamed share, a new account), same
  discipline as `docs/SYSTEM.md`.

---

# knowledge/

Persistent knowledge objects.

Contains structured information only.

Every object follows the Knowledge Schema.

---

# scripts/

Utility scripts.

Shell

Python

Migration

Backup

Maintenance

Every script requires documentation.

---

# services/

Runtime configuration.

Example

Home Assistant

Mosquitto

Zigbee2MQTT

OpenWebUI

MediaWiki (services/wiki/, ADR-0025)

Contains persistent configuration only.

---

# workflows/

Only exported workflows.

Rules

One JSON per workflow

Version controlled

Human readable filenames

---

# backups/

Manual snapshots.

Never used as working directory.

---

# Forbidden

The following must never be committed.

Docker volumes

Cache

Node modules

Temporary downloads

Secrets

Passwords

API Keys

Personal credentials

---

# Repository Changes

Changing the repository structure is an architectural decision.

Repository changes require:

- documentation
- ADR
- review

AI assistants must never reorganize the repository on their own.
