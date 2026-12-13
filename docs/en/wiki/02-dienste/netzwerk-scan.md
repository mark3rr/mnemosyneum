# Network scan

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/netzwerk-scan.md)

Finds the devices on your network, shows what they offer and checks them for typical
weaknesses – only on your own network and without breaking anything.

---

## Goal

After this article you start a scan, understand the device list and the findings, and know
which checks are available.

---

## Requirements

- You are an administrator (API key for the page).
- You scan your **own** network. Foreign networks are ruled out technically: only the
  subnets the server itself sits in are scanned.

---

## Step by step

1. Open the **"Network scan"** tile (group System), enter your key.
2. **Choose sources:** grouped by source.
   - **IP network:** the home network (e.g. `192.168.1.0/24`) is pre-selected; large
     networks (docker) are too big to sweep.
   - **Zigbee:** the paired zigbee2mqtt devices (vendor, model, type). No IP, so no port checks.
   - **Bluetooth:** coming soon (not selectable yet).
3. **Choose checks:**
   - **Risky open services** – unencrypted or exposed services (Telnet, FTP, RDP, databases …).
   - **TLS certificates** – expired, expiring soon, self-signed, outdated TLS versions.
   - **Open shares** – anonymous FTP, SMB without login, SNMP with the default community.
   - **Known weaknesses** (⚠) – matches versions against a CVE database; slower, more
     probes, but lookup only.
4. **"Scan starten"** (start). Progress shows in the card (discovery → services/OS → checks).
5. Result: a device list (IP, name/vendor, OS, open ports) and the findings by severity
   (critical, warning, info). You get a push notification when the scan is done.

---

## Verification

The card shows "fertig" (done) and "N Geräte, M Befunde"; the device list expands.

---

## Common problems

- **"Es läuft bereits ein Scan" (busy):** only one runs at a time. Wait or cancel.
- **A device is missing:** it was offline, blocks pings, or lies in a too-large network
  that is not swept. It appears next time or after some traffic.
- **Many "self-signed" notes:** normal for internal services (your own CA).

---

## Undo

Not applicable – a scan changes nothing on the devices. Results are private under
`generated/netzscan/<id>/`; delete the folder to remove them.

---

## Add your own check or source

- **Check:** a file in `scripts/jobs/netzscan_pruefungen/` (template `_VORLAGE.py`) with
  `NAME`, `TITEL`, `BESCHREIBUNG`, `pruefe(host, lauf)`.
- **Source** (a new kind of network, e.g. Bluetooth): a file in
  `scripts/jobs/netzscan_quellen/` (template `_VORLAGE.py`) with `interfaces()` and
  `finde(auswahl, z, melde)`.

Both appear in the selection automatically. Read-only, non-destructive only.

---

## Further reading

- Technical: `scripts/jobs/netzscan.py`, ADR-0176
