# Creating a task

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/task-erstellen.md)

How to commission a small, narrowly defined change via `mnemo task`.

---

## Goal

After this article you can start a task and know when a task is the right choice instead of
a sprint.

---

## Requirements

Access to the server.

---

## Step by step

1. Type:
   ```
   mnemo task
   ```
2. Enter a title, e.g. "Fix a typo in the FAQ".
3. Describe the task – several lines are allowed here too, ending with a line containing
   only `.`.
4. Optional: notes, also ending with `.`.
5. `mnemo` checks the system state, starts the job in the background and immediately shows
   you the job ID and the locations of log and report.

**When a task instead of a sprint?** Use `mnemo task` if the change is obviously small and
clearly limited – a typo, a single function, a small addition. Use
[Creating a sprint](sprint-erstellen.md) if the work affects several areas or you expect a
separate architecture decision (ADR) and several commits at the end. Both commands work
technically the same – it's your judgement, not a fixed rule `mnemo` checks.

---

## Verification

Right after starting you see a job ID (e.g. `task-20260716-143512-...`). Further progress
can be checked at any time with `mnemo status <that-id>` (see
[Monitoring status](status-ueberwachen.md)).

---

## Common problems

- **Describing an actually large change as a task:** not a technical error, but you may get
  less detailed documentation/decision records than would have been sensible for the actual
  scope – when in doubt, use [Creating a sprint](sprint-erstellen.md).
- **The description doesn't end:** a line of its own with only a full stop (`.`), then
  Enter.

---

## Undo

A running task can be cancelled, see [Monitoring status](status-ueberwachen.md),
`mnemo cancel`. Changes already made: see [Restore](../04-betrieb/wiederherstellung.md).

---

## Further reading

- [Creating a sprint](sprint-erstellen.md)
- [Local agent](lokaler-agent.md) – have briefs done locally, free and isolated
- [Monitoring status](status-ueberwachen.md)
- [Reading logs](logs-lesen.md)
- [Reading reports](reports-lesen.md)
