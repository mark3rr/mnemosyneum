# Viewing cameras

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/kameras.md)

The **Kameras** (cameras) tile on the dashboard shows your own cameras set up in
[Home Assistant](home-assistant.md) as snapshots – side by side, refreshed every
few seconds. Only on your home network or via VPN.

---

## Goal

See at a glance what your cameras show (door camera, workshop, 3D printer …)
without opening each one in an app. A button leads to Home Assistant for live
view and recordings.

**Your own devices only:** the page shows only cameras set up in your Home
Assistant. There is deliberately no way to add other people's cameras.

---

## Requirements

- Home Assistant runs and the cameras are set up there (Ring, OctoPrint,
  ONVIF/RTSP …). Check under Settings → Devices & services in Home Assistant.
- You are on your home network or connected via [VPN](../04-betrieb/vpn-zugriff.md).
- You have a **Job API key** (the same as for jobs, backup, knowledge). None yet?
  See [Mnemosyneum app](../00-einstieg/mnemosyneum-app.md).

---

## Step by step

1. Open the dashboard (`https://<server-ip>:1443/` or the installed app) and tap
   the **Kameras** tile.
2. Enter the **API key** at the top and tap **Merken** (remember). The key is
   stored only in this browser.
3. The cameras appear as tiles with a current snapshot and the time of the last
   refresh.
4. **Live** (button) exists only for cameras with real live video, e.g. an
   OctoPrint camera on a 3D printer. It runs only while you watch and stops by
   itself after 2 minutes. **Stopp** ends it immediately. **Ring** door cameras
   show "nur Standbild" (snapshot only) – they deliver no live picture via Home
   Assistant (see note).
5. **automatisch** (automatic) at the top switches the snapshot refresh every
   5 seconds on or off; **Standbilder aktualisieren** fetches fresh snapshots
   immediately.

**Note on Ring:** Ring cameras deliver **no live video** via Home Assistant –
Home Assistant explicitly reports that they don't support streaming. Only the
**last motion snapshot** and the recordings (in the Ring app) are available. The
tile therefore shows Ring cameras as snapshots without a live button.

---

## Verification

- After entering the key, the camera pictures appear within a few seconds.
- Below each picture a time is shown that increases regularly (with
  "automatisch").

---

## Common problems

| Observation | Cause | Solution |
|---|---|---|
| "Bitte zuerst den API-Schlüssel eintragen" | no key stored | enter the key and tap "Merken" |
| "API-Schlüssel ist falsch oder fehlt" | wrong key | enter the right key (same as for jobs/backup) |
| "kein Bild" (no picture) on a camera | camera offline or no snapshot right now | check in Home Assistant; Ring may take a moment |
| No "Live" button for Ring | Ring delivers no live video via Home Assistant | intended; live only for suitable cameras |
| "Live nicht möglich" on a live camera | stream could not be established (camera busy/offline) | wait a moment and tap "Live" again |
| No cameras at all | no camera set up in Home Assistant | set one up there (Settings → Devices & services) |
| Page doesn't load from away | not on home network/VPN | connect [VPN](../04-betrieb/vpn-zugriff.md) |

---

## Undo

Hide the tile by removing the "Kameras" entry from
`services/system/mnemo-tools/dashboard/dashboard-config.js`. The service itself
is part of the Job API.

---

## Technical notes

The page is served by the Job API at `/kameras`. It fetches snapshots via
`/v1/kameras/<camera>/bild` and live video via `/v1/kameras/<camera>/stream`
(MJPEG). The Job API requests both from Home Assistant and passes them on. The
**Home Assistant token stays on the server**
(`config/mnemo/zugaenge/ha-kameras.secret`, readable by root only, not in Git or
the installation package). Because an `<img>` cannot send a key header, the page
first obtains a **short-lived ticket** (`/v1/kameras/ticket`) with the API key
and appends it to the picture/stream address; the ticket is not the key and
expires after minutes. Without a valid ticket or key the Job API answers "not
authorized".

---

## Further reading

- [Home Assistant](home-assistant.md) – where cameras are set up
- [VPN access](../04-betrieb/vpn-zugriff.md) – from away
- [Mnemosyneum app](../00-einstieg/mnemosyneum-app.md) – API key
