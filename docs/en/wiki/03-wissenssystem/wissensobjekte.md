# Knowledge objects

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/03-wissenssystem/wissensobjekte.md)

The finished, permanently stored result of knowledge processing.

---

## Goal

After this article you know where a processed document ends up, how to find it,
and what happens when the same source is processed again later.

---

## Requirements

Having read [Curators](curatoren.md) helps.

---

## Step by step

1. **A knowledge object is a single file** under
   `knowledge/<collection>/<id>.json` – `<collection>` is one of the nine fixed
   categories (see [Qdrant](../02-dienste/qdrant.md)), `<id>` a name derived from
   the title.
2. **To find a specific knowledge object:** look in the matching collection
   (e.g. `knowledge/it/` for technical topics) for a file name similar to the
   title of the original document.
3. **A knowledge object contains, among other things:** title, summary,
   keywords, the underlying topic, the smaller sections ("chunks") the text was
   split into, and where it came from (which knowledge source, which curator).
4. **If a source is processed again later** (e.g. because the original document
   changed), a **new** knowledge object is created instead of overwriting the
   old one: the old one gets the status `superseded` and a reference to the new
   one – the history stays fully traceable, nothing is silently deleted.
5. **The collection follows from the topic:** each topic determines which
   collection its knowledge objects go to (e.g. health in `knowledge/health/`).
   If a topic is changed, `sudo scripts/sammlung-sync.py` re-sorts the existing
   objects including the search index.

### Private knowledge objects

- **Private** is whatever carries the tag `privat` or belongs to a private topic
  (e.g. "health", including findings and your own chats).
- **Exception:** the tag `oeffentlich` (public) keeps a knowledge object public
  despite a private topic – e.g. for general research
  (`recherche:<keyword>`). New research in a private topic is private at first;
  to make one public, add the tag `oeffentlich` when creating it.
- **Who sees private content?** Only you as the owner: in Open WebUI with your
  own account, in the terminal with `mnemo ask --privat` or
  `mnemo search --privat`. Other Open WebUI accounts, Home Assistant, Alexa, the
  Apple Watch and the wiki do **not** see it – they get answers as if this content
  didn't exist.
- **Unlocking your account:** in `config/mnemo/privacy.json`, enter the e-mail
  address of your Open WebUI account under `openwebui_owner_emails` (exactly as
  you sign in; several separated by commas). Then run
  `sudo python3 scripts/openwebui_seed_config.py`, which copies it into the
  knowledge filter. The file stays only on your server, it never goes into git
  or the installation package. The installer creates it empty: then nobody sees
  private content.
- **Questions about yourself** ("Do I have …?", "What does my findings report
  say?") prefer your private documents over general articles on the same topic;
  medical findings (tag `befund`) come first.
- **Your measurements** (Apple Health, Strava) are not in the knowledge base.
  For health questions the chat fetches them directly from the health page,
  likewise only for your account (setting `health_client` in the same file).
- You can also switch an object between private and public in the
  [knowledge map](wissenskarte.md).
- **Check:** `python3 scripts/privat-check.py` reports `0 Fehler` (0 errors) when
  everything is shielded correctly.

---

## Verification

`mnemo doctor` also checks private files. Its knowledge section shows the
total and any record types with errors. To see counts for all four types,
run `python3 -B scripts/validate-knowledge-object.py --all --summary`
from the project directory.

`checked` counts files inspected. `invalid` counts unreadable or invalid
files once each. The summary omits names and contents. Exit code 0 means
the check passed, 1 means some files failed and 2 means the check could
not finish. Omitting `--summary` may reveal private details. Keep the
detailed output in your local terminal.

Validation leaves files untouched. Back up originals before making
corrections. Forgetting an object on the [knowledge map](wissenskarte.md)
keeps its source inactive to prevent reimport. The reason and time are
recorded in `last_error`.

For a known document you can find the matching, currently valid knowledge object
under `knowledge/<collection>/` and recognize its title, summary and source.

---

## Common problems

- **Editing a knowledge object by hand and expecting the change to stay:** the
  next processing run of its source creates a new knowledge object – manual edits
  are not carried over.
- **Confusing two knowledge objects with very similar names:** the file name
  (`<id>`) is derived automatically from the AI-generated title. In one real case,
  two different test documents happened to produce the same file name, so an
  existing knowledge object was accidentally overwritten. The system currently
  does **not** detect such a name collision automatically – for important
  knowledge objects, an occasional check whether the content still matches the
  expected document is worthwhile.
- **A knowledge object is "missing" from a chat answer:** if it's private (see
  above), it only appears in your own Open WebUI account or with `--privat`.
  Otherwise check whether the index ran after processing (`mnemo rag index`).

---

## Undo

To remove a single knowledge object, delete its file under
`knowledge/<collection>/<id>.json` – or use **Vergessen** (forget) in the
[knowledge map](wissenskarte.md), which also removes it from the search index.
**Caution:** if a newer knowledge object references it via
`supersedes`/`superseded_by`, check first whether that reference would point
nowhere – back up first when in doubt (`git status`/`git diff` before deleting).
**Exception:** private and personal knowledge objects (health, findings, your
imported chats and Claude sessions) are no longer in git since 2026-12-01
(ADR-0140). They have no version history – deleted is deleted. Back them up
with a backup job.

---

## Further reading

- [Curators](curatoren.md) – who creates the knowledge object
- [Qdrant](../02-dienste/qdrant.md) – where it's made searchable
- [Backups](../04-betrieb/backups.md) – how knowledge objects are backed up
