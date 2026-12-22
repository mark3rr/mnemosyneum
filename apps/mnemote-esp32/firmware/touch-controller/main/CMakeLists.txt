idf_component_register(
    SRCS "app_main.c" "display.c" "touch.c" "battery.c" "device_config.c" "wifi_provisioning.c" "ha_client.c" "ui.c" "time_sync.c" "ota_update.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES "nvs_flash" "esp_wifi" "esp_netif" "esp_event" "esp_http_server" "esp_http_client" "esp_adc" "driver" "json" "esp_lcd_jd9853" "esp_lcd_touch_axs5106" "mbedtls" "app_update" "esp_https_ota" "esp_app_format"
)
