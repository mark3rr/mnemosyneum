# Project overview

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/00-einstieg/projektuebersicht.md)

The main building blocks of Mnemosyneum and how they fit together.

---

## Goal

After this article you know the three main building blocks of Mnemosyneum and
where to learn more about each.

---

## Requirements

Having read [What is Mnemosyneum?](was-ist-mnemosyneum.md) helps but is not
required.

---

## The building blocks

The three building blocks that together make up "Mnemosyneum":

1. **The knowledge system.** Collects documents ("knowledge sources"), has an
   AI process them ("curator") and stores the result permanently ("knowledge
   object") in a searchable database. Start with
   [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md).
2. **The AI platform.** The programs that provide the actual "intelligence": a
   chat window ([Open WebUI](../02-dienste/open-webui.md)), the language models
   themselves ([Ollama](../02-dienste/ollama.md)), the knowledge database
   ([Qdrant](../02-dienste/qdrant.md)) and the background automation
   ([n8n](../02-dienste/n8n.md)).
3. **The home automation.** [Home Assistant](../02-dienste/home-assistant.md)
   and the devices connected to it (Zigbee radio devices via a Zigbee2MQTT
   bridge).

All three run on the same server as independent programs ("containers") – if
one fails, the others keep running.

**How the project evolves:** changes to Mnemosyneum happen in clearly defined
work steps ("sprints"). Every sprint is documented – larger decisions as
"ADRs" (architecture decision records), open follow-up tasks and the long-term
direction in developer documents. For this wiki, the only important thing is:
the system changes over time, and the wiki is updated with every sprint.

---

## Verification

You can name the three building blocks (knowledge system, AI platform, home
automation) and one program belonging to each.

---

## Common mistakes

- **Treating the three building blocks as separate systems.** They run on the
  same server and partly use each other (e.g. the knowledge system can later
  also take in knowledge from Home Assistant).
- **Thinking you must understand every change yourself.** This wiki is enough
  for everyday use – the technical background is in the developer kit if you
  ever need it.

---

## Undo

Not applicable – this article only describes the structure and changes
nothing.

---

## Further reading

- [Adding knowledge sources](../03-wissenssystem/wissensquellen-hinzufuegen.md)
- [What is Mnemosyneum?](was-ist-mnemosyneum.md)
