#include "ota_update.h"

#include <string.h>
#include <ctype.h>
#include "esp_log.h"
#include "esp_app_desc.h"
#include "esp_ota_ops.h"
#include "esp_https_ota.h"
#include "esp_http_client.h"
#include "esp_system.h"
#include "esp_lvgl_port.h"
#include "lvgl.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "ota";

#define OTA_FIRST_CHECK_DELAY_MS (60 * 1000)          // let the UI settle after boot
#define OTA_CHECK_INTERVAL_MS (6 * 60 * 60 * 1000)    // then every 6 hours
#define OTA_IDLE_BEFORE_RESTART_MS (60 * 1000)        // never restart under the user's finger
#define OTA_PATH_VERSION "/local/mnemote/version.txt"
#define OTA_PATH_IMAGE "/local/mnemote/mnemote.bin"

static char base_url[128];

const char *ota_update_running_version(void)
{
    return esp_app_get_description()->version;
}

void ota_update_mark_running_ok(void)
{
    const esp_partition_t *running = esp_ota_get_running_partition();
    esp_ota_img_states_t state;
    if (esp_ota_get_state_partition(running, &state) == ESP_OK && state == ESP_OTA_IMG_PENDING_VERIFY) {
        esp_ota_mark_app_valid_cancel_rollback();
        ESP_LOGI(TAG, "New firmware %s confirmed", ota_update_running_version());
    }
}

// Reads the advertised version (first line of version.txt). Heap buffer:
// this task's stack is small and HTTP needs its own room.
static bool fetch_advertised_version(char *out, size_t out_len)
{
    char url[192];
    snprintf(url, sizeof(url), "%s%s", base_url, OTA_PATH_VERSION);
    esp_http_client_config_t cfg = { .url = url, .timeout_ms = 5000 };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (client == NULL) return false;
    bool ok = false;
    if (esp_http_client_open(client, 0) == ESP_OK) {
        esp_http_client_fetch_headers(client);
        if (esp_http_client_get_status_code(client) == 200) {
            int n = esp_http_client_read(client, out, out_len - 1);
            if (n > 0) {
                out[n] = '\0';
                for (int i = 0; i < n; i++) {               // first line, trimmed
                    if (out[i] == '\n' || out[i] == '\r') { out[i] = '\0'; break; }
                }
                size_t len = strlen(out);
                while (len > 0 && isspace((unsigned char)out[len - 1])) out[--len] = '\0';
                ok = len > 0;
            }
        }
    }
    esp_http_client_cleanup(client);
    return ok;
}

// A version that already failed (rolled back) is not tried again, or a broken
// image would make the panel restart every few hours.
static bool version_previously_failed(const char *version)
{
    const esp_partition_t *invalid = esp_ota_get_last_invalid_partition();
    esp_app_desc_t desc;
    return invalid != NULL && esp_ota_get_partition_description(invalid, &desc) == ESP_OK &&
           strcmp(desc.version, version) == 0;
}

static void wait_until_idle(void)
{
    while (true) {
        uint32_t idle = 0;
        if (lvgl_port_lock(0)) {
            idle = lv_disp_get_inactive_time(NULL);
            lvgl_port_unlock();
        }
        if (idle >= OTA_IDLE_BEFORE_RESTART_MS) return;
        vTaskDelay(pdMS_TO_TICKS(5000));
    }
}

static void install(const char *target)
{
    char url[192];
    snprintf(url, sizeof(url), "%s%s", base_url, OTA_PATH_IMAGE);
    esp_http_client_config_t http = { .url = url, .timeout_ms = 15000, .keep_alive_enable = true };
    esp_https_ota_config_t cfg = { .http_config = &http };
    esp_https_ota_handle_t handle = NULL;
    if (esp_https_ota_begin(&cfg, &handle) != ESP_OK) {
        ESP_LOGW(TAG, "Could not start download from %s", url);
        return;
    }
    // Check the image's own version before writing it: it must be what
    // version.txt promised (protects against a stale/mismatched upload).
    esp_app_desc_t desc;
    if (esp_https_ota_get_img_desc(handle, &desc) != ESP_OK || strcmp(desc.version, target) != 0) {
        ESP_LOGW(TAG, "Image version '%s' does not match version.txt '%s' -- skipped", desc.version, target);
        esp_https_ota_abort(handle);
        return;
    }
    esp_err_t err;
    while ((err = esp_https_ota_perform(handle)) == ESP_ERR_HTTPS_OTA_IN_PROGRESS) {
    }
    if (err != ESP_OK || !esp_https_ota_is_complete_data_received(handle)) {
        ESP_LOGW(TAG, "Download failed (%s)", esp_err_to_name(err));
        esp_https_ota_abort(handle);
        return;
    }
    if (esp_https_ota_finish(handle) != ESP_OK) {
        ESP_LOGW(TAG, "Image rejected (validation failed)");
        return;
    }
    ESP_LOGI(TAG, "Firmware %s installed; restarting when idle", target);
    wait_until_idle();
    esp_restart();
}

static void ota_task(void *arg)
{
    vTaskDelay(pdMS_TO_TICKS(OTA_FIRST_CHECK_DELAY_MS));
    while (true) {
        char advertised[32];
        if (fetch_advertised_version(advertised, sizeof(advertised))) {
            const char *running = ota_update_running_version();
            if (strcmp(advertised, running) == 0) {
                ESP_LOGI(TAG, "Up to date (%s)", running);
            } else if (version_previously_failed(advertised)) {
                ESP_LOGW(TAG, "Version %s was rolled back before -- not retrying", advertised);
            } else {
                ESP_LOGI(TAG, "Update available: %s -> %s", running, advertised);
                install(advertised);
            }
        }
        vTaskDelay(pdMS_TO_TICKS(OTA_CHECK_INTERVAL_MS));
    }
}

void ota_update_start(const char *home_assistant_base_url)
{
    if (home_assistant_base_url == NULL || home_assistant_base_url[0] == '\0') return;
    strlcpy(base_url, home_assistant_base_url, sizeof(base_url));
    size_t len = strlen(base_url);
    if (len > 0 && base_url[len - 1] == '/') base_url[len - 1] = '\0';
    ESP_LOGI(TAG, "Running firmware %s; updates from %s/local/mnemote/", ota_update_running_version(), base_url);
    xTaskCreate(ota_task, "ota", 6144, NULL, 3, NULL);
}
