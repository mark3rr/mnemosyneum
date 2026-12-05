# Local agent

A coding agent that runs entirely on the Mnemosyneum: the model
`qwen3-coder:30b` on your own GPU, no cost and no cloud. It takes a brief,
reads and changes files, runs tests and delivers the result as a patch for
review (ADR-0141).

---

## Goal

After this article you can give the local agent a brief, review and apply its
result, and you know what it may and may not do.

---

## Requirements

- An NVIDIA GPU with enough memory for `qwen3-coder:30b` (about 18 GB) and the
  model in Ollama.
- The installer has created the user `mnemo-ki` and the folder `/srv/mnemo-ki`.
- Root access to the server via SSH.

---

## Step by step

1. **Check the isolation** (once and after updates):
   `scripts/agents/lokal.sh --check` must report `0 Fehler`.
2. **Write a brief:** a short text file saying what to do, what to follow and
   how to check the result. The more precise, the better.
3. **Give the brief:** `MNEMO_AGENT=lokal mnemo task "<brief>"` (runs in the
   background, status with `mnemo status`) or directly
   `scripts/agents/lokal.sh brief.md supervised`.
4. **Review the result:** the agent writes a patch to
   `generated/agent/lokal-<time>.patch` and a log of every step to
   `generated/agent/lokal-<time>.log`. Read the patch.
5. **Apply** (only if it is good):
   `git apply --3way generated/agent/lokal-<time>.patch`, check, commit.

---

## What it may and may not do

- **It works in a fresh copy** of the last committed state, without git history
  and without untracked files. Private content (health, own chats, credentials)
  is not in it.
- **It runs as user `mnemo-ki`** in a hardened unit: no network, system files
  read-only, the real repo, all data disks, `/home`, `/root` and Docker invisible.
- **It reaches the model only through a gate** that lets nothing but chat
  requests to Ollama through. Otherwise it could query e.g. the search database
  with private content via `localhost`.
- **It never changes the real repo.** You decide what to apply.
- **Levels** (environment variable `MNEMO_AGENT_STUFE`):
  - `sandbox` (default): no network at all.
  - `netz`: additionally the home network, but not this server itself (Home
    Assistant, APIs), not localhost and not the Internet. Plus the tool
    `scan_netz` (find devices with open ports, e.g. ESPHome on port 6053). Call:
    `MNEMO_AGENT_STUFE=netz MNEMO_AGENT=lokal mnemo task "…"`.
  - **Flashing** (ESP32/ESP8266 via ESPHome): the agent only files a request
    with `flash_anfordern`. Nothing is flashed until you approve it on the
    "ESP flashing" page or with `mnemo esp freigeben <id>`, see
    [ESPHome](../02-dienste/esphome.md).
- **Model limits:** in a test the agent found a device correctly, then repeated
  itself and summarised wrongly. The program now stops repetitions; the log stays
  the reliable source.

---

## Verification

`scripts/agents/lokal.sh --check` reports `0 Fehler`, and a small brief ends
with "Änderungen zur Prüfung: …patch".

---

## Common problems

- **"Benutzer mnemo-ki fehlt":** run the installer (AI phase).
- **It gets lost or goes in circles:** it stops after 40 steps. Make the brief
  smaller and more precise.
- **The result is clumsy:** a local 30B model makes more mistakes than a large
  cloud model. Always read patches, never apply them blindly.

---

## Undo

Delete patches you don't apply. An applied patch is a normal commit and can be
reverted with `git revert`. Old work copies are under `/srv/mnemo-ki/arbeit-*`
and can be deleted.

---

## Further reading

- [Create a task](task-erstellen.md)
- [Working with mnemo](arbeiten-mit-mnemo.md)
- [Ollama](../02-dienste/ollama.md)
