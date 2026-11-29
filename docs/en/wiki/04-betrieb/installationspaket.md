# Sharing the installation package

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/installationspaket.md)

## Goal

Build and share a clean Mnemosyneum installation package that lets someone set up
a fresh Mnemosyneum on their own server, **without personal data** of this
installation.

## Requirements

- Access to the server (SSH or a mnemo job).

## Automatically after every commit

**Every change ends up in the installation package.** After every commit a Git hook
(`scripts/git-hooks/post-commit`) rebuilds the package and the clean repository in
the background. Status: `mnemo doctor` (line "Installationspaket") or
`generated/release/last-build.status`.

## Clean repository

Besides the archive there is a separate Git repository containing only the package
content with its own history (one commit per package version):
`/Mnemosyneum/generated/release/mnemosyneum-clean`. It contains no history of the
private main repository.

## Public on GitHub, with a sponsor button

The clean repository can be pushed to GitHub automatically. Everything is set in the
private file `config/mnemo/veroeffentlichung.json` (template:
`config/mnemo/veroeffentlichung.example.json`):

- `github.owner` / `github.repo`: address of the public repo. README and flyer then
  show installation via `git clone https://github.com/<owner>/<repo> /Mnemosyneum`.
- `github.push: true`: every package build pushes the new state – only **after** the
  privacy scan. For this, a deploy key lives at
  `config/mnemo/zugaenge/github-deploy` (0600) that may write only to this one repo
  (GitHub: repo → Settings → Deploy keys, "Allow write access").
- `spenden.github_sponsors` / `spenden.paypal`: creates the "Support" section in
  README and flyer and `.github/FUNDING.yml` – GitHub then shows a "Sponsor" button
  at the top of the repo. Empty values don't appear. GitHub Sponsors must be applied
  for once by the owner at GitHub.

Without the file the package stays neutral (placeholders, no donations). License:
AGPL-3.0 (`LICENSE`).

## Building by hand

1. Build the package and provide it on the dashboard:
   ```bash
   cd /Mnemosyneum && scripts/install/build-release.sh --auto     # package + download + clean repo
   ```
2. Open the flyer on the dashboard: `https://<server>/flyer.html` (or
   `https://<server-ip>:1443/flyer.html`). It contains the minimum requirements, a
   step-by-step guide and the button "Installationspaket herunterladen" with size,
   date and SHA-256 checksum. The flyer can also be printed or saved as PDF (light
   print layout).
3. Share the package (`mnemosyneum-<date>-<commit>.tar.gz`). The installation guide
   is included as `INSTALL.md`.

## What's in the package – and what isn't

**Included:** installer (`scripts/install/mnemosyneum-install.sh`), all scripts,
Compose files, n8n flows, dashboard and app, wiki basics (getting started,
services, knowledge system, operation, mnemo, voice) in German and English,
knowledge schema, topic and curator definitions, developer kit.

**Never included** (allow list, everything else stays out): knowledge objects and
sources, imported chats, health data, inventory, sprint reports and ADRs, backup
connections, `.env` files and keys, your own Home Assistant automations, your own
dashboard tiles, the VPN profile of your own home network.

**Neutralized:** owner ID → `admin`, example addresses in the docs → the router
default network `192.168.178.x`, privacy settings empty.

**Own system only:** your own website (CMS, business card, test service) is not in
the package; only the connection to a web space is (backup manager, "publish
pages"). Wiki sections that concern only your own system are placed between
`<!-- nur-eigenes-system: … -->` and `<!-- /nur-eigenes-system -->` and are removed
during the package build.

**Safety net:** before packing, a privacy scan checks the finished package (names,
email addresses, home network addresses, key patterns). On a hit, **no** package is
built. Necessary exceptions are listed in `scripts/install/release-scan-allow.txt`;
the deliberately published donation and repo addresses from
`veroeffentlichung.json` are allowed automatically.

## Verification

- The output ends with `OK: … Datenschutz-Scan ohne Treffer` (privacy scan without
  hits).
- The flyer shows file name, size and checksum.

## Common problems

- **"Datenschutz-Scan: n Treffer – KEIN Paket gebaut":** a new file contains
  personal data. Rephrase it neutrally or, if really needed, add the exact string to
  `release-scan-allow.txt`.
- **Download button greyed out:** not yet built with `--publish`.

## Sharing outside your home network

Dashboard and wiki are only reachable on your home network or via VPN. For people
outside: point them to the public GitHub repository (if set up, see above) or share
the package as a file.
