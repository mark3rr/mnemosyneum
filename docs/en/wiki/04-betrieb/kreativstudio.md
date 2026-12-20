# Creative studio for your own videos

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/kreativstudio.md)

Creative studio creates three thumbnails, a vertical clip and a list of
suggested cuts on your server. Your original stays intact. The studio
never publishes your footage or automatically sends files to third parties.

## Open the studio

- **Browser or web app** – Open **Creative studio** on the dashboard (`/studio.html`).
- **Mac** – Choose **Dashboard öffnen** (open dashboard) from the app menu,
  then select **Creative studio**.
- **iPhone** – On the dashboard, tap **Services** → **Creative studio**.
- **Apple Watch** – Select **Creative studio** under **Services**. The
  studio opens on your iPhone.

Enter the **Administrator API key** and select **Open studio**. Use only
your own footage and keep third-party data out of the studio. Your server
can process **MP4, MOV, WebM and MKV** videos up to **2 hours** long.

## Upload a video up to 6 GiB

1. Select **Choose video** in the **Inbox**. On iPhone or iPad, you can
   choose a video from **Photos** or **Files**.
2. Select **Upload** to start the transfer to your inbox on the server
   (`Archive/Kreativstudio`). Keep the studio page in the foreground.
   Select **Cancel** to stop the transfer.
3. After the upload, the studio selects the video for you. You can
   **Create drafts** immediately. If `Film.mp4` already exists, the studio
   uses an available name such as `Film (2).mp4` and keeps both files.

## Copy a video up to 8 GiB using your file manager

Copy the video directly to `Archive/Kreativstudio`. Select **Copy path**
in the **Inbox** to get the folder path. Only files copied this way need
to remain unchanged for **two minutes** after copying. Select **Refresh**
if needed. The studio skips subfolders, hidden files and links.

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

If the inbox is empty, check the folder and file format. If another video
is processing, wait for it to finish. If processing fails, check the
duration and make sure the video plays, then select **Try again**.
Videos without an audio track or any long pauses have no suggested cuts.
