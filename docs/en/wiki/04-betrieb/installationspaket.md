# Sharing the installation package

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/installationspaket.md)

## Goal

Build and share a clean Mnemosyneum installation package that lets someone set up
a fresh Mnemosyneum on their own server, **without personal data** of this
installation.

## Requirements

- Access to the server (SSH or a mnemo job).

## Downloads

Open your dashboard on the home network or over VPN. At that address, use
`/flyer.html` for the flyer, `/download/mnemosyneum-latest.tar.gz` for the
latest package and `/download/mnemosyneum-latest.tar.gz.sha256` for its checksum.

## Automatic builds

On the development server, the configured Git hook
(`scripts/git-hooks/post-commit`) rebuilds the package and the clean repository
in the background after each commit. Check the "Installationspaket" line in
`mnemo doctor` or read `generated/release/last-build.status`. Committing on
another computer does not trigger a build on the server.

`mnemo doctor` compares the commit in the package name with the current
Git revision. A build may still be running just after a commit. Publishing
warnings appear separately. The wiki preview checks local publisher state
and counts pending deletions. If the check fails, the wiki state remains
unknown. These warnings do not change the conditions for starting jobs.

The builder takes files, templates and privacy rules from a single Git
commit. Staged and uncommitted changes stay local. Select your own team
in Xcode and provide your server certificate when building Apple apps.

Before publishing, the builder verifies the checksum, archive paths,
ownership, Apple projects and neutral dashboard and backup templates.
To repeat this check, keep the SHA-256 file beside the package and run
the following command with the actual archive filename.

```bash
python3 scripts/install/test-release.py mnemosyneum-DATE-COMMIT.tar.gz
```

On the development server, `--auto --skip-sites` publishes to configured
release destinations while leaving independent websites alone. The
`mnemo doctor` topic check preserves all files and shows a local command
for investigating validation errors.

## Clean repository

Besides the archive there is a separate Git repository containing only the package
content with its own history (one commit per package version):
`/Mnemosyneum/generated/release/mnemosyneum-clean`. It contains no history of the
private main repository.

## Public on GitHub, with a sponsor button

The clean repository can be pushed to GitHub automatically. Everything is set in the
private file `config/mnemo/veroeffentlichung.json` (template:
`config/mnemo/veroeffentlichung.example.json`):

- `github.owner` and `github.repo` supply the public Git address for the
  setup instructions in the README, flyer, wiki and `INSTALL.md`.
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

1. Choose the command for your intended audience. For a **local build**, run
   `scripts/install/build-release.sh` in the project directory. Add `--publish`
   to provide the download on your dashboard. The following command with
   `--auto` can also publish to GitHub and your website when configured.
   ```bash
   cd /Mnemosyneum && scripts/install/build-release.sh --auto     # package + download + clean repo
   ```
2. After publishing, open `/flyer.html` on your dashboard. It contains the
   minimum requirements, a step-by-step guide and a "Download the installation
   package" button with size,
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

Every file and directory in the archive uses numeric user and group IDs of
zero. This keeps local account and group names from the build machine out
of the archive headers.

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
