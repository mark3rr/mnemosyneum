# Webflyer agent

A flyer becomes a small website: the agent reads texts, colours and font style,
builds a one-page site with imprint, privacy policy and map, and you adjust it
in a dialog. Then it goes to the customer's web space via "Seiten
veröffentlichen" (publish pages) (ADR-0142).

---

## Goal

After this article you can create, edit and publish a webflyer from a flyer, and
you know how the customer's data is protected.

---

## Requirements

- An NVIDIA GPU and the vision model `qwen2.5vl:7b` in Ollama (the installer
  downloads it).
- A connection to the customer's web space (page **Backup → Connections**).
- The API key (as on the other pages).

---

## Step by step

1. Dashboard → **Web projects** → "+ New webflyer from a flyer", or open
   `/webflyer` directly.
2. Create a **new project** (e.g. the customer's name).
3. **Upload the flyer** (photo, JPG/PNG or PDF). The agent reads it in about a
   minute. The **preview** appears on the right.
4. **Check and change the texts**: name, slogan, introduction, sections, offer,
   opening hours, contact. Formatting with `**bold**`, `*italic*`, lists with
   `- `. Then **Save & rebuild**.
5. **Style dialog**: write what should change, e.g. "light background" or
   "warmer colours". The agent changes style or texts and rebuilds.
6. Open and check **imprint and privacy policy** in the preview. They are
   templates filled with the flyer's data -- have them checked legally before
   publishing.
7. **Publish**: choose connection and target folder, "Hand over to publishing".
   Then review and upload the changes on **Backup → Seiten veröffentlichen**
   (with undo).

---

## Privacy for your customers

- The flyer is a customer file. It lives only in
  `/var/lib/mnemo-webflyer/<project>`, not in the repo, not in the knowledge
  base and in no backup.
- The agent works as its own user **without network**; it reaches the model only
  through a gate that lets nothing but chat requests through.
- The original file is deleted on hand-over, whole projects after 90 days
  without changes.
- The finished website loads nothing from third parties (no Google Fonts, no
  cookies); the map only after a click.

---

## Verification

After the upload the preview shows a page in the flyer's colours with its texts.
`sudo python3 scripts/webflyer/isolation-check.py` reports `0 Fehler`.

---

## Common problems

- **Status "fehler"**: the log is shown below the page. Often the vision model is
  not loaded (`docker exec ollama ollama list`).
- **Colours don't fit**: change them directly under Design or describe them in
  the style dialog.
- **Preview empty**: reload once; the preview needs the project's ticket and
  appears when the agent is done.

---

## Undo

Deleting the project removes all of the customer's data from the server. A site
already published is taken back with "Undo" on the Backup page.

---

## Further reading

- [Backups](../04-betrieb/backups.md) — publishing pages
- [Website CMS](../../../wiki/04-betrieb/website-cms.md) — the own flat-file CMS
- [Local agent](../06-mnemo/lokaler-agent.md)
