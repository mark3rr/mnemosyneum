# Operations

Host-level and runtime operational procedures — the things that happen
outside `git` but still need to be reproducible and documented.

---

# Known Good States (KGS)

A KGS marks a milestone where the repository, documentation and running
system are verified consistent. Recorded in `docs/SYSTEM.md` ("Current
Known Good State") and referenced from commit messages/ADRs (`KGS-0006`,
`KGS-0007`). Bump it when a sprint's verification step (`DEVELOPMENT.md`
Step 4) confirms the whole stack — not just the changed part — is healthy.

---

# Backups

Before any destructive host or data operation: back up first (see
`DEVELOPMENT.md`, "Non-Destructive by Default").

- **Where**: host-level backups that are not part of the repository (large
  binary snapshots of Docker volumes, `/etc` config before an
  infrastructure fix) go under `/root/<purpose>-backup-<timestamp>/`,
  timestamp format `YYYYMMDD-HHMMSS`. Established by ADR-0008
  (`/root/apt-sources-backup-*`) and reused since (ADR-0012's
  `/root/ai-migration-backup-*`).
- **Repository-relative manual snapshots** (small, meant to be kept
  long-term) go in `backups/` per `REPOSITORY.md` — never used as a
  working directory.
- **Retention**: a one-time migration backup is kept as a rollback safety
  net, not deleted immediately after the migration is verified — but it is
  not meant to be kept forever either. Either remove it manually once the
  change has proven stable over time (documented follow-up in
  `docs/TODO.md`, as with `/HomeAssistant` post-ADR-0006), or, where a
  fixed retention window is appropriate, automate the deletion with a
  `systemd-tmpfiles` rule (see ADR-0013 for the pattern: a versioned rule
  file in `services/system/backup/`, installed to `/etc/tmpfiles.d/`, ages
  out a specific backup path after a stated number of days). Prefer
  automation over "remember to clean this up later" whenever the retention
  period is already known at backup time.

---

# Host-Level Changes (Outside Git)

Package installs, APT repository fixes, kernel modules, systemd units —
none of this lives in `git`, all of it must be documented as an ADR if it
has lasting effect (`DOCUMENTATION.md`). Before changing a system APT
source or installing a driver: verify the actual hardware/OS first
(`lspci`, `lsb_release`, `uname`) rather than following instructions
written for a different distribution or a different GPU generation — both
ADR-0008 and ADR-0009 exist because that verification was skipped
upstream, by whoever set the system up originally.

---

# Benchmarking

`scripts/benchmark.sh` is the reproducible baseline measurement tool (see
`docs/reference/BENCHMARK-BASELINE-2026-07-15.md` for methodology and the
current baseline). Re-run it after any change that could plausibly affect
performance (driver update, model change, hardware change) and compare
against the existing baseline rather than eyeballing "it feels faster."

---

# Verifying the Whole Stack

A routine post-change check, not just for benchmarking:

```
docker ps                                    # everything Up?
docker exec ollama ollama list                # models intact?
curl -s localhost:3000/ -o /dev/null -w '%{http_code}\n'   # Open WebUI
curl -s localhost:5678/ -o /dev/null -w '%{http_code}\n'   # n8n
curl -s localhost:6333/                                     # Qdrant
```

Home Assistant, Zigbee2MQTT and Mosquitto use `network_mode: host` — check
them via their actual LAN ports/UI, not `docker inspect` port mappings.
