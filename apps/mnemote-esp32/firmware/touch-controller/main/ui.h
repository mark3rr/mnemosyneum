#pragma once

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

// Builds and shows the Home screen. Call once, after
// lvgl_port_add_disp()/lvgl_port_add_touch() have registered the display
// and touch input with LVGL.
void ui_init(void);

// Refreshes whatever the currently visible screen needs (clock, battery,
// Wi-Fi status row on Home; entity state polling on the Light screen).
// Call roughly once per second from app_main's main loop.
void ui_tick(void);

// Reflected in the status row and in a full-screen "HOME ASSISTANT /
// OFFLINE" state if a request fails -- see docs/en/home-assistant.md.
void ui_set_home_assistant_connected(bool connected);

// Deletes tiles for domains Home Assistant reports zero entities for, so
// swiping never lands on an empty "No X entities found" tile. Call once,
// after Wi-Fi is connected and ha_client_init() has run -- it makes one
// blocking HTTP request per prunable domain.
void ui_prune_empty_tiles(void);

#ifdef __cplusplus
}
#endif
