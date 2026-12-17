# First steps

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/00-einstieg/erste-schritte.md)

The starting point for everyone opening this wiki for the first time – whether
you built Mnemosyneum yourself or took it over.

---

## Goal

At the end of this article you know where to continue reading, depending on
what you want to do.

---

## Requirements

None. This article is the starting point.

---

## Step by step

1. **First decide what you want to do** – pick the matching row:

   | I want to … | Continue with … |
   |---|---|
   | understand what Mnemosyneum is | [What is Mnemosyneum?](was-ist-mnemosyneum.md) |
   | set up a new server | [Install Mnemosyneum](installation.md) |
   | find a service or organise tiles | [Dashboard search and groups](../04-betrieb/eigene-dashboard-kacheln.md) |
   | see which services are running | [Container overview](../04-betrieb/dashboard-steuern-container.md) |
   | chat with the AI | [Open WebUI](../02-dienste/open-webui.md) |
   | open Home Assistant or control a device | [Home Assistant](../02-dienste/home-assistant.md) |
   | add a new document or knowledge | [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md) |
   | restore a backup because something broke | [Restore](../04-betrieb/wiederherstellung.md) |

2. **Open the dashboard.** Replace the placeholder in `https://<server-ip>:1443/`
   with your server's IP address. At home you can also use
   `https://mnemo-start.local` if your device recognises the name.
3. **Find your first service.** Type **photos** into **Search services**
   at the top. Tap **Immich** if you have set up the photo service.
   Tap **×** to return to all services.

---

## Verification

You can open the dashboard and one of the configured services in your browser.

---

## Common problems

- **"I don't know the server's IP address."** It usually appears in your router
  under connected devices ("Mnemosyneum" as the device name). If you have
  direct access to the server, the command `hostname -I` shows it.
- **"The page doesn't load."** Check the address and your home network
  connection. Try `https://<server-ip>/` for AI chat or
  `http://<server-ip>:8123/` for Home Assistant if configured.
  If either service loads, the server is reachable.
- **"I'm away from home, not on my home network."** Mnemosyneum is deliberately
  not open to the internet ("local first", see
  [What is Mnemosyneum?](was-ist-mnemosyneum.md)). From outside, connect via a
  VPN to your home network, see [VPN access](../04-betrieb/vpn-zugriff.md).

---

## Undo

Not applicable – this article changes nothing; it is pure orientation.

---

## Further reading

- [What is Mnemosyneum?](was-ist-mnemosyneum.md)
- [Project overview](projektuebersicht.md)
