#include "wifi_provisioning.h"

#include <string.h>
#include <stdlib.h>
#include <ctype.h>
#include "esp_wifi.h"
#include "esp_netif.h"
#include "esp_event.h"
#include "esp_http_server.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"

#include "device_config.h"

static const char *TAG = "wifi";

#define SETUP_AP_SSID "Mnemote-Setup"
#define STA_CONNECT_TIMEOUT_MS 8000
// A single dropped association (weak signal, brief AP hiccup) shouldn't
// throw the device straight into setup mode -- retry a few times first.
// See docs/en/troubleshooting.md "Wi-Fi connects then drops".
#define STA_MAX_CONNECT_ATTEMPTS 3

// Set from the Wi-Fi event handler; woken up by wifi_event_group.
#define WIFI_CONNECTED_BIT BIT0
#define WIFI_FAILED_BIT BIT1

static EventGroupHandle_t wifi_event_group;

static void wifi_event_handler(void *arg, esp_event_base_t event_base, int32_t event_id, void *event_data)
{
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        // event_data->reason is one of the WIFI_REASON_* codes from
        // esp_wifi_types.h. Logged as a plain number rather than decoded
        // here (many possible values); see docs/en/troubleshooting.md for
        // how to look up what a specific number means -- the two most
        // common causes for "associates, then drops a few seconds later"
        // are a wrong Wi-Fi password and a weak signal.
        wifi_event_sta_disconnected_t *disconnected = (wifi_event_sta_disconnected_t *)event_data;
        ESP_LOGW(TAG, "Wi-Fi disconnected, reason code %d", disconnected->reason);
        xEventGroupSetBits(wifi_event_group, WIFI_FAILED_BIT);
        // Also covers reconnecting after the router/AP drops out later,
        // not just the initial connection attempt -- see
        // docs/en/home-assistant.md "Error states" (Wi-Fi OFFLINE, auto
        // reconnect).
        esp_wifi_connect();
    } else if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        xEventGroupSetBits(wifi_event_group, WIFI_CONNECTED_BIT);
    }
}

// Tries the stored Wi-Fi credentials, retrying up to
// STA_MAX_CONNECT_ATTEMPTS times so a transient drop doesn't immediately
// throw the device into setup mode. Returns true once an IP address is
// obtained.
static bool try_connect_as_station(const device_config_t *config)
{
    esp_netif_create_default_wifi_sta();

    wifi_config_t wifi_config = {0};
    strlcpy((char *)wifi_config.sta.ssid, config->wifi_ssid, sizeof(wifi_config.sta.ssid));
    strlcpy((char *)wifi_config.sta.password, config->wifi_password, sizeof(wifi_config.sta.password));

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config));
    ESP_ERROR_CHECK(esp_wifi_start());

    for (int attempt = 1; attempt <= STA_MAX_CONNECT_ATTEMPTS; attempt++) {
        // Never clear CONNECTED_BIT here -- only ever set once, by a
        // GOT_IP event, and losing it would mean waiting out a full
        // timeout despite already being connected.
        if (xEventGroupGetBits(wifi_event_group) & WIFI_CONNECTED_BIT) {
            return true;
        }
        xEventGroupClearBits(wifi_event_group, WIFI_FAILED_BIT);

        EventBits_t bits = xEventGroupWaitBits(
            wifi_event_group, WIFI_CONNECTED_BIT | WIFI_FAILED_BIT,
            pdFALSE, pdFALSE, pdMS_TO_TICKS(STA_CONNECT_TIMEOUT_MS));
        if (bits & WIFI_CONNECTED_BIT) {
            return true;
        }
        ESP_LOGW(TAG, "Wi-Fi connect attempt %d/%d failed", attempt, STA_MAX_CONNECT_ATTEMPTS);
    }
    return false;
}

// --- Setup access point + configuration web page -------------------------

static const char *SETUP_PAGE_HTML =
    "<!DOCTYPE html><html><head><meta charset='utf-8'>"
    "<meta name='viewport' content='width=device-width, initial-scale=1'>"
    "<title>Mnemote Setup</title>"
    "<style>body{font-family:sans-serif;max-width:26em;margin:2em auto;padding:0 1em;background:#111;color:#eee}"
    "input{width:100%;box-sizing:border-box;margin:0.3em 0 1em;padding:0.5em;background:#222;color:#eee;border:1px solid #444}"
    "button{width:100%;padding:0.7em;background:#eee;color:#111;border:none;font-size:1em}</style>"
    "</head><body>"
    "<h1>Mnemote Setup</h1>"
    "<p>Enter your Wi-Fi and Home Assistant details. Nothing is sent anywhere except to your own device.</p>"
    "<form method='POST' action='/save'>"
    // autocapitalize/autocorrect/spellcheck are disabled on every field:
    // phone keyboards silently capitalizing or "correcting" a Wi-Fi
    // password or SSID is a common, invisible cause of failed
    // connections -- see docs/en/troubleshooting.md. The password field
    // is intentionally plain text (not type='password'): this is a
    // temporary, local-only setup page, not an account login, and being
    // able to see what you typed matters more here than masking it.
    "<label>Wi-Fi SSID</label>"
    "<input name='wifi_ssid' required autocapitalize='off' autocorrect='off' spellcheck='false'>"
    "<label>Wi-Fi Password</label>"
    "<input name='wifi_pass' autocapitalize='off' autocorrect='off' spellcheck='false'>"
    "<label>Home Assistant URL (e.g. http://192.168.1.50:8123)</label>"
    "<input name='ha_url' required autocapitalize='off' autocorrect='off' spellcheck='false'>"
    "<label>Home Assistant Long-Lived Access Token</label>"
    "<input name='ha_token' required autocapitalize='off' autocorrect='off' spellcheck='false'>"
    "<button type='submit'>Save &amp; Connect</button>"
    "</form></body></html>";

static esp_err_t setup_page_get_handler(httpd_req_t *req)
{
    httpd_resp_set_type(req, "text/html");
    return httpd_resp_send(req, SETUP_PAGE_HTML, HTTPD_RESP_USE_STRLEN);
}

// Decodes application/x-www-form-urlencoded escaping: '+' -> space,
// "%XX" -> the byte 0xXX. Browsers apply this encoding to *any* form
// field containing spaces or reserved characters (very common in Wi-Fi
// passwords and long HA tokens), so without this step, a field like
// "my pass!" would be stored as the literal, useless string
// "my+pass%21" -- this was silently corrupting saved Wi-Fi passwords.
// See docs/en/troubleshooting.md.
static void url_decode(const char *src, char *dst, size_t dst_size)
{
    size_t di = 0;
    for (size_t si = 0; src[si] != '\0' && di + 1 < dst_size; si++) {
        if (src[si] == '+') {
            dst[di++] = ' ';
        } else if (src[si] == '%' && isxdigit((unsigned char)src[si + 1]) && isxdigit((unsigned char)src[si + 2])) {
            char hex[3] = {src[si + 1], src[si + 2], '\0'};
            dst[di++] = (char)strtol(hex, NULL, 16);
            si += 2;
        } else {
            dst[di++] = src[si];
        }
    }
    dst[di] = '\0';
}

// Extracts one field from an application/x-www-form-urlencoded body,
// percent-decoded (see url_decode()).
static void extract_form_field(const char *body, const char *key, char *out, size_t out_size)
{
    char raw[600]; // must fit the largest still-encoded field (ha_token)
    if (httpd_query_key_value(body, key, raw, sizeof(raw)) != ESP_OK) {
        out[0] = '\0';
        return;
    }
    url_decode(raw, out, out_size);
}

static esp_err_t setup_page_post_handler(httpd_req_t *req)
{
    // Heap-allocated rather than a stack buffer: this handler runs on
    // the httpd worker task, which has a much smaller default stack
    // than the main/LVGL tasks. A 2KB stack buffer here, plus
    // device_config_t's ~740 bytes and extract_form_field()'s own
    // temporary buffer, was enough to overflow that stack and crash the
    // device (Stack protection fault) the first time a real, full-length
    // Wi-Fi password + HA token were submitted together -- see
    // docs/en/troubleshooting.md "Setup page crashes on submit".
    char *body = malloc(2048);
    if (body == NULL) {
        httpd_resp_send_500(req);
        return ESP_FAIL;
    }

    int received = httpd_req_recv(req, body, 2047);
    if (received <= 0) {
        free(body);
        httpd_resp_send_500(req);
        return ESP_FAIL;
    }
    body[received] = '\0';

    device_config_t *config = calloc(1, sizeof(device_config_t));
    extract_form_field(body, "wifi_ssid", config->wifi_ssid, sizeof(config->wifi_ssid));
    extract_form_field(body, "wifi_pass", config->wifi_password, sizeof(config->wifi_password));
    extract_form_field(body, "ha_url", config->home_assistant_base_url, sizeof(config->home_assistant_base_url));
    extract_form_field(body, "ha_token", config->home_assistant_token, sizeof(config->home_assistant_token));
    free(body);

    // Temporary diagnostic (never logs the password itself, only its
    // length and first/last char, to help diagnose encoding issues
    // without exposing the secret in the serial log) -- see
    // docs/en/troubleshooting.md "Wi-Fi connects then drops". Remove
    // once Wi-Fi provisioning is confirmed reliable.
    size_t pw_len = strlen(config->wifi_password);
    ESP_LOGI(TAG, "Setup form received: SSID=\"%s\" password_len=%d password_first=%c password_last=%c",
             config->wifi_ssid, (int)pw_len,
             pw_len > 0 ? config->wifi_password[0] : '?',
             pw_len > 0 ? config->wifi_password[pw_len - 1] : '?');

    device_config_save(config);
    free(config);

    httpd_resp_set_type(req, "text/html");
    httpd_resp_send(req, "<html><body style='font-family:sans-serif'>"
                          "Saved. Restarting to connect...</body></html>",
                     HTTPD_RESP_USE_STRLEN);

    ESP_LOGI(TAG, "Setup complete, restarting");
    vTaskDelay(pdMS_TO_TICKS(1000));
    esp_restart();
    return ESP_OK; // unreachable
}

static void start_setup_web_server(void)
{
    httpd_config_t server_config = HTTPD_DEFAULT_CONFIG();
    // Extra headroom on top of the stack-usage fix in
    // setup_page_post_handler() -- see the comment there.
    server_config.stack_size = 8192;
    httpd_handle_t server = NULL;
    ESP_ERROR_CHECK(httpd_start(&server, &server_config));

    httpd_uri_t root_uri = {.uri = "/", .method = HTTP_GET, .handler = setup_page_get_handler};
    httpd_uri_t save_uri = {.uri = "/save", .method = HTTP_POST, .handler = setup_page_post_handler};
    httpd_register_uri_handler(server, &root_uri);
    httpd_register_uri_handler(server, &save_uri);
}

static void start_setup_access_point(void (*on_status_change)(const char *))
{
    esp_netif_create_default_wifi_ap();

    wifi_config_t ap_config = {
        .ap = {
            .ssid_len = strlen(SETUP_AP_SSID),
            .authmode = WIFI_AUTH_OPEN,
            .max_connection = 4,
        },
    };
    strlcpy((char *)ap_config.ap.ssid, SETUP_AP_SSID, sizeof(ap_config.ap.ssid));

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &ap_config));
    ESP_ERROR_CHECK(esp_wifi_start());

    start_setup_web_server();

    ESP_LOGI(TAG, "Setup mode: connect to Wi-Fi \"%s\" and open http://192.168.4.1", SETUP_AP_SSID);
    if (on_status_change) {
        on_status_change("Setup mode:\nconnect to \"" SETUP_AP_SSID "\"\nopen http://192.168.4.1");
    }
}

void wifi_provisioning_connect(void (*on_status_change)(const char *))
{
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    wifi_event_group = xEventGroupCreate();
    esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL, NULL);
    esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, NULL, NULL);

    wifi_init_config_t wifi_init_config = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&wifi_init_config));

    device_config_t config;
    bool has_stored_config = device_config_load(&config);

    if (has_stored_config && try_connect_as_station(&config)) {
        ESP_LOGI(TAG, "WiFi connected");
        return;
    }

    ESP_LOGW(TAG, "No usable Wi-Fi credentials, entering setup mode");
    start_setup_access_point(on_status_change);

    // Setup mode only ends via esp_restart() in setup_page_post_handler(),
    // once the user submits the configuration form.
    while (true) {
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
