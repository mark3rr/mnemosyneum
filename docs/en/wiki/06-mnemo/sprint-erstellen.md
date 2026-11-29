# Creating a sprint

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/sprint-erstellen.md)

How to commission a larger piece of work with several parts via `mnemo sprint`.

---

## Goal

After this article you can start a sprint and know what happens afterwards.

---

## Requirements

Access to the server. A "sprint" is meant for larger undertakings – for a small, narrowly
defined change, [Creating a task](task-erstellen.md) is usually the better choice (the
difference is explained briefly below).

---

## Step by step

1. Type:
   ```
   mnemo sprint
   ```
2. Enter a title, e.g. "Set up a new knowledge source for the coffee machine manual".
3. Describe what should be done – several lines are allowed. End the description with a
   line of its own containing only a full stop (`.`).
4. Optional: add notes (e.g. "don't touch existing files"), also ending with `.` – or enter
   `.` directly if you have no notes.
5. `mnemo` briefly checks the system state. If it reports problems, you're asked whether to
   continue anyway.
6. You immediately get a job ID, the location of the log file and of the later report – and
   the hint that you can close the session now.

**How a "sprint" differs from a "task":** both work technically the same – the difference is
the scope. A sprint is meant for work that affects several files or areas and usually
results in its own decision record (ADR) and several commits. For a single small change,
[Creating a task](task-erstellen.md) is more fitting – technically a sprint would work too;
it's a matter of expectation, not function.

---

## Verification

Right after starting you see a job ID (e.g. `sprint-20260716-143512-...`). With
`mnemo status <that-id>` (see [Monitoring status](status-ueberwachen.md)) you can check the
progress at any time.

---

## Common problems

- **The description doesn't end because `.` wasn't entered as its own line:** a line
  consisting ONLY of a full stop, then Enter.
- **`mnemo doctor` reports a problem and you're unsure whether to start anyway:** when in
  doubt, fix the reported problem first (e.g. restart a program that isn't running), then
  try again.

---

## Undo

A running sprint can be cancelled (see [Monitoring status](status-ueberwachen.md),
`mnemo cancel`). That doesn't automatically undo changes already made – for those, the same
restore applies as for any other change, see [Restore](../04-betrieb/wiederherstellung.md).

---

## Further reading

- [Creating a task](task-erstellen.md)
- [Monitoring status](status-ueberwachen.md)
- [Reading logs](logs-lesen.md)
- [Reading reports](reports-lesen.md)
