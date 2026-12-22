#include "display.h"

#include "driver/spi_master.h"
#include "driver/ledc.h"
#include "esp_lcd_jd9853.h"
#include "esp_lcd_panel_vendor.h"
#include "esp_log.h"

static const char *TAG = "display";

// Pins verified against the official schematic (docs/en/hardware.md).
// The LCD shares SPI2_HOST with the microSD slot, differentiated by CS.
#define PIN_LCD_SCLK GPIO_NUM_1
#define PIN_LCD_MOSI GPIO_NUM_2
#define PIN_LCD_CS   GPIO_NUM_14
#define PIN_LCD_DC   GPIO_NUM_15
#define PIN_LCD_RST  GPIO_NUM_22
#define PIN_LCD_BL   GPIO_NUM_23

#define LCD_SPI_HOST SPI2_HOST
#define LCD_PIXEL_CLOCK_HZ (80 * 1000 * 1000)

// One LVGL draw buffer's worth of rows; kept small since this is a
// 172px-wide panel and we double-buffer in RAM (no PSRAM on this SoC).
#define LCD_DRAW_BUFFER_ROWS 50

#define BACKLIGHT_LEDC_TIMER   LEDC_TIMER_0
#define BACKLIGHT_LEDC_MODE    LEDC_LOW_SPEED_MODE
#define BACKLIGHT_LEDC_CHANNEL LEDC_CHANNEL_0
#define BACKLIGHT_LEDC_DUTY_RES LEDC_TIMER_10_BIT
#define BACKLIGHT_LEDC_MAX_DUTY ((1 << 10) - 1)
#define BACKLIGHT_LEDC_FREQUENCY_HZ 5000

size_t display_draw_buffer_pixels(void)
{
    return (size_t)DISPLAY_WIDTH_PX * LCD_DRAW_BUFFER_ROWS;
}

static void backlight_pwm_init(void)
{
    ledc_timer_config_t timer_cfg = {
        .speed_mode = BACKLIGHT_LEDC_MODE,
        .timer_num = BACKLIGHT_LEDC_TIMER,
        .duty_resolution = BACKLIGHT_LEDC_DUTY_RES,
        .freq_hz = BACKLIGHT_LEDC_FREQUENCY_HZ,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer_cfg));

    ledc_channel_config_t channel_cfg = {
        .speed_mode = BACKLIGHT_LEDC_MODE,
        .channel = BACKLIGHT_LEDC_CHANNEL,
        .timer_sel = BACKLIGHT_LEDC_TIMER,
        .intr_type = LEDC_INTR_DISABLE,
        .gpio_num = PIN_LCD_BL,
        .duty = 0,
        .hpoint = 0,
    };
    ESP_ERROR_CHECK(ledc_channel_config(&channel_cfg));
}

void display_set_brightness(uint8_t brightness_percent)
{
    if (brightness_percent > 100) {
        brightness_percent = 100;
    }
    uint32_t duty = (brightness_percent * BACKLIGHT_LEDC_MAX_DUTY) / 100;
    ESP_ERROR_CHECK(ledc_set_duty(BACKLIGHT_LEDC_MODE, BACKLIGHT_LEDC_CHANNEL, duty));
    ESP_ERROR_CHECK(ledc_update_duty(BACKLIGHT_LEDC_MODE, BACKLIGHT_LEDC_CHANNEL));
}

void display_init(esp_lcd_panel_io_handle_t *io_handle, esp_lcd_panel_handle_t *panel_handle)
{
    spi_bus_config_t bus_cfg = {
        .sclk_io_num = PIN_LCD_SCLK,
        .mosi_io_num = PIN_LCD_MOSI,
        .miso_io_num = -1, // display is write-only; SD card (if used) would need MISO on GPIO3
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
    };
    ESP_ERROR_CHECK(spi_bus_initialize(LCD_SPI_HOST, &bus_cfg, SPI_DMA_CH_AUTO));

    esp_lcd_panel_io_spi_config_t io_cfg = JD9853_PANEL_IO_SPI_CONFIG(PIN_LCD_CS, PIN_LCD_DC, NULL, NULL);
    io_cfg.pclk_hz = LCD_PIXEL_CLOCK_HZ;
    ESP_ERROR_CHECK(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)LCD_SPI_HOST, &io_cfg, io_handle));

    esp_lcd_panel_dev_config_t panel_cfg = {
        .reset_gpio_num = PIN_LCD_RST,
        .rgb_ele_order = LCD_RGB_ELEMENT_ORDER_RGB,
        .bits_per_pixel = 16,
    };
    ESP_ERROR_CHECK(esp_lcd_new_panel_jd9853(*io_handle, &panel_cfg, panel_handle));

    ESP_ERROR_CHECK(esp_lcd_panel_reset(*panel_handle));
    ESP_ERROR_CHECK(esp_lcd_panel_init(*panel_handle));
    ESP_ERROR_CHECK(esp_lcd_panel_invert_color(*panel_handle, true));
    ESP_ERROR_CHECK(esp_lcd_panel_mirror(*panel_handle, false, false));
    // The JD9853 panel has a 34px column offset baked into this specific
    // module at rotation 0 -- without this the image shifts sideways.
    // Confirmed against the official factory demo's init sequence.
    ESP_ERROR_CHECK(esp_lcd_panel_set_gap(*panel_handle, 34, 0));
    ESP_ERROR_CHECK(esp_lcd_panel_disp_on_off(*panel_handle, true));

    backlight_pwm_init();
    display_set_brightness(100);

    ESP_LOGI(TAG, "Display initialized");
}
