# Bringing purchased music to the server

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/02-dienste/gekaufte-musik.md)

You can download songs once bought from Apple again. Your Mac fetches them a few at a time, the server files them into
your collection. You do not need iTunes. A part of the oldest purchases (before 2009), however, Apple only hands out with
copy protection (ending `.m4p`), which the server cannot play.

---

## Status (2026-12-28)

**Tested:** the whole way with Mac app 1.3. First package: 1,447 purchases read, 1,051 were already in the collection, of 20
downloaded songs 3 came without and 17 with copy protection.

---

## Requirements

- A Mac with the Mnemosyneum app (see the page **Mac agent** on the dashboard)
- Signed in to the **Music** app on the Mac with the Apple Account you bought the songs with
- Navidrome on the server

---

## Step by step

1. Open the tile **Project workshop** on the dashboard.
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

In the **Project workshop** a bar shows how many songs were fetched, were already there and are left.

---

## Common problems

| Sign | Solution |
|---|---|
| "Waiting for a new version of the Mac app" | update the Mac app |
| "no longer available from Apple" | Apple no longer offers the song |
| "Apple only hands it out copy-protected" | the song only plays in Apple's programs. Listen to it on Spotify, see [Music Assistant](music-assistant.md) |
| It does not go on | open the Mac; in the system settings under **Privacy & Security → Automation**, **Music** must be allowed |

---

## Undo

Switch **Switched on** off. Songs already fetched stay. If you do not want them, delete the folder `Mnemosyneum-Import`.

---

## Further reading

- [Navidrome](navidrome.md)
- [Music Assistant](music-assistant.md)
