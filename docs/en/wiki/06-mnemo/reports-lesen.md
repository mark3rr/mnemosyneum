# Reading reports

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/reports-lesen.md)

How to look at the summary after a sprint or task has finished.

---

## Goal

After this article you can retrieve a job's final report and know what it usually contains.

---

## Requirements

A job ID (see [Monitoring status](status-ueberwachen.md)).

---

## Step by step

1. Type:
   ```
   mnemo report <id>
   ```
2. If the job isn't finished yet, `mnemo` says so instead (with the current status) – the
   report is only written at the end.

A report usually contains: a short summary of what was done, the test results and
remaining open points.

---

## Verification

For a finished (`FINISHED` or `FAILED`) job, `mnemo report <id>` shows real, readable text
instead of the "no final report yet" message.

---

## Common problems

- **"no final report yet":** the job is still running (check `mnemo status <id>`) or failed
  before it could write a report – then [Reading logs](logs-lesen.md) gives the best hint
  as to why.
- **The report seems incomplete:** can happen with a cancelled (`CANCELLED`) job, since it
  was stopped in the middle of the work – not an error, the expected consequence of
  cancelling.

---

## Undo

Not applicable – reading a report changes nothing.

---

## Further reading

- [Monitoring status](status-ueberwachen.md)
- [Reading logs](logs-lesen.md)
- [Creating a sprint](sprint-erstellen.md), [Creating a task](task-erstellen.md)
