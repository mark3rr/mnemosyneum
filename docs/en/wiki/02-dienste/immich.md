# Immich

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/immich.md)

Your photo and video library – a replacement for Apple Photos.

---

## Goal

After this article you can open Immich, browse your photos in the timeline and
know where to find the map, faces and albums.

---

## Requirements

The server runs and is reachable on your home network (see
[First steps](../00-einstieg/erste-schritte.md)).

---

## Step by step

1. Open in a browser: `https://<server-ip>:2443/` (or `https://mnemo-fotos.local/`).
   If the browser warns about the certificate, install the Mnemosyneum root
   certificate once (the same certificate as for Open WebUI and the other
   services, see [TLS/certificates](../04-betrieb/tls-zertifikate.md)).
2. Log in with your Immich account (set up by an administrator the first time).
3. Timeline (start page): all photos/videos in chronological order by capture
   date.
4. The sidebar leads to: map (photos with GPS location), faces (automatically
   detected people, not yet named), albums, search.

---

## Verification

You see real photos from your library in the timeline, not just an empty page.

---

## Common problems

- **A photo is in the wrong place in the timeline (e.g. at the top although it's
  old):** happens with photos without a readable capture date in their metadata –
  Immich then shows the copy date instead. The date can be corrected by hand in
  the photo's detail view.
- **Faces are unnamed:** normal – Immich detects faces automatically; assigning
  a name is a manual step (click a face → enter a name).

---

## Undo

Using Immich changes nothing in the original files – the photo library is
mounted read-only. Changes in Immich (albums, names, edits) affect only Immich's
own database.

---

## Service reference

### Purpose

Timeline-based photo/video library with face/object recognition, map view and
search – a replacement for Apple Photos/iCloud Photos for your photo collection.

### Architecture

Four containers (API server, machine learning service, Postgres with vector
search, Redis-compatible cache), sharing a network with Navidrome and Jellyfin.

### Fact sheet

| Field | Value |
|---|---|
| URL | `https://mnemo-fotos.local/` or `https://<server-ip>:2443/` |
| Ports | `:2443` (external, via the proxy), internally `2283` (only `127.0.0.1`) |
| Compose file | `compose/medien/immich.yml` |
| Containers | `immich-server`, `immich-machine-learning`, `immich-postgres`, `immich-redis` |
| Images | `ghcr.io/immich-app/immich-server:release`, `ghcr.io/immich-app/immich-machine-learning:release`, `ghcr.io/immich-app/postgres:14-vectorchord…`, `docker.io/valkey/valkey:9` |
| Network | `medien-network` (shared with Navidrome, Jellyfin) |
| Data directories | `Archive/appdata/immich/{upload,model-cache,postgres}` |
| Mounts | `Archive/media/photos` → `/mnt/media/photos` (**read-only**, technically enforced) |

### Backup and restore

On Btrfs data disks, a daily snapshot of the whole `Archive` pool also covers
`appdata/immich/postgres` (the only data that can't be rebuilt from the original
photos). See [Restore](../04-betrieb/wiederherstellung.md).

### Users and passwords

Your own Immich account (independent of the rest of the system), created by an
administrator during setup. Keep the password in [Vaultwarden](vaultwarden.md),
never in plain text in this wiki.

### API keys

No API key in use for this service (web login is enough). If an Immich API key
is ever needed for automation, never put the value itself in documentation.

### Reverse proxy and TLS

The Mnemosyneum proxy (Caddy) terminates TLS on `:2443` and forwards to
`immich-server:2283`. Same local certificate authority as all other services –
see [TLS/certificates](../04-betrieb/tls-zertifikate.md).

### Dependencies

`immich-server` needs `immich-postgres` (metadata), `immich-redis` (job queue)
and `immich-machine-learning` (face/object recognition) – all four reachable via
`medien-network`. The proxy must run for access from other devices.

### Health check

All four containers have their own Docker health checks (`docker ps --filter
name=immich`).

### Update process

```bash
docker compose -p medien -f compose/medien/immich.yml pull
docker compose -p medien -f compose/medien/immich.yml up -d
```

### Maintenance

No regular manual tasks – snapshots and health checks run automatically.

---

## Further reading

- [Navidrome](navidrome.md) – the same principle for music
- [Jellyfin](jellyfin.md) – the same principle for movies/courses
