# Accessing Mnemosyneum from away (VPN)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/vpn-zugriff.md)

How to access Mnemosyneum services from your phone on the go (e.g. via cellular or a
foreign Wi-Fi) that are only reachable on your home network – above all
Vaultwarden, but also all other `mnemo-*.local` services.

The examples use a FRITZ!Box router, whose built-in VPN server offers **IPsec** and
**WireGuard**. The reference setup uses the **native iOS IPsec connection** – not
WireGuard – because WireGuard is actively blocked in some restrictive networks
(e.g. eduroam at universities/workplaces), while the older, more widespread IPsec
protocol usually gets through.

---

## Goal

After this article you know how the VPN connection works, how to optionally build a
configuration profile – easiest directly from the iPhone via a web page – so it
connects automatically instead of being switched on manually each time, and how to
reach the familiar `mnemo-*` short names (wiki, Open WebUI, …) via VPN too (they use a
different ending than on Wi-Fi, see "Short names via VPN" below).

---

## Requirements

- A VPN connection set up in your router (see "Background" below).
- For Mnemosyneum services without a security warning additionally: the Mnemosyneum
  root certificate installed (see [Certificate on iPhone/iPad](zertifikat-iphone-ipad.md)).

---

## Step by step (manual use)

1. **Settings → General → VPN & Device Management → VPN**
2. Tap the existing connection → **Connect**
3. Then open `https://<router-name-of-server>:6443` (or any other Mnemosyneum
   address) in the browser as usual – works like on your home network.

**Important limitation:** a **manually** entered VPN connection can **not** be
connected automatically by iOS – "on demand" only works, according to Apple, for
connections installed via a **configuration profile**. See the next section if you
want that.

---

## Setting up automatic connection (configuration profile with on-demand)

More effort than manual use, but once and then permanently automatic. Two equivalent
ways to build the same profile – the first is recommended.

### Option A: via the web page (recommended, directly from the iPhone)

The generator on the dashboard also offers **"immer, außer im Heim-WLAN"** (always,
except on home Wi-Fi – practically always-on), asks for DNS servers and Wi-Fi names
and includes instructions for WireGuard and iOS automations. Details:
[VPN always on and iOS automations](vpn-always-on.md).

```
https://<server>/vpn-profil/
```

It builds the same `.mobileconfig` profile as option B below, but **entirely in the
browser via JavaScript** – no Mac, no terminal, works directly from the iPhone. For
the very first setup the iPhone must still be on the home network (the page is behind
Mnemosyneum's reverse proxy); afterwards the finished profile handles the automatic
connection from anywhere.

1. Get the connection details from the router – see step 1 of option B.
2. Open the page, enter **server**, **user name**, **shared secret** and optionally
   the on-demand domain.
3. Optional: tick **"Verbindung immer erzwingen"** (always force connection – see
   "Forcing a full tunnel" below; only needed if the normal profile doesn't work
   reliably in certain networks like eduroam).
4. Tap **Profil erzeugen** (create profile) → **Profil herunterladen / installieren**
   → continue as in option B step 5 (Settings → install profile).

**Security advantage over option B:** the shared secret is never transmitted anywhere –
the page builds the file directly in browser memory (via `Blob`/`crypto.randomUUID()`)
and offers it locally for download.

### Option B: entirely via terminal (alternative, e.g. without Mnemosyneum access)

Builds the same profile **entirely via terminal** (Mac) – no text editor, no Apple
Configurator needed. Useful as a fallback if Mnemosyneum itself isn't reachable.

#### 1. Get the connection details from the router

FRITZ!Box: `http://fritz.box` → **Internet → Permit Access → VPN** → open/edit the
existing connection – there you find **server name/address**, **shared secret** and
**user name** (on a FRITZ!Box, group name and user name are identical).

#### 2. Create the profile build script

In Terminal (Mac), change to any working directory and save the following script:

```bash
cat > build-vpn-profile.sh << 'SCRIPT_EOF'
#!/bin/bash
# Builds a .mobileconfig profile for an IPsec VPN to the home router with
# on-demand (automatic connection). Asks for the values interactively -- the
# shared secret is NOT shown on screen and doesn't end up in the shell history.
set -euo pipefail

echo "Router server address (e.g. yourname.myfritz.net):"
read -r VPN_SERVER

echo "User name (FRITZ!Box: group name = user name):"
read -r VPN_USERNAME

echo -n "Shared secret (not shown): "
read -rs VPN_SECRET
echo

echo "DNS server(s) on your home network that know the mnemo-* names"
echo "(e.g. your Pi-hole IPs, separated by spaces):"
read -r VPN_DNS

echo "Always force connection -- all traffic permanently via VPN, not only"
echo "when accessing fritz.box (for networks like eduroam)? [y/N]:"
read -r VPN_FORCE_ALWAYS

SECRET_B64=$(printf '%s' "$VPN_SECRET" | base64)
UUID1=$(uuidgen)
UUID2=$(uuidgen)
OUTFILE="$HOME/Desktop/mnemosyneum-vpn.mobileconfig"
DNS_XML=$(for ip in $VPN_DNS; do printf '                    <string>%s</string>\n' "$ip"; done)

if [[ "$VPN_FORCE_ALWAYS" =~ ^[yYjJ] ]]; then
    ONDEMAND_BLOCK='                <key>OnDemandRules</key>
                <array>
                    <dict>
                        <key>Action</key>
                        <string>Connect</string>
                    </dict>
                </array>'
    PAYLOAD_DESC="Mnemosyneum VPN, always connected (full tunnel)"
else
    ONDEMAND_BLOCK='                <key>OnDemandMatchDomainsAlways</key>
                <array>
                    <string>fritz.box</string>
                </array>'
    PAYLOAD_DESC="Mnemosyneum VPN with automatic connection"
fi

cat > "$OUTFILE" << PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>PayloadContent</key>
    <array>
        <dict>
            <key>IPSec</key>
            <dict>
                <key>AuthenticationMethod</key>
                <string>SharedSecret</string>
                <key>LocalIdentifier</key>
                <string>${VPN_USERNAME}</string>
                <key>LocalIdentifierType</key>
                <string>KeyID</string>
                <key>RemoteAddress</key>
                <string>${VPN_SERVER}</string>
                <key>SharedSecret</key>
                <data>${SECRET_B64}</data>
                <key>XAuthEnabled</key>
                <integer>1</integer>
                <key>XAuthName</key>
                <string>${VPN_USERNAME}</string>
                <key>OnDemandEnabled</key>
                <integer>1</integer>
${ONDEMAND_BLOCK}
            </dict>
            <key>IPv4</key>
            <dict>
                <key>OverridePrimary</key>
                <integer>1</integer>
            </dict>
            <key>DNS</key>
            <dict>
                <key>ServerAddresses</key>
                <array>
${DNS_XML}
                </array>
            </dict>
            <key>PayloadDescription</key>
            <string>${PAYLOAD_DESC}</string>
            <key>PayloadDisplayName</key>
            <string>Mnemosyneum VPN</string>
            <key>PayloadIdentifier</key>
            <string>box.fritz.vpn.${UUID1}</string>
            <key>PayloadType</key>
            <string>com.apple.vpn.managed</string>
            <key>PayloadUUID</key>
            <string>${UUID1}</string>
            <key>PayloadVersion</key>
            <real>1</real>
            <key>Proxies</key>
            <dict/>
            <key>UserDefinedName</key>
            <string>Mnemosyneum VPN</string>
            <key>VPNType</key>
            <string>IPSec</string>
        </dict>
    </array>
    <key>PayloadDisplayName</key>
    <string>Mnemosyneum VPN (On-Demand)</string>
    <key>PayloadIdentifier</key>
    <string>local.mnemosyneum.vpnprofile.${UUID2}</string>
    <key>PayloadRemovalDisallowed</key>
    <false/>
    <key>PayloadType</key>
    <string>Configuration</string>
    <key>PayloadUUID</key>
    <string>${UUID2}</string>
    <key>PayloadVersion</key>
    <integer>1</integer>
</dict>
</plist>
PLIST_EOF

echo "Done: $OUTFILE"
SCRIPT_EOF
chmod +x build-vpn-profile.sh
```

**Deliberately no `XAuthPassword` field** in the profile – otherwise a second secret
would be in it in plain text. If the router connection requires one, iOS asks once on
the first connection.

**The `DNS` payload is required**, not optional – without it the VPN connection gets
the router itself as DNS server, which doesn't know the `mnemo-*` short names (see
"Short names via VPN" below). If the IPs of your DNS servers change, the profile must
be recreated.

#### 3. Run the script

```bash
./build-vpn-profile.sh
```

Enter one after the other: server address, user name, shared secret (input stays
invisible, not even asterisks – normal behaviour of `read -s`, not stuck), DNS
servers, then `y`/`N` for "always force connection" (when in doubt `N`/Enter). Result:
`~/Desktop/mnemosyneum-vpn.mobileconfig`.

#### 4. Transfer the profile to the iPhone via terminal

No AirDrop/email needed – a short-lived local web server is enough while Mac and
iPhone are on the same Wi-Fi:

```bash
cd ~/Desktop
python3 -m http.server 8787
```

Find your Mac's IP (in a second terminal tab while the server runs):

```bash
ipconfig getifaddr en0
```

On the iPhone open in Safari: `http://<that-ip>:8787/mnemosyneum-vpn.mobileconfig`.
Safari offers the download.

**Clean up immediately afterwards:**
```bash
# In the first terminal tab: stop the server
Ctrl+C

# Delete the file locally -- it contains the shared secret (only base64-encoded)
rm ~/Desktop/mnemosyneum-vpn.mobileconfig
```

#### 5. Install the profile on the iPhone

1. After the download open **Settings** → **"Profile Downloaded"** appears at the top.
2. Tap it → **Install** (confirm with passcode/Face ID).
3. A "Not Verified" warning appears because the profile isn't signed by a known
   authority – normal and harmless for a self-made profile for your own router;
   confirm.

#### 6. Remove the old manual connection (optional)

To avoid confusion, remove the old manually entered VPN connection: **Settings → VPN**
→ tap the connection → **Delete VPN**. The new profile takes over the same function,
just with automatic connection.

---

## Short names (`mnemo-chat`, `mnemo-wiki`, …) via VPN

The `mnemo-*.local` short names work on the home Wi-Fi via mDNS/Bonjour. **Via VPN that
fundamentally doesn't work** – mDNS is pure local multicast and doesn't cross a routed
tunnel, and iOS never asks a regular DNS server for `.local` names anyway. That can't
be fixed by any DNS configuration, only worked around.

Therefore the same names can also exist with the ending of your router's domain (e.g.
`.fritz.box`), resolved by your own DNS server (e.g. Pi-hole, with local DNS entries
pointing to the server) instead of mDNS – **that** works via VPN, because the profile
above enters those DNS servers for the VPN connection:

| Service | On Wi-Fi | Via VPN (example) |
|---|---|---|
| **Dashboard (all services at a glance)** | `https://mnemo-start.local/` | `https://mnemo-start.fritz.box/` |
| Open WebUI | `https://mnemo-chat.local/` | `https://mnemo-chat.fritz.box/` |
| Wiki | `https://mnemo-wiki.local/` | `https://mnemo-wiki.fritz.box/` |
| Immich | `https://mnemo-fotos.local/` | `https://mnemo-fotos.fritz.box/` |
| Navidrome | `https://mnemo-musik.local/` | `https://mnemo-musik.fritz.box/` |
| Jellyfin | `https://mnemo-video.local/` | `https://mnemo-video.fritz.box/` |
| Vaultwarden | `https://mnemo-vault.local/` | `https://mnemo-vault.fritz.box/` |
| Ask API | `https://mnemo-ask.local/` | `https://mnemo-ask.fritz.box/` |
| n8n | `https://mnemo-n8n.local/` | `https://mnemo-n8n.fritz.box/` |
| Job API | `https://mnemo-jobs.local/` | `https://mnemo-jobs.fritz.box/` |
| Add knowledge by URL | `https://mnemo-knowledge.local/` | `https://mnemo-knowledge.fritz.box/` |

**No single name works in both situations** – just remember: `.local` on Wi-Fi, the
router domain via VPN. The numbered port addresses (e.g. `<server>:6443` for
Vaultwarden) also keep working in both cases.

**Easiest to remember: only the start page** – a page with tiles for all services; it
detects which of the two ways it was opened by and links every tile accordingly.

---

## If "server not found" appears via VPN: port addresses

Observed in practice (iPhone, cellular, new profile): the tunnel is up, but no
`mnemo-*` name resolves – the router's own name for the server with a port does.
Cause: iOS uses the **router** as DNS server for this IPSec connection instead of the
DNS servers from the profile, and the router only knows its own device names (e.g.
`mnemosyneum.fritz.box`), none of the `mnemo-*` names.

**Solution that works with any DNS:** enter via the start page with port address

> **`https://<router-name-of-server>:1443/`**

It detects this and links all cards automatically as port addresses on that one name:

| Service | Port address |
|---|---|
| Start page | `https://<server>:1443/` |
| Open WebUI | `https://<server>/` |
| Wiki | `https://<server>:8443/` |
| n8n | `https://<server>:3443/` |
| Immich | `https://<server>:2443/` |
| Navidrome | `https://<server>:4443/` |
| Vaultwarden | `https://<server>:6443/` |
| Jellyfin | `https://<server>:7443/` |
| Jobs / knowledge / chat import / backup / iCloud | `https://<server>:9443/` (`/wissen`, `/import`, `/backup`, `/icloud`) |
| iCloud photos login | `https://<server>:10443/` |

Tip: add the start page to the home screen. Downside of port addresses: password
managers store credentials per host name + port – save them once more there if needed.

**Note:** the router must resolve the server's own name correctly. If the server ever
had a second IP address (alias) on its network interface, a FRITZ!Box may lose the
name; `networkctl renew <interface>` on the server re-registers it via DHCP.

## Forcing a full tunnel (for restrictive networks like eduroam)

The standard profile connects automatically **only when** iOS actually tries to resolve
a `*.fritz.box` name (`OnDemandMatchDomainsAlways`). In some networks that's not
enough: eduroam (and similar university/company networks) intercept DNS requests
themselves before the VPN connection is up – a **new** `mnemo-*` name (not yet in the
device's DNS cache) fails, while **older** names already cached keep seeming to work –
confusing, but not a Mnemosyneum error.

Both options above therefore offer a second variant: instead of the domain-based rule,
`OnDemandRules` with an unconditional `Connect` rule is set – the VPN connection is
then up **immediately and permanently in every network**. All DNS requests then always
go through the tunnel, the foreign network never sees them.

- **Option A:** tick "Verbindung immer erzwingen".
- **Option B:** answer the script question with `y`.

**Downside, hence not the default:** all of the device's cellular/Wi-Fi traffic then
runs *permanently* through your home internet line, not just access to Mnemosyneum –
normal surfing/streaming is limited by its upload bandwidth, and the always-on tunnel
uses more battery. Useful specifically for networks like eduroam, not as a permanent
default everywhere.

An installed profile can't be switched afterwards – remove the old profile (see
"Undo") and create it again with the box ticked / `y`.

---

## Verification

Use cellular/a foreign Wi-Fi, open `https://<server>:6443` without switching on the
VPN manually first – if the page loads normally, iOS connected automatically in the
background (shown as "Connected" in the VPN settings). Additionally open a short name
via VPN (e.g. `https://mnemo-wiki.fritz.box/`) – works only with a profile that
contains the DNS setting.

---

## Common problems

- **Security warning despite VPN:** the Mnemosyneum root certificate must be installed
  once in addition to and independently of the VPN setup – a VPN connection doesn't
  replace it.
- **`mnemo-*.local` addresses don't work via VPN:** structural, not fixable (see "Short
  names via VPN"). Use the router-domain names or port addresses instead.
- **Router-domain names don't work via VPN / "server not found":** either the installed
  profile is an old one without the DNS setting (recreate it) – or one of your DNS
  servers is down.
- **Older names work via VPN, a newly added one doesn't, in a certain network (e.g.
  eduroam):** not a broken profile – see "Forcing a full tunnel".
- **Profile installed but doesn't connect automatically:** `OnDemandMatchDomainsAlways`
  only works with domain names, not IP addresses – make sure you actually open a
  `*.fritz.box` address when testing.
- **The start page loads but linked pages (wiki, chat) load endlessly / abort, even
  with a forced full tunnel:** a different problem – points to an MTU/fragmentation
  problem in the foreign network that drops larger HTTPS responses in the tunnel
  (reproduced in eduroam, not on cellular). Can't be fixed from the Mnemosyneum side.
  Workaround: switch briefly to cellular/hotspot. The dashboard detects this pattern and
  shows a banner with this workaround.
- **WireGuard doesn't work in certain places** (e.g. eduroam): known – some networks
  actively block WireGuard traffic. That's why IPsec is the primary method here.
- **`/vpn-profil/` page doesn't load / certificate warning:** same requirement as for
  any other Mnemosyneum address – on the home network or connected via VPN, and root
  certificate installed.
- **Download button on the `/vpn-profil/` page does nothing:** Safari occasionally
  blocks the automatic download link – long-press the button and choose "Download
  Linked File".

---

## Undo

Remove the profile: **Settings → General → VPN & Device Management** → select the
profile → **Remove Profile**. To revoke access completely: also delete the VPN access
in the router (FRITZ!Box: **Internet → Permit Access → VPN**).

---

## Background: how it works technically

The FRITZ!Box offers a built-in VPN endpoint for IPsec (shared secret/XAuth) **and**
WireGuard – both without an additional service on Mnemosyneum, simply using existing
router hardware. Once the VPN connection is active, the phone behaves network-wise as
if it were on the home network – all LAN-only services become reachable without
opening ports to the public internet.

A configuration profile (`.mobileconfig`) is technically just an XML property list
with the same settings you'd otherwise enter manually in iOS settings – the only
difference is that iOS unlocks additional automation options (on-demand) for
profile-based connections.

The web page at `/vpn-profil/` (option A) builds exactly the same XML structure as the
terminal script (option B), just with client-side JavaScript. It's a standalone static
page served by the proxy under `/vpn-profil/*` (see `services/system/proxy/Caddyfile`).
Both options deliberately create **no** `XAuthPassword` field and never transmit the
secret to a server.

**Why the VPN connection needs its own DNS server:** without the `DNS` payload, a VPN
client gets the router itself as DNS server. The router only knows its own addresses
derived from device names – the `mnemo-*` short names are only announced via mDNS on
the LAN. The profile therefore explicitly enters your own DNS servers (e.g. Pi-hole),
which resolve the `mnemo-*` names to the server's LAN IP. Side effect: Pi-hole's ad
and tracker blocking then also applies to the whole VPN session.

---

## Further reading

- [Certificate on iPhone/iPad](zertifikat-iphone-ipad.md) – necessary addition so
  Mnemosyneum addresses load without a security warning
- [Vaultwarden](../02-dienste/vaultwarden.md) – a main reason for VPN access
- [VPN always on and iOS automations](vpn-always-on.md)
