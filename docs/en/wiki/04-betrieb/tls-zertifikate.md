# TLS/HTTPS and certificates

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/tls-zertifikate.md)

Why every Mnemosyneum service runs via `https://`, why your device has to set
something up once, and what to do when an address suddenly stops working.

---

## Goal

After this article you understand why the certificate warning happens (and when it
doesn't), where to look when there are problems, and that "doesn't work" can have
two very different causes.

---

## Summary

Mnemosyneum has no public internet address, so the server issues its own HTTPS
certificates (via the internal reverse proxy `mnemo-proxy`, software "Caddy"). For
your device to accept them, you must trust Mnemosyneum's own certificate authority
**once per device** – choose your platform:

- [Certificate on iPhone/iPad](zertifikat-iphone-ipad.md)
- [Certificate on macOS](zertifikat-macos.md)
- [Certificate on Windows](zertifikat-windows.md)
- **Firefox** (any system) uses its own list: Settings → Privacy & Security → View
  Certificates → Authorities → Import, tick "Trust this CA to identify websites".
- **Chrome/Edge on Linux:** `chrome://settings/certificates` → Authorities → Import.

All guides start from zero – no prior knowledge needed.

---

## Downloading the root certificate directly

The server serves its root certificate live at a fixed address – no need to send it
via AirDrop/email/message, and if the certificate ever changes, the same address
automatically delivers the current file:

**`https://<server-ip>/downloads/root.crt`** (or `https://mnemo-chat.local/downloads/root.crt`)

This address works regardless of which Mnemosyneum service you actually want to use
– the root certificate is the same for all services.

---

## SHA-256 fingerprint

To check that you're really installing the certificate of **your own** Mnemosyneum
server (not that of another device on the same network), compare its fingerprint
with what your operating system shows during installation. **Every installation has
its own certificate authority**, so read the fingerprint on your server:

```
docker exec mnemo-proxy sh -c 'apk add -q openssl >/dev/null 2>&1; \
  openssl x509 -noout -fingerprint -sha256 -in /data/caddy/pki/authorities/local/root.crt'
```

The common name (CN) is `Caddy Local Authority - <year> ECC Root`; the root is valid
for about ten years.

**Careful when checking yourself:** a simple file hash (e.g. `sha256sum root.crt` or
Windows' `certutil -hashfile`) of the downloaded file does **not** give the same
value – the file is Base64 text (PEM format), while the fingerprint refers to the
certificate encoded inside. The platform guides (linked above) show the correct way
for each operating system.

---

## The HTTPS addresses

Every service has its own name (recommended) as well as an IP:port address; all
need the same one-time certificate trust, whether called by name or IP:port.

| Address | Name | Service |
|---|---|---|
| `https://<server-ip>/` | `https://mnemo-chat.local/` | Open WebUI |
| `https://<server-ip>:1443/` | `https://mnemo-start.local/` | Dashboard |
| `https://<server-ip>:2443/` | `https://mnemo-fotos.local/` | Immich (photos) |
| `https://<server-ip>:3443/` | `https://mnemo-n8n.local/` | n8n |
| `https://<server-ip>:4443/` | `https://mnemo-musik.local/` | Navidrome (music) |
| `https://<server-ip>:5443/` | `https://mnemo-ask.local/` | Ask API (technical, Apple Watch/Alexa) |
| `https://<server-ip>:6443/` | `https://mnemo-vault.local/` | Vaultwarden (passwords) |
| `https://<server-ip>:7443/` | `https://mnemo-video.local/` | Jellyfin (videos) |
| `http://<server-ip>:8090/` (no TLS) | `https://mnemo-wiki.local/` | MediaWiki |

**Calling by IP address:** browsers send no server name (SNI) for IP addresses.
Mnemosyneum therefore tells the proxy the server's IP (`MNEMO_HOST_IP` in
`config/mnemo/proxy.env`, global option `default_sni` in the Caddyfile), so that
`https://<server-ip>:1443/` gets a matching certificate. Without it the proxy issued
a certificate for its internal Docker address that no device could trust. Packages
before 2026-11-29: run `sudo scripts/install/mnemosyneum-install.sh --phase secrets`
and recreate the proxy.

---

## Automatic certificate renewal

All certificates renew themselves – without manual intervention. Two independent
mechanisms work together:

**1. The certificate authority itself (root/intermediate) renews fully
automatically** as long as the proxy service keeps running – the intermediate
certificate is renewed about a day and a half before it would expire.

**2. The individual certificates per service** (the ones you see in the browser,
e.g. for `mnemo-chat.local`) are renewed when someone calls the respective address –
so the server automatically "touches" **every hour** all its addresses itself (start
page, services, IP ports and VPN names), so it never depends on chance whether
someone happened to visit. A timer does this (`mnemosyneum-tls-warmup.timer`), and
after each run it checks and logs: are all addresses reachable, and is no
certificate expired?

**3. Access by IP address (`https://192.168.x.y:<port>/`, ADR-0159).** For the
bare IP address, `scripts/proxy-ip-zertifikat.py` creates a certificate of its
own with 90 days validity (signed by the same root CA, so your devices already
trust it). The hourly run renews it at 45 days left and briefly restarts the
proxy for it. Previously the proxy gave the IP a 12-hour certificate and renewed
it in the middle of a connection. Afterwards, access by IP hung for one to two
minutes every time, and the push message "Dienstfehler … tls-warmup" arrived.
Access by name (dashboard, app) was never affected. In addition, the check retries
an unreachable address three times before raising an alarm.

**4. Our own names only (ADR-0166).** The proxy issues on-demand certificates
only for `localhost`, IP addresses from the home or VPN network and names
starting with `mnemo`. Before, every name a device asked for got one. That
included tracking hosts that the Pi-hole points at the server: a single
Datadog address alone was renewed 95 times a week, each time in the middle of a
connection. Foreign names now get a TLS error, and the storage no longer fills
up with foreign certificates.

### How an administrator checks this

For anyone with direct access to the server (SSH/console):

```
systemctl status mnemosyneum-tls-warmup.timer      # is the timer running?
systemctl status mnemosyneum-tls-warmup.service    # last run successful?
journalctl -u mnemosyneum-tls-warmup.service -n 50 # read the log
```

An immediate manual check of all addresses and expiry dates:

```
bash /Mnemosyneum/scripts/tls-check.sh
```

The result is one line per address (`OK`, `WARN` or `FAIL`) plus a summary.
`WARN`/`FAIL` mean a real problem worth checking – not the normal red browser warning
from the next section, which is something completely different.

`sudo scripts/install/mnemosyneum-install.sh --phase verify` additionally checks the
certificate strictly (like a browser with the root certificate installed).

### If something goes wrong after all

Usually calling the address once in the browser triggers renewal immediately. The
last resort is to regenerate the certificate authority completely – then every
device must trust it once again (see above).

---

## Two different error pictures – don't confuse them

- **Red certificate warning in the browser** ("Your connection is not private" or
  similar): your device doesn't trust the Mnemosyneum CA yet – the one-time setup
  step is missing, see above. Not a bug, not a server problem.
- **Page doesn't load at all, timeout, "server not reachable":** that's a real
  technical problem (service down, network problem, name not resolving, expired
  certificate without timely renewal). Report as precisely as possible which address,
  which error message (a screenshot helps) and which device.

---

## Common problems

- **Certificate warning despite earlier setup:** can happen after a change of the
  certificate authority – then repeat the trust step once.
- **One service works, another doesn't:** unusual, since all services share the same
  certificate chain – check that service itself.
- **Chrome/Edge show `NET::ERR_CERT_AUTHORITY_INVALID`:** the root certificate isn't
  trusted on this device yet – follow the guide for your platform. "Advanced" →
  "Proceed anyway" only bypasses the warning for that one visit, it's **no**
  replacement for the one-time setup.
- **Firefox still warns although Safari/Chrome/Edge work:** Firefox uses its **own**
  certificate store on macOS **and** Windows by default, not the operating system's –
  see the Firefox section of the platform guides.
- **Still doesn't work after installing:** did you **fully restart** the browser
  (not just close the window)? Some browsers cache the certificate check for the
  running session.
- **A device (e.g. a smart TV, an older app) can't install its own root
  certificate:** such devices can't reach Mnemosyneum services without a security
  warning – a technical limit of `tls internal` (no publicly recognized certificate
  authority), not a fixable configuration error.

---

## Service reference

### Purpose

Encryption (HTTPS) for all browser-based services via a self-hosted, local
certificate authority (CA) – needed because the server has no public internet
domain.

### Architecture

Two-level local PKI (root + intermediate CA), managed by the reverse proxy (Caddy)
itself, on-demand issuance per host name.

### Fact sheet

| Field | Value |
|---|---|
| Ports | `:443`, `:1443`, `:2443`, `:3443`, `:4443`, `:5443`, `:6443`, `:7443` plus the `mnemo-*.local` host names on `:443` |
| Compose file | `compose/system/proxy.yml` (part of the proxy container, no separate service) |
| Container name | `mnemo-proxy` |
| Image | `caddy` (pinned) |
| Data directories | `services/system/proxy/data/caddy/pki/` (CA keys), `.../certificates/` (leaf certificates) |

### Backup and restore

**No backup** of the CA keys (neither Git nor Btrfs snapshot) – a deliberately
accepted consequence. If lost: automatic regeneration on the next start; every
client device must then trust again.

### Dependencies

The reverse proxy (same container).

### Maintenance

`mnemosyneum-tls-warmup.timer` (hourly, `scripts/tls-warmup.sh`) keeps all
certificates fresh – introduced after certificates had once expired for days without
Caddy renewing them in the background. Right afterwards `scripts/tls-check.sh`
(second `ExecStart=` line of the same unit) checks all endpoints and both CA
certificates and logs the result.

### Known limitations

No `ask` protection for on-demand TLS (Caddy itself reports this as an abuse risk) –
accepted because it's only reachable on the LAN. A switch away from on-demand TLS was
tried once and caused a total outage – rejected for now.

---

## Further reading

- [Certificate on iPhone/iPad](zertifikat-iphone-ipad.md)
- [Certificate on macOS](zertifikat-macos.md)
- [Certificate on Windows](zertifikat-windows.md)
- [Voice on the iPhone](../07-sprache-ueberall/sprache-iphone.md) – what you can do
  with voice/microphone **after** trusting the certificate
- [Restore](wiederherstellung.md)
