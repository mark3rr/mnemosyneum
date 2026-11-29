# What is Mnemosyneum?

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/00-einstieg/was-ist-mnemosyneum.md)

A short, non-technical explanation of what this system is and is meant to be.

---

## Goal

After this article you can explain in your own words what Mnemosyneum is – and
what it (deliberately) is not.

---

## Requirements

None.

---

## The core idea

No technical procedure – instead, the core idea in four points:

1. **Mnemosyneum is your own small server** (a computer that runs permanently
   at home) that collects, organizes and keeps knowledge – documents, notes,
   decisions, technical context.
2. **It runs completely locally.** None of your knowledge is sent to a company
   on the internet for processing. The AI models, the database, the
   automation – everything runs on your own server. This is a deliberate
   principle of the project ("local first"), not an accidental limitation.
3. **It should answer questions – from real, personal knowledge.** For
   example: ask "Why did we choose Zigbee2MQTT back then?" and get an answer
   based on project knowledge that was actually stored – not on a general
   guess by the AI.
4. **It is also a home automation hub.** Smart devices at home are controlled
   through Home Assistant (see [Home Assistant](../02-dienste/home-assistant.md)) –
   so Mnemosyneum is not only a knowledge store but also the technical
   foundation of the smart home.

---

## Verification

You could explain to someone else in two or three sentences what Mnemosyneum
is, without using the words "Docker", "container" or "workflow".

---

## Common misconceptions

- **Confusing it with an ordinary cloud chatbot.** Mnemosyneum runs locally and
  only knows what was actually fed into it – it does not automatically "know"
  everything on the internet.
- **Assuming it is finished.** Mnemosyneum is developed continuously in small
  stages ("sprints") – see [Project overview](projektuebersicht.md).

---

## Undo

Not applicable – this article only describes the idea and changes nothing.

---

## Further reading

- [Project overview](projektuebersicht.md) – which parts exist
- [Knowledge objects](../03-wissenssystem/wissensobjekte.md) – what stored
  knowledge looks like
