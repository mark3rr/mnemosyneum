# Runbook: render a page with JavaScript (Playwright) — safely

Abort-safe build plan for Codex. Area 2 "v2": a `web_seite_rendern` tool that
loads a public page in a **real browser** (so JS-built pages become readable),
on top of the pre-installed Playwright/Chromium. Each step is one commit + a
mirror sync, so an interruption leaves a consistent repo.

This complements, not replaces, `web_seite_lesen` (ADR-0190, a stdlib fetch with
no JS). Prefer the stdlib tool; this one is for pages that need rendering.

> **Status 21.12.2026: DONE and verified (ADR-0193).** Built on this server:
> `scripts/web/seite_rendern.mjs` (render helper with the in-browser request
> allowlist), `scripts/jobs/web_render.py` + Job API `POST /v1/web/rendern`
> (host service), and the MCP tool `web_seite_rendern` calling it (works from the
> mcpo container too). The key change from the plan below: the SSRF defense is
> the **in-browser request allowlist**, NOT systemd IP filtering — the latter was
> found ineffective here (loopback still reachable in this nested host). Verified:
> renders example.com, blocks 127.0.0.1/localhost/file://. The steps below are
> the original design record.

## The core risk — read first

A rendered browser **executes the page's JavaScript** and can make its own
sub-requests (fetch, XHR, `<img>`, iframes) to **any** address — including
`127.0.0.1:5060/5070/8888` and the home LAN. So a URL-level SSRF check (as in
`web_seite_lesen`) is **not enough**: the dangerous requests come from inside the
page, after it loads. Therefore the isolation must be at the **network/sandbox
layer**, not just on the input URL:

- Run the browser as an **unprivileged, network-isolated** process that may reach
  the public internet but **not** loopback, private (10/8, 172.16/12, 192.168/16),
  link-local or the host — e.g. a `systemd` unit / `systemd-run` scope with
  `DynamicUser=yes`, `IPAddressDeny=` for those ranges and `IPAddressAllow=any`
  ordered so private ranges stay denied, plus `PrivateTmp`, `ProtectSystem`,
  `NoNewPrivileges`, memory/CPU limits. Model it on the studio render sandbox
  (ADR-0183) and the local agent (ADR-0141).
- Keep the URL-level SSRF guard too (reject private hosts up front), as defense
  in depth, but do not rely on it alone.
- Hard timeout and a max page/text size; one page per call; no downloads.

If this network isolation cannot be guaranteed on the host, **do not ship the
tool** — document the gap instead. Executing arbitrary web JS next to the local
services without it would break the isolation rule (CLAUDE.md).

## Overall steps (Gesamtschritte)

1. A standalone render helper (Playwright) that takes a URL and prints text JSON.
2. The sandbox unit that runs the helper network-isolated from localhost/LAN.
3. Wire it as a tool (MCP `web_seite_rendern`, subprocess into the sandbox).
4. Tests (offline, helper mocked) + a real run against a JS page.
5. Docs: ADR, wiki DE/EN, assessment/TODO; translation check.

## Step 1 — the render helper

- Add `scripts/web/seite_rendern.mjs` (or `.py` with the Python Playwright).
  Launch Chromium headless (the pre-installed one; from a project that pins a
  different `@playwright/test`, use `executablePath: '/opt/pw-browsers/chromium'`
  and `--headless --no-sandbox` only if the OS sandbox below replaces it).
  `page.goto(url, {waitUntil: 'networkidle', timeout: 20000})`, then extract
  `document.title` + `document.body.innerText`, collapse whitespace, cap length,
  print `{title, text, url}` as JSON. Close the browser in a `finally`.
- File header + why-comments (English). No secrets, no file access.
- **Verify:** `node scripts/web/seite_rendern.mjs https://example.com` prints JSON
  (where network allows). **Commit** + **sync**.

## Step 2 — the sandbox unit

- Add `scripts/systemd/mnemo-seite-rendern@.service` (a template, one instance per
  call) or a `systemd-run` invocation wrapper `scripts/web/rendern_sandbox.sh`:
  `DynamicUser`, `IPAddressDeny` for loopback/private/link-local, `IPAddressAllow`
  for the rest, `PrivateTmp`, `ProtectHome`, `NoNewPrivileges`, `MemoryMax`,
  `RuntimeMaxSec=30`. It runs the step-1 helper and captures stdout.
- **Verify (host):** a run against a public URL works; a run against
  `http://127.0.0.1:5070/` is **blocked at the network layer** (connection
  refused/denied), proving the in-page SSRF path is closed. Document the exact
  check. **Commit** + **sync**.

## Step 3 — wire it as a tool

- Add `web_seite_rendern` to `scripts/mcp/mnemo_mcp.py`: it keeps the URL-level
  `_ist_oeffentlich` guard, then runs the sandbox wrapper (step 2) via
  `subprocess` with a timeout, parses the helper's JSON and returns title + text.
  A failure/timeout is a result string, not a crash (same shape as the other
  tools). Register it after `web_seite_lesen`; update the header comment.
- Keep it read-only and within the "no private data" line (ADR-0191) — it reads
  public web pages only.
- **Verify:** tool list includes it; a mocked subprocess returns shaped text.
  **Commit** + **sync**.

## Step 4 — tests

- Extend `scripts/mcp/test_mnemo_mcp.py`: the tool with the subprocess mocked
  (shaped text), the URL guard blocking a local URL without running anything,
  a timeout/error becoming a result not a crash, and the tool present in
  `tools/list`.
- **Verify:** `python3 -IB scripts/mcp/test_mnemo_mcp.py` is green.
  **Commit** + **sync**.

## Step 5 — docs

- Add an ADR (why a sandbox + network isolation, not just the URL guard; relation
  to `web_seite_lesen`). Extend `docs/wiki/04-betrieb/mcp-server.md` (+ `docs/en/…`)
  with the new tool. Update the assessment (area 2) and `docs/TODO.md`.
- **Verify:** `python3 scripts/check-uebersetzungen.py` all-current.
  **Commit** + **sync**; update `developer-kit/CONTEXT.md`.

## Do NOT

- Do not run the browser in the host MCP process or as a privileged user.
- Do not rely on the URL guard alone — the page's own requests must be blocked
  from localhost/LAN at the network layer.
- Do not add file access, downloads or private-data tools here.
