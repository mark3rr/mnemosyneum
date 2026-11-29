# Fetching iCloud photos and iCloud Drive to Mnemosyneum

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/icloud-sync.md)

How Mnemosyneum fetches your iCloud photos and iCloud Drive files automatically –
without a Mac. It only copies: nothing in your iCloud is ever changed or deleted.

---

## First: is "Advanced Data Protection" switched on?

Then **no server** can access your iCloud – that's intended and the more secure
setting. You don't have to switch it off. Instead:

**Photos and videos – Immich app on the iPhone:**

1. Install the **"Immich"** app from the App Store.
2. Server address `https://mnemo-fotos.local` (on Wi-Fi), on the go via VPN
   `https://<server>:2443`. In the app under Settings → Network you can store both;
   it then switches automatically depending on the Wi-Fi.
3. Log in with your Immich account.
4. Open **Backup**, choose albums, switch on **Backup** and **Background backup**.

The iPhone uploads the photos itself into Immich's own storage. If a certificate
warning appears: [Certificate on iPhone/iPad](zertifikat-iphone-ipad.md).

**Files from iCloud Drive – Files app:**

1. **Files** app → "…" at the top → **Connect to Server** → `smb://<server>`.
2. Log in as "Registered User" with your NAS user and password.
3. Open the share **Archive** → `documents` → `iCloud-Drive`.
4. In "iCloud Drive" select folders → **Copy** into this folder. Repeat regularly
   (e.g. monthly).

The rest of this article describes the fully automatic way, which only works
**without** Advanced Data Protection.

---

## Goal

After this article all your iCloud photos and iCloud Drive files arrive on
Mnemosyneum regularly. You also see the photos in Immich.

---

## Requirements

- Your iPhone (for Apple's verification code).
- The Job API key (in Vaultwarden, as for "Wissen per URL").
- Two settings in your iCloud, on the iPhone under
  **Settings → [your name] → iCloud**, at the very bottom:
  - **"Advanced Data Protection"** must be **off**.
  - **"Access iCloud Data on the Web"** must be **on**.

**Note:** with "Advanced Data Protection" on, only an Apple device can reach your
data – then this synchronization doesn't work.

---

## Step by step

1. Open the dashboard and tap the **iCloud** card (or directly
   `https://<server-ip>:9443/icloud`).
2. Enter the API key and tap **Merken** (remember).
3. Enter your **Apple ID** (email address) and tap
   **Speichern & Foto-Sync starten** (save & start photo sync).
4. **Photos:** tap **Foto-Anmeldung öffnen** (open photo login). A page "iCloud
   Photos Downloader" opens. Enter your **Apple password** there, then the
   **6-digit code** that appears on your iPhone. The password is not stored.
5. **iCloud Drive:** back on the iCloud page under "iCloud Drive", enter your Apple
   password, tap **Anmelden** (log in), then enter the new code from the iPhone.
   The first sync starts immediately.

After that everything runs by itself: photos every 6 hours, iCloud Drive every
night at 03:30.

---

## Where are the files?

| What | Folder on Mnemosyneum |
|---|---|
| Photos and videos | `Archive/media/photos/icloud/<year>/<month>` (also in Immich) |
| iCloud Drive | `Archive/documents/iCloud-Drive` |
| Files deleted or changed in iCloud Drive | `Archive/documents/iCloud-Drive-geloescht/<date>` |

Photos deleted in iCloud are kept on Mnemosyneum.

---

## Verification

On the iCloud page, "Fotos" shows **lädt …** (loading) or **aktuell** (up to date)
and a growing number of files; "iCloud Drive" shows **aktuell** and the time of the
last sync. The dashboard shows a green dot with **iCloud ok** under "Laufzeit".

---

## Common problems

- **"Anmeldung nötig" (login needed, about every 2 months):** Apple lets the login
  expire. Simply repeat step 4 or 5. The dashboard shows beforehand in how many
  days that will be.
- **"Apple-ID oder Passwort falsch":** a typo – or the Apple ID differs from the one
  on the iPhone.
- **"Erweiterter Datenschutz ist eingeschaltet":** see requirements.
- **The code doesn't arrive:** look for it on another Apple device or in the iPhone
  settings under "Sign-In & Security" → "Get Verification Code".
- **The first sync takes very long:** normal – many hours depending on the size of
  the library. You can close the page meanwhile.

---

## Undo

On the iCloud page tap **Trennen** (disconnect) under "iCloud Drive". For the photos
on the server: `docker compose -p medien-icloud --env-file compose/medien/icloudpd.env
-f compose/medien/icloudpd.yml down`. Files already fetched are kept in both cases;
nothing changes in your iCloud.

---

## Further reading

- [Backups](backups.md) – what else is backed up
- [Immich](../02-dienste/immich.md) – viewing photos
