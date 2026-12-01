# Jellyfin

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/jellyfin.md)

Your video media server – for movies, courses and personal recordings.

---

## Requirements

The server runs and is reachable on your home network (see
[First steps](../00-einstieg/erste-schritte.md)).

---

## Setting up libraries (your part)

The media folders are prepared, but you create the libraries once yourself in
the web interface:

1. Open `https://<server-ip>:7443/web/#/dashboard/libraries` (or
   `https://mnemo-video.local/`) and log in with your admin account (created in
   the first-run wizard).
2. "Add Media Library" – create four libraries:
   - **Movies** → folder `/media/movies`
   - **Shows** → folder `/media/tv`
   - **Courses** → folder `/media/courses` (best as type "Shows", then Jellyfin
     tracks progress per lesson)
   - **Home videos** → folder `/media/home-videos`
3. Wait briefly until the metadata scan has finished.

---

## Why are some old movies/shows missing?

Movies and shows bought in the old iTunes Store are often protected with Apple's
**FairPlay copy protection (DRM)** – this applies only to store purchases, not to
your own recordings. Such files can't be played in Jellyfin; only authorized Apple
devices have the key. They stay untouched in their original place and remain
watchable in the Apple TV app on an authorized device. There is no legitimate way
to change this, and Mnemosyneum does not circumvent copy protection. If you own a
DVD/Blu-ray of a title, ripping your own disc yourself is a separate matter.

---

## Why separate from Immich/Navidrome?

Your personal photos/videos live in **Immich**, your music in **Navidrome**.
Jellyfin is meant for movies, courses and similar video content that doesn't
belong there – each service does one thing well.

---

## Common problems

- **A library stays empty:** check that you created the libraries as described
  above – a folder with files alone doesn't create a Jellyfin library.
- **A specific movie/show is missing:** very likely the DRM case above.
- **Video stutters:** hardware acceleration (NVENC) is configured when an NVIDIA
  GPU is present; without a GPU, transcoding runs on the CPU (`compose/*/*.cpu.yml`).

---

## Service reference

### Purpose

Video media server with transcoding support for movies, courses and personal
recordings.

### Architecture

One container, hardware transcoding via the host GPU (NVENC/NVDEC) if available;
libraries as a de-duplicated symlink tree.

### Fact sheet

| Field | Value |
|---|---|
| URL | `https://mnemo-video.local/` or `https://<server-ip>:7443/` |
| Ports | `:7443` (external), internally `8096` (only `127.0.0.1`) |
| Compose file | `compose/medien/jellyfin.yml` |
| Container name | `jellyfin` |
| Image | `jellyfin/jellyfin` |
| Network | `medien-network` |
| Data directories | `Archive/appdata/jellyfin/{config,cache}` |
| Mounts | `Archive/media/{movies,tv,courses,home-videos}` (read-only) |

### Backup and restore

On Btrfs data disks, the daily snapshot covers `appdata/jellyfin/config`
(accounts, library configuration). Symlink trees can be recreated at any time
(`scripts/build-jellyfin-library-tree.py`).

### Users and passwords

Admin account created by the user in the first-run wizard. Keep the password in
[Vaultwarden](vaultwarden.md), never in plain text in this wiki.

### API keys

None needed in normal operation (web login is enough).

### Reverse proxy and TLS

The proxy terminates TLS on `:7443` and forwards to `jellyfin:8096`. See
[TLS/certificates](../04-betrieb/tls-zertifikate.md).

### Dependencies

The host's NVIDIA GPU for hardware transcoding (optional). The proxy must run for
access from other devices.

### Health check

Docker health check active.

### Update process

```bash
docker compose -p medien -f compose/medien/jellyfin.yml pull
docker compose -p medien -f compose/medien/jellyfin.yml up -d
```

After an NVIDIA driver update: regenerate the CDI spec
(`nvidia-ctk cdi generate`).

### Known limitations

DRM-protected store purchases can't be played (see above).

---

## Further reading

- [Immich](immich.md), [Navidrome](navidrome.md) – for photos/music
- [Vaultwarden](vaultwarden.md) – where credentials belong
