# Knowledge map

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/03-wissenssystem/wissenskarte.md)

All stored knowledge at a glance – as a searchable list.

---

## Goal

After this article you know how to find your knowledge objects in the knowledge
map and what the three buttons **Auffrischen** (refresh), **Vergessen** (forget)
and **Privat** (private) do for each object. Most important: **forgetting is
final.**

---

## Requirements

Having read [Knowledge objects](wissensobjekte.md) first helps. The page and its
actions are for **administrators** only (API key) – it also shows summaries of
private objects, and forgetting deletes.

---

## What the page shows

The dashboard tile **"Wissenskarte"** opens a **list of all knowledge objects**,
sorted alphabetically by title. Each entry shows the title (linked to the
original if it's a web address), topic, importance and summary.

- **Search:** the search field filters by title and summary.
- **Filter:** by topic and by "Nur privat" (private only) / "Nur öffentlich"
  (public only).
- On first opening, enter the administrator API key and tap **"Merken"**
  (remember).
- 100 entries are shown at a time; **"Weitere anzeigen"** (show more) loads the
  next ones.

(This used to be a 2D point cloud. It was hard to use on a phone and was replaced
by the list.)

---

## Private yes/no

The button **"Privat: ja"** / **"Privat: nein"** switches whether an object belongs
only to you. Private means: it doesn't appear in search and chat of other
accounts (family, guests).

- The tag `privat` or `oeffentlich` is set explicitly – in the object, in its
  source (so refreshing keeps it) and immediately in the search index.
- "Public" applies even if the topic is private (e.g. general research within a
  private topic).

---

## Refresh

Triggers **re-curation of the source**: the source's checksum is cleared so the
[knowledge pipeline](wissensquellen-hinzufuegen.md) treats it as "pending" on the
next run and processes it again; the Qdrant index follows afterwards.

- **Non-blocking:** the run happens in the background; the page only reports
  "angestoßen" (triggered). The refreshed object appears after the next nightly
  map run.
- If an object has **no linked source** (e.g. an imported chat), refreshing isn't
  possible – the page says so.

---

## Forget (final!)

**Forgetting removes a knowledge object completely and irreversibly.** That's why
the interface asks explicitly first ("really forget?").

This happens, in this order:

1. **Qdrant points deleted** – all chunks of the object from its collection.
2. **Object file deleted** – `knowledge/<collection>/<id>.json`.
3. **Source deactivated** – the registry source is set to `active: false` so the
   pipeline and night shift **don't read it in again right away**.

Afterwards the object is gone from search and chat. There is **no restore**. (The
action is logged briefly – only IDs and numbers, no content – under
`generated/reports/`.)

---

## Where the data comes from (updated nightly)

The page **computes nothing live** – it only loads a finished file
(`generated/wissenskarte.json`, runtime data, not in Git/package). The **night
shift** (task "Wissenskarte", see [Night shift](../04-betrieb/nachtschicht.md))
rebuilds it once per night from the Qdrant vectors of all collections, using UMAP
from its own isolated venv (`generated/wissenskarte/venv`, created by the
installer via `services/ki/wissenskarte/setup.sh`), falling back to PCA if the venv
is missing. In the morning the list shows the current state; changes made via the
buttons appear immediately.

Only **active** objects are listed – superseded or forgotten ones disappear
automatically on the next run.
