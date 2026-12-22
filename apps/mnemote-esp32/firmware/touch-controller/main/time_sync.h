#pragma once

#ifdef __cplusplus
extern "C" {
#endif

// Starts background SNTP time sync. Call once, after Wi-Fi is connected.
// The system clock reads as UTC until the first sync completes; the
// Home screen clock should tolerate that rather than blocking on it.
void time_sync_start(void);

#ifdef __cplusplus
}
#endif
