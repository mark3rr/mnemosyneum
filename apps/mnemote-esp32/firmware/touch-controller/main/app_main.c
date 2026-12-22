#include "esp_log.h"
#include "nvs_flash.h"
#include "esp_lvgl_port.h"
#include "lvgl.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "display.h"
#include "touch.h"
#include "battery.h"
#include "wifi_provisioning.h"
#include "device_config.h"
#include "time_sync.h"
#include "ha_client.h"
#include "ui.h"
#include "ota_update.h"

static const char *TAG = "mnemote";

// Requested for battery operation: dims the backlight fully off after
// this long without a touch, wakes instantly on the next touch. Kept as
// a plain backlight timeout rather than an ESP32 light/deep sleep state
// for now -- much simpler and lower-risk, and Wi-Fi/HA polling keeps
// running so the panel is instantly current when it wakes (no
// reconnect delay). See docs/en/decisions.md.
#define DISPLAY_SLEEP_TIMEOUT_MS 20000

static esp_lcd_panel_io_handle_t lcd_io_handle;
static esp_lcd_panel_handle_t lcd_panel_handle;

// Registers the display and touch controller with LVGL. This is the only
// place that needs to know about esp_lvgl_port -- everything else in the
// app talks to LVGL's normal widget API (see ui.c).
static void lvgl_display_init(esp_lcd_touch_handle_t touch_handle)
{
    const lvgl_port_cfg_t port_cfg = {
        .task_priority = 4,
        .task_stack = 1024 * 10,
        .task_affinity = -1,
        .task_max_sleep_ms = 500,
        .timer_period_ms = 5,
    };
    ESP_ERROR_CHECK(lvgl_port_init(&port_cfg));

    const lvgl_port_display_cfg_t disp_cfg = {
        .io_handle = lcd_io_handle,
        .panel_handle = lcd_panel_handle,
        .buffer_size = display_draw_buffer_pixels(),
        .double_buffer = true,
        .hres = DISPLAY_WIDTH_PX,
        .vres = DISPLAY_HEIGHT_PX,
        .monochrome = false,
        .rotation = {
            .swap_xy = false,
            .mirror_x = false,
            .mirror_y = false,
        },
        .flags = {
            .buff_dma = true,
        },
    };
    lv_display_t *display = lvgl_port_add_disp(&disp_cfg);

    const lvgl_port_touch_cfg_t touch_cfg = {
        .disp = display,
        .handle = touch_handle,
    };
    lvgl_port_add_touch(&touch_cfg);
}

void app_main(void)
{
    esp_err_t nvs_result = nvs_flash_init();
    if (nvs_result == ESP_ERR_NVS_NO_FREE_PAGES || nvs_result == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        nvs_result = nvs_flash_init();
    }
    ESP_ERROR_CHECK(nvs_result);

    display_init(&lcd_io_handle, &lcd_panel_handle);
    esp_lcd_touch_handle_t touch_handle = touch_init();
    battery_init();

    // lvgl_port_init() creates the lock used by ui_init(), so display/touch
    // registration must happen first.
    lvgl_display_init(touch_handle);
    if (lvgl_port_lock(0)) {
        ui_init();
        lvgl_port_unlock();
    }

    float voltage = battery_read_voltage();
    ESP_LOGI(TAG, "Battery: %d%% (%.2fV)", battery_voltage_to_percent(voltage), voltage);

    // Blocks until connected. If no working credentials are stored, this
    // opens the "Mnemote-Setup" access point and only returns after a
    // fresh boot with valid credentials (see wifi_provisioning.c).
    wifi_provisioning_connect(NULL);
    ESP_LOGI(TAG, "WiFi connected");

    time_sync_start();

    device_config_t config;
    device_config_load(&config);
    ha_client_init(config.home_assistant_base_url, config.home_assistant_token);
    ESP_LOGI(TAG, "Home Assistant client initialized for %s", config.home_assistant_base_url);

    if (lvgl_port_lock(0)) {
        ui_prune_empty_tiles();
        lvgl_port_unlock();
    }

    // Booted, UI up, Wi-Fi connected: this firmware works. Confirming it
    // cancels the bootloader's rollback after a Wi-Fi update (ota_update.c).
    ota_update_mark_running_ok();
    ota_update_start(config.home_assistant_base_url);

    // Main loop: drives the clock/battery/Wi-Fi status row and, when the
    // Light screen is open, polls Home Assistant for entity state. See
    // docs/en/home-assistant.md "Polling interval" for why this is a
    // simple fixed-interval poll rather than a push-based subscription.
    // Also turns the backlight off after a period of no touch input, and
    // straight back on on the next touch -- requested for battery
    // operation (unplugged from USB). lv_disp_get_inactive_time() is
    // LVGL's own "ms since the last input event on this display" timer,
    // so this needs no manual touch-event bookkeeping of its own.
    bool display_asleep = false;
    while (true) {
        if (lvgl_port_lock(0)) {
            ui_tick();

            uint32_t inactive_ms = lv_disp_get_inactive_time(NULL);
            if (!display_asleep && inactive_ms >= DISPLAY_SLEEP_TIMEOUT_MS) {
                display_set_brightness(0);
                display_asleep = true;
                ESP_LOGI(TAG, "Display sleep (%lu s inactivity)", (unsigned long)(inactive_ms / 1000));
            } else if (display_asleep && inactive_ms < DISPLAY_SLEEP_TIMEOUT_MS) {
                display_set_brightness(100);
                display_asleep = false;
                ESP_LOGI(TAG, "Display wake");
            }

            lvgl_port_unlock();
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
