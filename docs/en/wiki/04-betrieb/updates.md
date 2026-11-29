# Updates

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/updates.md)

How Mnemosyneum is kept up to date.

---

## Goal

After this article you know how an update works and how to check afterwards that
everything still works.

---

## Requirements

Access to the server.

---

## Step by step

1. **How changes to Mnemosyneum come about:** there are no automatic updates in
   the background. Changes are made in completed work steps ("sprints", see
   [Project overview](../00-einstieg/projektuebersicht.md)) and are then applied
   deliberately.
2. **Get the current state of the project:**
   ```
   cd /Mnemosyneum
   git pull
   ```
3. **Check what changed** before continuing: the commit messages (`git log`) and
   the wiki (see [README](../README.md)) show what was changed or added.
4. **Program versions:** **all** containers are pinned to a fixed image digest –
   so `docker compose … pull` **doesn't** download anything new on its own. That's
   intended: installing a new version is always a deliberate change of the
   `image:` line in the respective Compose file (with backup and check). Home
   Assistant has a detailed step-by-step guide for this:
   [Home Assistant](../02-dienste/home-assistant.md), "Update process". After the
   change:
   ```
   docker compose -f <compose-file> -p <project> up -d
   ```
5. **Two pitfalls when updating manually:**
   - **Kernel and graphics driver:** the NVIDIA driver is rebuilt for every new
     kernel – that only works if the matching kernel headers are installed. The
     package `linux-headers-amd64` takes care of that. Before rebooting after a
     kernel update, check: `dkms status` must show the new kernel as `installed`,
     otherwise the GPU is gone after the reboot (AI only on the CPU). Best trigger
     the reboot itself with `sudo scripts/reboot-with-check.sh`: it waits until no
     knowledge pipeline is running, reboots and then automatically checks kernel,
     GPU, all programs, certificates and dashboard – result in
     `/var/log/mnemosyneum-post-reboot-check.md`. Only the check (e.g. after a
     power cut): `sudo scripts/post-reboot-check.sh`.
   - **Don't update Ollama beyond 0.17.x** while the NVIDIA driver is older than
     550: newer versions then silently run on the CPU only. Check after every
     Ollama update: `docker exec ollama ollama ps` must show "100% GPU" for qwen3.
6. **Operating system security updates** run automatically
   (`unattended-upgrades`). A full Debian point release (including boot loader /
   kernel-related packages) is a planned maintenance task with console access,
   not a routine step.
7. **Check that everything still works:** `docker ps`, the dashboard, or
   `sudo scripts/install/mnemosyneum-install.sh --phase verify`.

---

## Verification

`docker ps` shows all programs with status `Up` (`healthy`; containers without a
health check only show `Up`), and the chat interface and Home Assistant open as
usual.

---

## Common problems

- **A program doesn't start after the update:** look at the logs
  (`docker logs <name>`) – with an unclear error message, rather stop and don't
  guess; consult the developer documentation (`developer-kit/`) or a developer.
- **`git pull` reports a conflict / "changes would be overwritten":** there are
  local, uncommitted changes. Don't simply overwrite – check `git status` first and
  save your changes (`git stash` or commit) before continuing.
- **An AI model is suddenly missing after the update:** models are not updated
  automatically – download again if needed (see [Ollama](../02-dienste/ollama.md)).

---

## Undo

Go back to a previous software state: check out an earlier commit (`git log`, then
`git checkout <commit>`) and run the `docker compose ... up -d` steps again. When
unsure: don't experiment, back up first (see [Backups](backups.md)).

---

## Further reading

- [Restore](wiederherstellung.md) – if an update goes wrong
- [Backups](backups.md)
