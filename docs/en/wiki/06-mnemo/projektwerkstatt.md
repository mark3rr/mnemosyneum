# Project workshop

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/06-mnemo/projektwerkstatt.md)

Enter a wish – Claude plans once, the local coding model builds the solution part by part
on your own GPU until every test is green.

---

## Goal

After this article you can order a small tool or web page, follow its progress, give a
hint when needed and open the result.

---

## Requirements

- You are an administrator (API key for the page).
- The local agent is set up ([Local agent](lokaler-agent.md)), Claude Code is logged in
  on the server.
- The wish has a **checkable result**: calculators, converters, generators, small web
  pages. "Make it prettier" cannot be accepted automatically.

---

## Step by step

1. Open the **"Project workshop"** tile (group AI & knowledge), enter your key.
2. Enter a **name** (e.g. `base64-converter`) and the **wish**: what goes in, what comes
   out, an example. Then **"Planen und bauen lassen"** (plan and build).
3. The flow you see in the project's card:
   - **Claude plans** (one call): contract, acceptance tests with a real oracle, parts.
   - **Checking the acceptance:** automatic, without a reference solution.
   - **Part 1, 2, …:** the local coder builds; red tests go back to it automatically.
     Independent parts run at the same time on both GPUs (GPU 0 only while no chat model
     is loaded).
     If there are more independent parts than GPUs, the CPU joins in too (only with enough
     free RAM; slower).
   - **Look:** for web pages a last part checks the look against fixed rules (dark
     Mnemosyneum style, cards, accent colours, phone width).
   - **If it gets stuck**, Claude takes a short look and gives a hint (at most three times).
4. When the review budget is used up, the card shows **"wartet auf Review"** with the red
   cases. Write a short hint (what is wrong, where) and click **"Mit Hinweis weiter"**.
5. When everything is green: **"Ergebnis öffnen"** (open result) or **ZIP**.

**Notifications:** you get a push notification on your phone (and watch) when a project is
done, when it waits for your hint and when planning, acceptance or the run fail. A tap opens
the workshop.

---

## Verification

The card shows "fertig" (done) and "Abnahme: N grün, 0 rot"; the link "Ergebnis öffnen"
loads the page.

---

## Common problems

- **"Die Werkstatt arbeitet gerade an …" (busy):** only one project runs at a time (the
  GPU is shared). Wait until it is done.
- **"Abnahme nicht in Ordnung" / "Planung gescheitert":** Claude could not write
  checkable acceptance tests (not even after one repair). Make the wish more precise:
  give an example with input and output.
- **Chat briefly slower:** while a part runs on GPU 0 and you chat, the chat waits until the
  current coder step ends (up to about a minute).
- **Duration:** typically 30–90 minutes; each coder run can take up to 20 minutes.

---

## Undo

A project changes nothing in the system. Results are in
`/srv/mnemo-ki/veroeffentlicht/<name>/`, the working state in
`/srv/mnemo-ki/ausgabe/<name>/`, logs in `generated/werkstatt/<name>/` – to remove a
project, delete these folders and `scripts/agents/abnahme/<name>/`.

---

## Further reading

- [Local agent](lokaler-agent.md) – the sandbox the coder works in
- [CSR editor](../02-dienste/csr-editor.md) – a result of this flow
- Technical: `scripts/agents/werkstatt.py`, ADR-0175
