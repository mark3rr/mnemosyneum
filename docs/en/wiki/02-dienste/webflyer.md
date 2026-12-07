# Webflyer agent

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/webflyer.md)

A flyer becomes a finished website: the agent reads texts, products and
prices, colours and font style and builds pages of the own flat-file CMS from
them – menu or services, opening hours, contact, Google map, imprint and
privacy policy. You check and edit, test protected on the web space and switch
live. Afterwards the website can be maintained directly in its own backend.
Everything runs locally on the Mnemosyneum (ADR-0142, ADR-0145 to ADR-0148).

---

## Goal

After this article you can create websites from flyers for several customers,
edit them, test them protected, release and later maintain them – and you know
how the customers' data is protected.

---

## Requirements

- An NVIDIA graphics card, the vision model `qwen2.5vl:7b` in Ollama, the OCR
  `tesseract-ocr` and `php-cli` (the installer sets up all of them).
- For the customer's web space: SFTP, FTPS or FTP access and **PHP 8.1** or newer.
- The API key (as on the other pages; once per device).

---

## Step by step

The page `/webflyer` (dashboard → **Web projects** → "Customer websites", or the address directly) has
three tabs at the top: **Websites**, **Customers**, **Settings**.

**Set up once**

1. **Customers** → "+ New customer": name and – if available – web space
   (type, server, user, password, default folder, address). **Test connection**
   lists the folders on the web space.
2. Optional **Settings** → "My preview area": an own connection (from the
   Backup page), a folder (e.g. `html/vorschau`) and its address – test copies
   can live there instead of at the customer.

**Create a website**

3. **Websites** → "+ New website": choose the customer, name, flyer (photo,
   image or PDF) → **Create & let the agent read the flyer**. After about
   20–30 seconds the **preview** appears on the right.
4. A step bar at the top shows where the website stands: **Flyer → Check
   content → Test → Live**.

**Check the content** (sub-tab **Content**)

5. Choose a page (start, imprint, privacy …) and edit it in the **WYSIWYG
   editor**: headings, bold, lists, tables, links, **pictures** and **code
   blocks**. Building blocks like `[[karte]]` and `[[visitenkarte]]` stand
   alone on a line. **Save**. Title and menu position are under "Page
   settings".
   - **Pictures** (PNG, JPG, WebP or SVG up to 5 MB, e.g. partner logos):
     upload and insert with the picture button in the editor, or upload in
     the **Pictures** card below and put them at the cursor with **Insert**.
   - **Code blocks**: button "code block" in the editor. On the website the
     content shows as monospaced text and is never executed.
6. Or ask the **assistant**, e.g. "add a sentence about delivery on the home
   page" – or in the **coder chat** (Open WebUI, model **Mnemo-Coder**), e.g.
   "In the webflyer Anadolu Grill change the price of Dürüm to 8 €". Use a
   **temporary chat** for customer work.

**Look** (sub-tab **Design & contact**)

7. **Layout**: "Everything on one page (webflyer)" – menu or services opened
   right on the start page, like on the flyer (default) – or "as their own
   page" with a menu item. Switching only moves the section, your edits stay.
8. Change colours, font style and contact data (business card, map, vCard),
   **Save**. Under **Logo** upload the customer's logo (PNG, JPG, WebP or SVG):
   it replaces the generated monogram in the site's header and as the browser
   tab icon; wide lettering logos keep their shape. **Remove logo** brings the
   monogram back.

**Test and release** (sub-tab **Publish**)

9. **1 · Where to**: customer, test location ("directly on the customer's
   webspace" or "on my webspace"), folder and address for live.
10. **2 · Test**: **Upload test version**. Visitors only see an **under
    construction** page; with the **preview password** (shown there) you and
    the customer open the real site. Imprint and privacy policy stay public,
    search engines get "noindex".
11. **3 · Switch live**: check imprint, privacy policy, prices and contact,
    tick the four boxes, **Switch live**. The website goes to the customer's
    web space without the construction page; a test copy on your web space is
    removed. **Back to test mode** works any time.

Before every upload the old state on the web space is backed up ("Undo" on
the Backup page → publish pages).

---

## Maintaining the website later in its backend

Every website has its own backend: `<address>/admin` (address and password
are under **Publish → Backend of the website**). Everything can be maintained
there without the Mnemosyneum.

**Secret backend address (extra protection, ADR-0171):** with the tick "Secret
backend address" the backend lives at a random address such as
`<address>/24epx6hkuxhq` instead of `/admin`. Bots that try `/admin` on every
site then find no login page (`/admin` returns "not found"), and robots.txt
does not name the address. Takes effect with the next upload; then give the
customer the new address. **New address** creates another one, untick to go
back to `/admin`.

In the backend:

- **Pages** in the same WYSIWYG editor, with live preview; create new pages.
- Upload and insert **images**.
- **Website & contact**: name, contact data, colours, font style, change the
  own password (at least 12 characters).
- Security: password (PBKDF2), 15 minutes lockout after 5 failed attempts,
  session only for the admin area, logout after inactivity, security token
  on every change.

**Sync check:** if something was changed in the backend, the next upload from
`/webflyer` stops and asks. **Take over changes from the webspace** pulls
pages, name, contact and design into the project; "overwrite anyway" needs a
second confirmation. So nothing gets lost, wherever it was edited.

---

## Privacy for your customers

- The flyer is a customer file. It lives only in
  `/var/lib/mnemo-webflyer/<project>`, not in the repo, not in the knowledge
  base and in no backup, and is deleted on the first upload. Whole projects
  disappear after 90 days without changes.
- The agent works as its own user **without network**; it reaches the model
  only through a gate that lets nothing but chat requests through.
- The sites' passwords (`/var/lib/mnemo-webflyer/.zugang`) and the
  **customers' web space logins** (`/var/lib/mnemo-webflyer/.kunden`) are
  root-only – not with your own connections, not in Git, in no own backup. On
  the Backup page they appear as customer connections, because uploading uses
  the same path.
- The coder chat uses its own key that may only use the webflyer routes. What
  it reads ends up in the chat history, though – hence temporary chats.
- The finished website loads nothing from third parties (no Google Fonts, no
  cookies for visitors); the map only after a click.
- Uploaded logos and pictures are customer data too: they live in the project
  folder and disappear with the project. SVG files are rebuilt on upload, only
  drawing elements stay (no scripts, no external links). On the webspace and
  in the preview SVGs also get a security policy that blocks scripts
  (ADR-0170).
- Check: `sudo python3 scripts/webflyer/isolation-check.py` reports `0 Fehler`.

---

## Verification

After the flyer the preview shows a page in the flyer's colours with texts
and prices. On the web space the construction page appears without the
preview password; after switching live the real site.

---

## Common problems

- **Status "fehler"**: the log is shown at the top. Often the vision model is
  not loaded (`docker exec ollama ollama list`).
- **Single words misread**: correct them in the editor; always check prices
  against the flyer.
- **"Kopfdaten zwischen --- fehlen"**: the page settings must start and end with `---`.
- **"Webspace und Zielordner fehlen"**: enter customer and folder under
  **Publish → 1 · Where to** (for the test location "my webspace": Settings).
- **Upload stops ("im Backend etwas geändert")**: intended, see sync check.
- **Web space shows PHP code or error 500**: the web space has no or too old PHP.
- **Coder chat changes nothing**: choose the model **Mnemo-Coder**.

---

## Undo

An uploaded state is taken back with "Undo" on the Backup page, a released
website with **Back to test mode**. **Delete website** (at the bottom of
Publish) removes all customer data from the server; nothing is removed from
the web space.

---

## Further reading

- [Backups](../04-betrieb/backups.md) — connections, publishing pages, undo
- [Open WebUI](open-webui.md) — the coder chat
- [Local agent](../06-mnemo/lokaler-agent.md)
