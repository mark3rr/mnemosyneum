# Reading logs

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/logs-lesen.md)

How to look at exactly what a sprint or task is doing or did.

---

## Goal

After this article you can show a job's log and follow it continuously while it's running.

---

## Requirements

A job ID (see [Monitoring status](status-ueberwachen.md), `mnemo queue` if you no longer
know it).

---

## Step by step

1. **Show the last lines of the log:**
   ```
   mnemo logs <id>
   ```
2. **Follow the log continuously while the job is running:**
   ```
   mnemo logs <id> -f
   ```
   `Ctrl+C` only stops watching – the job itself keeps running.

The log shows roughly: when the job started, which agent is handling it, and then the
agent's actual output – for a real sprint/task essentially what the agent "thinks" and
does while working.

---

## Verification

`mnemo logs <id>` shows real text, not an empty output or an error about a missing log file.

---

## Common problems

- **"no log for job … found":** wrong or no longer existing ID – check with `mnemo queue`.
- **The log seems "stuck" (no new lines, but status still `RUNNING`):** with a real AI agent,
  a single step (e.g. a complex analysis) can take a while without visible intermediate
  output – not automatically an error. Cross-check the reported work step ("phase") with
  `mnemo status <id>`.
- **Very long, technical-looking output:** normal for a real agent run – the log is
  deliberately the complete, unchanged output, not a shortened summary (that's in the
  report, see [Reading reports](reports-lesen.md)).

---

## Undo

Not applicable – looking at logs changes nothing about the job or the system.

---

## Further reading

- [Monitoring status](status-ueberwachen.md)
- [Reading reports](reports-lesen.md)
