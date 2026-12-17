# Installing Mnemosyneum

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/00-einstieg/installation.md)

How to set up Mnemosyneum on your own machine – with an installer that does
the work in manageable steps.

> English translation of `docs/wiki/00-einstieg/installation.md`. The German
> article is the reference; if both differ, the German one is newer.

---

## Goal

After this guide your machine runs a complete Mnemosyneum: dashboard, AI chat
with a personal knowledge base, photos, music, movies, password manager, smart
home and the wiki.

---

## Requirements

- A fresh **Debian 12 or 13** installation on an x86-64 machine with
  internet access. Debian 12 is the reference system. A tester also
  completed the installation on Debian 13 in a virtual machine.
  To manage your disks with OpenMediaVault, add `--with-omv` (see below).
- **16 GB RAM** recommended and about **60 GB free** on the system disk for
  programs and AI models (measured: 47 GB used after a fresh install including
  OpenMediaVault).
- **Data disks** or folders for three areas: *Archive* (photos, music, movies,
  app data – the largest part), *Private* (personal files), *Public* (shares).
  They can live on the same disk.
- Optional: an **NVIDIA GPU** for fast AI answers. Without one, the AI runs on
  the CPU – it works, just more slowly.
- Administrator access (root or `sudo`).

**Tested on 2026-11-13** on a fresh Debian 12 VM (6 cores, 10 GB RAM, no GPU,
with `--with-omv`): `--all` finished without errors in about **47 minutes**,
most of it (36 minutes) spent downloading Docker images; the AI models (about
12 GB) are downloaded later in the `ai` phase. All services were healthy, also
after a reboot. With 10 GB RAM the chat model on the CPU only fits while the
media services are idle – hence the 16 GB recommendation.

---

## Downloads

Use the Git repository or the installation archive. On an existing server,
open `/flyer.html` on the dashboard for the download and SHA-256 checksum.
Compare the checksum with the output of `sha256sum` for the file you downloaded.
See [Sharing an installation package](../04-betrieb/installationspaket.md).

---

## Step by step

1. **Get Mnemosyneum.** For Git, use the project's repository URL.
   If you already unpacked the archive into `/Mnemosyneum`, start at `cd`.
   ```bash
   sudo apt install -y git
   sudo git clone 'https://github.com/Mark3rr/mnemosyneum' /Mnemosyneum
   cd /Mnemosyneum
   ```
2. **Check the requirements.** The installer records its checks in a log.
   ```bash
   sudo scripts/install/mnemosyneum-install.sh --check
   ```
   Resolve errors in red before you continue. Yellow messages are warnings.
3. **Preview the installation.** Replace all three paths below with directories
   on your mounted disks. Use a separate directory for each purpose. They can
   share a disk. Include `--with-omv` now if you plan to install OpenMediaVault.
   ```bash
   sudo scripts/install/mnemosyneum-install.sh --all --dry-run \
        --archive /srv/disk1/Archive \
        --private /srv/disk2/Private \
        --public  /srv/disk2/Public
   ```
4. **Install.** Check the paths and the preview, then repeat the command
   without `--dry-run`. The installer works
   through its phases: base packages, Docker, GPU, storage locations,
   passwords and keys, tools, wiki, all services, background jobs, AI models,
   verification.
   - **Choose building blocks:** at the start the installer asks which parts
     to set up (Zigbee, Home Assistant, voice, music, Matter, wiki, media,
     password vault, web search, 3D from photos). Type numbers to deselect;
     Enter = everything. Deselected parts are skipped without warnings and the
     choice is remembered. Without asking: `--ohne zigbee,medien,3d`.
   - **Change later:** `mnemo bausteine` shows what is selected and running,
     `mnemo bausteine hinzufuegen medien` adds a building block (creates
     missing passwords, starts only that part), `mnemo bausteine entfernen
     medien` stops and deselects it – your data (photos, databases) is kept.
   - **Long steps** (downloading images, compiling 3D from photos) show a
     running clock – the installer is not stuck, it is downloading.
   - **Ctrl+C** cancels only the current step and continues with the next
     one; the installer lists containers that are not running. **Press Ctrl+C
     twice** to quit. To continue, run the same command again.
   - **Note:** if an NVIDIA driver is newly installed, the installer asks for
     a **reboot** – afterwards just run the same command again, it continues
     where it stopped.
5. **Save your passwords:** the installer generates random passwords in
   `compose/wiki/.env`, `compose/security/.env`, `compose/medien/.env` and
   shows the **API key** for the browser tools. Copy everything into your
   password manager.
6. **First logins in the browser:**
   - Dashboard: `https://<server-ip>:1443/`
   - **First** trust the root certificate on every device (download:
     `https://<server-ip>/downloads/root.crt`). **Firefox** uses its own list:
     Settings → Privacy & Security → View Certificates → Authorities →
     Import, tick "Trust this CA to identify websites". Chrome/Edge on Linux:
     `chrome://settings/certificates`. iPhone/iPad: install the profile, then
     Settings → General → About → Certificate Trust Settings.
   - Open WebUI: create the first account, then:
     `sudo scripts/install/mnemosyneum-install.sh --phase ai`
   - Home Assistant: `http://<server-ip>:8123`
7. **Fill the wiki and the knowledge base:**
   ```
   mnemo wiki publish
   sudo scripts/install/mnemosyneum-install.sh --phase ai --with-knowledge
   ```
   Building the knowledge base runs in the background and can take hours
   depending on your hardware. Run `mnemo wiki publish` again after each
   update so new or changed articles appear in the wiki – unchanged pages are
   skipped.

**Single phases** can be repeated at any time, e.g. `--phase stacks` (start
all services) or `--phase verify` (check). The installer remembers your
storage locations in `/etc/mnemosyneum/install.conf`.

---

## Verification

`sudo scripts/install/mnemosyneum-install.sh --phase verify` ends with
"0 Fehler" (0 errors), and the dashboard shows all containers green under
"Laufzeit" (runtime).

---

## Common problems

- **"APT-Komponente 'non-free' fehlt" (non-free component missing):** the
  NVIDIA driver needs `non-free` and `non-free-firmware` enabled in
  `/etc/apt/sources.list`.
- **"Speicherorte fehlen" (storage locations missing):** pass `--archive`,
  `--private` and `--public` with absolute paths. On a fresh machine, a dry
  run needs all three. Only an interactive installation without `--yes`
  prompts for missing paths.
- **Zigbee2MQTT is skipped:** no Zigbee USB stick found – normal if you don't
  have one (just a hint, not a warning).
- **Certificate not trusted despite import:** packages before 2026-11-29 gave
  an IP-address request a certificate for an internal Docker address. Fix:
  `sudo scripts/install/mnemosyneum-install.sh --phase secrets` (adds
  `MNEMO_HOST_IP` to `config/mnemo/proxy.env`), then
  `docker compose -p system -f compose/system/proxy.yml up -d --force-recreate proxy`.
  `--phase verify` then checks the certificate strictly.
- **No SSH login after `--with-omv`:** OpenMediaVault only admits members of
  the group `_ssh`. The installer adds the user who runs it via `sudo`; for
  other users: `sudo usermod -aG _ssh <user>` (or in the OMV interface under
  Users → Groups).
- **Without a GPU:** pass `--no-gpu` (remembered). Ollama and Jellyfin then
  compute on the CPU (`compose/*/*.cpu.yml`).
- **AI answers very slowly:** no NVIDIA GPU or driver not active;
  `--phase verify` shows whether the GPU is visible in the Ollama container.
- **Do not update Ollama beyond 0.17.x** while the NVIDIA driver is older than
  550.

---

## Undo

To stop a stack, run `docker compose down` with the same project name
(`-p`) and Compose files (`-f`) you used to start it.
Your data on the data disks is kept. Systemd services:
`systemctl disable --now mnemo-ask-api mnemo-job-api mnemo-tts-bridge` and
the `mnemosyneum-*` timers.

---

## Further reading

- [First steps](erste-schritte.md)
- [Restore data](../04-betrieb/wiederherstellung.md)

---

## Installing OpenMediaVault as well (optional)

With `--with-omv` the installer sets up the NAS interface OpenMediaVault
**before** Docker, following the official guide (Debian 12 → OMV 7,
Debian 13 → OMV 8). Replace the example paths and run the preview. To install,
repeat the command without `--dry-run`.

```
sudo scripts/install/mnemosyneum-install.sh --all --with-omv --dry-run \
     --archive /srv/disk1/Archive \
     --private /srv/disk2/Private \
     --public  /srv/disk2/Public
```

- The OMV interface then runs on **port 880** (`http://<server-ip>:880/`,
  user `admin`, password `openmediavault` – change it immediately). Ports
  80/443 are used by the Mnemosyneum proxy.
- The network stays unchanged. If OMV should manage it, add `--omv-network` –
  the SSH connection drops briefly; reconnect and start the installer again
  (finished steps are skipped).
- Then in OMV: mount data disks, create SMB shares for Archive, Private and
  Public, set up NAS users.
- Without OMV, Mnemosyneum works the same; mount disks via `/etc/fstab` and
  set up SMB shares yourself if needed.
