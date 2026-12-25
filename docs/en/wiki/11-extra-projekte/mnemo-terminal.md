# Mnemo-Terminal (Cardputer)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/11-extra-projekte/mnemo-terminal.md)

An M5 Cardputer (ESP32-S3 with keyboard and small display) as a typed and spoken
terminal for Mnemosyneum: ask questions, see the server status, read the shopping
list and **suggest** new items. **Extra project** (see
[Extra projects – overview](uebersicht.md)), **actively in development**.

---

## Goal

After this article you know what the terminal can do, how to use it at home and
**on the go** (port forwarding and DynDNS), and where the source code is.

---

## Requirements

- For use at home: the terminal on the home Wi-Fi.
- For remote use on the go: a port forwarding in the router and an IPv4-capable
  DynDNS name (see below).

---

## Step by step

1. **Ask (typing):** type the question, Enter. The answer comes from Home
   Assistant (weather, time, house commands) or from the knowledge base.
2. **Ask (speaking):** push-to-talk — hold the key, speak, release. The
   recording goes to the server (`/v1/terminal/sprache`), is transcribed there
   (Whisper on the graphics card) and answered; on request the terminal speaks
   the answer back in the Voice Assist voice.
3. **Server status:** CPU, RAM, services, night shift (like the dashboard).
4. **Shopping list:** read the open items and **suggest** new ones — the
   suggestion appears in the iPhone app and is confirmed there as usual; the
   terminal never writes directly.

---

## Using it on the go (port forwarding + DynDNS)

At home the terminal reaches the server directly. On the go (e.g. via the iPhone
hotspot) two things are needed:

1. **Port forwarding in the router.** Only the terminal endpoint is open from
   outside: a dedicated Caddy endpoint on **port 13443** that passes exclusively
   `/v1/terminal/*` (everything else answers 403). In the router a port
   forwarding external **13443** → server:13443 is set (in the FRITZ!Box under
   *Internet → Permit Access*). Protection stays the key scoped to the terminal
   routes (on the device, never in files/Git) plus a rate limit; the rest of the
   server remains closed from outside (ADR-0207).
2. **IPv4-capable DynDNS name.** The terminal needs a name that resolves from
   outside to the connection's **IPv4** address. The MyFRITZ name returns both
   IPv4 and IPv6; on the hotspot the ESP32 then picks IPv6 and fails. Remedy: a
   **pure IPv4 name**, e.g. via [DuckDNS](https://www.duckdns.org) — create a
   free subdomain, generate a token, and set up a small updater on the server
   that reports the current IPv4 to DuckDNS periodically (`curl -4` to the update
   URL, empty IP field = A record only). The name is then stored in the terminal
   firmware. **Status: planned** — once the subdomain and token exist, the
   updater will be set up as a service.

> Note: the iPhone does **not** route hotspot clients through its VPN (neither
> IPSec nor WireGuard), and the ESP32 can't practically do IPSec — hence the
> narrowly limited port forwarding instead of the VPN.

---

## Verification

- At home: a typed question gets an answer; the server status shows a data age
  of a few seconds.
- On the go: a question via the port forwarding is answered; paths other than
  `/v1/terminal/*` answer 403 from outside.

---

## Common mistakes

| Display | Meaning | Remedy |
|---|---|---|
| "Server not reachable" (on the go) | Name resolves to IPv6, hotspot has no IPv6 route | Use an IPv4 DynDNS name (see above). |
| "only the Mnemo terminal is reachable here" (403) | Wrong path on port 13443 | Only `/v1/terminal/*` is open from outside — correct. |
| 401 with no answer | Key missing or wrong | Re-enter the terminal key via USB. |
| Misheard voice command | Speech recognition | Speak more clearly; report affected words (see [Ollama](../02-dienste/ollama.md) / speech recognition). |

---

## Undo

Remove the port forwarding in the router, then port 13443 is closed from
outside. The Caddy endpoint itself does no harm as long as the router does not
forward to it.

---

## Service reference

### Architecture and classification

**Does not run on Mnemosyneum**, a standalone ESP32-S3. Talks only HTTPS to the
server, verified against its root CA. Dedicated API client `terminal` with scope
`terminal` — only `/v1/terminal/*`, otherwise 403; no admin key (ADR-0207):

- `POST /v1/terminal/frage` {text} — type a question; answer from HA or RAG.
- `POST /v1/terminal/sprache` (WAV) — voice recording; transcription + answer,
  optionally returned as audio.
- `GET /v1/terminal/einkaufen` — read the shopping list.
- `POST /v1/terminal/einkaufen` {titel} — **suggest** an item (confirmed in the
  iPhone app).
- `GET /api/stats` — server status (like the dashboard, no key).

### Remote access (summary)

Caddy endpoint **:13443** (`compose/system/proxy.yml` publishes the port) with
`@terminal path /v1/terminal/*` → Job API; everything else → 403. Certificate
from the local CA (`tls internal`). Reachable from outside only through the
router port forwarding on 13443 and an IPv4 DynDNS name (ADR-0207).

### User management / API keys

The `terminal` client's key lives only locally (`job-api-clients.json`,
gitignored) and in the device's NVS (via USB). Never in files or Git.

### Known limitations

- **DynDNS still open:** without an IPv4 name, access on the go does not work
  reliably on an IPv6-first hotspot.
- **Only terminal routes from outside:** deliberate — the rest of the server
  stays closed.

---

## Further reading

- [Extra projects – overview](uebersicht.md)
- [Mnemo-Band](mnemo-band.md): same principle on the wrist
- [Ollama](../02-dienste/ollama.md): the language model behind the answers
