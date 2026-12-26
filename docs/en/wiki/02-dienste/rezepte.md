<!--
  rezepte.md -- User doc "Recipes" (ADR-0206).
  Mirror of: docs/wiki/02-dienste/rezepte.md (check-uebersetzungen.py).
  Parts: scripts/jobs/rezept_manager.py, job_api.py (/v1/rezept),
  services/system/mnemo-tools/dashboard/rezepte.html, Telegram bridge (ADR-0187).
-->
# Recipes

Send a **link to a recipe** — Mnemosyneum reads the recipe and files it as a
**note in the folder "Rezepte"**: in **Apple Notes** (synced to your iPhone) and
in a **server collection** in the dashboard.

> Public links only. Your data stays local.

## How to send a recipe

- **Via the dashboard:** open the **"Recipes"** tile (administrator key), paste
  the link, **Save recipe**. It appears in the collection at once; you can open
  or delete it.
- **Via Telegram:** just send the link to the Mnemosyneum bot. It replies with
  "Recipe saved: …". The same approved chats apply as for the morning briefing
  (the bot's allow-list).

## What gets saved

Mnemosyneum recognises structured recipe data (schema.org) and takes over
**title, ingredients, steps, servings and time**. If the page has no recipe
data, the **title and a short excerpt** plus the link are saved — nothing is lost.

## In Apple Notes

Every recipe is also created as a note in the folder **"Rezepte"** in Apple Notes
(via the Mac agent). This needs the Mac running and the notes tool set up; until
then the recipe waits in the server collection and is added once the Mac
processes it.

## Existing recipes from Apple Notes

Mnemosyneum can also read recipes that already are in Apple Notes. You can then ask
for them in the chat, by voice or on the Mnemo-Terminal, for example "Do I have a
pancake recipe?".

1. Put the recipes into the folder **"Rezepte"** in Apple Notes. Subfolders count,
   too.
2. Open the page **Mac agent** on the dashboard and start **"Rezepte aus Notizen
   lesen"**.

Only this one folder is read and nothing is changed. Locked notes are skipped. The
texts stay on your own server. If you delete a note, it disappears there with the
next run.

## Long recipes: ingredients first, then "next"

If you ask by voice or at the terminal for a long recipe, Mnemosyneum reads it
**in pieces**: first the title and **ingredients**, then you say **"next"** (or
"more") and it reads the **preparation** step by step. That way you don't get a
wall of text at once. A short recipe comes in one piece.

## Check the result

After saving, the recipe is in the dashboard collection and — once the Mac has
processed it — in Apple Notes, folder "Rezepte".

## Troubleshooting

- **"Public links only":** internal addresses (home network, `.fritz.box`) are
  blocked for safety.
- **No recipe found:** the page offers no schema.org data — the link is still
  saved with its title and excerpt.
- **Not in Apple Notes:** the Mac was offline or the notes tool is not set up
  yet; the server collection has the recipe anyway.
