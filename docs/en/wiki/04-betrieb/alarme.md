# Alarms: watch conditions and notify via push

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/alarme.md)

The **alarm agent** watches conditions in the background and sends you a **push
notification** as soon as one of them is met. It's deliberately generic so new alarm
types can be added easily. Types include **price** – for example: "Tell me when a
certain graphics card drops below my target price" – as well as service and load
checks (see "Alarm types").

---

## Goal

You can create, edit and activate watchers (title, search term or product URL,
threshold, check interval, price sources), see their status (last price read, when
last reported) and even enter a rule **in your own words**.

---

## Requirements

- Access to the dashboard or the Mnemosyneum app (Wi-Fi or VPN)
- The Job API key (as for the "Jobs" and "Wissen" pages) – alarms are reserved for
  **administrators**
- For push: the app must be **added to the home screen** and notifications allowed (see
  "Push" below)

---

## Step by step

1. Open the dashboard, tap the **Alarme** tile (address `/alarme`). Enter the API key the
   first time.
2. The **push status** is shown at the top: how many devices are registered. If none is,
   a hint appears to add the app to the home screen.
3. Below you can enter a **rule in your own words** (see next section) or create a
   watcher by hand with **+ Neu** (new).
4. Per watcher set:
   - **Title** – what the alarm should be called (e.g. "RTX 5060 Ti 16GB")
   - **Search term** *or* a fixed **product URL** (only `amazon.de` or `geizhals.de`)
   - **Threshold** – the price **below** which to report
   - **Check every … minutes** – the watcher's own interval
   - **Plausible from/to** – a price window that keeps accessories (cables, holders) out
     of the search hits
   - **Price sources** – Amazon and/or Geizhals
   - **Jump to the offer when tapping the notification** – if ticked, tapping the push
     message opens the offer page directly (the product link found with the hit,
     otherwise the configured search/product URL). If off, tapping opens the app as usual.
5. **Preis jetzt lesen** (read price now) shows immediately which price is found right
   now (or honestly "nicht lesbar" – not readable).
6. **Alle speichern** (save all) – only then are the watchers active.
7. **Jetzt alle prüfen** (check all now) triggers an immediate check (runs in the
   background).

---

## Rule in your own words ("If …, then …")

Instead of filling in the form you can simply write (in German or English):

> "If the RTX 5060 Ti 16GB drops below 600 euros, notify me."

When you click **Regel deuten** (interpret rule), the server sends the sentence to the
**local AI model** (your Ollama; if an external model is active and enabled for the Ask
API, that one is used). The model turns it into **exactly one** structured watcher.

Important for security:

- The model may **only** map to the supported watcher types and fields. The result is
  then **strictly validated on the server** – free text can never become an arbitrary
  call, an arbitrary URL or another alarm type.
- Before saving, the page shows the **interpretation** ("Understood as: type price,
  search 'RTX 5060 Ti 16GB', threshold 600 €, action push"). Only after **confirming**
  does the watcher land in the form, and only with **Alle speichern** is it active. A
  misinterpretation never silently creates a wrong alarm.
- If the sentence can't be mapped, a clear message with an example appears.

The form always remains – you can still edit the parsed rule there.

---

## How often is it checked? (Real time where it makes sense)

The alarm agent runs as a **permanent service** (`mnemosyneum-alarme.service`) and checks
every few seconds which watchers are due. Each watcher has its own interval
(`intervall_sek`):

- **Local conditions** (service not running, load, failed services): default every
  30–60 seconds, down to 10 seconds if desired – practically real time.
- **Prices**: at least 30 minutes apart (default 3 hours). That's intentional: shops block
  frequent requests, and prices don't change by the second.

To avoid repeating the same message: it only reports again once the condition was
**gone** in between (the watcher is then "armed" again) – or after 24 hours as a
reminder. Against flapping there's **debouncing**: only after so many hits in a row is
it reported.

---

## Alarm types

| Type | Reports when … | Important fields |
|---|---|---|
| **Price** | a product drops below the threshold | product URL or search term, threshold in euros |
| **Service not running** | a container or systemd service isn't running | container/service name |
| **Load** | CPU, memory, GPU or disk is above the threshold | metric, threshold in percent, path for disks |
| **Failed services** | any systemd service has failed | optional ignore list |
| **3D printer** | a print starts, finishes, is cancelled or the printer reports an error | "Melden bei" (print started / finished / cancelled / print error), entity prefix from Home Assistant |

Create new ones: choose the type on the page and **+ Neu**, or write the rule in your own
words ("If the disk is more than 90 % full, tell me").

### 3D printer (OctoPrint)

Reads the state via Home Assistant's OctoPrint integration (no connection of its
own to the printer). The **entity prefix** is the part between the dot and
`_printing` in the entities, e.g. `werkstatt_octoprint` for
`binary_sensor.werkstatt_octoprint_printing`.

- **Print finished**: once per print, as soon as the job has reached 100 % and the
  printer no longer prints. No repeat the next day; the watcher is armed again
  with the next print.
- **Print error**: when OctoPrint reports an error (e.g. "Offline after error").
- Printer off or OctoPrint unreachable: no notification (no false alarm).

### Triple protection against false price alarms

1. **Title filter**: in a search only a hit whose title contains all required words counts.
2. **Plausibility window**: prices outside "from/to" are ignored.
3. **AI cross-check** (optional, recommended for searches): the language model confirms
   that the hit really is the product searched for (no accessory, no bundle). If it's
   unsure or unreachable, **nothing** is reported.

A fixed **product URL** remains the most reliable.

---

## Reporting via notification or announcement

Selectable per alarm (also both):

- **Notification** (push) to the app.
- **Announcement** via Home Assistant on a voice satellite or speaker. You choose the
  speaker under [Notifications](../02-dienste/mitteilungen.md) → **Set up ways**. If the announcement fails and no notification was chosen, the message
  comes as a notification instead – it's never silently lost.
- **More ways** (a single device, Mnemo-Terminal, Telegram, iMessage) and the quiet hours:
  also under [Notifications](../02-dienste/mitteilungen.md).

**How the messages read (ADR-0160):** they say in everyday words what is affected,
what it means for you and what to do; the technical name only comes at the end in
brackets. Examples (the messages themselves are German):

- "**Störung: Zertifikatsprüfung** – Die stündliche Prüfung der HTTPS-Zugänge hat
  einen Fehler gefunden. Dashboard und App laufen meist trotzdem. Antippen für
  Details. (mnemosyneum-tls-warmup)" (fault: certificate check; dashboard and app
  usually keep working)
- "**Ausgefallen: Bilderzeugung** – Bilder, Logos und SVG lassen sich gerade nicht
  erzeugen." (down: image generation)
- "**Backup fehlgeschlagen: Zweitkopie Fotos** – Die Sicherung hat nicht geklappt:
  <reason>. Die letzte erfolgreiche bleibt erhalten." (backup failed, the last good
  one is kept)

The plain-language names live in `scripts/jobs/klartext.py`. A new service gets
an entry there; otherwise its systemd description is shown.

---

## Push: reach, honestly

Web push reaches iPhone and Apple Watch via the **PWA** – the Mnemosyneum web app added to
the home screen (iOS 16.4+) – and via the browser. That fully covers the alarms.

The **native** iOS/Watch apps would additionally need **APNs** (Apple developer push) for
real native push. That's **not** part of this feature and a possible follow-up; the PWA is
enough for alarms.

**Tap opens the offer:** if you tick "jump to the offer" for a watcher, the message carries
the offer link; tapping opens it in a new window. For security reasons only links to
`amazon.de`/`geizhals.de` (http/https) are allowed – the same allow list as for fetching.
Messages about sprints and backups behave unchanged (they open the app).

More on setting up the app: [Mnemosyneum app on the iPhone](../00-einstieg/mnemosyneum-app.md).

---

## Limits (important to know)

- **Amazon is fragile.** Amazon changes and blocks pages (a "200" can also be a captcha).
  The price watcher reads defensively (several selectors) and treats an unreadable page
  honestly as "not readable" – it then triggers **no** false alarm.
- **Geizhals is more robust** because it aggregates many German shops. At setup time,
  however, Geizhals answered the server with "403" (bot protection); then only Amazon
  delivers a value. Both sources are configured so the alarm works as soon as either is
  readable.
- **Search is imprecise, a product URL is reliable.** An Amazon search also returns loosely
  matching items (accessories, other models, other memory sizes). Exactly that caused a
  first **false alarm** (a wrong hit for €479.95). Therefore: in a search only **hits whose
  title contains all required tokens** count (field "Titel muss enthalten", e.g.
  `5060, ti, 16gb`; default from the search term). If no hit matches strictly, the source
  counts as "not readable" – then there's **no** alarm. The plausibility window filters
  gross outliers additionally. For a precise value, best enter a **fixed product URL**
  (`.../dp/…`) – it's read directly, without a title filter.
- **No accounts, no logins.** Only the public page is fetched, with a generic browser
  identifier ("Mnemosyneum-Preiswecker") – **never** with personal data such as an email
  address.

---

## For technical readers

- Code: `scripts/jobs/alarme_manager.py` (logic and permanent service, call
  `alarme_manager.py dienst`), page `scripts/jobs/static/alarme_ui.html`, endpoints in
  `scripts/jobs/job_api.py` (`/v1/alarme…`, administrators only).
- New type = a check function + an entry in `TYP_REGISTRY`, `TYPEN`, `_TYP_DEFAULTS` and a
  branch in `_validiere_parameter`.
- Configuration: `config/mnemo/alarme.json` (runtime, not in Git; from
  `alarme.example.json`), announcement target: `config/mnemo/zugaenge/alarme-stimme.json`,
  runtime state: `generated/alarme/state.json`.
- Service: `scripts/systemd/mnemosyneum-alarme.service` (runs permanently).
