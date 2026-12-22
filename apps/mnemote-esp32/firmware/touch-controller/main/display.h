#pragma once

#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"

#ifdef __cplusplus
extern "C" {
#endif

// Panel resolution as wired on the Waveshare ESP32-C6-Touch-LCD-1.47.
// Verified against the official schematic + factory demo source,
// see docs/en/hardware.md. Portrait is rotation 0, the only orientation
// this firmware currently supports.
#define DISPLAY_WIDTH_PX  172
#define DISPLAY_HEIGHT_PX 320

// Brings up the shared SPI bus, the JD9853 display controller, and the
// LEDC-driven backlight. Must be called before touch_init(), since both
// eventually feed into the same LVGL display object.
void display_init(esp_lcd_panel_io_handle_t *io_handle, esp_lcd_panel_handle_t *panel_handle);

// brightness_percent is clamped to 0-100.
void display_set_brightness(uint8_t brightness_percent);

// Pixel count of one LVGL draw buffer (one buffer's worth of display rows).
size_t display_draw_buffer_pixels(void);

#ifdef __cplusplus
}
#endif
