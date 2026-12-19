# Creative studio for your own videos

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/kreativstudio.md)

Creative studio creates three thumbnails, a vertical clip and a list of
suggested cuts on your server. Your original stays intact. You decide
which suggestions to use. The studio never uploads or publishes anything.

## Prepare a video

1. Open **Creative studio** on the dashboard (`/studio.html`). Enter the
   **Administrator API key** and select **Open studio**.
2. Copy your own videos directly into the `Archive/Kreativstudio` server
   folder. You can copy the path from the **Inbox**. Keep other people’s
   footage and third-party data out of this folder.
3. Once the copy finishes, leave the file unchanged for at least
   **120 seconds**. Select **Refresh** in the **Inbox** if needed.

**From an iPhone, iPad or Mac:** instead of copying, tap (or click) the upload
icon (an up arrow) in the **Inbox** and pick a video from **Files** or
**Photos**. It lands straight in the inbox (up to 6 GB). On the Mac use the
**dashboard window of the Mnemosyneum app** (the browser there often fails to
load the page); the file dialog shows the Finder and, via the “Media” sidebar,
the Photos library. The short wait from step 3 applies afterwards too.

The studio only processes visible, regular MP4, MOV, WebM or MKV files.
It skips subfolders, hidden files and symbolic links. Each video can be
**up to 8 GiB in size and 2 hours long**.

## Create drafts

Select a video in the **Inbox**. Enter up to 72 characters in
**Thumbnail title** or leave the field blank for images without text.
Select **Create drafts**. To change the wording later, edit the title
and select **Create new version**.

For automatic processing, open [Night shift](nachtschicht.md) and turn
the studio task on or off. When enabled, it processes only
new videos by default. You can review the drafts in the studio later
and add a title if you like.

## Review and save the results

- **Thumbnails** – Compare the three images from different parts of your
  video. Select **Enlarge** to check the details. Pick your favourite
  and select **Save JPG** (1280 × 720 pixels).
- **Vertical clip** – Play the excerpt, which lasts up to 30 seconds.
  The full picture stays visible in the 9:16 frame. A blurred background
  fills any empty space. Select **Save MP4** for a 720 × 1280 pixel clip.
- **Suggested cuts** – Select **Save cut list (CSV)** to get the start,
  end and duration of detected silences lasting at least 1.2 seconds.
  Times are in seconds from the start of the original video. Review each
  suggestion in your editor before cutting. A quiet moment might show an
  important step in a demonstration.

## Clearing orphaned drafts

If you delete or replace a source video in the inbox, its draft stays in the
private cache but can no longer be opened. The studio lists such **orphaned
drafts** in their own section with a preview image. The trash button deletes one
— after a confirmation — for good. Nothing is deleted on its own; you decide.

## If something is missing

If the inbox is empty, check the folder, file format and waiting time.
If another video is processing, wait for it to finish and refresh the
inbox. Videos without an audio track or any long pauses have no suggested
cuts.
