-- export-photos.applescript
--
-- Exports Apple Photos media items changed since a given time, using
-- Photos.app's own "export ... using originals" command -- the exact
-- code path behind File > Export > Unmodified Original, automated via
-- osascript instead of clicked by hand. Preserves EXIF, HEIC, video
-- streams, and Live Photo pairing because the original resource bytes
-- are never touched or re-encoded, only copied out.
--
-- Usage:
--   osascript export-photos.applescript <output_dir> <since_epoch> <manifest_path>
--
-- Writes one manifest line per exported file to <manifest_path>:
--   filename<TAB>apple_id<TAB>albums(comma-separated)<TAB>created_iso<TAB>modified_iso
--
-- Honesty note (see docs/architecture/APPLE-CONNECTOR.md, "What Was
-- Built This Sprint"): written and reasoned about against Apple's
-- published Photos.app AppleScript dictionary, but never run against
-- a real Photos library -- this sandbox has no macOS, no Photos.app,
-- no AppleScript interpreter. Treat this as a detailed starting point,
-- not verified working code. Known open questions for whoever first
-- runs this on a real Mac:
--   * Does `whose date > lastSyncDate` filter efficiently on a large
--     library, or does it walk every item?
--   * Photos.app's AppleScript dictionary exposes only `date` (not
--     separate created/modified) on a media item -- itemCreated and
--     itemModified below are therefore always equal; if Immich needs
--     a real modification date, that gap needs a different source.
--   * An item belonging to more than one album is currently recorded
--     under only the first album this script's Pass 1 loop reaches
--     (Photos.app doesn't expose a stable album order) -- multi-album
--     fidelity is a known, documented limitation, not silently lost.
--   * epochToDate/dateToISOString below assume an English system
--     locale (a well-known AppleScript date-parsing limitation, not
--     specific to this script) -- verify on a non-English Mac before
--     relying on it there.

property epochReferenceDate : date "Thursday, January 1, 1970 12:00:00 AM"

on run argv
    set outputDir to item 1 of argv
    set sinceEpoch to (item 2 of argv) as integer
    set manifestPath to item 3 of argv

    do shell script "mkdir -p " & quoted form of outputDir

    set lastSyncDate to epochToDate(sinceEpoch)
    set exportedIDs to {}
    set manifestLines to {}

    tell application "Photos"
        -- Pass 1: items inside an album (captures album membership).
        repeat with anAlbum in albums
            set albumName to name of anAlbum
            try
                set changedItems to (media items of anAlbum whose date > lastSyncDate)
            on error
                set changedItems to {}
            end try
            repeat with anItem in changedItems
                set itemID to id of anItem
                if itemID is not in exportedIDs then
                    set end of exportedIDs to itemID
                    set end of manifestLines to exportOneItem(anItem, outputDir, albumName)
                end if
            end repeat
        end repeat

        -- Pass 2: everything else changed since last sync, not in any album.
        set allChanged to (media items whose date > lastSyncDate)
        repeat with anItem in allChanged
            set itemID to id of anItem
            if itemID is not in exportedIDs then
                set end of exportedIDs to itemID
                set end of manifestLines to exportOneItem(anItem, outputDir, "")
            end if
        end repeat
    end tell

    set manifestText to ""
    repeat with aLine in manifestLines
        set manifestText to manifestText & aLine & linefeed
    end repeat
    set manifestFile to open for access (POSIX file manifestPath) with write permission
    set eof manifestFile to 0
    write manifestText to manifestFile
    close access manifestFile
end run

on exportOneItem(anItem, outputDir, albumName)
    tell application "Photos"
        set itemFilename to filename of anItem
        set itemID to id of anItem
        set itemDate to date of anItem
        export {anItem} to (POSIX file outputDir) using originals
    end tell
    set isoDate to dateToISOString(itemDate)
    return itemFilename & tab & itemID & tab & albumName & tab & isoDate & tab & isoDate
end exportOneItem

on epochToDate(unixSeconds)
    return epochReferenceDate + unixSeconds
end epochToDate

on dateToISOString(aDate)
    set deltaSeconds to (aDate - epochReferenceDate) as integer
    return (do shell script "date -u -r " & deltaSeconds & " '+%Y-%m-%dT%H:%M:%SZ'")
end dateToISOString
