# Vaultwarden

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/vaultwarden.md)

Your password manager – a replacement for 1Password/Bitwarden Cloud.

---

## Goal

After this article you know how to set up your own Vaultwarden account and where
passwords for other Mnemosyneum services are documented.

---

## Status after installation

A fresh installation has **no account and no stored passwords** – that is a step
only you can and should do. Registration must be opened briefly for your first
account and then closed again (see below).

---

## Requirements

The server runs and is reachable on your home network (see
[First steps](../00-einstieg/erste-schritte.md)).

---

## Setting up the first account

1. Open registration: in `compose/security/.env` (on the server) set
   `VAULTWARDEN_SIGNUPS_ALLOWED=true` and restart the service:
   `docker compose -p security -f compose/security/vaultwarden.yml up -d`.
2. Open `https://<server-ip>:6443/#/register` and create your account – remember
   your master password well, it cannot be reset.
3. Set `VAULTWARDEN_SIGNUPS_ALLOWED` back to `false` and restart, so nobody else
   can register.
4. Connect the Bitwarden apps (iPhone, Android, browser extension) under
   "Self-hosted server" with `https://<server-ip>:6443/` (or the address set as
   `VAULTWARDEN_DOMAIN`, see fact sheet).

---

## Important: passwords never belong in the wiki

For the whole Mnemosyneum wiki: **no password, token or secret is ever documented
here in plain text.** Instead, the relevant place (e.g. a service article) only
refers to the matching Vaultwarden entry ("credentials: see Vaultwarden, folder
*Mnemosyneum*"). This rule applies to you as well when you extend the wiki.

---

## Common problems

- **Registration fails ("Registration not allowed or user already exists"):**
  `VAULTWARDEN_SIGNUPS_ALLOWED` is probably `false` – usually intentional (see
  above). The message doesn't necessarily mean "account exists" (Vaultwarden
  deliberately uses the same message for both cases).
- **Forgot your master password:** there is no reset – Vaultwarden itself doesn't
  know your master password (zero knowledge). Without a backup export, the vault
  is lost.

---

## Service reference

### Purpose

Self-hosted password manager, compatible with all official Bitwarden clients –
the central place for all passwords/secrets of this system.

### Architecture

One container with an embedded SQLite database, no external dependencies.

### Fact sheet

| Field | Value |
|---|---|
| URL | browser (any address): `https://mnemo-vault.local/`, `https://<server-ip>:6443/` or your VPN name with `:6443`. **Bitwarden app/extension (needs CORS):** only the address set as `VAULTWARDEN_DOMAIN` works – choose one that is reachable both at home and via VPN. |
| Ports | `:6443` (external), internally `80` (only `127.0.0.1:8222`) |
| Compose file | `compose/security/vaultwarden.yml` |
| Container name | `vaultwarden` |
| Image | `vaultwarden/server` |
| Network | `security-network` |
| Data directory | `Archive/appdata/vaultwarden/data` |
| Mounts | none besides – everything in `data` (DB, attachments, JWT keys) |

### Backup and restore

On Btrfs data disks, the daily snapshot covers `appdata/vaultwarden/data` – a loss
between two snapshots is a real data loss (no "original files" as with media
services from which the vault could be rebuilt). Recommendation: additionally
create your own Bitwarden export once real data exists.

### Users

One account, created by the user (see above).

### API keys

No API key in normal operation. `VAULTWARDEN_ADMIN_TOKEN` protects the admin panel
(`/admin`) – the value lives only in `compose/security/.env` (gitignored), never
in the wiki.

### Reverse proxy and TLS

The proxy terminates TLS on `:6443` and forwards to `vaultwarden:80`. HTTPS is not
optional for a password manager. See
[TLS/certificates](../04-betrieb/tls-zertifikate.md).

### Dependencies

No other containers – a standalone service.

### Health check

Docker health check active (`/alive` endpoint).

### Update process

```bash
docker compose -p security -f compose/security/vaultwarden.yml pull
docker compose -p security -f compose/security/vaultwarden.yml up -d
```

Database migrations run automatically at start.

### Maintenance

Close registration again after creating the account (see above).

### Known limitations

`VAULTWARDEN_ADMIN_TOKEN` is a plain-text token, not an Argon2id hash.

---

## Further reading

- [Jellyfin](jellyfin.md), [Immich](immich.md) – other services whose
  credentials belong in Vaultwarden
