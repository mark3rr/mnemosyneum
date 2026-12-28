# Bringing purchased music to the server

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/gekaufte-musik.md)

Songs once bought from Apple are often copy-protected (ending `.m4p`) and only play in Apple's programs. Today Apple hands
out the same songs again without protection. Your Mac downloads them a few at a time, the server files them into your
collection. You do not need iTunes.

---

## Status (2026-12-28)

**Tested:** the server side with test files: duplicates, checks, filing, progress.

**Not tested yet:** downloading on the Mac. It needs a new version of the Mac app.

---

## Requirements

- A Mac with the Mnemosyneum app (see the page **Mac agent** on the dashboard)
- Signed in to the **Music** app on the Mac with the Apple Account you bought the songs with
- Navidrome on the server

---

## Step by step

1. Open the tile **Mac agent** on the dashboard.
2. Under **Purchased music** tap **Switched on**.
3. The first time, the Mac asks whether Mnemosyneum may control the **Music** app. Choose **Allow**.

Everything else runs by itself: 20 songs at a time, a pause of five minutes, the next 20. If the Mac is closed, it goes on
when it wakes up. You get a notification at the end.

---

## What the server does

- **Duplicates:** what is already there with the same title, artist and length is skipped. A remix counts as a song of its
  own.
- **Check:** every file is played completely once. Broken and copy-protected files do not enter the collection.
- **Filing:** in the music folder under `Mnemosyneum-Import/<artist>/<album>/`. Navidrome reads new songs every hour.
- **Nothing is deleted**, neither on the Mac nor on the server.

Songs from an **Apple Music subscription** do not belong to you and cannot be taken over. Many of them are on Spotify, see
[Music Assistant](music-assistant.md).

---

## How to check

On the page **Mac agent** a bar shows how many songs were fetched, were already there and are left.

---

## Common problems

| Sign | Solution |
|---|---|
| "Waiting for a new version of the Mac app" | update the Mac app |
| "no longer available from Apple" | Apple no longer offers the song |
| "still copy-protected" | the old file is still on the Mac. Remove it in the Music app and download it again, then **Try these again** |
| It does not go on | open the Mac; in the system settings under **Privacy & Security → Automation**, **Music** must be allowed |

---

## Undo

Switch **Switched on** off. Songs already fetched stay. If you do not want them, delete the folder `Mnemosyneum-Import`.

---

## Further reading

- [Navidrome](navidrome.md)
- [Music Assistant](music-assistant.md)
