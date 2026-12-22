#pragma once

#include "esp_lcd_touch.h"

#ifdef __cplusplus
extern "C" {
#endif

// Brings up the shared I2C bus and the AXS5106L touch controller.
// Must be called after display_init() is not required, but the returned
// handle is meant to be registered with LVGL alongside the display.
esp_lcd_touch_handle_t touch_init(void);

#ifdef __cplusplus
}
#endif
