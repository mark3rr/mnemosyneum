# Privacy in one place

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/datenschutz.md)

On one page you decide who may see your private knowledge, what leaves your house and what is kept.

---

## Goal

After this article you know every privacy switch and what it does.

---

## Requirements

- the administrator key for the dashboard

---

## Step by step

1. On the dashboard open **More → Privacy** (or the tile, address `/datenschutz.html`).
2. The top says in words what your switches add up to right now.
3. Change what does not suit you. Everything applies and is saved at once.

**Who may see private knowledge?** Private is knowledge marked "privat" (see
[Knowledge objects](../03-wissenssystem/wissensobjekte.md)). One switch per access. Alexa, Telegram and the tools
for other AI programs cannot be allowed, because their answers pass through foreign servers. Home Assistant answers
anybody in the room, so the page asks first. In the chat only the owner's account sees private knowledge.

**What may leave the house?**

- **Web search for unknown questions:** if your own knowledge has nothing, the question goes to search engines, never
  your knowledge. Health, money and similar topics are always excluded. Add words of your own, for example names,
  under **Words that are never searched for**.
- **External AI model:** only if you have [set one up](../02-dienste/externes-llm.md). It never gets anything private.

**What is kept?** The [memory of the Mnemo-Terminal](../02-dienste/erinnern-gedaechtnis.md): on or off, deleted after 30
days, 90 days or a year, or emptied at once. Also how many messages and job histories stay.

**Devices with a key:** lock a single device or service here, for example after a loss.

---

## Check the result

- The text at the top changes with your switches.
- If you take private knowledge away from the Mnemo-Terminal, it stops answering from it with the next question.

---

## Common problems

- **A switch is grey:** the access runs through foreign servers, or the service is not set up.
- **Something is missing here:** [notifications](../02-dienste/mitteilungen.md), [iCloud](icloud-sync.md) and
  [backups](backups.md) have pages of their own. The weather forecast comes from Open-Meteo, which only gets the place.

---

## Undo

Flip the switch back. Deleted conversations do not return.

---

## Further reading

- [Lock the Mnemo-Terminal](../11-extra-projekte/mnemo-terminal.md)
- Decisions: ADR-0221 and ADR-0106 in `docs/DECISIONS.md`
