# Wi-Fi firmware updates (OTA)

Since firmware 1.1.0 the panel updates itself over Wi-Fi. A USB cable is
only needed once, to install the first OTA-capable firmware (or to recover).

## How it works

- **Pull, no open port.** The panel never listens on the network. One
  minute after boot and then every 6 hours it reads
  `<home-assistant>/local/mnemote/version.txt`. Home Assistant serves its
  `config/www/` folder under `/local/` without login.
- If that version differs from the running one, it downloads
  `/local/mnemote/mnemote.bin` into the **other** app slot. Before
  writing, it checks the image's built-in version matches `version.txt`
  (a stale or mismatched upload is skipped).
- It restarts only after **1 minute without a touch**, so it never reboots
  while you are using it.
- **Rollback:** the new firmware confirms itself once the UI is up and
  Wi-Fi is connected. If it crashes before that, the bootloader falls back
  to the previous firmware. A version that was rolled back is not tried
  again.
- The "More" tile shows the running version.

## Partition layout (8 MB flash)

| Name | Offset | Size | Purpose |
|---|---|---|---|
| nvs | 0x9000 | 24 KB | Wi-Fi + Home Assistant settings (unchanged position) |
| otadata | 0xF000 | 8 KB | which slot boots |
| phy_init | 0x11000 | 4 KB | RF calibration |
| ota_0 | 0x20000 | 3 MB | app slot A |
| ota_1 | 0x320000 | 3 MB | app slot B |

The old layout had one 1.5 MB app slot (98% full). `nvs` kept its offset and
size, so switching layouts over USB keeps the stored settings.

## Publishing an update

1. Raise `firmware/touch-controller/version.txt` (e.g. `1.1.1`).
2. `idf.py build`
3. `tools/ota-publish.sh <home-assistant-config-dir>` -- copies the image
   to `www/mnemote/mnemote.bin`, then writes `www/mnemote/version.txt`.
4. Within 6 hours (or after a restart of the panel) it updates itself.

Security note: whoever can write Home Assistant's `www` folder can update
the panel; that is already full admin access. Images are not signed.
`/local/` is readable by anyone in the home network (it holds only the
firmware image, no secrets -- credentials live in the panel's NVS).
