# Mnemosyneum Apple Connector

Copies your Apple Photos library and selected iCloud Drive folders
into your own Mnemosyneum -- as plain shell scripts you can read
top to bottom in a few minutes, not a compiled app. Your originals
always stay in Apple's own care; this only ever reads and copies.

Design and rationale: `docs/architecture/APPLE-CONNECTOR.md` and
`docs/architecture/CONNECTOR-FRAMEWORK.md` in the main Mnemosyneum
repository. User-facing setup guide (screenshots, FAQ,
troubleshooting): `docs/wiki/09-integrationen/apple-fotos-icloud-drive.md`.
Decision record: ADR-0067 (`docs/DECISIONS.md`).

This directory is meant to work as its own, independent, MIT-licensed
repository -- see "Standing On Its Own" below -- even though it
currently lives inside the main Mnemosyneum monorepo.

**Status: written, never run against a real Photos library or a real
iCloud Drive.** Authored on a Debian Linux host with no macOS, no
Photos.app, no AppleScript interpreter to test against -- the same
account-/environment-gated situation `docs/architecture/
ALEXA-DEPLOYMENT.md` already established a precedent for documenting
honestly. Every script here has at least been syntax-checked
(`bash -n`) and, where the logic doesn't depend on macOS-only tools,
exercised against `config.example.yaml` on Linux (see "Testing" in
ADR-0067). Treat it as a detailed, working-shaped starting point for
whoever runs it on a real Mac first, not as verified end-to-end.

---

## Why Shell Scripts, Not an App

The previous design (Sprint 027, ADR-0066) was a native SwiftUI
menu-bar app: `Photos.framework`/PhotoKit, an Xcode project, App
Sandbox entitlements, and -- eventually -- a signed, notarized
installer requiring a paid Apple Developer Program membership. That
design was fully reasoned through and documented, but it made this
project's most open, most inspectable integration also its least
transparent one: a binary a user has to trust rather than read.

This version does the same job -- copy photos/videos and iCloud Drive
files out to Mnemosyneum, official mechanisms only, originals never
touched -- using only tools that already ship with every Mac (`osascript`,
`security`, `rsync`, `ssh`, `curl`, `launchd`) plus one common,
inspectable command-line tool (`jq`). No Xcode, no code signing, no
Apple Developer account, nothing to build. See ADR-0067 for the full
reasoning and what was evaluated and rejected.

---

## Layout

```
apple-connector/
├── install.sh                       # One-time setup: checks tools, writes config, loads the LaunchAgent
├── uninstall.sh                      # Unloads the LaunchAgent (leaves your data/config alone)
├── config.example.yaml               # Annotated example -- copy to config.yaml and edit
├── com.mnemosyneum.connector.plist   # LaunchAgent template (optional -- you can run bin/mnemo-connector by hand instead)
├── bin/
│   └── mnemo-connector               # Main entry point: sync, sync-photos, sync-icloud, status, test-connection, set-immich-key
├── lib/
│   ├── config.sh                     # Minimal reader for this connector's fixed config schema
│   ├── log.sh                        # Timestamped logging to ~/Library/Logs/MnemosyneumConnector/
│   ├── keychain.sh                   # Wraps macOS's own `security` CLI for the Immich API key
│   ├── transfer.sh                   # rsync -aE over SSH, copy-only (never --delete)
│   ├── immich.sh                     # Immich REST API client (curl + jq): upload, album create/assign
│   ├── photos-sync.sh                # Drives the AppleScript export, then uploads to Immich
│   └── icloud-drive-sync.sh          # Materializes + copies configured iCloud Drive folders
└── applescript/
    └── export-photos.applescript     # Automates Photos.app's own "export using originals" command
```

---

## Requirements

- A Mac running a reasonably current macOS.
- An Apple ID with Photos/iCloud Drive already set up on that Mac.
- A running Mnemosyneum with Immich, and SSH reachability to the
  Mnemosyneum host.
- [`jq`](https://jqlang.org/) (`brew install jq`) -- the one tool here
  that doesn't ship with macOS itself. `install.sh` checks for it and
  tells you if it's missing.

No Xcode, no Apple Developer Program account, ever.

---

## Quick Start

```sh
git clone <this-repository-url> apple-connector   # or download+unzip from the wiki
cd apple-connector
chmod +x install.sh bin/mnemo-connector
./install.sh
```

`install.sh` is safe to re-run: first run writes `config.yaml` from
the example and stops so you can edit it; second run generates an SSH
key (if needed), prints the public key to add to your Mnemosyneum
server, and offers to load the LaunchAgent for background syncing.

After that:

```sh
bin/mnemo-connector set-immich-key <your-immich-api-key>
bin/mnemo-connector test-connection
bin/mnemo-connector sync
```

---

## Configuration

Edit `config.yaml` (created from `config.example.yaml` by
`install.sh`) directly -- there is no setup wizard. Every field is
commented in the example file. No secret ever lives in this file: the
SSH key is a real key file unlocked via `ssh-add --apple-use-keychain`,
and the Immich API key lives in the macOS Keychain as a generic
password item (`bin/mnemo-connector set-immich-key`).

---

## Standing On Its Own

This directory is designed to be extractable into its own Git
repository with no changes needed:

- No path outside `apple-connector/` is referenced by any script here.
- `LICENSE` (MIT) and this `README.md` are self-contained.
- The only links back to the main Mnemosyneum repository are
  documentation cross-references (this file, code comments) -- purely
  informational, not a functional dependency.

If/when this becomes its own repository, only the deep architecture
rationale (`docs/architecture/APPLE-CONNECTOR.md`,
`CONNECTOR-FRAMEWORK.md`) and the ADR history stay behind in the main
Mnemosyneum repo; everything needed to actually run the connector is
already here.

---

## What Is Deliberately Not Here

- Any compiled code, Xcode project, or signed installer -- see "Why
  Shell Scripts, Not an App" above.
- A general-purpose YAML parser -- `lib/config.sh` reads exactly this
  connector's fixed config shape, on purpose (see the comment at the
  top of that file).
- Automated tests exercising the AppleScript/Photos/iCloud Drive
  paths -- they need a real Mac, real Photos library, and real iCloud
  Drive account to mean anything; see "Status" above and ADR-0067's
  "Bekannte Einschränkungen".
