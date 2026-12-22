<!--
  fritzing.md -- User doc "Fritzing" (test, ADR-0203).
  Mirror of: docs/wiki/02-dienste/fritzing.md (checker check-uebersetzungen.py).
  Compose: compose/system/fritzing.yml. Still a test on port :3100.
-->
# Fritzing (test)

**Fritzing** is a program for designing electronics (breadboard, schematic, PCB)
— handy for your own ESP/maker projects. It is a **desktop app** with no browser
version. So on Mnemosyneum it runs as a **desktop in the browser**: a small
container shows a workspace with Fritzing that you operate in the browser. Your
designs stay locally on the server.

> **Meant for a big screen (computer/laptop)** – Fritzing is a mouse tool and
> only an emergency view on a phone.

## Opening
- The **"Fritzing"** tile, or `https://<server>:12443/` (behind the Mnemosyneum
  proxy, trusted certificate – no warning).
- **Fritzing starts on its own** in the browser desktop. Then work as usual;
  saving goes into the container (on your own disk, volume `fritzing-config`).
- If you close Fritzing, reopen it from the desktop's application menu (category
  Education/Electronics).
