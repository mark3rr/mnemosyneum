#include "device_config.h"

#include <string.h>
#include "nvs.h"
#include "esp_log.h"

static const char *TAG = "device_config";
static const char *NVS_NAMESPACE = "mnemo_cfg";

static void read_string(nvs_handle_t handle, const char *key, char *out, size_t out_size)
{
    size_t required_size = out_size;
    esp_err_t err = nvs_get_str(handle, key, out, &required_size);
    if (err != ESP_OK) {
        out[0] = '\0';
    }
}

bool device_config_load(device_config_t *out_config)
{
    memset(out_config, 0, sizeof(*out_config));

    nvs_handle_t handle;
    esp_err_t err = nvs_open(NVS_NAMESPACE, NVS_READONLY, &handle);
    if (err != ESP_OK) {
        // Namespace doesn't exist yet -- normal on first boot.
        return false;
    }

    read_string(handle, "wifi_ssid", out_config->wifi_ssid, sizeof(out_config->wifi_ssid));
    read_string(handle, "wifi_pass", out_config->wifi_password, sizeof(out_config->wifi_password));
    read_string(handle, "ha_url", out_config->home_assistant_base_url, sizeof(out_config->home_assistant_base_url));
    read_string(handle, "ha_token", out_config->home_assistant_token, sizeof(out_config->home_assistant_token));
    nvs_close(handle);

    return out_config->wifi_ssid[0] != '\0';
}

void device_config_save(const device_config_t *config)
{
    nvs_handle_t handle;
    ESP_ERROR_CHECK(nvs_open(NVS_NAMESPACE, NVS_READWRITE, &handle));

    ESP_ERROR_CHECK(nvs_set_str(handle, "wifi_ssid", config->wifi_ssid));
    ESP_ERROR_CHECK(nvs_set_str(handle, "wifi_pass", config->wifi_password));
    ESP_ERROR_CHECK(nvs_set_str(handle, "ha_url", config->home_assistant_base_url));
    ESP_ERROR_CHECK(nvs_set_str(handle, "ha_token", config->home_assistant_token));
    ESP_ERROR_CHECK(nvs_commit(handle));
    nvs_close(handle);

    ESP_LOGI(TAG, "Configuration saved");
}
