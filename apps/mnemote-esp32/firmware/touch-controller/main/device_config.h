#pragma once

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Everything the device needs to connect to Wi-Fi and Home Assistant.
// Stored in NVS only -- never hardcoded, never committed to git. See
// docs/en/home-assistant.md and docs/en/installation.md.
typedef struct {
    char wifi_ssid[33];
    char wifi_password[65];
    char home_assistant_base_url[128]; // e.g. "http://192.168.1.50:8123"
    char home_assistant_token[512];    // long-lived access token (JWT)
} device_config_t;

// Loads the config from NVS. Returns false if nothing has been stored
// yet (first boot / after factory reset) -- callers should fall back to
// Wi-Fi provisioning in that case rather than treating this as an error.
bool device_config_load(device_config_t *out_config);

void device_config_save(const device_config_t *config);

#ifdef __cplusplus
}
#endif
