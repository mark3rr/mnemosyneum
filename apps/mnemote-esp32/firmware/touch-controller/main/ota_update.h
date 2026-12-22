#pragma once

#ifdef __cplusplus
extern "C" {
#endif

// Wi-Fi firmware updates (pull-based, no open port on the device).
//
// The panel periodically reads <home-assistant>/local/mnemote/version.txt
// (Home Assistant serves its config/www folder there without login). If that
// version differs from the running firmware, it downloads
// <home-assistant>/local/mnemote/mnemote.bin into the other OTA slot,
// verifies the image's own version matches, and restarts. The bootloader's
// rollback falls back to the previous firmware if the new one does not
// confirm itself (ota_update_mark_running_ok) after booting.
// See docs/en/ota.md.

// Starts the background update check (call once Wi-Fi + HA URL are known).
void ota_update_start(const char *home_assistant_base_url);

// Confirms the running firmware works; cancels a pending rollback.
void ota_update_mark_running_ok(void);

// Version string of the running firmware (from version.txt at build time).
const char *ota_update_running_version(void);

#ifdef __cplusplus
}
#endif
