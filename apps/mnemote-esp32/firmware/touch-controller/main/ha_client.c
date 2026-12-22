#include "ha_client.h"

#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "esp_http_client.h"
#include "esp_crt_bundle.h"
#include "esp_log.h"

static const char *TAG = "ha_client";

// LVGL's built-in Montserrat fonts only include Basic Latin plus a
// handful of individually-added extras (the degree sign, used
// elsewhere for temperatures) -- not the broader Latin-1 Supplement
// block, so German umlauts from Home Assistant entity names rendered as
// missing-glyph boxes. Transliterating to their common ASCII spelling
// (ae/oe/ue/ss) is a pragmatic fix; a custom-built LVGL font with full
// Latin-1 coverage would be the "correct" fix but is more than this v1
// panel's UI needs -- see docs/en/troubleshooting.md "German umlauts
// render as boxes".
//
// Every German umlaut/eszett is exactly 2 UTF-8 bytes (0xC3 0x9F/0x84/
// .../0xBC) and every replacement below is also exactly 2 ASCII bytes,
// so this can replace in place without resizing the buffer.
static void transliterate_german_umlauts(char *text)
{
    for (size_t i = 0; text[i] != '\0' && text[i + 1] != '\0'; i++) {
        if ((unsigned char)text[i] != 0xC3) {
            continue;
        }
        switch ((unsigned char)text[i + 1]) {
            case 0xA4: text[i] = 'a'; text[i + 1] = 'e'; break; // ä
            case 0xB6: text[i] = 'o'; text[i + 1] = 'e'; break; // ö
            case 0xBC: text[i] = 'u'; text[i + 1] = 'e'; break; // ü
            case 0x84: text[i] = 'A'; text[i + 1] = 'e'; break; // Ä
            case 0x96: text[i] = 'O'; text[i + 1] = 'e'; break; // Ö
            case 0x9C: text[i] = 'U'; text[i + 1] = 'e'; break; // Ü
            case 0x9F: text[i] = 's'; text[i + 1] = 's'; break; // ß
            default: continue;
        }
        i++; // skip the second byte we just consumed
    }
}

// Response bodies for single-entity states are small in practice, but
// media_player/climate entities can carry a fair number of attributes.
// This is a pragmatic cap, not a protocol limit -- see docs/en/home-assistant.md.
#define HTTP_RESPONSE_BUFFER_SIZE 4096
// Kept short deliberately: these calls run on the LVGL task and block
// its rendering/touch pipeline for the duration -- see ui.c
// "tile_refresh_pending". A shorter timeout means a stuck/unreachable
// Home Assistant is felt as a brief hiccup rather than a multi-second
// freeze.
#define HTTP_TIMEOUT_MS 3000

static char base_url[128];
static char auth_header[600]; // "Bearer <token>"
static bool last_request_ok;

typedef struct {
    char *buffer;
    size_t buffer_size;
    size_t written;
} response_accumulator_t;

static esp_err_t http_event_handler(esp_http_client_event_t *evt)
{
    if (evt->event_id != HTTP_EVENT_ON_DATA) {
        return ESP_OK;
    }
    response_accumulator_t *acc = (response_accumulator_t *)evt->user_data;
    size_t space_left = acc->buffer_size - acc->written - 1; // keep room for '\0'
    size_t to_copy = evt->data_len < (int)space_left ? (size_t)evt->data_len : space_left;
    if (to_copy > 0) {
        memcpy(acc->buffer + acc->written, evt->data, to_copy);
        acc->written += to_copy;
        acc->buffer[acc->written] = '\0';
    }
    return ESP_OK;
}

void ha_client_init(const char *ha_base_url, const char *access_token)
{
    strlcpy(base_url, ha_base_url, sizeof(base_url));
    snprintf(auth_header, sizeof(auth_header), "Bearer %s", access_token);
}

// Guards against calling any request function before ha_client_init()
// has run: an empty base_url produces a malformed URL like
// "/api/template", which made esp_http_client_init() return NULL and
// crashed the next call (esp_http_client_set_post_field on a NULL
// handle) the first time this happened -- see
// docs/en/troubleshooting.md "Weather widget crashes on boot". Belt and
// braces alongside fixing the actual premature call site.
static bool is_configured(void)
{
    return base_url[0] != '\0';
}

static esp_http_client_handle_t open_request(const char *url, esp_http_client_method_t method, response_accumulator_t *acc)
{
    esp_http_client_config_t config = {
        .url = url,
        .method = method,
        .timeout_ms = HTTP_TIMEOUT_MS,
        .event_handler = http_event_handler,
        .user_data = acc,
        .crt_bundle_attach = esp_crt_bundle_attach, // only used if url is https://
    };
    esp_http_client_handle_t client = esp_http_client_init(&config);
    esp_http_client_set_header(client, "Authorization", auth_header);
    esp_http_client_set_header(client, "Content-Type", "application/json");
    return client;
}

bool ha_client_get_state(const char *entity_id, cJSON **out_json)
{
    if (!is_configured()) {
        last_request_ok = false;
        return false;
    }

    char url[256]; // base_url(128) + path + long entity_id must fit, see HA_ENTITY_ID_MAX_LEN
    snprintf(url, sizeof(url), "%s/api/states/%s", base_url, entity_id);

    // Heap-allocated, not a stack buffer: this is called from several
    // contexts with very different stack budgets (LVGL task, ~10KB; the
    // main/app_main task, only a few KB by default) -- a 4KB local
    // buffer here overflowed the smaller one. See
    // docs/en/troubleshooting.md "Entity tiles crash on load".
    char *response = malloc(HTTP_RESPONSE_BUFFER_SIZE);
    if (response == NULL) {
        ESP_LOGE(TAG, "Out of memory for response buffer");
        return false;
    }
    response_accumulator_t acc = {.buffer = response, .buffer_size = HTTP_RESPONSE_BUFFER_SIZE, .written = 0};
    response[0] = '\0';

    esp_http_client_handle_t client = open_request(url, HTTP_METHOD_GET, &acc);
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);

    last_request_ok = (err == ESP_OK && status >= 200 && status < 300);
    if (!last_request_ok) {
        ESP_LOGW(TAG, "GET %s failed (err=%d, status=%d)", entity_id, err, status);
        free(response);
        return false;
    }

    *out_json = cJSON_Parse(response);
    free(response);
    if (*out_json == NULL) {
        ESP_LOGW(TAG, "GET %s returned invalid JSON", entity_id);
        last_request_ok = false;
        return false;
    }
    return true;
}

bool ha_client_call_service(const char *domain, const char *service, const char *entity_id, cJSON *extra_fields)
{
    if (!is_configured()) {
        last_request_ok = false;
        if (extra_fields != NULL) {
            cJSON_Delete(extra_fields); // ownership contract: always consumed, even on early return
        }
        return false;
    }

    char url[256]; // base_url(128) + path + long entity_id must fit, see HA_ENTITY_ID_MAX_LEN
    snprintf(url, sizeof(url), "%s/api/services/%s/%s", base_url, domain, service);

    cJSON *body = extra_fields != NULL ? extra_fields : cJSON_CreateObject();
    cJSON_AddStringToObject(body, "entity_id", entity_id);
    char *body_str = cJSON_PrintUnformatted(body);
    cJSON_Delete(body);

    // Heap-allocated -- see the comment in ha_client_get_state().
    char *response = malloc(HTTP_RESPONSE_BUFFER_SIZE);
    if (response == NULL) {
        ESP_LOGE(TAG, "Out of memory for response buffer");
        free(body_str);
        return false;
    }
    response_accumulator_t acc = {.buffer = response, .buffer_size = HTTP_RESPONSE_BUFFER_SIZE, .written = 0};
    response[0] = '\0';

    esp_http_client_handle_t client = open_request(url, HTTP_METHOD_POST, &acc);
    esp_http_client_set_post_field(client, body_str, strlen(body_str));
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);
    free(body_str);
    free(response);

    last_request_ok = (err == ESP_OK && status >= 200 && status < 300);
    if (!last_request_ok) {
        ESP_LOGW(TAG, "POST %s/%s for %s failed (err=%d, status=%d)", domain, service, entity_id, err, status);
    }
    return last_request_ok;
}

bool ha_client_is_reachable(void)
{
    return last_request_ok;
}

// Template response buffer: entity discovery is infrequent (only when a
// domain screen is opened) but can be a few KB even after the [:60]
// slice below, so this is heap-allocated per call rather than put on
// the caller's stack (which is shared with the whole LVGL task).
#define TEMPLATE_RESPONSE_BUFFER_SIZE 8192
#define MAX_ENTITIES_PER_TEMPLATE_QUERY 60

// Shared by ha_client_list_domain_entities() and
// ha_client_list_climate_sensors(): posts a pre-built Jinja template to
// /api/template and parses the "entity_id|name" lines it returns.
static size_t run_entity_list_template(const char *template_body, ha_entity_ref_t *out_entities, size_t max_entities)
{
    if (!is_configured()) {
        last_request_ok = false;
        return 0;
    }

    char url[256]; // base_url(128) + path + long entity_id must fit, see HA_ENTITY_ID_MAX_LEN
    snprintf(url, sizeof(url), "%s/api/template", base_url);

    cJSON *request = cJSON_CreateObject();
    cJSON_AddStringToObject(request, "template", template_body);
    char *request_str = cJSON_PrintUnformatted(request);
    cJSON_Delete(request);

    char *response = malloc(TEMPLATE_RESPONSE_BUFFER_SIZE);
    if (response == NULL) {
        ESP_LOGE(TAG, "Out of memory for template response buffer");
        free(request_str);
        return 0;
    }
    response_accumulator_t acc = {.buffer = response, .buffer_size = TEMPLATE_RESPONSE_BUFFER_SIZE, .written = 0};
    response[0] = '\0';

    esp_http_client_handle_t client = open_request(url, HTTP_METHOD_POST, &acc);
    esp_http_client_set_post_field(client, request_str, strlen(request_str));
    esp_err_t err = esp_http_client_perform(client);
    int status = esp_http_client_get_status_code(client);
    esp_http_client_cleanup(client);
    free(request_str);

    last_request_ok = (err == ESP_OK && status >= 200 && status < 300);
    if (!last_request_ok) {
        ESP_LOGW(TAG, "Template query failed (err=%d, status=%d): %s", err, status, template_body);
        free(response);
        return 0;
    }

    size_t count = 0;
    char *line = strtok(response, "\n");
    while (line != NULL && count < max_entities) {
        char *separator = strchr(line, '|');
        if (separator != NULL) {
            *separator = '\0';
            const char *entity_id = line;
            const char *name = separator + 1;
            strlcpy(out_entities[count].entity_id, entity_id, sizeof(out_entities[count].entity_id));
            strlcpy(out_entities[count].friendly_name, name, sizeof(out_entities[count].friendly_name));
            transliterate_german_umlauts(out_entities[count].friendly_name);
            count++;
        }
        line = strtok(NULL, "\n");
    }

    free(response);
    return count;
}

size_t ha_client_list_domain_entities(const char *domain, ha_entity_ref_t *out_entities, size_t max_entities)
{
    // "| list" converts Home Assistant's states.<domain> proxy object
    // into a plain Python list before slicing -- the proxy itself
    // doesn't support "[:N]" and rendering raised an error, which Home
    // Assistant reports as HTTP 400. The list conversion + slice caps
    // the response size even for domains with many entities (e.g.
    // "sensor" on a large install). "name" is Home Assistant's computed
    // friendly name (falls back to entity_id-derived name if none set).
    char template_body[256];
    snprintf(template_body, sizeof(template_body),
              "{%% for s in (states.%s | list)[:%d] %%}{{ s.entity_id }}|{{ s.name }}\n{%% endfor %%}",
              domain, MAX_ENTITIES_PER_TEMPLATE_QUERY);
    return run_entity_list_template(template_body, out_entities, max_entities);
}

// Entity_id substrings excluded from the Temp/Humidity tile even though
// they match device_class temperature/humidity: equipment like solar
// inverters and batteries commonly expose a device_class=temperature
// sensor for their own internal thermal monitoring, which isn't "room
// climate" and just adds noise -- found via direct user feedback
// ("mixed with inverter data"). This is a pragmatic heuristic, not a
// generalizable solution -- see docs/en/troubleshooting.md "Temp/Humidity
// tile mixed in unrelated equipment sensors".
static const char *CLIMATE_SENSOR_EXCLUDE_KEYWORDS[] = {
    "inverter", "wechselrichter", "solar", "batter", "akku",
};

static bool entity_id_is_excluded_from_climate_sensors(const char *entity_id)
{
    for (size_t i = 0; i < sizeof(CLIMATE_SENSOR_EXCLUDE_KEYWORDS) / sizeof(CLIMATE_SENSOR_EXCLUDE_KEYWORDS[0]); i++) {
        if (strstr(entity_id, CLIMATE_SENSOR_EXCLUDE_KEYWORDS[i]) != NULL) {
            return true;
        }
    }
    return false;
}

size_t ha_client_list_climate_sensors(ha_entity_ref_t *out_entities, size_t max_entities)
{
    // selectattr('attributes.device_class', 'in', [...]) is Home
    // Assistant's own way of tagging what a sensor actually measures --
    // filtering on it server-side turns an unfiltered (and typically
    // huge/noisy) sensor.* dump into a small, genuinely useful list.
    // "| default('')" on unit_of_measurement matters: a handful of
    // temperature/humidity sensors don't report a unit at all, and
    // without the default, Jinja renders the literal text "None" right
    // into the value (e.g. "45.2None") -- found via direct user
    // feedback ("displayed unreadably").
    // Second "|" (name vs. value) is intentional: run_entity_list_template()
    // only splits on the *first* "|" (entity_id vs. everything else), so
    // friendly_name ends up as "name|value" -- ui.c's
    // populate_climate_sensors_tile() splits that itself to show the
    // location name and the reading as two separately styled lines
    // instead of one flat "name: value" string.
    static const char *TEMPLATE =
        "{% for s in (states.sensor | selectattr('attributes.device_class', 'in', ['temperature', 'humidity']) | list)[:40] %}"
        "{{ s.entity_id }}|{{ s.name }}|{{ s.state }}{{ s.attributes.unit_of_measurement | default('') }}\n"
        "{% endfor %}";

    // Over-fetch (40) then filter+truncate to max_entities client-side,
    // since the exclude-keyword filter can't easily live in the Jinja
    // template without risking another template-syntax bug like the
    // states.domain[:N] slice issue -- see decisions.md. Heap-allocated,
    // not a stack array: 40 * sizeof(ha_entity_ref_t) is ~6KB, and this
    // runs on the same small task stack that has already overflowed
    // once from exactly this class of buffer -- see
    // docs/en/troubleshooting.md "Entity tiles crash on load".
    ha_entity_ref_t *raw = malloc(sizeof(ha_entity_ref_t) * 40);
    if (raw == NULL) {
        ESP_LOGE(TAG, "Out of memory for climate sensor scratch buffer");
        return 0;
    }
    size_t raw_count = run_entity_list_template(TEMPLATE, raw, 40);

    size_t count = 0;
    for (size_t i = 0; i < raw_count && count < max_entities; i++) {
        if (!entity_id_is_excluded_from_climate_sensors(raw[i].entity_id)) {
            out_entities[count++] = raw[i];
        }
    }
    free(raw);
    return count;
}
