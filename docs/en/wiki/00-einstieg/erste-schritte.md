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
   | chat with the AI | [Open WebUI](../02-dienste/open-webui.md) |
   | open Home Assistant or control a device | [Home Assistant](../02-dienste/home-assistant.md) |
   | add a new document or knowledge | [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md) |
   | restore a backup because something broke | [Restore](../04-betrieb/wiederherstellung.md) |

2. **Easiest: open the dashboard** – `https://mnemo-start.local` on your home
   Wi-Fi or `https://<server-ip>:1443/` (via VPN, e.g.
   `https://mnemosyneum.fritz.box:1443/`). It shows live whether all containers
   are healthy and how busy the server is, and links all services.
   Without the dashboard: **check whether the server is running at all.** In a
   browser on your home network, open `https://<server-ip>/` for the AI chat
   (Open WebUI – **with** `https://`, the chat is only reachable via this
   secured address, see [Open WebUI](../02-dienste/open-webui.md)) or
   `http://<server-ip>:8123` for Home Assistant. If a page appears, the server
   is running.
3. **If you want to dig deeper technically** (look at files, change settings):
   anything beyond everyday use needs access to the server itself (via SSH or
   directly).

---

## Verification

You know which article is relevant next, and you could open at least one of the
two interfaces (chat or Home Assistant) in your browser.

---

## Common problems

- **"I don't know the server's IP address."** It usually appears in your router
  under connected devices ("Mnemosyneum" as the device name). If you have
  direct access to the server, the command `hostname -I` shows it.
- **"The page doesn't load."** Either the server is off or the services are
  stopped.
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
