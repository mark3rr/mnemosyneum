# Monitoring status

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/status-ueberwachen.md)

How to check how far a sprint or task has got – even long after you closed the session.

---

## Goal

After this article you can retrieve the status of a specific job and the list of all jobs,
and cancel a running job if needed.

---

## Requirements

A job ID you got when starting with `mnemo sprint`/`mnemo task` (see
[Creating a sprint](sprint-erstellen.md)/[Creating a task](task-erstellen.md)). Without an
ID, `mnemo queue` helps (step 2 below).

---

## Step by step

1. **Status of a specific job:**
   ```
   mnemo status <id>
   ```
   Shows: title, current status (see table below), which work step is running, start/end
   time and the locations of log and report.
2. **List all previous jobs** (if you no longer know the ID):
   ```
   mnemo queue
   ```
3. **Cancel a running job** if needed:
   ```
   mnemo cancel <id>
   ```

## The possible status values

| Status | Meaning |
|---|---|
| `WAITING` | job is registered and starting |
| `RUNNING` | job is working |
| `FINISHED` | job completed successfully |
| `FAILED` | job ended with an error |
| `CANCELLED` | job was cancelled (`mnemo cancel`) |

---

## Verification

For a real, known job ID, `mnemo status <id>` shows one of the five status values above, not
"unknown" or an error message.

---

## Common problems

- **"no job with ID … found":** a typo in the ID, or you mixed up IDs – `mnemo queue` shows
  all real IDs.
- **Status stays at `RUNNING` for a long time:** normal for larger sprints, especially when
  the agent has a lot to do – [Reading logs](logs-lesen.md) shows whether it's actually
  still working.
- **`mnemo cancel` applied to an already finished job:** nothing harmful happens – `mnemo`
  only reports that the job has already ended.

---

## Undo

`mnemo cancel <id>` is itself the "undo" action for a running job – it stops it, but
doesn't automatically undo changes already made (see
[Restore](../04-betrieb/wiederherstellung.md) for that).

---

## Further reading

- [Reading logs](logs-lesen.md)
- [Reading reports](reports-lesen.md)
- [Creating a sprint](sprint-erstellen.md), [Creating a task](task-erstellen.md)
