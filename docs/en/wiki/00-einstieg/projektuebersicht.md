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

These services share a server. Many run in their own Docker containers.
The knowledge system, for example, uses the AI platform to answer questions
about your documents.

## How Mnemosyneum is built

The project’s maintainer works with **Claude Code (Anthropic)** and
**Codex (OpenAI)** on code, tests and documentation. In this approach to
*vibe coding*, the maintainer describes what should change, makes the
decisions and tries out the results in daily use. Each sprint includes
updates to the relevant wiki articles.

You can run the local services without an account with either AI provider.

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
- [Installing Mnemosyneum](installation.md)
- [First steps](erste-schritte.md)
