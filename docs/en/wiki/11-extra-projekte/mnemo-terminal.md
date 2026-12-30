# Mnemo-Terminal (Cardputer)

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/11-extra-projekte/mnemo-terminal.md)

An M5 Cardputer (ESP32-S3 with keyboard and small display) as a typed and spoken
terminal for Mnemosyneum: ask questions, see the server status, read the shopping
list and **suggest** new items. **Extra project** (see
[Extra projects – overview](../../../wiki/11-extra-projekte/uebersicht.md)), **actively in development**.

---

## Goal

After this article you know what the terminal can do, how to use it at home and
**on the go** (two ways), and where the source code is.

---

## Requirements

- For use at home: the terminal on the home Wi-Fi.
- For the go: set up one of the two ways below (webspace relay **or** port
  forwarding + DynDNS). Both are available.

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
   suggestion appears in the iPhone app and is confirmed there as usual.

5. **Calendar, notes, lists, alarm clock, podcasts** (from firmware 1.1.0 on): see
   [Using the Mnemo-Terminal](mnemo-terminal-bedienung.md) and the
   [handbook with pictures](https://github.com/Mark3rr/mnemosyneum/blob/main/apps/mnemo-terminal/docs/handbook.en.md).
   Calendar, handing over notes and iCloud lists need a server with ADR-0229.

---

## Using it on the go — two ways (both available)

At home the terminal reaches the server directly. On the go (e.g. via the iPhone
hotspot) there are **two ways**. If a relay is entered,
the terminal takes it, otherwise the port forwarding.

### Way A — webspace relay (recommended, no port forwarding/DynDNS, ADR-0209)

1. The terminal sends the question **encrypted** to your own webspace
   (your own domain, always reachable publicly).
2. The home server fetches pending questions from the webspace (outbound only),
   answers them as at home and stores the **encrypted** answer there.
3. The terminal fetches the answer.

**All terminal data** goes this way — questions, the shopping list (read and
suggest), the server status and also **voice** (upload the recording, get back
transcript + answer + answer voice), each as its own job.

**Zero-knowledge:** the content is end-to-end encrypted (AES-256-GCM); the
terminal and the home server share the key, the **webspace sees only ciphertext**
(only the operation name is visible, never the content). Pros: no open port into
the home, works on an IPv6-first hotspot. Con: a pickup delay of a second or two
(polling).

### Way B — port forwarding + DynDNS (direct, ADR-0207)

1. **Port forwarding in the router:** a dedicated Caddy endpoint on **port
   13443** that passes only `/v1/terminal/*` (everything else 403). In the
   router external **13443** → server:13443 (FRITZ!Box: *Internet → Permit
   Access*). Protection: the key scoped to the terminal routes plus a rate limit.
2. **IPv4-capable DynDNS name:** the terminal needs a name resolving from outside
   to the **IPv4** address. The MyFRITZ name returns IPv4 **and** IPv6; on the
   hotspot the ESP32 picks IPv6 and fails. Remedy: a pure IPv4 name, e.g. via
   [DuckDNS](https://www.duckdns.org) — create a subdomain + token and set up a
   small updater on the server (`curl -4` to the update URL, empty IP field = A
   record only). **Status: open** until the subdomain and token exist.

Pro: direct connection, no delay. Con: an open port at the router, IPv4 name
needed.

### Why not the VPN

The iPhone does **not** route hotspot clients through its VPN (neither IPSec nor
WireGuard), and the ESP32 can't practically do IPSec. So the VPN is not an option
for the terminal — hence the two ways above.

---

## Private knowledge on the terminal

The terminal answers from knowledge marked as private only if you allow it on the page
[Privacy](../04-betrieb/datenschutz.md). That counts for the terminal only, every other device has a switch of its own
there.

- **Set a password on the device** (page SETUP, key s). Without one, anybody who holds it can ask.
- **SD card:** up to firmware 1.0.57 the terminal stores spoken questions with answer and sound readable in the
  folder `antworten`. The password does not protect the card. From 1.0.58 on (tested in the simulator) only
  what the server marks as not private stays there. Delete older files on SETUP with the key **x** and **ja** (yes).
  Special tools can partly recover deleted files, so do not give the card away.

---

## Terminal lost? Lock it

1. Open the tile **Mnemo-Terminal** on the dashboard (`/terminal.html`).
2. Tap **Lock terminal**. It works at once and on every way: at home, through the webspace
   and through the port forwarding.
3. **Last contact** shows when the device was last heard of. Through the webspace this also
   works while it is locked.

Got it back? **Unlock terminal**. What was asked in the meantime is not carried out later. If
it stays lost, leave it locked. Before you set up a new device, all three keys must be made
anew (API key, device token, AES key), because the old ones can be read from the device's memory.

**Protection against repetition:** the server carries out every request from the webspace only
once. A request that was captured and handed in again, such as "light on", has no effect.

---

## Verification

- At home: a typed question gets an answer; the server status shows a data age of
  a few seconds.
- On the go: a question is answered within a second or two (Way A) or directly
  (Way B).

---

## Common mistakes

| Display | Meaning | Remedy |
|---|---|---|
| No answer on the go (Way A) | Relay service off at home, or webspace unreachable | Check `mnemo-terminal-relay.service`; check the webspace URL on the device. |
| "Server not reachable" (Way B) | Name resolves to IPv6, hotspot has no IPv6 route | Use an IPv4 DynDNS name — or use Way A (webspace). |
| "not authorized" / 401 | Token missing or wrong | Re-enter the token via USB. |
| Answer is delayed (Way A) | normal (pickup cadence ~1–2 s) | — |
| Misheard voice command | Speech recognition | Speak more clearly; report affected words (see [Ollama](../02-dienste/ollama.md)). |

---

## Undo

- **Way A:** stop the relay service (`mnemo-terminal-relay.service`); the relay
  folder on the webspace clears itself after 5 minutes per entry anyway.
- **Way B:** remove the port forwarding in the router, then :13443 is closed.

At home the terminal stays usable either way.

---

## Service reference

### Architecture and classification

**Does not run on Mnemosyneum**, a standalone ESP32-S3. At home it talks HTTPS
directly to the server (against its root CA), dedicated API client `terminal`
with scope `terminal` — only `/v1/terminal/*`, otherwise 403 (ADR-0207):

- `POST /v1/terminal/frage` {text} — type a question; answer from HA or RAG.
- `POST /v1/terminal/sprache` (WAV) — voice recording; transcription + answer.
- `GET /v1/terminal/einkaufen` — read the shopping list.
- `POST /v1/terminal/einkaufen` {titel} — **suggest** an item.
- `GET /v1/terminal/termine` — events of the next days from Home Assistant (ADR-0229). Calendars and period:
  `config/mnemo/terminal-kalender.json`, without the file `calendar.familie` and 14 days.
- `POST /v1/terminal/notiz` {id, text} — **suggest** a note; after the yes in the app the Mac creates it in Apple Notes.
- `GET /v1/terminal/listen` — open entries of the shared reminder lists.
- `POST /v1/terminal/liste` {id, liste, titel, aktion} — **suggest** an entry or a tick. Lists that the Mac syncs by itself are
  read only. You can allow ticking there one by one in `config/mnemo/terminal-listen.json`:
  `{"abhaken_ohne_ja": ["Einkaufen"]}`. The Mac then applies the tick without asking.
- `GET /api/stats` — server status (like the dashboard, no key).

### Remote access (summary)

Two ways, both documented and usable:

- **Way A (ADR-0209):** encrypted relay on the webspace
  (`services/website/app/TerminalRelay.php`, route `api/terminal/*`): the device
  drops the question (device token), the home server picks it up and drops the
  answer (worker token). Content is always AES-256-GCM ciphertext (the webspace
  never decrypts). Home side: `scripts/jobs/terminal_relay_poller.py` as
  `mnemo-terminal-relay.service` — outbound only, answers via the local terminal
  route.
- **Way B (ADR-0207):** Caddy endpoint **:13443** (`compose/system/proxy.yml`)
  that passes only `/v1/terminal/*`, plus router port forwarding and IPv4 DynDNS.

### User management / API keys

- Local client `terminal` (scope `terminal`) in `job-api-clients.json`.
- Lock and unlock: `GET/POST /v1/geraete/terminal` (administrators only, ADR-0217);
  switches off the client `terminal`.
- Requests already answered: `config/mnemo/terminal-gesehen.txt`, do not delete.
- Relay: device token (bearer) on the device; its hash is in the webspace
  `config.php`. The AES key lives only on the device and the home server
  (`config/mnemo/service-webspace.json`), **never** on the webspace. All
  gitignored, never in files/Git.

### Known limitations

- **Way A:** pickup delay (polling, ~1–2 s).
- **Way B:** an open port at the router; needs an IPv4 DynDNS name (open).
- **Both ways set up:** away from home the firmware then takes the relay (way A).
  It uses the port forwarding (way B) only when no relay is entered.

---

## Source code & optional password

The terminal firmware's source is in the project under
[`apps/mnemo-terminal`](https://github.com/Mark3rr/mnemosyneum/tree/main/apps/mnemo-terminal)
(source and ready firmware **1.2.1**, runs on the device with its own server; separate services have not been tried there yet). It is built
with PlatformIO. Server, services, keys and name are only entered on the device, see
[Build and customise your own Mnemo-Terminal](mnemo-terminal-eigenes.md). Address and root certificate can be built in
with `src/site.h` (template `src/site.example.h`), that file is **not** in Git.

The terminal can **optionally require a password**: when one is set, it locks on
start and with Fn + L, if you want also when the display is dark (SETUP, "Sperren, wenn es dunkel wird").

1. Press **Tab** until the page **SETUP** appears.
2. Press **s** (shown in the line "Passwort", up to 1.0.45 at the bottom as "Sperre").
3. Type a new password, at least 4 characters, then **Enter**. It is visible while
   you type.
4. The line "Passwort" now says **"an"** (on). Lock at once: **Fn + L**.

**Change:** press **s** again, first the current password. **Switch off:** leave the
new password empty and press **Enter**. **Forgotten:** reset via USB
(`terminal-zuruecksetzen ja`, also deletes the key and the Wi-Fi networks).

Without a password the terminal starts directly — the outward
protection is the device-bound key anyway (and the encrypted relay on the go).

---

## Further reading

- [Using the Mnemo-Terminal](mnemo-terminal-bedienung.md): all keys on the Cardputer ADV
- [Build and customise your own Mnemo-Terminal](mnemo-terminal-eigenes.md): for your own device, also without a Mnemosyneum server
- [Extra projects – overview](../../../wiki/11-extra-projekte/uebersicht.md)
- [Mnemo-Band](mnemo-band.md): same principle on the wrist
- [Ollama](../02-dienste/ollama.md): the language model behind the answers
