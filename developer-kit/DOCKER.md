# Docker & Compose Conventions

Repository = Runtime (ADR-0012). If a container is running something that
isn't exactly what `git` tracks, that's a bug to fix, not a state to
document around.

---

# Compose File Layout

- One compose file per logical stack, under `compose/<domain>/`. A "stack"
  is a group of services that are deployed and reasoned about together
  (e.g. `compose/ki/ollama.yml` bundles Ollama, Open WebUI, Qdrant and n8n
  — four containers, one AI platform). Don't split a stack into one file
  per container; don't merge unrelated stacks into one file.
- `compose/smarthome/` is the exception that proves the rule: Home
  Assistant, Zigbee2MQTT and Mosquitto are one file each, because they are
  reasoned about and restarted independently, not as a unit.
- No runtime data and no documentation inside `compose/` — only Compose
  definitions (`REPOSITORY.md`).

---

# Volumes: Bind Mounts, Not Named Volumes

Every service's persistent state is a bind mount to
`../../services/<domain>/<service>/...`, relative to the compose file. No
named Docker volumes for anything meant to be reproducible from the
repository (`REPOSITORY.md`: "Docker volumes must never be committed" — the
corollary is that nothing important should live *only* in one).

```yaml
volumes:
  - ../../services/ki/ollama:/root/.ollama
```

Runtime-generated or credential-bearing content within those bind mounts
(model weights, session databases, `.storage/`, workflow credentials) is
excluded via `.gitignore`, not by keeping it out of `services/` — the
*directory structure* is always reproducible from the repo, the *contents*
are excluded when they're secrets or regeneratable bulk data. See the
`.gitignore` entries for `services/smarthome/homeassistant/config/secrets.yaml`
and `services/ki/{ollama,n8n/data,openwebui/data,qdrant/storage}` for the
pattern.

## Exception: top-level `knowledge/` and `docs/`

`compose/ki/ollama.yml`'s `n8n` service also bind-mounts
`../../knowledge:/home/node/knowledge` and
`../../docs:/home/node/.n8n-files/docs:ro` — repository-root directories,
not `services/ki/n8n/...`. Deliberate: `knowledge/` and `docs/` are
cross-cutting content any Curator should be able to reach, not n8n-private
runtime state (unlike `services/ki/n8n/data`, which genuinely is n8n's
own). Don't move them under `services/ki/n8n/` to "fit the pattern" —
they aren't n8n's data, n8n just happens to be what currently reads and
writes them.

---

# Project Naming

Compose project name matches the domain directory name: `docker compose -f
compose/ki/ollama.yml -p ki up -d`, `-p smarthome` for
`compose/smarthome/*.yml`. This is not cosmetic — Compose derives
container/volume identity from the project name, and a mismatched project
name is exactly what caused the split-brain resolved in ADR-0012 (n8n
silently running as project `ki` while three sibling services ran as
project `ai`, each with their own volume namespace). Always pass `-p`
explicitly; never rely on Compose inferring it from the current directory.

---

# Networking

- One bridge network per domain, declared `external: true` in the compose
  file it's used from (e.g. `ai-network` for `compose/ki/`). Created once,
  outside any single compose file's lifecycle, so `docker compose down` on
  one service never takes the network out from under its siblings.
- Smart home containers use `network_mode: host` (Home Assistant,
  Zigbee2MQTT, Mosquitto need to be reachable on the LAN directly, e.g. for
  mDNS/SSDP discovery of IoT devices) — don't "fix" this to bridge
  networking without understanding why it's host-mode. A useful
  consequence (used by `mnemosyneum_conversation`, ADR-0043): a
  host-mode container reaches a host-level service via plain
  `localhost:<port>`, no `extra_hosts` mapping needed.
- **Reaching a host-level service from a bridge-networked container**
  (`compose/ki/ollama.yml`'s `openwebui`, `compose/system/proxy.yml`'s
  `proxy` -- both need to reach host-level `systemd` services,
  ADR-0042): add `extra_hosts: ["host.docker.internal:host-gateway"]`
  to that service and address the host as `host.docker.internal` --
  the standard Docker Compose pattern for this, not project-specific.
  Not needed for `network_mode: host` containers (see above).
- `compose/system/` (new domain, Sprint 012, ADR-0042): cross-cutting
  infrastructure that isn't specific to `ki`/`smarthome`/`wiki` -- so
  far, the Caddy reverse proxy. Same `-p system` project-naming
  convention as every other domain.

---

# GPU Access

GPU reservation is per-service, minimal, and explicit — not a Docker
daemon-wide default runtime change:

```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: 1
          capabilities: [gpu]
```

Requires `nvidia-container-toolkit` installed and `nvidia-ctk runtime
configure --runtime=docker` run on the host (ADR-0011) — this registers the
`nvidia` runtime without making it the default, so only services that ask
for a GPU get one. If the NVIDIA driver is reinstalled or upgraded, the CDI
spec must be regenerated (`nvidia-ctk cdi generate
--output=/var/run/cdi/nvidia.yaml`) or containers can silently lose GPU
library access — this has already happened once (ADR-0011's `libcuda1`
gap).

---

# Images

- Pin to a specific, meaningful tag where the project cares about
  reproducibility (`qdrant/qdrant`, `eclipse-mosquitto:2`). `:latest` /
  `:main` is acceptable for fast-moving tools where pinning would mean
  manually bumping the version on every update anyway (Ollama, Open WebUI,
  n8n) — but know that's the tradeoff being made.
- Record the resolved version (not just the tag) in benchmarks and ADRs
  when it matters for reproducibility — see
  `docs/reference/BENCHMARK-BASELINE-*.md`.

---

# Verifying a Container Actually Works

`docker ps` showing "Up" is necessary, not sufficient. Test the thing the
container is supposed to do: an HTTP endpoint returns the right status, a
model actually loads and generates, a service's own CLI reports the
expected state (`docker exec ollama ollama list`, `docker exec n8n n8n
list:workflow`). See `DEVELOPMENT.md` Step 4.
