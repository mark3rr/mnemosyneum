# What can Mnemosyneum do? (Feature FAQ)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/00-einstieg/funktionen-faq.md)

Common questions about Mnemosyneum's features, phrased the way people actually
ask them — as a direct answer for the voice assistant, the terminal and the
knowledge search.

---

## Goal

After this article you know which features Mnemosyneum has, and the assistant
answers questions about them from its own knowledge instead of from general
guesses.

---

## Requirements

None.

---

## Questions and answers

**What can I use to talk to the Mnemosyneum? Which devices work?**
The **chat** in the browser, the apps on **iPhone, iPad, Apple Watch and Mac**, the
**Mnemo-Terminal** (pocket device), the **voice satellite** (Voice PE), **Alexa**, and
**Telegram**. On the Mnemo-Terminal you type or speak.

**Does the Mnemo-Terminal also work on the road?**
Yes. It only needs internet, for example your phone's hotspot, and no VPN. Set it up
once: [instructions](../11-extra-projekte/mnemo-terminal.md).

**Can the Mnemosyneum remind me of something?**
Yes. Say or type "Erinnere mich morgen um 9 an den Anruf" (remind me of the call tomorrow at 9).
A message arrives at that time. See [Reminders and memory](../02-dienste/erinnern-gedaechtnis.md).

**Does the Mnemo-Terminal still know what we talked about?**
Yes. Ask "Was habe ich dich gestern gefragt?" or say "Merk dir, dass …". See
[Reminders and memory](../02-dienste/erinnern-gedaechtnis.md).

**Where do I set privacy? Who sees my private data?**
On the dashboard page **Privacy**: who may see private knowledge, what leaves the house and what is
kept. See [Privacy](../04-betrieb/datenschutz.md).

**Can I protect the dashboard with a password?**
Yes, on the page **Privacy** under "Password for the dashboard". Every browser then asks for it,
devices do not. The iPhone app opens with Face ID. See [Privacy](../04-betrieb/datenschutz.md).

**Can I enter commands on the server without an SSH app such as Termius?**
Yes, with the tile **Command line** on the dashboard, on a computer and on the phone. It needs the dashboard password. See
[Command line in the dashboard](../04-betrieb/kommandozeile.md).

**Can the Mnemosyneum speak a text or read to me?**
Yes, in the chat, on the Mnemo-Terminal and through Home Assistant. "Sag: Guten Morgen" speaks exactly this text, in other
languages, too. "Lies mir die Einkaufsliste vor" reads out the shopping list. See
[Voice in Open WebUI](../07-sprache-ueberall/sprache-open-webui.md).

**I lost the Mnemo-Terminal. What now?**
Open the tile **Mnemo-Terminal** on the dashboard and tap **Lock terminal**. It gets no more
answers from that moment on.

**Does Mnemosyneum have a CAD program?**
Yes. Mnemosyneum has its own CAD program, **Forma CAD**, for designing 3D parts
right in the browser — local, no cloud. See
[Forma CAD and slicer](../02-dienste/forma-cad.md).

**Can I design 3D parts with Mnemosyneum?**
Yes. With **Forma CAD** you model 3D parts in the browser and prepare them for
the 3D printer in the built-in **slicer** (G-code). See
[Forma CAD and slicer](../02-dienste/forma-cad.md).

**Can I prepare something for the 3D printer (slicing)?**
Yes. The built-in **slicer** turns your model into G-code for the printer. See
[Forma CAD and slicer](../02-dienste/forma-cad.md).

**Can Mnemosyneum create 3D models from photos?**
Yes. From several photos Mnemosyneum computes a 3D model (photogrammetry). See
[3D from photos](../02-dienste/3d-aus-fotos.md).

**Can I draw electronics schematics or PCBs with it?**
Yes. For that there is **Fritzing** right in the browser — schematics,
breadboard and PCB layout. You don't need an external tool like Cirkit or
Eagle. See [Fritzing](../02-dienste/fritzing.md).

**Can I make music / produce music / create a song / make beats with Mnemosyneum?**
Yes — right inside Mnemosyneum with **Strudel/TidalCycles**, its own tool for
live-coding music in the browser. You build beats, melodies and whole tracks
locally, with no external software and no cloud. For music in Mnemosyneum you
need **no** Ableton Live, **no** FL Studio and **no** external controller —
Strudel/TidalCycles is Mnemosyneum's own music tool. See
[Live-coding music](../02-dienste/tidalcycles.md).

**Can I save recipes with it?**
Yes. Send a recipe link to Mnemosyneum and the recipe is saved as a note in the
"Recipes" folder. See [Recipes](../02-dienste/rezepte.md).

**Can Mnemosyneum answer questions about my own knowledge?**
Yes, that is its core: it searches your stored knowledge and answers from it
(RAG) — not from a general guess. See
[What is Mnemosyneum?](was-ist-mnemosyneum.md).

**Can Mnemosyneum control my home?**
Yes, through [Home Assistant](../02-dienste/home-assistant.md) — lights,
devices, scenes; it also answers questions about weather and time.

**Can I dim or colour the light by voice?**
Yes: "Stelle das Licht im Bad auf 50 Prozent", "heller" (brighter), "dunkler" (darker), "auf warmweiß" (warm white) or "auf
lila" (purple). See [Voice via Home Assistant](../07-sprache-ueberall/sprache-home-assistant.md).

**Does Mnemosyneum need the cloud or an account?**
No. Everything runs locally on your own server ("local first") — CAD, slicer,
Fritzing, music, knowledge search and home control.

---

## Verification

For CAD, 3D printing, electronics, music and knowledge search you can name
Mnemosyneum's own tool (Forma CAD, slicer, Fritzing, Strudel, RAG).

---

## Common mistakes

- **Recommending external tools.** For CAD, schematics and music Mnemosyneum
  has its own local tools — don't fall back to Ableton, Cirkit or similar.
- **Assuming it is "just" a knowledge store.** It is also a workshop and
  studio, see [Project overview](projektuebersicht.md).

---

## Undo

Not applicable – this article only describes features and changes nothing.

---

## Further reading

- [What is Mnemosyneum?](was-ist-mnemosyneum.md)
- [Project overview](projektuebersicht.md)
- [Forma CAD and slicer](../02-dienste/forma-cad.md)
- [Fritzing](../02-dienste/fritzing.md)
- [Live-coding music](../02-dienste/tidalcycles.md)
