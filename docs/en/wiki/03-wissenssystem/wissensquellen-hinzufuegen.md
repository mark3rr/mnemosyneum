# Adding knowledge sources

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/03-wissenssystem/wissensquellen-hinzufuegen.md)

How to bring a new document into the knowledge system so it is processed
automatically.

---

## Goal

After this article you can register a new document as a "knowledge source" so
the system processes it automatically on the next run.

---

## Requirements

- Access to the server to create files.
- A text in Markdown format (a plain text file ending in `.md`) for the path in
  this section. Websites (`source_type: "website"`) and YouTube videos
  (`"youtube"`) are processed directly as well (see [Curators](curatoren.md)); the
  easiest way to add them is the web interface, see "External sources" below.
- At least one matching topic must exist (see [Adding topics](themen-hinzufuegen.md))
  – if not, read that first.

---

## Step by step

1. **Store the document itself** somewhere under `docs/` in the project directory,
   e.g. `docs/anleitungen/kaffeemaschine.md`. **Important:** only locations under
   `docs/` work – the knowledge system can only read from there.
2. **Create a new registration entry**, a new file under
   `knowledge/sources/<your-id>.json` (the id only lowercase letters, digits and
   hyphens, e.g. `kaffeemaschine-anleitung`). Use an existing entry as a template:
   ```json
   {
     "id": "kaffeemaschine-anleitung",
     "name": "Coffee machine manual",
     "description": "Operating manual of the kitchen coffee machine.",
     "source_type": "markdown",
     "uri": "docs/anleitungen/kaffeemaschine.md",
     "active": true,
     "topics": ["haushalt"],
     "tags": ["kaffeemaschine", "kueche"],
     "priority": "low",
     "update_interval": "P30D",
     "schedule": null,
     "last_successful_run": null,
     "last_error": null,
     "last_wissensobjekt_id": null,
     "version": 1,
     "last_known_checksum": null,
     "owner": "<your name>",
     "config": { "encoding": "utf-8" }
   }
   ```
   You **don't** fill in the fields starting with `last_` or `version` – the system
   maintains them on the first run. What matters for you: `id`, `name`,
   `description`, `source_type` (here `"markdown"`), `uri` (the path from step 1),
   `active` (`true`), `topics` (at least one existing topic, see
   [Adding topics](themen-hinzufuegen.md)) and `owner`. **Note:** `"haushalt"` in
   this example is made up – enter a topic that exists under `knowledge/topics/`,
   or create it first.
3. **Make sure the new file belongs to the right user** so the system may read and
   update it:
   ```
   chown -R 1000:1000 knowledge/sources/kaffeemaschine-anleitung.json
   ```
4. **Wait for the next automatic run**, or trigger it manually (see
   [n8n](../02-dienste/n8n.md), step 4).

---

## Adding external sources (Wikipedia articles, any web pages)

### Option A: via the web interface (recommended)

- `https://mnemo-knowledge.local/` (on your home Wi-Fi)
- your VPN name for the same service (see [VPN access](../04-betrieb/vpn-zugriff.md))
- `https://<server-ip>:9443/wissen` (port address, always works)

Enter the URL, choose a topic (or create one right on the page), **Hinzufügen**
(add) – this does all the steps below (fetch the page, save as Markdown, register,
trigger the pipeline) automatically in the background. Same API key as the Job
API.

### Podcasts, audio, videos and research ("Wissen" page)

The page has four tabs:

| Tab | What you enter | What happens |
|---|---|---|
| 🌐 **Webseite** (website) | address of a page | text is extracted (as above) |
| 🎧 **Podcast / Audio** | podcast feed (RSS), episode page or MP3 address | "Prüfen" (check) lists a feed's episodes to choose from; the episode is downloaded and converted to text with **Whisper** (on the CPU) |
| 🎬 **Video** | YouTube, Vimeo, broadcaster media libraries and more | existing **subtitles** are preferred (takes seconds), otherwise speech recognition |
| 🔎 **Recherche** (research) | keyword or question, **depth** (0–6) and **scope** (3–100 pages) via sliders | search via your own search engine (SearXNG); the best hits are read and their links followed up to the chosen depth (optionally only within the same website) |

- **Speech recognition time** (Whisper `small`, default): about a third of the
  playing time – one hour of podcast ≈ 20 minutes. `medium` is more accurate but
  takes about as long as the playing time; at most 4 hours per medium. Only one
  transcription runs at a time (others wait), at most two research jobs.
- **Research quality:** only pages with enough text (≥ 1,200 characters) that
  contain at least 60 % of the search terms and have one of them in the title or
  address are stored; duplicate content and already known addresses are skipped,
  `robots.txt` is respected, at most one request per second and website. Each page
  becomes its own source with the tag `recherche:<keyword>`.
- **No ads or catalogue pages:** shops, marketplaces (Amazon, eBay, Idealo …) and
  product catalogues are filtered out during research – recognized by the address
  (`/shop`, `/produkt`, `/warenkorb` …) and by buying signals in the text (prices,
  "add to cart", "plus shipping" …). The filter is deliberately cautious: a guide
  that mentions a price in passing is kept. A page you add *individually* (tab
  "Webseite") is not affected – you chose it on purpose.
- **No PR or press releases:** corporate press centres, press portals
  (presseportal, openpr, PR Newswire …) and press releases are filtered out as
  well – recognized by the address (`/presse`, `/newsroom`, `/press-release` …),
  the host or the title. That's marketing, not knowledge.
- **What was skipped? (transparency):** below each research job a line like
  "335 besucht · 100 gespeichert · übersprungen: 1 Shop, 12 PR/Presse, 0 bekannt"
  (visited · stored · skipped) shows how many pages were looked at and why some
  were discarded. The list of actually stored sources is under "Details".
- **"Done" doesn't mean "searchable" yet:** a finished job has only stored the
  sources. Embedding them into searchable knowledge is done afterwards by a
  background pipeline (one after the other). The top of the "Wissen" page shows a
  line "⏳ Nachbearbeitung – noch N Eintrag(e) …" (post-processing, N entries
  left) while that runs. Only when it disappears is the new knowledge fully
  searchable.
- **Jobs** at the bottom of the page show progress (minutes or pages), log and the
  stored sources; running jobs can be cancelled. Jobs run as their own systemd
  units and continue even if the Job API restarts.
- **privat** sets the tag `privat`: the source is then visible only to you (chat,
  search, voice assistants), see
  [Knowledge objects](wissensobjekte.md#private-knowledge-objects). If it lands in
  a private topic like "health", it's private anyway – unless you add the tag
  `oeffentlich` (e.g. general research).
- Storage: `docs/externe-quellen/medien/` (transcripts with source, duration,
  method, timestamps about every 2 minutes) and `docs/externe-quellen/recherche/`;
  source files with `origin_url`.
- **Spotify / Apple Podcasts:** these links are copy-protected and can't be
  downloaded. If you enter such a link, "Prüfen" recognizes it, explains this and
  **automatically searches the podcast's RSS feed** (via the open directory fyyd).
  One click on "Diesen RSS-Feed verwenden" (use this RSS feed) takes it over, and
  you choose the episode as for any other podcast.
- **Other limits:** pages with bot protection or a paywall deliver no text.

### Option B: by hand (background, or if the web interface isn't reachable)

Option A automates exactly the following – here is the manual way behind it:
save the article once as a clean Markdown file, then register it normally via
steps 1–4 above.

**Tool:** [`trafilatura`](https://trafilatura.readthedocs.io/) (installed on the
server, `pip install --break-system-packages trafilatura lxml_html_clean`) –
extracts the actual article content and ignores navigation/ads/sidebars (like a
browser's reader mode) instead of converting raw HTML 1:1. A plain
`curl | pandoc` approach was tested and rejected – the result was almost only menu
and sidebar markup.

```bash
trafilatura --URL "https://en.wikipedia.org/wiki/Raspberry_Pi" \
  --markdown --with-metadata > docs/externe-quellen/raspberry-pi.md
```

Result: a finished `.md` file with title, source URL, date and – if the page
states it – license info (e.g. `CC BY-SA 4.0` for Wikipedia) as front matter,
followed by the plain article text with real Markdown headings. Then create a
`knowledge/sources/<id>.json` entry as in steps 2–4 (`source_type: "markdown"`,
`uri` pointing to the new file) and wait/trigger manually.

**Works reliably for:** Wikipedia (any language, including the license), most
blogs, documentation sites, news articles – anything with normal server-rendered
HTML.

**Doesn't work:** pages with bot/JavaScript protection (tested: some
documentation sites only deliver a Cloudflare "Enable JavaScript" page, since the
server fetches without a real browser) and content behind a paywall or login.

**Legal note:** the original page's license still applies – for Wikipedia
(CC BY-SA) adding it to your private, non-public knowledge base is unproblematic;
for other pages, check the terms of use before saving, especially for copyrighted
content that isn't freely licensed.

---

## Importing chats from ChatGPT/Claude

Complete chat exports (ZIP) can be uploaded at `https://mnemo-knowledge.local/import`
– projects are mapped to topics, missing topics are created, each chat becomes a
knowledge source.

---

## Verification

After a successful run:
- the entry under `knowledge/sources/<id>.json` has `last_successful_run` and
  `last_known_checksum` filled in,
- a new knowledge object exists under `knowledge/<collection>/` (see
  [Knowledge objects](wissensobjekte.md)).

---

## Common problems

- **`last_error` is filled instead of `last_successful_run`:** its text describes
  which step failed – e.g. a topic in `topics` that doesn't exist, or a `uri` not
  under `docs/`.
- **No new knowledge object, but no error either:** the document was recognized as
  "unchanged" (the system remembers a checksum of the content). Typically happens
  if you created the entry but left `active` at `false` – check and set it to
  `true`.
- **"EACCES: permission denied" in the n8n log:** the file belongs to the wrong
  user – repeat step 3.
- **Wrong format in `id` or `topics`:** only lowercase letters, digits and hyphens,
  no spaces or capitals.

---

## Finding gaps: `scripts/knowledge-audit.py`

Created after an incident where 26 wiki pages were published but never
registered/indexed. A small check script that finds exactly this class of gap
automatically instead of only when someone happens to ask:

```bash
python3 scripts/knowledge-audit.py
```

For every `docs/wiki/*.md` page it checks:
- Is it registered as a knowledge source at all?
- Is the registration `active`?
- Has it run through the pipeline successfully at least once
  (`last_successful_run` set)?
- Does the referenced knowledge object (`last_wissensobjekt_id`) actually exist?
- Are all internal Markdown links of the page valid (no dead links)?

In reverse as well: every registered `wiki-*` source whose `uri` no longer exists
(e.g. after a renamed/deleted page).

Exit code `0` with no findings, `1` otherwise – suitable for automatic runs too.
`--json` for machine-readable output, `--out <file>` additionally writes the
report to a file.

---

## Undo

Temporarily deactivate a knowledge source without deleting it: set `active` to
`false` in its file – it's skipped in future runs, its history is kept. To remove
it completely: delete the file under `knowledge/sources/` – knowledge objects
already created from it stay and must be removed separately if needed (see
[Knowledge objects](wissensobjekte.md), "Undo").

---

## Further reading

- [Adding topics](themen-hinzufuegen.md) – prerequisite for step 2
- [Curators](curatoren.md) – what happens to the source after registration
- [Knowledge objects](wissensobjekte.md) – the result of processing
- [n8n](../02-dienste/n8n.md) – how to trigger a run manually
