# Map

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/karte.md)

A map for your places and routes – switchable between map, satellite and hybrid. Import
from GPX, Komoot, Google Maps and your iCloud photos; export and share as GPX or as a link
for Google Maps and Apple Maps.

---

## Goal

After this article you save places and routes, bring locations in from files and photos, and
pass them on to other apps.

---

## Requirements

- You are an administrator (API key for the page).
- For iCloud photos: Immich is set up (your photos with GPS).

---

## Step by step

1. Open the **"Map"** tile (group Kreativ), enter your key.
2. **View:** top right switch between **OpenStreetMap**, **Satellit** and **Hybrid**.
3. **Add a place:** **"+ Ort"**, then tap the map, enter a name. The popup offers a note,
   "open in Google Maps / Apple Maps", share and delete.
4. **Draw a route:** **"+ Route"**, tap points on the map one by one, then **"Route fertig"**
   and enter a name.
5. **Import:** **"Import"** → pick a `.gpx`, `.kml` or `.geojson` (Komoot and the Google Maps
   "Takeout" export produce such files). Or **"Google-Maps-Link"** → paste a link and the
   place is set.
6. **iCloud photos:** **"iCloud-Fotos"** shows your geotagged photos as dots; a tap opens the
   thumbnail.
7. **Export/share:** **"GPX exportieren"** for everything, or per place/route "Teilen" (GPX)
   and the links to Google Maps and Apple Maps.
8. **My location:** shows your current position (the browser asks once) and saves it as a
   place if you want. In the iPhone app the map opens in a Safari window – if no prompt
   appears, the setting is usually at **Settings → Apps → Safari → Location** on "Deny"; set
   it to "Ask"/"Allow".
9. **Notify on arrival:** tick it in a place's popup and pick a radius. While the map is open,
   the device notifies you when you arrive (allow notifications once). **Even while the app is
   closed** the iPhone app can notify you if you turn it on: **Settings → Map → "Notify on
   arrival"**. It is optional and off by default; turning it on asks for "Location: Always".
   Without granting that permanently, background notifications stay off. Up to 20 flagged
   places are monitored.
10. **Add to knowledge:** writes your places and routes privately into the knowledge base so
    you can ask the chat about them ("which places do I have in …?"). Only for you, not in
    git/package. You get a notification when it is done.

Places and routes are saved on your server automatically.

---

## Verification

A place you add survives a page reload; the GPX export opens in another map app.

---

## Common problems

- **Map stays grey:** no internet connection to the map tiles (only the tiles come from
  outside; your data stays local).
- **"iCloud-Fotos" missing:** Immich is not reachable or has no photos with GPS.
- **Google Maps link without coordinates:** some short links carry no coordinates – open the
  place in Google Maps and copy the full link.

---

## Undo

Delete places and routes via the popup "Löschen". All data lives in `config/mnemo/karte/` on
the server; delete that file to remove everything. Photos are only shown, never changed.

---

## Further reading

- Technical: ADR-0177, `scripts/jobs/static/karte_ui.html`
