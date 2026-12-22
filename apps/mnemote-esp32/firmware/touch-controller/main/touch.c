#include "touch.h"

#include "driver/i2c_master.h"
#include "esp_lcd_touch_axs5106.h"
#include "esp_log.h"
#include "display.h"

static const char *TAG = "touch";

// Pins verified against the official schematic (docs/en/hardware.md).
// This I2C bus is shared with the QMI8658 IMU (not used by this firmware
// yet), which is why bus setup lives here rather than being touch-only.
#define PIN_I2C_SDA GPIO_NUM_18
#define PIN_I2C_SCL GPIO_NUM_19
#define I2C_PORT_NUM 0

#define PIN_TOUCH_RST GPIO_NUM_20
#define PIN_TOUCH_INT GPIO_NUM_21

static i2c_master_bus_handle_t i2c_bus_init(void)
{
    i2c_master_bus_config_t bus_cfg = {
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .i2c_port = (i2c_port_num_t)I2C_PORT_NUM,
        .scl_io_num = PIN_I2C_SCL,
        .sda_io_num = PIN_I2C_SDA,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    i2c_master_bus_handle_t bus_handle;
    ESP_ERROR_CHECK(i2c_new_master_bus(&bus_cfg, &bus_handle));
    return bus_handle;
}

esp_lcd_touch_handle_t touch_init(void)
{
    i2c_master_bus_handle_t i2c_bus = i2c_bus_init();

    i2c_master_dev_handle_t i2c_dev;
    i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = ESP_LCD_TOUCH_IO_I2C_AXS5106_ADDRESS,
        .scl_speed_hz = 400000,
    };
    ESP_ERROR_CHECK(i2c_master_bus_add_device(i2c_bus, &dev_cfg, &i2c_dev));

    esp_lcd_touch_config_t touch_cfg = {
        .x_max = DISPLAY_WIDTH_PX,
        .y_max = DISPLAY_HEIGHT_PX,
        .rst_gpio_num = PIN_TOUCH_RST,
        .int_gpio_num = PIN_TOUCH_INT,
        // At the display's default portrait rotation, the touch panel's
        // X axis is mirrored relative to the display -- confirmed against
        // the official BSP (bsp_touch.c), not guessed.
        .flags = {
            .swap_xy = 0,
            .mirror_x = 1,
            .mirror_y = 0,
        },
    };

    esp_lcd_touch_handle_t touch_handle;
    ESP_ERROR_CHECK(esp_lcd_touch_new_i2c_axs5106(i2c_dev, &touch_cfg, &touch_handle));

    ESP_LOGI(TAG, "Touch initialized");
    return touch_handle;
}
