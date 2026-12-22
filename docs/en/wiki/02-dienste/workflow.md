<!--
  workflow.md -- User doc "Workflows / Recipes" (ADR-0198).
  Mirror of: docs/wiki/02-dienste/workflow.md (checker check-uebersetzungen.py).
  Audience: dashboard users. Internals live in the sketch and ADR-0198.
-->
# Workflows (Recipes)

A **workflow** is a named **recipe**: a short sequence of safe steps that run one
after another. Each step produces text that the next step can reuse. This lets
you define a recurring routine once and run it the same way every time – by hand
or on a schedule.

## The "Workflows" tile

In the dashboard, the **Workflows** tile opens the overview. Enter the
administrator key (Job API) once and click **Load**. Each recipe gets a card
with:

- **Title and steps** (as chips). A recipe allowed to control something in the
  home carries a **controls** badge.
- **Run (preview)** – dry run: shows what each step returns and what *would* be
  sent, without actually sending.
- **Send now** – runs the recipe for real (notifications go out).
- **schedule** – tick the box and pick a time: the recipe then runs
  automatically once a day at the chosen time.

## Steps

Only safe, approved step types are allowed:

- **list** – contents of a reminder list (e.g. "Shopping").
- **web_search** – web search (local search, no third-party accounts).
- **ask_knowledge** – a question to your own knowledge base.
- **appointments** – appointments from the calendar.
- **agent** – a local language model summarises, phrases or plans (the real
  benefit over rigid routines).
- **notify** – a message via push or Telegram. Nothing is sent in a dry run.
- **home_control** – calls an action in the home automation. Runs **only** if the
  recipe is explicitly allowed to control; otherwise the step stays locked.

Values from earlier steps are inserted with `{step-id}`, parameters with
`{name}`. Your own recipes live as JSON under `config/mnemo/workflows/` and stay
private (not in Git).

## On the command line

```
mnemo workflow list                 # show recipes
mnemo workflow show <name>          # inspect one recipe
mnemo workflow run <name>           # dry run (preview)
mnemo workflow run <name> --senden  # run for real
mnemo workflow enable <name> --zeit 07:00   # daily at 07:00
mnemo workflow disable <name>
```

A timer checks every ten minutes whether a scheduled recipe is due and catches
up missed runs. If nothing is scheduled, nothing happens.
