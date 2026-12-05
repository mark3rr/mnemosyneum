# Webflyer agent

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/webflyer.md)

A flyer becomes a website on the own CMS: the agent reads texts, products and
prices, colours and font style and writes pages from them (home, menu or
offer, imprint, privacy policy, Google map). You check and edit them – in the
editor, in the style dialog or in the coder chat – and upload them to the
customer's web space. There the site first runs in a protected test mode and
is switched live after your check (ADR-0142, ADR-0145).

---

## Goal

After this article you can create websites from flyers for several customers,
edit them, upload them protected and release them, and you know how the
customers' data is protected.

---

## Requirements

- An NVIDIA graphics card, the vision model `qwen2.5vl:7b` in Ollama and the
  OCR `tesseract-ocr` (the installer sets up both).
- A connection to the customer's web space (page **Backup → Connections**).
  The web space needs **PHP 8.1** or newer.
- The API key (as on the other pages).

---

## Step by step

1. Dashboard → **Web projects**. Under **Customer websites** all sites are
   listed with their state (test/live); "New customer website" opens `/webflyer`.
2. Once: open **Customers & webspace logins**, create the customer and – if
   available – enter their web space (SFTP/FTPS/FTP, server, user, password,
   default target folder, address). **Test connection** lists the folders.
3. Once, if you want to show test copies on your side: **My preview area** –
   own connection, folder (e.g. `html/vorschau`) and its address.
4. Choose the customer, name the **website**, **+ New website**. One customer
   can have several websites; the list is grouped by customer.
5. **Upload the flyer** (photo, JPG/PNG or PDF). The agent reads it in about
   20–30 seconds, the **preview** appears on the right. Links in the preview
   work like on the real site.
6. **Edit pages**: choose a page (start, produkte, impressum, …); at the top
   the header data (title, menu position), below it the content in the
   **WYSIWYG editor** (headings, bold, lists, tables, links; bottom right
   switches to Markdown). Building blocks like `[[karte]]` and
   `[[visitenkarte]]` stand alone on a line. **Save & rebuild**.
7. Change **contact** (business card, map, vCard) and **design** (colours,
   font style) below.
8. **Style dialog**: write what should change, e.g. "warmer colours" or
   "add a sentence about delivery on the home page".
9. **Or in the coder chat** (Open WebUI, model **Mnemo-Coder**): e.g. "In the
   webflyer Anadolu Grill change the price of Dürüm to 8 €". The coder reads
   the pages through its tool "Webflyer" and saves the change; the preview
   shows it afterwards. For customer work best use a **temporary chat** (see
   below).
10. **Target and test location** in the Publish area: customer, **test
    location** ("directly on the customer's webspace" or "on my webspace")
    and folder and address for live (prefilled from the customer). **Upload
    into test mode**. The old state is backed up first ("Undo" on the Backup
    page).
11. **Test mode**: at the test location visitors only see an **under
    construction** page. With the **preview password** you and the customer
    open the real site. Imprint and privacy policy stay public, search engines
    get "noindex". On your web space every website gets its own sub-folder
    with a random part.
12. **Switch live**: check imprint, privacy policy, prices and contact, tick
    the four boxes, **Switch live**. The site goes to the **customer's web
    space** without the construction page; a test copy on your web space is
    removed. **Back to test mode** protects the site at the customer again.

---

## Editing later

Every website has its own admin area: `<address>/admin`. The password is on
the `/webflyer` page in the Publish area. There you or the customer edit the
pages in the same WYSIWYG editor, with live preview.

- Login with a password (PBKDF2), 15 minutes lockout after 5 failed attempts,
  session only for the admin area, logout after inactivity, every change
  with a security token (CSRF).
- Note: uploading again from `/webflyer` overwrites pages changed in the
  site's admin area. Edit either there or here.

---

## Privacy for your customers

- The flyer is a customer file. It lives only in
  `/var/lib/mnemo-webflyer/<project>`, not in the repo, not in the knowledge
  base and in no backup.
- The agent works as its own user **without network**; it reaches the model
  only through a gate that lets nothing but chat requests through.
- The sites' passwords are root-only in `/var/lib/mnemo-webflyer/.zugang`,
  invisible to the agent.
- The **customers' web space logins** are root-only in
  `/var/lib/mnemo-webflyer/.kunden` – not with your own connections, not in
  Git, in no own backup. On the Backup page they appear as customer
  connections, because uploading uses the same path.
- The coder chat uses its own key that may only use the webflyer routes. What
  it reads ends up in the chat history, though – so use a temporary chat for
  customers.
- The original file is deleted on upload, whole projects after 90 days
  without changes.
- The finished site loads nothing from third parties (no Google Fonts, no
  cookies for visitors); the map only after a click.

---

## Verification

After uploading the flyer the preview shows pages in the flyer's colours with
its texts and prices. On the web space the construction page appears without
the preview password. `sudo python3 scripts/webflyer/isolation-check.py`
reports `0 Fehler`.

---

## Common problems

- **Status "fehler"**: the log is shown below the page. Often the vision
  model is not loaded (`docker exec ollama ollama list`).
- **Single words misread**: correct them in the editor; always check prices
  against the flyer.
- **"Kopfdaten zwischen --- fehlen"**: the header field must start and end
  with `---`.
- **Web space shows PHP code or error 500**: the web space has no or too old PHP.
- **Coder chat changes nothing**: choose the model **Mnemo-Coder** and keep
  the tool "Webflyer" switched on.

---

## Undo

Deleting the project removes all customer data from the server. An uploaded
state is taken back with "Undo" on the Backup page, a released site with
**Back to test mode**.

---

## Further reading

- [Backups](../04-betrieb/backups.md) — publishing pages
- [Website CMS](../../../wiki/04-betrieb/website-cms.md) — the own flat-file CMS
- [Open WebUI](open-webui.md) — the coder chat
- [Local agent](../06-mnemo/lokaler-agent.md)
