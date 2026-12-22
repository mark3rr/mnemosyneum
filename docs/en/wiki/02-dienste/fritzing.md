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

> **Still a test.** Meant for a big screen (computer/laptop) – Fritzing is a
> mouse tool and awkward on a phone.

## Opening
- The **"Fritzing"** tile, or `https://<server>:3100/`.
- The first time the browser warns about the (still) own certificate →
  **"Details → open anyway"** (normal during the test; later behind the
  Mnemosyneum proxy with a trusted certificate).
- In the browser desktop, start **Fritzing from the application menu** (category
  Education/Electronics). Then work as usual; saving goes into the container.

## Note
This is a first test. If it proves useful, it moves behind the proxy (trusted
certificate), possibly with Fritzing starting automatically.
