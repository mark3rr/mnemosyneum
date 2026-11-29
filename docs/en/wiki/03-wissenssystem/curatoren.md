# Curators

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/03-wissenssystem/curatoren.md)

Who actually turns a document into knowledge in the background.

---

## Goal

After this article you understand what a "curator" is, how it relates to the
"pipeline", and which kinds of documents can currently be processed.

---

## Requirements

Having read [Adding knowledge sources](wissensquellen-hinzufuegen.md) helps but is
not required.

---

## How it works

No procedure to run yourself – instead, how it works in simple words:

1. **The background flow is called the "pipeline"** and runs automatically in n8n
   (see [n8n](../02-dienste/n8n.md)) in several steps: it checks which knowledge
   sources exist, whether anything changed since last time, finds the matching
   topic and curator, has the AI process the text, checks the result for
   completeness, stores it permanently as a knowledge object (see
   [Knowledge objects](wissensobjekte.md)) and records the success.
2. **A "curator" is exactly the one building block in this flow that reads the
   actual content and summarizes it with the AI** – title, summary, keywords,
   importance. Everything else (which source is next, where the result is stored,
   whether it was processed before) is decided by the flow, not the curator.
3. **Each kind of document has its own, replaceable curator.** Currently **three**
   are ready: the curator for Markdown text files (`.md`), the curator for
   **websites** (`source_type: "website"`) and the curator for **YouTube/media**
   (`source_type: "youtube"`). Placeholders exist for PDF, RSS, podcasts, Office
   documents, images (OCR) and other audio/video – they're recognized but not yet
   processed.
4. **To see which curators exist and which are active:** look at the files under
   `knowledge/curators/` – each has a field `active`: `true` means ready, `false`
   means prepared but not yet implemented.

---

## Website curator

A knowledge source with `source_type: "website"` and an `http(s)://` address as
`uri` is processed for real:

1. The **pipeline controller** treats remote sources (website/YouTube) neutrally –
   there's no local file, so it passes the URL to the curator as `resolved_path`.
   Change detection by file checksum doesn't apply; a remote source is processed
   **once** and not reloaded automatically afterwards (saves bandwidth and, for
   YouTube, Whisper time). To re-curate, clear `last_known_checksum` in the source
   file – or use **Auffrischen** (refresh) in the
   [knowledge map](wissenskarte.md).
2. The **website curator** (`workflows/Knowledge-Curator-Website-V1.json`) loads
   the page, extracts the **main text** (navigation, scripts, headers/footers
   removed, `<article>`/`<main>` preferred), **filters out PR/press releases** and
   has the AI (qwen3:8b) produce title, summary, keywords and importance, as with
   the Markdown curator.
3. **Third-party data:** the loaded page content is third-party content – it's
   processed only in memory; nothing raw ends up in Git, logs or the package; only
   the curated knowledge object stays. Instead of a file checksum, the curator
   stores a **content checksum** (`content_checksum`).

The website curator runs entirely **inside the n8n container** (only HTTP needed),
without additional host services.

## YouTube/media curator

A knowledge source with `source_type: "youtube"` and a video address as `uri` is
processed for real – the spoken word becomes knowledge:

1. The **pipeline controller** passes the URL neutrally as `resolved_path`, as for
   websites (processed once, saves Whisper time; to re-curate, clear
   `last_known_checksum`).
2. The **YouTube curator** (`workflows/Knowledge-Curator-YouTube-V1.json`) fetches
   the transcript from the **host transcript service** and has the AI (qwen3:8b)
   produce title, summary, keywords and importance, like the other curators.
3. **Host transcript service** (`services/ki/transkript/transkript_dienst.py`,
   service `mnemo-transkript.service`, port **5072**): downloads only the audio
   track with `yt-dlp` and transcribes it locally with **Whisper**
   (`faster-whisper`, model "small"). These tools don't run in the n8n container,
   hence a separate host service; n8n reaches it via `host.docker.internal:5072`.
4. **Isolating third-party data (central here):** YouTube audio is third-party
   content. The service runs as its **own unprivileged user** (`mnemo-transkript`)
   in a **hardened** systemd unit (`NoNewPrivileges`, `ProtectSystem`,
   `PrivateTmp`, …). The raw audio is **deleted right after transcription**;
   nothing raw ends up in Git, logs or the package – only the curated knowledge
   object stays.

**Limits (honestly):** YouTube throttles repeated downloads of the same video
(then only that one source fails, not the run). Very long videos cost
corresponding transcription time (CPU). Subtitles aren't used as a shortcut – it
always transcribes properly.

---

## Verification

You can explain why a newly added PDF file can't be processed automatically yet,
while a newly added Markdown file can.

---

## Common problems

- **Expecting every kind of document to work already:** active are
  `source_type: "markdown"`, `"website"` and `"youtube"`. A knowledge source with
  another `source_type` fails during processing with a clear error ("no active
  curator registered for source_type …") – not a bug, but the expected, documented
  state.
- **A curator doesn't "improve" title/summary as expected:** the AI generates these
  fields automatically; for unsatisfying results, only re-processing helps, no
  manual correction of single fields.

---

## Undo

Not applicable directly – a curator itself stores nothing; the result to undo is
always a knowledge object (see [Knowledge objects](wissensobjekte.md), "Undo").

---

## Further reading

- [Adding knowledge sources](wissensquellen-hinzufuegen.md)
- [Knowledge objects](wissensobjekte.md) – the result of the curator's work
- [n8n](../02-dienste/n8n.md) – where the pipeline actually runs
