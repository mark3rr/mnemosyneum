# Night shift: using the server's idle time

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/nachtschicht.md)

At night, when nobody needs the server, it does pending work: enriching knowledge, a
quality check of the search, a weekly report and transcribing your own recordings. As
soon as someone uses the server, it stops.

---

## Goal

You can switch the night shift on and off, set its time window and tasks, start it
once by hand and see what it did in the last nights.

---

## Requirements

- Access to the dashboard or the Mnemosyneum app (Wi-Fi or VPN)
- The Job API key (as for the "Jobs" and "Wissen" pages)

---

## Step by step

1. Open the dashboard, tap the **Nachtschicht** tile (address `/nachtschicht`).
   Enter the API key the first time.
2. The **status** is shown at the top:
   - **läuft** (running) – a task is working right now (which one is shown next to it)
   - **pausiert** (paused) – someone is using the server (reason next to it, e.g. "agent
     job running" or "chat active"); it continues on the next attempt (every 10 minutes).
     If you ask by **voice or at the terminal**, the night shift frees the GPU at once
     (at the end of the current, short section) – your first question does not wait for a
     whole run to finish.
   - **wartet** (waiting) – outside the time window
   - **fertig** (done) – all tasks of this night finished
3. Set the **time window** (default 01:00–06:00) and the **pause conditions** (CPU load,
   minutes without chat activity).
4. Per **task**: on/off, weekdays, time budget per night and its own settings. The order
   in the list is the order of processing. Don't forget **Speichern** (save).
5. **Jetzt einmal starten** (start once now) runs one (or all) tasks immediately –
   regardless of the time window. **Stopp** ends the running task cleanly at the next
   checkpoint.

The tasks at a glance:

| Task | What it does |
|---|---|
| Learn the documentation | adds new and changed wiki pages to the knowledge base, so the chat knows them |
| Enrich knowledge | splits very long chats/sources into sections and adds a summary per section as an extra search hit; private stays private |
| Weekly report | Sundays: what's new in the knowledge base, health trends (if available), system state – as a notification on your phone and as a file (private, not in the wiki) |
| RAG check | asks the search a fixed set of questions and tracks the hit rate over time |
| Transcription inbox | your own recordings from the folder `Archive/documents/Transkription-Eingang` are transcribed and added as a (private) knowledge source; the original moves to `erledigt/` |
| Knowledge map | rebuilds the data for the [knowledge map](../03-wissenssystem/wissenskarte.md) |

---

## Verification

- On the dashboard, the **Laufzeit** (runtime) area shows a chip "Nachtschicht" with
  the current status.
- The page lists the last runs per task with result (ok, aborted, error), duration and
  a short message.
- Terminal: `sudo scripts/nachtschicht/nachtschicht.py status`

---

## Common problems

- **The search model stays loaded.** The `bge-m3` search model can stay
  in memory for up to 24 hours. When Ollama reports zero bytes of GPU
  memory for it, the night shift can keep working. Active chats and
  running jobs still pause work according to your settings.
- **Nothing ever happens.** Often an agent job is running or a chat was just active –
  that's intentional. The reason is shown in the status.
- **Transcription inbox "skipped".** The inbox folder is unknown: enter a folder in the
  task's settings.
- **Enriching knowledge takes several nights.** Normal for very large sources; progress
  is kept.

---

## Undo

- Switch the night shift off completely: switch **aktiv** on the page, or
  `sudo systemctl disable --now mnemosyneum-nachtschicht.timer`.
- Single tasks: switch them off on the page.

---

## Further reading

- [Backups](backups.md)
- [Alarms](alarme.md)
