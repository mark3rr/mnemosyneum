# VPN always on and iOS automations

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/vpn-always-on.md)

## Goal

Away from home your iPhone (iPad, Mac) connects to your home network
**automatically**, at home automatically not – dashboard, Mnemosyneum app, photo
backup and voice commands work everywhere without you having to think of the VPN.
The server stays invisible from outside.

## Requirements

- VPN access set up in your router (example FRITZ!Box: IPSec via System →
  FRITZ!Box Users → user with VPN permission; or WireGuard from FRITZ!OS 7.50).
- Your router's dynamic DNS address (e.g. MyFRITZ!).

## Option 1: IPSec profile from the generator (recommended for IPSec)

1. Open the generator on the dashboard: `https://<server>/vpn-profil/` (or
   `https://<server-ip>:1443/vpn-profil/`). The profile is created entirely in the
   browser; keys never leave the device.
2. Enter the router address, VPN user, shared secret (optionally password).
3. Choose the mode **"Immer, außer im Heim-WLAN"** (always, except on home Wi-Fi)
   and enter the name(s) of your home Wi-Fi.
4. Optionally enter DNS servers (e.g. Pi-holes) if names are only known there.
5. "Profil erzeugen" (create profile) → download → Settings → "Profile Downloaded" →
   install.

Technically: on-demand rules in the profile – `Disconnect` on the home Wi-Fi,
`Connect` otherwise. Apple's real "Always On VPN" exists only for supervised company
devices; the rules achieve the same on private devices.

## Option 2: WireGuard

1. Router (FRITZ!Box): Internet → Permit Access → VPN (WireGuard) → Add connection →
   "Connect a single device".
2. App "WireGuard" → "+" → "Create from QR code".
3. Tunnel → Edit → **"On-Demand Activation"**: Wi-Fi and cellular on, for Wi-Fi
   "Except these SSIDs" → home Wi-Fi.

## Option 3: Shortcuts automations

Only needed if the VPN has no rules of its own or something else should happen as
well. App **Shortcuts → Automation → +**:

| Automation | Trigger | Action |
|---|---|---|
| VPN off at home | Wi-Fi → home Wi-Fi → "Connects", "Run Immediately" | **Set VPN** → "Disable On-Demand" (without on-demand: "Disconnect") |
| VPN on away | Wi-Fi → home Wi-Fi → "Disconnects", "Run Immediately" | **Set VPN** → "Enable On-Demand" (or "Connect") |
| Back up photos immediately | App is opened → Immich | Set VPN → "Connect" |
| Backup overnight | Charging starts (at home) | Shortcut "Open App: Immich" |

Alternative to the Wi-Fi trigger: **Arrive/Leave** (location "Home"). Labels may
differ slightly depending on the iOS version.

## Verification

- Wi-Fi off, cellular on → "VPN" appears at the top, the dashboard loads.
- Switch to the home Wi-Fi → the VPN icon disappears after a few seconds.

## Common problems

- **VPN stays on at home:** Wi-Fi name in the profile not exactly the same (case,
  spaces, 5 GHz name). Create the profile again.
- **Names don't resolve via VPN:** enter the DNS servers (e.g. Pi-hole) in the
  generator.
- **Password asked every time:** include the VPN user's password when creating the
  profile.

See also: [Accessing from away (VPN)](vpn-zugriff.md).
