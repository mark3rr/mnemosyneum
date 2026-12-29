# Smart bulbs in Home Assistant

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/smarte-leuchtmittel.md)

Which smart bulbs can be added **locally** to Home Assistant – and which can't.
Short version: **TP-Link Tapo, Govee, Zigbee and Matter yes**, **Amazon Basics no**
(Alexa only). Background and setup below.

---

## Rule of thumb when buying bulbs

| Type | Local in HA? | How |
|---|---|---|
| **TP-Link Tapo** (e.g. L530E) | ✅ yes, local | integration "TP-Link Smart Home" (`tplink`); TP-Link account only for login, control stays in the house |
| **Zigbee** (IKEA, Hue, Innr, Lidl …) | ✅ yes, local | via the Zigbee stick (ZHA or Zigbee2MQTT); no cloud |
| **Matter** (with Matter logo) | ✅ yes, local | see [Matter](matter.md) |
| **Govee (Wi-Fi)** (e.g. H6008) | ✅ yes, local | integration "Govee lights local"; switch on "LAN Control" per lamp in the Govee app (see below) |
| **Amazon Basics Smart Bulb** | ❌ no | Alexa only, no local path without hardware hacking (see below) |

Look for **"Works with Home Assistant"**, the **Matter logo** or **Zigbee** on
the packaging/bulb. Pure "Works with Alexa" Wi-Fi bulbs without Matter are, in
practice, a dead end for a local smart home.

---

## Adding TP-Link Tapo (recommended Wi-Fi option)

1. First set up the bulb **once in the Tapo app** (connect it to your home
   Wi-Fi) and check that it works. Have your TP-Link account (email + password)
   ready.
2. In HA: **Settings → Devices & services → Add integration → "TP-Link Smart
   Home"**.
3. **If auto-discovery finds nothing**, that's normal with newer Tapo firmware:
   use **"Add device manually" / enter host** and type the **bulb's IP**. The IP
   is in the Tapo app (device info) or in your router (DHCP list).
4. Enter the **TP-Link account** when adding. The login is only used for the
   encrypted handshake (KLAP) – the actual **control runs locally** on the LAN,
   without a cloud detour.
5. The bulb appears as a **light entity**: colour, brightness, white tone.
   Assign it to a **room/area**, then it also works by voice via Nemo (see
   [Voice PE with the wake word "Nemo"](../07-sprache-ueberall/voice-pe-nemo.md)).

**Note:** enter the TP-Link password only directly in HA – it's a secret and
doesn't belong in the wiki/package.

### Pitfall: "Unsupported device … encrypt_scheme TPAP"

Via a **firmware update**, TP-Link switched newer Tapo devices (e.g. L530, L510,
L900, P110) to a new encryption scheme **TPAP**, which the bundled
`python-kasa` library (basis of the tplink integration) **did not support yet**
(as of 11/2026, HA 2026.11 / python-kasa 0.12: only KLAP/AES/XOR). The bulb is
detected (`SMART.TAPOBULB`) but rejected as **"unsupported"** – a known upstream
issue ([python-kasa #1590](https://github.com/python-kasa/python-kasa/issues/1590),
[HA core #167990](https://github.com/home-assistant/core/issues/167990)), not a
configuration error.

**Solution (confirmed 2026-11-22):** in the **Tapo app** → device → **"Third-party
services"** → switch on **"Third-party compatibility"**. The bulb then switches
from TPAP to the supported **KLAP** (verified via `kasa` discovery:
`encrypt=KLAP`), and adding it manually by IP in HA works. The option is **off**
by default – that was the actual cause.

If a device still stays on TPAP:
- **Wait:** once `python-kasa` officially supports TPAP, an HA update fixes it.
- **Not recommended:** unreviewed HACS forks or cloud-based third-party
  integrations – against the local approach.

> Privacy note: the Tapo app warns that third-party compatibility may carry some
> privacy risks. It is needed for local HA access, though; firmware-independent
> and without this issue, **Zigbee** is the more robust alternative.

---

## Adding Govee lamps

1. Set up the lamp in the **Govee Home** app (home Wi-Fi).
2. In the app: tap the lamp → **gear** → switch on **"LAN Control"**. This is **per lamp**,
   not for all of them together.
3. In HA: **Settings → Devices & services → Add integration → "Govee lights local"**. Further
   lamps are added by themselves afterwards.

**Check:** the lamp shows "On" or "Off" in HA. If it stays "Unavailable":

- **Does it have power?** Switched off at the wall, it disappears after about a minute and a half.
- **Power is there and still unavailable?** Then "LAN Control" is off. This can also affect a lamp
  that worked before. This command shows it on the server; if "unreachable" comes back, the lamp
  refuses:

```bash
sudo tcpdump -ni any "icmp and host <LAMP-IP>" &
echo '{"msg":{"cmd":"scan","data":{"account_topic":"reserve"}}}' > /dev/udp/<LAMP-IP>/4001
```

---

## Why Amazon Basics smart bulbs don't work locally

The **Amazon Basics Smart Light Bulb** (e.g. A60/E27) is a pure **Alexa Wi-Fi
bulb** with Amazon's "Frustration-Free Setup" – **without Matter** (no Matter
logo on the bulb). Consequences:

- **No official local HA path.** Control only via the Alexa cloud; Alexa doesn't
  expose these devices to HA locally.
- **Matter is out** (the bulb simply can't do it).
- **Free firmware (OpenBeken) would be conceivable**, but:
  - the convenient **tuya-cloudcutter** (flashing over Wi-Fi without opening)
    needs **Linux + Wi-Fi AP mode**, and newer firmware (around 2025) is often
    **patched**;
  - that leaves **UART** (open the bulb, 3.3 V serial adapter) – with a risk of
    bricking and hardly worth it for a simple bulb.

**Recommendation:** leave Amazon Basics bulbs with **Alexa** and use **Tapo,
Zigbee or Matter** for local control. (The newer Amazon Basics bulbs with a
Matter logo are a different story – see [Matter](matter.md).)

---

## Further reading

- [Matter](matter.md) – real Matter devices without cloud
- [Home Assistant](home-assistant.md) – home automation
- [Voice PE with the wake word "Nemo"](../07-sprache-ueberall/voice-pe-nemo.md) – lights by voice
