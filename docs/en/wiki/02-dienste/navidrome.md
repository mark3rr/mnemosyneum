# Navidrome

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/navidrome.md)

Your music streaming server – a replacement for iTunes/Apple Music.

---

## Goal

After this article you can open Navidrome in a browser or a mobile app and browse
and play your music library.

---

## Requirements

The server runs and is reachable on your home network (see
[First steps](../00-einstieg/erste-schritte.md)).

---

## Step by step

1. Open in a browser: `https://<server-ip>:4443/` (or `https://mnemo-musik.local/`;
   same certificate as all other services here).
2. Log in with your Navidrome account.
3. Browse artists, albums or playlists; click a track to play it.

**On the iPhone/with CarPlay:** Navidrome has no app of its own but works with
any Subsonic-compatible app (e.g. play:Sub, Amperfy) – enter the same address
(`https://<server-ip>:4443/`) with your Navidrome account as the server.

---

## Verification

A track actually plays in the browser or the app.

---

## Common problems

- **A track is missing:** older tracks bought in the iTunes Store before about
  2009 may be copy-protected (DRM) and technically can't be played.
- **No cover image for an album:** not every old file has an embedded cover – not
  an error.
- **Playlists from iTunes are missing:** playlists are not imported automatically.

---

## Undo

Using Navidrome changes nothing in the original files – the music library is
mounted read-only.

---

## Service reference

### Purpose

Music streaming server (Subsonic API compatible) for your music collection – a
local replacement for iTunes/Apple Music.

### Architecture

A single container with an embedded SQLite database; reads from a music library
de-duplicated via symlinks (`music-merged`).

### Fact sheet

| Field | Value |
|---|---|
| URL | `https://mnemo-musik.local/` or `https://<server-ip>:4443/` |
| Ports | `:4443` (external), internally `4533` (only `127.0.0.1`) |
| Compose file | `compose/medien/navidrome.yml` |
| Container name | `navidrome` |
| Image | `deluan/navidrome` (digest-pinned) |
| Network | `medien-network` |
| Data directory | `Archive/appdata/navidrome/data` |
| Mounts | `Archive/media/music-merged` → `/music` (read-only), `Archive/media/music` → `/music-source` (read-only, symlink targets) |

### Backup and restore

On Btrfs data disks, the daily snapshot of the `Archive` pool covers the
Navidrome database (playlists, ratings). See
[Restore](../04-betrieb/wiederherstellung.md).

### Users, passwords, API keys

Your own Navidrome account, created by an administrator during setup. Keep the
password in [Vaultwarden](vaultwarden.md). Subsonic apps use username/password
directly; no separate API key.

### Usage statistics

Switched off. Otherwise Navidrome reports anonymous figures to its developers once a
day, for example the size of the collection and the settings. The switch is in the
compose file: `ND_ENABLEINSIGHTSCOLLECTOR=false`.

### Reverse proxy and TLS

The proxy terminates TLS on `:4443` and forwards to `navidrome:4533`. See
[TLS/certificates](../04-betrieb/tls-zertifikate.md).

### Dependencies

No other containers – a standalone service with an embedded database. The proxy
must run for access from other devices.

### Health check

Docker health check active.

### Update process

```bash
docker compose -p medien -f compose/medien/navidrome.yml pull
docker compose -p medien -f compose/medien/navidrome.yml up -d
```

### Known limitations

Playlists from iTunes are not imported automatically.

---

## Further reading

- [Immich](immich.md) – the same principle for photos
- [Jellyfin](jellyfin.md) – the same principle for movies/courses
- [Music Assistant](music-assistant.md) – plays the Navidrome library on speakers
  around the house (own read-only user)
