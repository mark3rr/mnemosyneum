#include "ui.h"
#include "ota_update.h"

#include <time.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "lvgl.h"
#include "esp_wifi.h"
#include "esp_log.h"

#include "battery.h"
#include "ha_client.h"

static const char *TAG = "ui";

// Design system: black background, white text, minimal grayscale, with
// one warm accent color used sparingly (tile titles, active/checked
// state, temperature readouts) -- see docs/en/ui.md. Still no
// color-coded tiles and no icon images (LVGL's built-in symbol font
// covers Wi-Fi/battery, so no image assets needed).
//
// Navigation: a single horizontally swipeable LVGL tileview (matching
// the official Waveshare demo's UX), not a scrolling menu of buttons --
// each domain is one tile, swiped left/right like the factory demo.
// Every domain tile discovers its entities live from Home Assistant
// (ha_client_list_domain_entities) instead of a hardcoded list, so
// *any* light/switch/scene/etc. the user has in Home Assistant shows up
// automatically -- see docs/en/decisions.md "Entity discovery".
#define UI_MAX_ENTITY_ROWS 30
// Mnemosyneum palette (same tokens as the dashboard's :root): deep navy
// background, slightly lighter panels with a quiet border, violet for
// anything you can touch, cyan for read-only readings.
#define UI_BG_COLOR_HEX 0x000000      // pure black: this LCD renders even very dark navy as bright blue
#define UI_PANEL_COLOR_HEX 0x000000   // panels black too; the border carries the shape
#define UI_LINE_COLOR_HEX 0x6A6A80    // neutral grey border (no blue tint, see above)
#define UI_FG_COLOR_HEX 0xFFFFFF      // primary text: full white for legibility
#define UI_MUTED_COLOR_HEX 0xC9D3F2   // --muted (light variant): hints
#define UI_ACCENT_COLOR_HEX 0xC8B4FF  // --violet, brightened: controls (tile titles, "on" state, sliders, climate target temp)
#define UI_ACCENT_COLOR2_HEX 0x7FEEFF // --cyan, brightened: read-only readings (Temp/Humidity tile values)
#define UI_ACCENT_DIM_COLOR_HEX UI_LINE_COLOR_HEX // row/card borders
#define UI_RADIUS 8                   // rounded panels, like the dashboard cards

// Ordered to match the original brief's Home/Light/TV/Scenes/Climate
// shape first, then the domains added afterward, with More last.
// No "Sensors" tile: an unfiltered list of every sensor.* entity in a
// real Home Assistant install is typically dozens of auto-generated
// diagnostic values, not a curated, useful screen -- removed after
// direct user feedback that it felt "overloaded". Tiles for domains
// with zero entities are pruned at runtime once Home Assistant is
// reachable -- see ui_prune_empty_tiles().
typedef enum {
    TILE_HOME = 0,
    TILE_LIGHT,
    TILE_MEDIA,
    TILE_SCENES,
    TILE_CLIMATE,
    TILE_CLIMATE_SENSORS, // temperature/humidity sensor.* entities, device_class-filtered
    TILE_SWITCH,
    TILE_COVER,
    TILE_HUMIDIFIER,
    TILE_MORE,
    TILE_COUNT,
} tile_index_t;

// LV_SYMBOL_TINT (a water-drop glyph) is LVGL's built-in icon closest to
// "humidity"; there's no thermometer glyph in LVGL's default symbol set,
// so Climate keeps a plain (short) text title. "Temp / Humidity" was
// long enough to clip against the 172px screen width -- shortened
// alongside adding the icon, per direct user feedback ("words get cut
// off").
static const char *TILE_TITLES[TILE_COUNT] = {
    "Home", "Light", "Media / TV", "Scenes", "Climate", LV_SYMBOL_TINT " Sensors", "Switch", "Cover", "Humidifier", "More",
};

// Domains that get pruned (tile deleted) if Home Assistant reports zero
// entities for them -- Home and More always stay since they're not
// entity-list tiles. TILE_CLIMATE_SENSORS uses a filtered query
// (ha_client_list_climate_sensors), not a plain domain string, so it's
// NULL here and handled as a special case in ui_prune_empty_tiles().
static const char *PRUNABLE_TILE_DOMAINS[TILE_COUNT] = {
    NULL, "light", "media_player", "scene", "climate", NULL, "switch", "cover", "humidifier", NULL,
};

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    lv_obj_t *switch_obj;
    lv_obj_t *slider_obj; // NULL until we learn the entity supports brightness
} toggle_row_t;

static lv_obj_t *home_screen; // the tileview itself, used as the LVGL "screen"
static lv_obj_t *tile_content[TILE_COUNT]; // scrollable content area within each tile
static lv_obj_t *tile_objects[TILE_COUNT]; // the tile itself (parent of tile_content[i]); NULL once pruned
static int tile_col_ids[TILE_COUNT]; // sequential column position actually assigned (pruning removes gaps)
static int last_col_id; // column id of the last built tile, for wrap-around swiping
static tile_index_t active_tile = TILE_HOME;
static int active_col_id;

// Wraps swiping past the last tile back to Home. First attempt used
// LV_EVENT_GESTURE to detect the edge-swipe directly, on the assumption
// it fires alongside the tileview's own scroll handling -- it didn't
// fire at all in practice (a scrollable widget like tileview consumes
// the drag as scrolling, not as a standalone "gesture"). This uses the
// tileview's own, already-proven snap mechanism instead: one extra,
// invisible "sentinel" tile sits right after the last real tile: landing
// on it (a normal, working swipe, since it's a real tile) immediately
// (no animation) redirects to Home, so the sentinel itself is never
// visible to the user. See docs/en/troubleshooting.md "Wrap-around
// swiping does nothing".
//
// Only wraps forward (last tile -> Home); LVGL tile column ids are
// non-negative, so a symmetric "before Home" sentinel isn't possible the
// same way -- swiping right from Home just stops there, same as before.
static lv_obj_t *wrap_sentinel_tile;

static lv_obj_t *home_time_label;
static lv_obj_t *home_date_label;
static lv_obj_t *home_wifi_label;
static lv_obj_t *home_battery_label;
static lv_obj_t *home_ha_status_label;
static lv_obj_t *home_weather_label;

static lv_obj_t *detail_screen; // temporary overlay (media detail), NULL if none

static char active_toggle_domain[16];
static toggle_row_t toggle_rows[UI_MAX_ENTITY_ROWS];
static size_t toggle_row_count;

// Shared scratch buffer for entity discovery results, allocated once in
// ui_init(). Only one tile is ever being populated at a time, so a
// single reused heap buffer is simpler than six separate mallocs -- and
// crucially, NOT a ~2.6KB stack-local array: tile population runs from
// ui_tick() on the main/app_main task, whose default stack is much
// smaller than the LVGL task's, and a stack array that size overflowed
// it. See docs/en/troubleshooting.md "Entity tiles crash on load".
static ha_entity_ref_t *shared_entity_buffer;

static bool home_assistant_connected = true;

// Weather changes slowly -- refreshed on this cadence rather than every
// tick, and independent of which tile is currently visible so it's
// ready by the time the user swipes back to Home. Also force-reset to 0
// (fetch on the very next tick) whenever Home becomes visible again
// with an empty label -- see tileview_value_changed_cb().
#define WEATHER_REFRESH_INTERVAL_TICKS 300 // ~5 minutes at 1 tick/second
static uint32_t weather_refresh_countdown;

// --- shared style helpers -------------------------------------------------

static void style_screen_black(lv_obj_t *screen)
{
    lv_obj_set_style_bg_color(screen, lv_color_hex(UI_BG_COLOR_HEX), 0);
    lv_obj_set_style_text_color(screen, lv_color_hex(UI_FG_COLOR_HEX), 0);
}

static lv_obj_t *create_label(lv_obj_t *parent, const char *text)
{
    lv_obj_t *label = lv_label_create(parent);
    lv_label_set_text(label, text);
    lv_obj_set_style_text_color(label, lv_color_hex(UI_FG_COLOR_HEX), 0);
    return label;
}

static lv_obj_t *create_outlined_button(lv_obj_t *parent, lv_event_cb_t event_cb, void *user_data)
{
    lv_obj_t *btn = lv_btn_create(parent);
    lv_obj_set_style_bg_color(btn, lv_color_hex(UI_PANEL_COLOR_HEX), 0);
    lv_obj_set_style_border_color(btn, lv_color_hex(UI_ACCENT_COLOR_HEX), 0);
    lv_obj_set_style_border_width(btn, 1, 0);
    lv_obj_set_style_radius(btn, UI_RADIUS, 0);
    lv_obj_set_style_border_color(btn, lv_color_hex(UI_FG_COLOR_HEX), LV_STATE_PRESSED);
    lv_obj_set_style_bg_color(btn, lv_color_hex(UI_ACCENT_COLOR_HEX), LV_STATE_PRESSED);
    lv_obj_set_style_bg_opa(btn, LV_OPA_30, LV_STATE_PRESSED);
    if (event_cb != NULL) {
        lv_obj_add_event_cb(btn, event_cb, LV_EVENT_CLICKED, user_data);
    }
    return btn;
}

// Label for a full-width list button (scenes, media players, sources, apps):
// long names wrap onto a second line, centered, instead of being clipped at
// both edges. The button grows to fit (min 40 px keeps a comfortable target).
static lv_obj_t *create_list_button_label(lv_obj_t *btn, const char *text)
{
    lv_obj_set_height(btn, LV_SIZE_CONTENT);
    lv_obj_set_style_min_height(btn, 40, 0);
    lv_obj_set_style_pad_ver(btn, 8, 0);
    lv_obj_set_style_pad_hor(btn, 8, 0);
    lv_obj_t *label = create_label(btn, text);
    lv_obj_set_width(label, LV_PCT(100));
    lv_label_set_long_mode(label, LV_LABEL_LONG_WRAP);
    lv_obj_set_style_text_align(label, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_center(label);
    return label;
}

// LVGL calls LV_EVENT_DELETE callbacks as normal event handlers (passing
// the lv_event_t*, not the raw user_data pointer) -- casting free()
// directly to lv_event_cb_t would free the wrong address, so this thin
// wrapper unpacks user_data first.
static void free_event_user_data(lv_event_t *e)
{
    free(lv_event_get_user_data(e));
}

static void show_no_entities_message(lv_obj_t *content, const char *domain)
{
    char text[64];
    snprintf(text, sizeof(text), "No %s entities found\nin Home Assistant.", domain);
    lv_obj_t *label = create_label(content, text);
    lv_obj_set_style_text_align(label, LV_TEXT_ALIGN_CENTER, 0);
}

// --- Detail overlay (only used by Media/TV, which needs a second level
// of navigation into one entity's controls) ----------------------------

static void close_detail_screen(lv_event_t *e)
{
    (void)e;
    lv_scr_load(home_screen);
    if (detail_screen != NULL) {
        lv_obj_del(detail_screen);
        detail_screen = NULL;
    }
}

static lv_obj_t *open_detail_screen(const char *title)
{
    detail_screen = lv_obj_create(NULL);
    style_screen_black(detail_screen);
    lv_obj_set_flex_flow(detail_screen, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_all(detail_screen, 8, 0);
    lv_obj_set_style_pad_row(detail_screen, 6, 0);

    lv_obj_t *header = lv_obj_create(detail_screen);
    lv_obj_remove_style_all(header);
    lv_obj_set_size(header, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_flex_flow(header, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(header, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_t *back_btn = create_outlined_button(header, close_detail_screen, NULL);
    create_label(back_btn, LV_SYMBOL_LEFT " Back");
    create_label(header, title);

    lv_obj_t *content = lv_obj_create(detail_screen);
    lv_obj_remove_style_all(content);
    lv_obj_set_size(content, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_flex_grow(content, 1);
    lv_obj_set_flex_flow(content, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(content, 6, 0);
    lv_obj_set_scroll_dir(content, LV_DIR_VER);

    lv_scr_load(detail_screen);
    return content;
}

// --- Home tile (status row) -------------------------------------------------

static void update_clock_labels(void)
{
    time_t now = time(NULL);
    struct tm local_time;
    localtime_r(&now, &local_time);

    char time_text[16];
    strftime(time_text, sizeof(time_text), "%H:%M", &local_time);
    lv_label_set_text(home_time_label, time_text);

    char date_text[32];
    strftime(date_text, sizeof(date_text), "%a, %d %b", &local_time);
    lv_label_set_text(home_date_label, date_text);
}

static void update_wifi_label(void)
{
    wifi_ap_record_t ap_info;
    if (esp_wifi_sta_get_ap_info(&ap_info) == ESP_OK) {
        lv_label_set_text(home_wifi_label, LV_SYMBOL_WIFI);
    } else {
        lv_label_set_text(home_wifi_label, LV_SYMBOL_WIFI " " LV_SYMBOL_CLOSE);
    }
}

static void update_battery_label(void)
{
    float voltage = battery_read_voltage();
    uint8_t percent = battery_voltage_to_percent(voltage);

    const char *symbol;
    if (percent >= 90) symbol = LV_SYMBOL_BATTERY_FULL;
    else if (percent >= 60) symbol = LV_SYMBOL_BATTERY_3;
    else if (percent >= 40) symbol = LV_SYMBOL_BATTERY_2;
    else if (percent >= 15) symbol = LV_SYMBOL_BATTERY_1;
    else symbol = LV_SYMBOL_BATTERY_EMPTY;

    char text[16];
    snprintf(text, sizeof(text), "%s %d%%", symbol, percent);
    lv_label_set_text(home_battery_label, text);
}

static void update_ha_status_label(void)
{
    lv_label_set_text(home_ha_status_label, home_assistant_connected ? "" : "Home Assistant offline");
    lv_obj_set_style_text_color(home_ha_status_label, lv_color_hex(0xFF879B) /* --crit */, 0);
}

// Home Assistant weather entities report one of a fixed set of
// condition strings (see the weather integration docs); this maps them
// to short, capitalized display text since LVGL has no weather icon
// glyphs built in and adding custom icon images is more than this v1
// panel needs.
static const char *weather_condition_display_text(const char *condition)
{
    if (strcmp(condition, "clear-night") == 0) return "Clear";
    if (strcmp(condition, "cloudy") == 0) return "Cloudy";
    if (strcmp(condition, "fog") == 0) return "Fog";
    if (strcmp(condition, "hail") == 0) return "Hail";
    if (strcmp(condition, "lightning") == 0) return "Lightning";
    if (strcmp(condition, "lightning-rainy") == 0) return "Thunderstorm";
    if (strcmp(condition, "partlycloudy") == 0) return "Partly cloudy";
    if (strcmp(condition, "pouring") == 0) return "Pouring";
    if (strcmp(condition, "rainy") == 0) return "Rainy";
    if (strcmp(condition, "snowy") == 0) return "Snowy";
    if (strcmp(condition, "snowy-rainy") == 0) return "Snow/rain";
    if (strcmp(condition, "sunny") == 0) return "Sunny";
    if (strcmp(condition, "windy") == 0) return "Windy";
    if (strcmp(condition, "windy-variant") == 0) return "Windy";
    if (strcmp(condition, "exceptional") == 0) return "Exceptional";
    return condition; // unrecognized -- show whatever HA sent verbatim
}

// Fetches the first weather.* entity (most Home Assistant installs have
// exactly one) and shows its condition + temperature on the Home tile.
// Not polled every second like entity tiles -- weather changes slowly,
// see ui_tick()'s periodic-refresh counter.
static void update_weather_label(void)
{
    ha_entity_ref_t weather_entity;
    size_t found = ha_client_list_domain_entities("weather", &weather_entity, 1);
    if (found == 0) {
        // Temporary diagnostic: distinguishes "no weather.* entity in
        // Home Assistant" from "the request itself failed" (network/
        // reachability), since both silently leave the label blank
        // otherwise -- see docs/en/troubleshooting.md "Weather widget
        // stays blank".
        ESP_LOGW(TAG, "No weather entity found (reachable=%d)", ha_client_is_reachable());
        lv_label_set_text(home_weather_label, "");
        return;
    }
    ESP_LOGI(TAG, "Weather entity: %s", weather_entity.entity_id);

    cJSON *state_json = NULL;
    if (!ha_client_get_state(weather_entity.entity_id, &state_json)) {
        ESP_LOGW(TAG, "Weather state fetch failed for %s", weather_entity.entity_id);
        ui_set_home_assistant_connected(false);
        return;
    }
    ui_set_home_assistant_connected(true);

    const cJSON *state = cJSON_GetObjectItem(state_json, "state");
    const cJSON *attributes = cJSON_GetObjectItem(state_json, "attributes");
    const cJSON *temperature = attributes ? cJSON_GetObjectItem(attributes, "temperature") : NULL;

    char text[48];
    if (cJSON_IsString(state) && cJSON_IsNumber(temperature)) {
        // Plain ", " rather than a middle-dot separator: LVGL's default
        // Montserrat glyph subset includes the degree sign (used
        // elsewhere, e.g. Climate) but not U+00B7, which rendered as a
        // missing-glyph box -- see docs/en/troubleshooting.md.
        snprintf(text, sizeof(text), "%s, %.0f\xC2\xB0",
                 weather_condition_display_text(state->valuestring), temperature->valuedouble);
    } else {
        ESP_LOGW(TAG, "Weather entity %s missing state/temperature attribute", weather_entity.entity_id);
        text[0] = '\0';
    }
    lv_label_set_text(home_weather_label, text);
    cJSON_Delete(state_json);
}

static void populate_home_tile(lv_obj_t *content)
{
    lv_obj_set_flex_flow(content, LV_FLEX_FLOW_COLUMN);

    lv_obj_t *status_row = lv_obj_create(content);
    lv_obj_remove_style_all(status_row);
    lv_obj_set_size(status_row, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_flex_flow(status_row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(status_row, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);

    lv_obj_t *left_col = lv_obj_create(status_row);
    lv_obj_remove_style_all(left_col);
    // Without an explicit size, a style-stripped container collapses to
    // 0x0 and its children (the labels below) all render stacked at the
    // same point instead of flowing in a column.
    lv_obj_set_size(left_col, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_flex_flow(left_col, LV_FLEX_FLOW_COLUMN);
    home_time_label = create_label(left_col, "--:--");
    lv_obj_set_style_text_font(home_time_label, &lv_font_montserrat_20, 0);
    home_date_label = create_label(left_col, "");

    lv_obj_t *right_col = lv_obj_create(status_row);
    lv_obj_remove_style_all(right_col);
    lv_obj_set_size(right_col, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_flex_flow(right_col, LV_FLEX_FLOW_COLUMN);
    home_wifi_label = create_label(right_col, LV_SYMBOL_WIFI);
    home_battery_label = create_label(right_col, LV_SYMBOL_BATTERY_FULL " --%");

    home_ha_status_label = create_label(content, "");

    home_weather_label = create_label(content, "");
    lv_obj_set_style_text_color(home_weather_label, lv_color_hex(UI_ACCENT_COLOR2_HEX), 0);
    lv_obj_set_style_text_font(home_weather_label, &lv_font_montserrat_20, 0);

    lv_obj_t *hint = create_label(content, "Swipe for more " LV_SYMBOL_RIGHT);
    lv_obj_set_style_text_color(hint, lv_color_hex(UI_MUTED_COLOR_HEX), 0);

    update_clock_labels();
    update_wifi_label();
    update_battery_label();
    update_ha_status_label();
    // NOTE: deliberately not calling update_weather_label() here.
    // populate_home_tile() runs once during ui_init(), which happens
    // before Wi-Fi/Home Assistant are set up (see app_main.c) --
    // ha_client_init() hasn't been called yet at that point, so
    // base_url is still empty. The periodic refresh in ui_tick() (which
    // only runs once the main loop starts, i.e. after HA is configured)
    // populates it instead. Calling it here crashed the device (NULL
    // esp_http_client handle from an empty/malformed URL) -- see
    // docs/en/troubleshooting.md "Weather widget crashes on boot".
}

// --- Generic on/off domains: Light, Switch, Humidifier ---------------------

static void toggle_switch_event_cb(lv_event_t *e)
{
    lv_obj_t *switch_obj = lv_event_get_target(e);
    const char *entity_id = (const char *)lv_event_get_user_data(e);
    bool is_on = lv_obj_has_state(switch_obj, LV_STATE_CHECKED);

    // NOTE: this HTTP call runs on the LVGL task and blocks it for the
    // duration of the request (up to HTTP_TIMEOUT_MS in ha_client.c).
    // Acceptable for a v1 panel talking to a local-network Home
    // Assistant instance; a request queue would be the fix if this ever
    // causes noticeable UI stutter -- see docs/en/decisions.md.
    ha_client_call_service(active_toggle_domain, is_on ? "turn_on" : "turn_off", entity_id, NULL);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static void toggle_slider_event_cb(lv_event_t *e)
{
    lv_obj_t *slider = lv_event_get_target(e);
    const char *entity_id = (const char *)lv_event_get_user_data(e);
    int32_t brightness_0_255 = lv_slider_get_value(slider);

    cJSON *extra = cJSON_CreateObject();
    cJSON_AddNumberToObject(extra, "brightness", brightness_0_255);
    ha_client_call_service("light", "turn_on", entity_id, extra);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static void build_toggle_row(lv_obj_t *parent, const ha_entity_ref_t *entity, toggle_row_t *row)
{
    strlcpy(row->entity_id, entity->entity_id, sizeof(row->entity_id));
    row->slider_obj = NULL;

    lv_obj_t *container = lv_obj_create(parent);
    lv_obj_set_size(container, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_color(container, lv_color_hex(UI_PANEL_COLOR_HEX), 0);
    lv_obj_set_style_radius(container, UI_RADIUS, 0);
    lv_obj_set_style_border_color(container, lv_color_hex(UI_ACCENT_DIM_COLOR_HEX), 0);
    lv_obj_set_style_border_width(container, 1, 0);
    lv_obj_set_flex_flow(container, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_all(container, 6, 0);

    lv_obj_t *top = lv_obj_create(container);
    lv_obj_remove_style_all(top);
    lv_obj_set_size(top, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_flex_flow(top, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

    lv_obj_t *name_label = create_label(top, entity->friendly_name);
    lv_obj_set_flex_grow(name_label, 1);
    lv_label_set_long_mode(name_label, LV_LABEL_LONG_WRAP); // long entity names wrap instead of clipping off-screen

    row->switch_obj = lv_switch_create(top);
    lv_obj_set_style_bg_color(row->switch_obj, lv_color_hex(UI_LINE_COLOR_HEX), LV_PART_MAIN);
    lv_obj_set_style_bg_color(row->switch_obj, lv_color_hex(UI_ACCENT_COLOR_HEX), LV_PART_INDICATOR | LV_STATE_CHECKED);
    lv_obj_add_event_cb(row->switch_obj, toggle_switch_event_cb, LV_EVENT_VALUE_CHANGED, (void *)row->entity_id);

    // The slider (if any) is added into `container` (below `top`) the
    // first time refresh_toggle_rows() sees a "brightness" attribute --
    // found there via lv_obj_get_parent(lv_obj_get_parent(switch_obj)).
}

// Adds a brightness slider the first time we learn (from a state poll)
// that the entity reports a "brightness" attribute. Entities without
// brightness support (switches, on/off-only lights) never get one --
// see docs/en/ui.md.
static void ensure_brightness_slider(toggle_row_t *row, lv_obj_t *container)
{
    if (row->slider_obj != NULL) {
        return;
    }
    row->slider_obj = lv_slider_create(container);
    lv_obj_set_size(row->slider_obj, LV_PCT(100), 12);
    lv_slider_set_range(row->slider_obj, 0, 255);
    lv_obj_set_style_bg_color(row->slider_obj, lv_color_hex(UI_ACCENT_COLOR_HEX), LV_PART_INDICATOR);
    lv_obj_set_style_bg_color(row->slider_obj, lv_color_hex(UI_ACCENT_COLOR_HEX), LV_PART_KNOB);
    lv_obj_set_style_bg_color(row->slider_obj, lv_color_hex(UI_LINE_COLOR_HEX), LV_PART_MAIN);
    lv_obj_add_event_cb(row->slider_obj, toggle_slider_event_cb, LV_EVENT_RELEASED, (void *)row->entity_id);
}

static void refresh_toggle_rows(void)
{
    for (size_t i = 0; i < toggle_row_count; i++) {
        toggle_row_t *row = &toggle_rows[i];
        cJSON *state_json = NULL;
        if (!ha_client_get_state(row->entity_id, &state_json)) {
            ui_set_home_assistant_connected(false);
            continue;
        }
        ui_set_home_assistant_connected(true);

        const cJSON *state = cJSON_GetObjectItem(state_json, "state");
        bool is_on = cJSON_IsString(state) && strcmp(state->valuestring, "on") == 0;
        if (is_on) {
            lv_obj_add_state(row->switch_obj, LV_STATE_CHECKED);
        } else {
            lv_obj_clear_state(row->switch_obj, LV_STATE_CHECKED);
        }

        const cJSON *attributes = cJSON_GetObjectItem(state_json, "attributes");
        const cJSON *brightness = attributes ? cJSON_GetObjectItem(attributes, "brightness") : NULL;
        if (cJSON_IsNumber(brightness)) {
            lv_obj_t *container = lv_obj_get_parent(lv_obj_get_parent(row->switch_obj));
            ensure_brightness_slider(row, container);
            lv_slider_set_value(row->slider_obj, brightness->valueint, LV_ANIM_OFF);
        }

        cJSON_Delete(state_json);
    }
}

static void populate_toggle_tile(lv_obj_t *content, const char *domain)
{
    strlcpy(active_toggle_domain, domain, sizeof(active_toggle_domain));

    ha_entity_ref_t *entities = shared_entity_buffer;
    toggle_row_count = ha_client_list_domain_entities(domain, entities, UI_MAX_ENTITY_ROWS);
    ui_set_home_assistant_connected(ha_client_is_reachable());

    if (toggle_row_count == 0) {
        show_no_entities_message(content, domain);
        return;
    }
    for (size_t i = 0; i < toggle_row_count; i++) {
        build_toggle_row(content, &entities[i], &toggle_rows[i]);
    }
    refresh_toggle_rows();
}

static void populate_light_tile(lv_obj_t *content) { populate_toggle_tile(content, "light"); }
static void populate_switch_tile(lv_obj_t *content) { populate_toggle_tile(content, "switch"); }
static void populate_humidifier_tile(lv_obj_t *content) { populate_toggle_tile(content, "humidifier"); }

// --- Scenes (trigger-only, no state) ---------------------------------------

static void scene_button_event_cb(lv_event_t *e)
{
    const char *entity_id = (const char *)lv_event_get_user_data(e);
    ha_client_call_service("scene", "turn_on", entity_id, NULL);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static void populate_scenes_tile(lv_obj_t *content)
{
    ha_entity_ref_t *entities = shared_entity_buffer;
    size_t count = ha_client_list_domain_entities("scene", entities, UI_MAX_ENTITY_ROWS);
    ui_set_home_assistant_connected(ha_client_is_reachable());

    if (count == 0) {
        show_no_entities_message(content, "scene");
        return;
    }
    for (size_t i = 0; i < count; i++) {
        char *entity_id_copy = strdup(entities[i].entity_id);
        lv_obj_t *btn = create_outlined_button(content, scene_button_event_cb, entity_id_copy);
        lv_obj_set_size(btn, LV_PCT(100), 40);
        lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, entity_id_copy);
        create_list_button_label(btn, entities[i].friendly_name);
    }
}

// --- Cover (open / close / stop) --------------------------------------------

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char service[16];
} cover_action_t;

static void cover_action_event_cb(lv_event_t *e)
{
    cover_action_t *action = (cover_action_t *)lv_event_get_user_data(e);
    ha_client_call_service("cover", action->service, action->entity_id, NULL);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static void add_cover_action_button(lv_obj_t *parent, const char *label_text, const char *entity_id, const char *service)
{
    cover_action_t *action = malloc(sizeof(cover_action_t));
    strlcpy(action->entity_id, entity_id, sizeof(action->entity_id));
    strlcpy(action->service, service, sizeof(action->service));

    lv_obj_t *btn = create_outlined_button(parent, cover_action_event_cb, action);
    lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, action);
    lv_obj_set_flex_grow(btn, 1);
    lv_obj_t *label = create_label(btn, label_text);
    lv_obj_center(label);
}

static void populate_cover_tile(lv_obj_t *content)
{
    ha_entity_ref_t *entities = shared_entity_buffer;
    size_t count = ha_client_list_domain_entities("cover", entities, UI_MAX_ENTITY_ROWS);
    ui_set_home_assistant_connected(ha_client_is_reachable());

    if (count == 0) {
        show_no_entities_message(content, "cover");
        return;
    }
    for (size_t i = 0; i < count; i++) {
        lv_obj_t *row = lv_obj_create(content);
        lv_obj_set_size(row, LV_PCT(100), LV_SIZE_CONTENT);
        lv_obj_set_style_bg_color(row, lv_color_hex(UI_PANEL_COLOR_HEX), 0);
        lv_obj_set_style_radius(row, UI_RADIUS, 0);
        lv_obj_set_style_border_color(row, lv_color_hex(UI_ACCENT_DIM_COLOR_HEX), 0);
        lv_obj_set_style_border_width(row, 1, 0);
        lv_obj_set_flex_flow(row, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_style_pad_all(row, 6, 0);

        lv_obj_t *cover_name_label = create_label(row, entities[i].friendly_name);
        lv_obj_set_width(cover_name_label, LV_PCT(100));
        lv_label_set_long_mode(cover_name_label, LV_LABEL_LONG_WRAP);

        lv_obj_t *btn_row = lv_obj_create(row);
        lv_obj_remove_style_all(btn_row);
        lv_obj_set_size(btn_row, LV_PCT(100), 36);
        lv_obj_set_flex_flow(btn_row, LV_FLEX_FLOW_ROW);
        lv_obj_set_style_pad_column(btn_row, 4, 0);

        add_cover_action_button(btn_row, LV_SYMBOL_UP, entities[i].entity_id, "open_cover");
        add_cover_action_button(btn_row, LV_SYMBOL_STOP, entities[i].entity_id, "stop_cover");
        add_cover_action_button(btn_row, LV_SYMBOL_DOWN, entities[i].entity_id, "close_cover");
    }
}

// --- Climate (current temp, target +/-) -------------------------------------

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    float target_temperature;
    lv_obj_t *target_label;
} climate_row_state_t;

static void climate_apply_temperature(climate_row_state_t *row)
{
    char text[16];
    snprintf(text, sizeof(text), "%.1f\xC2\xB0", row->target_temperature); // \xC2\xB0 = UTF-8 degree sign
    lv_label_set_text(row->target_label, text);

    cJSON *extra = cJSON_CreateObject();
    cJSON_AddNumberToObject(extra, "temperature", row->target_temperature);
    ha_client_call_service("climate", "set_temperature", row->entity_id, extra);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static void climate_minus_event_cb(lv_event_t *e)
{
    climate_row_state_t *row = (climate_row_state_t *)lv_event_get_user_data(e);
    row->target_temperature -= 0.5f;
    climate_apply_temperature(row);
}

static void climate_plus_event_cb(lv_event_t *e)
{
    climate_row_state_t *row = (climate_row_state_t *)lv_event_get_user_data(e);
    row->target_temperature += 0.5f;
    climate_apply_temperature(row);
}

static void populate_climate_tile(lv_obj_t *content)
{
    ha_entity_ref_t *entities = shared_entity_buffer;
    size_t count = ha_client_list_domain_entities("climate", entities, UI_MAX_ENTITY_ROWS);
    ui_set_home_assistant_connected(ha_client_is_reachable());

    if (count == 0) {
        show_no_entities_message(content, "climate");
        return;
    }
    for (size_t i = 0; i < count; i++) {
        cJSON *state_json = NULL;
        float current_temp = 0, target_temp = 20;
        if (ha_client_get_state(entities[i].entity_id, &state_json)) {
            const cJSON *attributes = cJSON_GetObjectItem(state_json, "attributes");
            const cJSON *current = attributes ? cJSON_GetObjectItem(attributes, "current_temperature") : NULL;
            const cJSON *target = attributes ? cJSON_GetObjectItem(attributes, "temperature") : NULL;
            if (cJSON_IsNumber(current)) current_temp = (float)current->valuedouble;
            if (cJSON_IsNumber(target)) target_temp = (float)target->valuedouble;
            cJSON_Delete(state_json);
        }
        ui_set_home_assistant_connected(ha_client_is_reachable());

        climate_row_state_t *row_state = malloc(sizeof(climate_row_state_t));
        strlcpy(row_state->entity_id, entities[i].entity_id, sizeof(row_state->entity_id));
        row_state->target_temperature = target_temp;

        lv_obj_t *row = lv_obj_create(content);
        lv_obj_set_size(row, LV_PCT(100), LV_SIZE_CONTENT);
        lv_obj_set_style_bg_color(row, lv_color_hex(UI_PANEL_COLOR_HEX), 0);
        lv_obj_set_style_radius(row, UI_RADIUS, 0);
        lv_obj_set_style_border_color(row, lv_color_hex(UI_ACCENT_DIM_COLOR_HEX), 0);
        lv_obj_set_style_border_width(row, 1, 0);
        lv_obj_set_flex_flow(row, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_style_pad_all(row, 6, 0);
        lv_obj_add_event_cb(row, free_event_user_data, LV_EVENT_DELETE, row_state);

        char name_and_current[HA_FRIENDLY_NAME_MAX_LEN + 16];
        snprintf(name_and_current, sizeof(name_and_current), "%s (%.1f\xC2\xB0 now)", entities[i].friendly_name, current_temp);
        lv_obj_t *climate_name_label = create_label(row, name_and_current);
        lv_obj_set_width(climate_name_label, LV_PCT(100));
        lv_label_set_long_mode(climate_name_label, LV_LABEL_LONG_WRAP);

        lv_obj_t *ctrl_row = lv_obj_create(row);
        lv_obj_remove_style_all(ctrl_row);
        lv_obj_set_size(ctrl_row, LV_PCT(100), 40);
        lv_obj_set_flex_flow(ctrl_row, LV_FLEX_FLOW_ROW);
        lv_obj_set_flex_align(ctrl_row, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

        lv_obj_t *minus_btn = create_outlined_button(ctrl_row, climate_minus_event_cb, row_state);
        create_label(minus_btn, LV_SYMBOL_MINUS);

        char target_text[16];
        snprintf(target_text, sizeof(target_text), "%.1f\xC2\xB0", target_temp);
        row_state->target_label = create_label(ctrl_row, target_text);
        lv_obj_set_style_text_color(row_state->target_label, lv_color_hex(UI_ACCENT_COLOR_HEX), 0);
        lv_obj_set_style_text_font(row_state->target_label, &lv_font_montserrat_20, 0);

        lv_obj_t *plus_btn = create_outlined_button(ctrl_row, climate_plus_event_cb, row_state);
        create_label(plus_btn, LV_SYMBOL_PLUS);
    }
}

// --- Temperature / humidity sensors (read-only, device_class-filtered) -----

static void populate_climate_sensors_tile(lv_obj_t *content)
{
    ha_entity_ref_t *entities = shared_entity_buffer;
    size_t count = ha_client_list_climate_sensors(entities, UI_MAX_ENTITY_ROWS);
    ui_set_home_assistant_connected(ha_client_is_reachable());

    if (count == 0) {
        show_no_entities_message(content, "temperature/humidity");
        return;
    }
    for (size_t i = 0; i < count; i++) {
        // friendly_name is "<name>|<value+unit>" -- see
        // ha_client_list_climate_sensors(). Split it here so the
        // location name and the reading can be styled as two separate
        // lines (name on top, large accent-colored value below) instead
        // of one flat string -- per direct user feedback ("name/location
        // on top and the values nicely displayed").
        char *value_part = strchr(entities[i].friendly_name, '|');
        if (value_part != NULL) {
            *value_part = '\0';
            value_part++;
        }

        lv_obj_t *card = lv_obj_create(content);
        lv_obj_set_size(card, LV_PCT(100), LV_SIZE_CONTENT);
        lv_obj_set_style_bg_color(card, lv_color_hex(UI_PANEL_COLOR_HEX), 0);
        lv_obj_set_style_radius(card, UI_RADIUS, 0);
        lv_obj_set_style_border_color(card, lv_color_hex(UI_ACCENT_DIM_COLOR_HEX), 0);
        lv_obj_set_style_border_width(card, 1, 0);
        lv_obj_set_flex_flow(card, LV_FLEX_FLOW_COLUMN);
        lv_obj_set_style_pad_all(card, 6, 0);

        lv_obj_t *sensor_name_label = create_label(card, entities[i].friendly_name); // the name (value_part was split off above)
        lv_obj_set_width(sensor_name_label, LV_PCT(100));
        lv_label_set_long_mode(sensor_name_label, LV_LABEL_LONG_WRAP);

        if (value_part != NULL) {
            lv_obj_t *value_label = create_label(card, value_part);
            lv_obj_set_style_text_color(value_label, lv_color_hex(UI_ACCENT_COLOR2_HEX), 0);
            lv_obj_set_style_text_font(value_label, &lv_font_montserrat_20, 0);
        }
    }
}

// --- Media / TV --------------------------------------------------------------

// Home Assistant media_player SUPPORT_* feature bits (stable public API,
// see docs/en/home-assistant.md "TV / media player: don't assume features").
#define MEDIA_SUPPORT_PAUSE 1
#define MEDIA_SUPPORT_VOLUME_SET 4
#define MEDIA_SUPPORT_VOLUME_MUTE 8
#define MEDIA_SUPPORT_PREVIOUS_TRACK 16
#define MEDIA_SUPPORT_NEXT_TRACK 32
#define MEDIA_SUPPORT_TURN_ON 128
#define MEDIA_SUPPORT_TURN_OFF 256
#define MEDIA_SUPPORT_VOLUME_STEP 1024
#define MEDIA_SUPPORT_SELECT_SOURCE 2048
#define MEDIA_SUPPORT_PLAY 16384

// Sources/apps listed under "Apps / Sources" come from whatever the
// entity's own `source_list` attribute reports -- never a hardcoded
// "Netflix"/"Prime Video" list. The generic media_player domain has no
// D-pad (up/down/left/right/select), Home, Back, or Menu concept; those
// only exist via integration-specific custom services, so the D-pad
// section below picks between two known integrations rather than being
// generic. Which one applies to a given entity is detected from its own
// attributes (see media_remote_flavor_t below) since the two entities
// this device owner actually has (an LG webOS TV and an Android/Fire TV
// stick) can appear side by side in the same Media/TV list -- this is
// deliberately scoped to those two, not a speculative framework for
// integrations nobody here uses.
#define MEDIA_MAX_SOURCES 10

// Detected from the entity's own state attributes (see
// show_media_detail_screen), not guessed from entity_id/friendly_name:
//  - androidtv (ADB-based "Android TV"/"Fire TV" integration) always
//    initializes an `adb_response` attribute on its media_player entity
//    (present even when null), so its presence is a reliable fingerprint.
//  - webostv (LG webOS TV integration) only sets `sound_output` when the
//    TV reports one, so it's a weaker signal, used as the fallback.
// Verified against home-assistant/core's androidtv/webostv media_player.py
// (extra_state_attributes), not assumed.
typedef enum {
    MEDIA_REMOTE_NONE,
    MEDIA_REMOTE_WEBOS,
    MEDIA_REMOTE_ANDROIDTV,
} media_remote_flavor_t;

// Sized to comfortably fit three per row on the 172px screen (content
// area is ~156px after padding: 3 * 44 = 132px, leaving room for gaps).
// The original layout used fixed 70px buttons and put up to six of them
// in one unwrapped flex row -- way more than the screen could fit, so
// they overlapped instead of just running off-screen. Found via direct
// user feedback ("buttons hang on top of each other") once a real TV
// entity with many supported features was available to test against.
#define MEDIA_BUTTON_SIZE 44

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char service[24];
} media_action_t;

static void media_action_event_cb(lv_event_t *e)
{
    media_action_t *action = (media_action_t *)lv_event_get_user_data(e);
    ha_client_call_service("media_player", action->service, action->entity_id, NULL);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

// Unlike volume_up/volume_down, `media_player.volume_mute` requires an
// `is_volume_muted` field in the service call -- without it Home
// Assistant rejects the call outright. Found via direct user feedback
// ("mute geht nicht") after volume_up/volume_down (which take no extra
// fields) worked. Toggles based on the entity's current mute state.
typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    bool mute;
} media_mute_action_t;

static void media_mute_action_event_cb(lv_event_t *e)
{
    media_mute_action_t *action = (media_mute_action_t *)lv_event_get_user_data(e);
    cJSON *extra = cJSON_CreateObject();
    cJSON_AddBoolToObject(extra, "is_volume_muted", action->mute);
    ha_client_call_service("media_player", "volume_mute", action->entity_id, extra);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static void add_media_mute_button(lv_obj_t *parent, const char *entity_id, bool currently_muted)
{
    media_mute_action_t *action = malloc(sizeof(media_mute_action_t));
    strlcpy(action->entity_id, entity_id, sizeof(action->entity_id));
    action->mute = !currently_muted;

    lv_obj_t *btn = create_outlined_button(parent, media_mute_action_event_cb, action);
    lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, action);
    lv_obj_set_size(btn, MEDIA_BUTTON_SIZE, MEDIA_BUTTON_SIZE);
    lv_obj_t *label = create_label(btn, LV_SYMBOL_MUTE);
    lv_obj_center(label);
}

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char source[64];
} media_source_action_t;

static void media_source_action_event_cb(lv_event_t *e)
{
    media_source_action_t *action = (media_source_action_t *)lv_event_get_user_data(e);
    cJSON *extra = cJSON_CreateObject();
    cJSON_AddStringToObject(extra, "source", action->source);
    ha_client_call_service("media_player", "select_source", action->entity_id, extra);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

// `label_text` and `source_value` differ for quick-launch buttons (e.g.
// label "Netflix" but source_value the app's package id); for the
// dynamic Apps/Sources list they're the same string.
static void add_media_source_button(lv_obj_t *parent, const char *entity_id, const char *label_text, const char *source_value)
{
    media_source_action_t *action = malloc(sizeof(media_source_action_t));
    strlcpy(action->entity_id, entity_id, sizeof(action->entity_id));
    strlcpy(action->source, source_value, sizeof(action->source));

    lv_obj_t *btn = create_outlined_button(parent, media_source_action_event_cb, action);
    lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, action);
    lv_obj_set_size(btn, LV_PCT(100), 40);
    create_list_button_label(btn, label_text);
}

static lv_obj_t *add_media_action_button(lv_obj_t *parent, const char *label_text, const char *entity_id, const char *service)
{
    media_action_t *action = malloc(sizeof(media_action_t));
    strlcpy(action->entity_id, entity_id, sizeof(action->entity_id));
    strlcpy(action->service, service, sizeof(action->service));

    lv_obj_t *btn = create_outlined_button(parent, media_action_event_cb, action);
    lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, action);
    lv_obj_set_size(btn, MEDIA_BUTTON_SIZE, MEDIA_BUTTON_SIZE);
    lv_obj_t *label = create_label(btn, label_text);
    lv_obj_center(label);
    return btn;
}

static lv_obj_t *create_button_row(lv_obj_t *parent)
{
    lv_obj_t *row = lv_obj_create(parent);
    lv_obj_remove_style_all(row);
    lv_obj_set_size(row, LV_PCT(100), MEDIA_BUTTON_SIZE);
    lv_obj_set_flex_flow(row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(row, LV_FLEX_ALIGN_SPACE_EVENLY, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    return row;
}

// Invisible placeholder so the D-pad cross can leave the four corners
// of its 3x3 grid empty without breaking the SPACE_EVENLY row layout.
static void add_media_spacer(lv_obj_t *parent)
{
    lv_obj_t *spacer = lv_obj_create(parent);
    lv_obj_remove_style_all(spacer);
    lv_obj_set_size(spacer, MEDIA_BUTTON_SIZE, MEDIA_BUTTON_SIZE);
}

// --- webOS remote (LG webOS TVs only) ---------------------------------------
//
// The `webostv` integration exposes two custom services beyond the
// generic media_player ones: `webostv.button` (presses a named remote
// button) and `webostv.command` (sends a raw webOS Luna API call). Home
// Assistant/aiowebostv do not validate the button name client-side --
// it's forwarded verbatim to the TV's own remote-input socket -- so
// these names come from the LG webOS remote protocol itself (the same
// names LG's own remote app and community webOS tools use), not from
// Home Assistant's media_player feature bitmask, which has no concept
// of D-pad navigation at all.

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char button[16];
} webos_button_action_t;

static void webos_button_action_event_cb(lv_event_t *e)
{
    webos_button_action_t *action = (webos_button_action_t *)lv_event_get_user_data(e);
    cJSON *extra = cJSON_CreateObject();
    cJSON_AddStringToObject(extra, "button", action->button);
    ha_client_call_service("webostv", "button", action->entity_id, extra);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static lv_obj_t *add_webos_button(lv_obj_t *parent, const char *label_text, const char *entity_id, const char *button)
{
    webos_button_action_t *action = malloc(sizeof(webos_button_action_t));
    strlcpy(action->entity_id, entity_id, sizeof(action->entity_id));
    strlcpy(action->button, button, sizeof(action->button));

    lv_obj_t *btn = create_outlined_button(parent, webos_button_action_event_cb, action);
    lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, action);
    lv_obj_set_size(btn, MEDIA_BUTTON_SIZE, MEDIA_BUTTON_SIZE);
    lv_obj_t *label = create_label(btn, label_text);
    lv_obj_center(label);
    return btn;
}

// Launches an app by its webOS app id via `system.launcher/launch`
// (e.g. "netflix" for Netflix). Unlike source_list-based switching,
// this works even when the app isn't currently listed as a "source" by
// the TV.
typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char app_id[32];
} webos_app_action_t;

static void webos_app_action_event_cb(lv_event_t *e)
{
    webos_app_action_t *action = (webos_app_action_t *)lv_event_get_user_data(e);
    cJSON *payload = cJSON_CreateObject();
    cJSON_AddStringToObject(payload, "id", action->app_id);
    cJSON *extra = cJSON_CreateObject();
    cJSON_AddStringToObject(extra, "command", "system.launcher/launch");
    cJSON_AddItemToObject(extra, "payload", payload);
    ha_client_call_service("webostv", "command", action->entity_id, extra);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static void add_webos_app_launch_button(lv_obj_t *parent, const char *label_text, const char *entity_id, const char *app_id)
{
    webos_app_action_t *action = malloc(sizeof(webos_app_action_t));
    strlcpy(action->entity_id, entity_id, sizeof(action->entity_id));
    strlcpy(action->app_id, app_id, sizeof(action->app_id));

    lv_obj_t *btn = create_outlined_button(parent, webos_app_action_event_cb, action);
    lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, action);
    lv_obj_set_size(btn, LV_PCT(100), 40);
    create_list_button_label(btn, label_text);
}

// --- Android TV / Fire TV remote (ADB-based "androidtv" integration) -------
//
// The `androidtv` integration's only custom service is
// `androidtv.adb_command`, which looks up its `command` string in a
// fixed table of Android keyevent names and sends that keyevent over
// ADB -- verified against python-androidtv's KEYS dict (JeffLIrion/
// python-androidtv, constants.py), not assumed. Relevant names: UP,
// DOWN, LEFT, RIGHT, CENTER (the physical D-pad OK button -- there is
// also an ENTER, but that's the keyboard Enter key, not what a remote's
// center button sends), HOME, BACK, MENU.

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char command[16];
} androidtv_key_action_t;

static void androidtv_key_action_event_cb(lv_event_t *e)
{
    androidtv_key_action_t *action = (androidtv_key_action_t *)lv_event_get_user_data(e);
    cJSON *extra = cJSON_CreateObject();
    cJSON_AddStringToObject(extra, "command", action->command);
    ha_client_call_service("androidtv", "adb_command", action->entity_id, extra);
    ui_set_home_assistant_connected(ha_client_is_reachable());
}

static lv_obj_t *add_androidtv_key_button(lv_obj_t *parent, const char *label_text, const char *entity_id, const char *command)
{
    androidtv_key_action_t *action = malloc(sizeof(androidtv_key_action_t));
    strlcpy(action->entity_id, entity_id, sizeof(action->entity_id));
    strlcpy(action->command, command, sizeof(action->command));

    lv_obj_t *btn = create_outlined_button(parent, androidtv_key_action_event_cb, action);
    lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, action);
    lv_obj_set_size(btn, MEDIA_BUTTON_SIZE, MEDIA_BUTTON_SIZE);
    lv_obj_t *label = create_label(btn, label_text);
    lv_obj_center(label);
    return btn;
}

// Opens a detail overlay for one media_player entity, laid out like a
// simple remote control (power / transport / volume, one row each) and
// showing only the controls its supported_features bitmask actually
// reports -- never assumed. See docs/en/home-assistant.md. Power and
// Play/Pause are each a single button whose icon and target service
// depend on the entity's *current* state (matching how a real remote
// or the HA frontend itself behaves), rather than separate on/off or
// play/pause buttons -- both simpler to use and avoids the previous
// overlap problem outright.
static void show_media_detail_screen(const char *entity_id, const char *friendly_name)
{
    lv_obj_t *content = open_detail_screen(friendly_name);

    long supported_features = 0;
    bool is_off = false;
    bool is_playing = false;
    bool is_muted = false;
    media_remote_flavor_t remote_flavor = MEDIA_REMOTE_NONE;
    char source_names[MEDIA_MAX_SOURCES][64];
    int source_count = 0;
    cJSON *state_json = NULL;
    if (ha_client_get_state(entity_id, &state_json)) {
        const cJSON *state = cJSON_GetObjectItem(state_json, "state");
        if (cJSON_IsString(state)) {
            is_off = (strcmp(state->valuestring, "off") == 0);
            is_playing = (strcmp(state->valuestring, "playing") == 0);
        }
        const cJSON *attributes = cJSON_GetObjectItem(state_json, "attributes");
        const cJSON *features = attributes ? cJSON_GetObjectItem(attributes, "supported_features") : NULL;
        if (cJSON_IsNumber(features)) {
            supported_features = (long)features->valuedouble;
        }
        const cJSON *muted = attributes ? cJSON_GetObjectItem(attributes, "is_volume_muted") : NULL;
        is_muted = cJSON_IsTrue(muted);
        if (attributes != NULL && cJSON_HasObjectItem(attributes, "adb_response")) {
            remote_flavor = MEDIA_REMOTE_ANDROIDTV;
        } else if (attributes != NULL && cJSON_HasObjectItem(attributes, "sound_output")) {
            remote_flavor = MEDIA_REMOTE_WEBOS;
        }
        const cJSON *source_list = attributes ? cJSON_GetObjectItem(attributes, "source_list") : NULL;
        if (cJSON_IsArray(source_list)) {
            const cJSON *source_item;
            cJSON_ArrayForEach(source_item, source_list) {
                if (source_count >= MEDIA_MAX_SOURCES) {
                    break;
                }
                if (cJSON_IsString(source_item)) {
                    strlcpy(source_names[source_count], source_item->valuestring, sizeof(source_names[source_count]));
                    source_count++;
                }
            }
        }
        cJSON_Delete(state_json);
    }
    ui_set_home_assistant_connected(ha_client_is_reachable());

    if (supported_features == 0) {
        create_label(content, "No controllable features\nreported by this entity.");
        return;
    }

    char power_volume_entity_id[HA_ENTITY_ID_MAX_LEN];
    strlcpy(power_volume_entity_id, entity_id, sizeof(power_volume_entity_id));
    long power_volume_supported_features = supported_features;
    bool power_volume_is_off = is_off;
    bool power_volume_is_muted = is_muted;
    bool power_volume_is_webos_tv = false;

    // Fire TV's media_player entity can't reliably power on (ADB becomes
    // unreachable once it's asleep) or control volume at all (see
    // docs/en/decisions.md "Media/TV remote" and troubleshooting.md) --
    // both are limitations of the androidtv integration/ADB itself, not
    // fixable from here. If a paired TV entity (LG webOS) exists in the
    // same Home Assistant instance, route Power and Volume to it instead
    // -- mirrors how a real Fire TV remote's power/volume buttons go
    // straight to the TV over HDMI-CEC while D-pad/apps go to the stick.
    if (remote_flavor == MEDIA_REMOTE_ANDROIDTV) {
        ha_entity_ref_t *siblings = shared_entity_buffer;
        size_t sibling_count = ha_client_list_domain_entities("media_player", siblings, UI_MAX_ENTITY_ROWS);
        for (size_t i = 0; i < sibling_count; i++) {
            if (strcmp(siblings[i].entity_id, entity_id) == 0) {
                continue;
            }
            cJSON *sibling_json = NULL;
            if (!ha_client_get_state(siblings[i].entity_id, &sibling_json)) {
                continue;
            }
            const cJSON *sibling_attrs = cJSON_GetObjectItem(sibling_json, "attributes");
            if (sibling_attrs != NULL && cJSON_HasObjectItem(sibling_attrs, "sound_output")) {
                strlcpy(power_volume_entity_id, siblings[i].entity_id, sizeof(power_volume_entity_id));
                const cJSON *sibling_state = cJSON_GetObjectItem(sibling_json, "state");
                power_volume_is_off = cJSON_IsString(sibling_state) && strcmp(sibling_state->valuestring, "off") == 0;
                const cJSON *sibling_features = cJSON_GetObjectItem(sibling_attrs, "supported_features");
                power_volume_supported_features = cJSON_IsNumber(sibling_features) ? (long)sibling_features->valuedouble : 0;
                const cJSON *sibling_muted = cJSON_GetObjectItem(sibling_attrs, "is_volume_muted");
                power_volume_is_muted = cJSON_IsTrue(sibling_muted);
                power_volume_is_webos_tv = true;
                cJSON_Delete(sibling_json);
                break;
            }
            cJSON_Delete(sibling_json);
        }
        ui_set_home_assistant_connected(ha_client_is_reachable());
    }

    if (power_volume_supported_features & (MEDIA_SUPPORT_TURN_ON | MEDIA_SUPPORT_TURN_OFF)) {
        lv_obj_t *power_row = create_button_row(content);
        add_media_action_button(power_row, LV_SYMBOL_POWER, power_volume_entity_id, power_volume_is_off ? "turn_on" : "turn_off");
    }

    // D-pad: three rows forming a cross (up / left-OK-right / down), plus
    // a Back/Home(/Menu) row. Which service each button press sends
    // depends on remote_flavor, detected above from the entity's own
    // attributes -- see media_remote_flavor_t and the two integration
    // blocks above for why this can't be a single generic block.
    if (remote_flavor == MEDIA_REMOTE_WEBOS) {
        lv_obj_t *dpad_up_row = create_button_row(content);
        add_media_spacer(dpad_up_row);
        add_webos_button(dpad_up_row, LV_SYMBOL_UP, entity_id, "UP");
        add_media_spacer(dpad_up_row);

        lv_obj_t *dpad_mid_row = create_button_row(content);
        add_webos_button(dpad_mid_row, LV_SYMBOL_LEFT, entity_id, "LEFT");
        add_webos_button(dpad_mid_row, LV_SYMBOL_OK, entity_id, "ENTER");
        add_webos_button(dpad_mid_row, LV_SYMBOL_RIGHT, entity_id, "RIGHT");

        lv_obj_t *dpad_down_row = create_button_row(content);
        add_media_spacer(dpad_down_row);
        add_webos_button(dpad_down_row, LV_SYMBOL_DOWN, entity_id, "DOWN");
        add_media_spacer(dpad_down_row);

        lv_obj_t *dpad_nav_row = create_button_row(content);
        lv_obj_t *back_btn = add_webos_button(dpad_nav_row, "Back", entity_id, "BACK");
        lv_obj_set_width(back_btn, 76);
        lv_obj_t *home_btn = add_webos_button(dpad_nav_row, LV_SYMBOL_HOME, entity_id, "HOME");
        lv_obj_set_width(home_btn, 76);
    } else if (remote_flavor == MEDIA_REMOTE_ANDROIDTV) {
        lv_obj_t *dpad_up_row = create_button_row(content);
        add_media_spacer(dpad_up_row);
        add_androidtv_key_button(dpad_up_row, LV_SYMBOL_UP, entity_id, "UP");
        add_media_spacer(dpad_up_row);

        lv_obj_t *dpad_mid_row = create_button_row(content);
        add_androidtv_key_button(dpad_mid_row, LV_SYMBOL_LEFT, entity_id, "LEFT");
        add_androidtv_key_button(dpad_mid_row, LV_SYMBOL_OK, entity_id, "CENTER");
        add_androidtv_key_button(dpad_mid_row, LV_SYMBOL_RIGHT, entity_id, "RIGHT");

        lv_obj_t *dpad_down_row = create_button_row(content);
        add_media_spacer(dpad_down_row);
        add_androidtv_key_button(dpad_down_row, LV_SYMBOL_DOWN, entity_id, "DOWN");
        add_media_spacer(dpad_down_row);

        lv_obj_t *dpad_nav_row = create_button_row(content);
        add_androidtv_key_button(dpad_nav_row, "Back", entity_id, "BACK");
        add_androidtv_key_button(dpad_nav_row, LV_SYMBOL_HOME, entity_id, "HOME");
        add_androidtv_key_button(dpad_nav_row, LV_SYMBOL_LIST, entity_id, "MENU");

        if (!power_volume_is_webos_tv) {
            // Best-effort fallback only: Fire TV's media_player entity
            // doesn't implement volume control at all (confirmed in
            // home-assistant/core's androidtv media_player.py), and ADB
            // volume keyevents often have no effect either since Fire TV
            // usually routes hardware volume to the TV via HDMI-CEC
            // rather than handling it in software. Used only when no
            // paired TV entity was found above to delegate to instead.
            lv_obj_t *androidtv_volume_row = create_button_row(content);
            add_androidtv_key_button(androidtv_volume_row, LV_SYMBOL_VOLUME_MID, entity_id, "VOLUME_DOWN");
            add_androidtv_key_button(androidtv_volume_row, LV_SYMBOL_MUTE, entity_id, "MUTE");
            add_androidtv_key_button(androidtv_volume_row, LV_SYMBOL_VOLUME_MAX, entity_id, "VOLUME_UP");
        }
    }

    bool has_prev_next = supported_features & (MEDIA_SUPPORT_PREVIOUS_TRACK | MEDIA_SUPPORT_NEXT_TRACK);
    bool has_play_pause = supported_features & (MEDIA_SUPPORT_PLAY | MEDIA_SUPPORT_PAUSE);
    if (has_prev_next || has_play_pause) {
        lv_obj_t *transport_row = create_button_row(content);
        if (supported_features & MEDIA_SUPPORT_PREVIOUS_TRACK) {
            add_media_action_button(transport_row, LV_SYMBOL_PREV, entity_id, "media_previous_track");
        }
        if (has_play_pause) {
            add_media_action_button(transport_row, is_playing ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY, entity_id,
                                     is_playing ? "media_pause" : "media_play");
        }
        if (supported_features & MEDIA_SUPPORT_NEXT_TRACK) {
            add_media_action_button(transport_row, LV_SYMBOL_NEXT, entity_id, "media_next_track");
        }
    }

    // Uses power_volume_entity_id/power_volume_supported_features, which
    // for androidtv with a paired TV entity found above point at the TV,
    // not the Fire TV stick (see the lookup earlier in this function).
    if (power_volume_supported_features & (MEDIA_SUPPORT_VOLUME_STEP | MEDIA_SUPPORT_VOLUME_SET | MEDIA_SUPPORT_VOLUME_MUTE)) {
        lv_obj_t *volume_row = create_button_row(content);
        if (power_volume_supported_features & (MEDIA_SUPPORT_VOLUME_STEP | MEDIA_SUPPORT_VOLUME_SET)) {
            add_media_action_button(volume_row, LV_SYMBOL_VOLUME_MID, power_volume_entity_id, "volume_down");
        }
        if (power_volume_supported_features & MEDIA_SUPPORT_VOLUME_MUTE) {
            add_media_mute_button(volume_row, power_volume_entity_id, power_volume_is_muted);
        }
        if (power_volume_supported_features & (MEDIA_SUPPORT_VOLUME_STEP | MEDIA_SUPPORT_VOLUME_SET)) {
            add_media_action_button(volume_row, LV_SYMBOL_VOLUME_MAX, power_volume_entity_id, "volume_up");
        }
    }

    if (remote_flavor == MEDIA_REMOTE_WEBOS) {
        add_webos_app_launch_button(content, "Netflix", entity_id, "netflix");
    } else if (remote_flavor == MEDIA_REMOTE_ANDROIDTV) {
        // Well-known, stable Android package ids (not integration-specific
        // guesses) -- select_source on an androidtv entity launches an app
        // by package id, see aftv.launch_app() in python-androidtv.
        add_media_source_button(content, entity_id, "Netflix", "com.netflix.ninja");
        add_media_source_button(content, entity_id, "Prime Video", "com.amazon.avod.thirdpartyclient");
    }

    if ((supported_features & MEDIA_SUPPORT_SELECT_SOURCE) && source_count > 0) {
        lv_obj_t *sources_label = create_label(content, "Apps / Sources");
        lv_obj_set_style_text_color(sources_label, lv_color_hex(UI_ACCENT_COLOR2_HEX), 0);
        for (int i = 0; i < source_count; i++) {
            add_media_source_button(content, entity_id, source_names[i], source_names[i]);
        }
    }
}

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char friendly_name[HA_FRIENDLY_NAME_MAX_LEN];
} media_list_entry_t;

static void media_list_button_event_cb(lv_event_t *e)
{
    media_list_entry_t *entry = (media_list_entry_t *)lv_event_get_user_data(e);
    show_media_detail_screen(entry->entity_id, entry->friendly_name);
}

static void populate_media_tile(lv_obj_t *content)
{
    ha_entity_ref_t *entities = shared_entity_buffer;
    size_t count = ha_client_list_domain_entities("media_player", entities, UI_MAX_ENTITY_ROWS);
    ui_set_home_assistant_connected(ha_client_is_reachable());

    if (count == 0) {
        show_no_entities_message(content, "media_player");
        return;
    }
    for (size_t i = 0; i < count; i++) {
        media_list_entry_t *entry = malloc(sizeof(media_list_entry_t));
        strlcpy(entry->entity_id, entities[i].entity_id, sizeof(entry->entity_id));
        strlcpy(entry->friendly_name, entities[i].friendly_name, sizeof(entry->friendly_name));

        lv_obj_t *btn = create_outlined_button(content, media_list_button_event_cb, entry);
        lv_obj_add_event_cb(btn, free_event_user_data, LV_EVENT_DELETE, entry);
        lv_obj_set_size(btn, LV_PCT(100), 40);
        create_list_button_label(btn, entities[i].friendly_name);
    }
}

// --- More / status tile -----------------------------------------------------

static void populate_more_tile(lv_obj_t *content)
{
    wifi_ap_record_t ap_info;
    char wifi_text[64];
    if (esp_wifi_sta_get_ap_info(&ap_info) == ESP_OK) {
        snprintf(wifi_text, sizeof(wifi_text), "Wi-Fi: %s (%d dBm)", (char *)ap_info.ssid, ap_info.rssi);
    } else {
        snprintf(wifi_text, sizeof(wifi_text), "Wi-Fi: not connected");
    }
    create_label(content, wifi_text);
    create_label(content, home_assistant_connected ? "Home Assistant: connected" : "Home Assistant: offline");
    char version_text[48];
    snprintf(version_text, sizeof(version_text), "Mnemote %s", ota_update_running_version());
    create_label(content, version_text);
}

// --- Tileview scaffolding ----------------------------------------------------

typedef void (*tile_populate_fn_t)(lv_obj_t *content);

static const tile_populate_fn_t TILE_POPULATE_FNS[TILE_COUNT] = {
    populate_home_tile,
    populate_light_tile,
    populate_media_tile,
    populate_scenes_tile,
    populate_climate_tile,
    populate_climate_sensors_tile,
    populate_switch_tile,
    populate_cover_tile,
    populate_humidifier_tile,
    populate_more_tile,
};

// Re-fetches and rebuilds one tile's content from Home Assistant. Called
// once eagerly for the Home tile at startup, and again every time the
// user swipes onto a given tile, so data is never stale from a previous
// visit -- see docs/en/home-assistant.md "Polling interval".
static void refresh_tile(tile_index_t index)
{
    lv_obj_t *content = tile_content[index];
    lv_obj_clean(content);
    TILE_POPULATE_FNS[index](content);
}

// Set by tileview_value_changed_cb, consumed by ui_tick(). The tile
// population functions make blocking HTTP calls (ha_client_*), so they
// must never run directly inside the tileview's swipe/gesture event --
// doing so used to freeze the whole touch/swipe pipeline for seconds
// whenever Home Assistant was slow or unreachable (worst case: the full
// HTTP_TIMEOUT_MS per call). Deferring the actual fetch to the next
// ui_tick() keeps every swipe instant regardless of network state --
// see docs/en/troubleshooting.md "Swiping feels stuck".
static bool tile_refresh_pending;

static void tileview_value_changed_cb(lv_event_t *e)
{
    lv_obj_t *tv = lv_event_get_target(e);
    lv_obj_t *act_tile = lv_tileview_get_tile_act(tv);

    if (act_tile == wrap_sentinel_tile) {
        lv_obj_set_tile_id(home_screen, 0, 0, LV_ANIM_OFF);
        return;
    }

    for (int i = 0; i < TILE_COUNT; i++) {
        if (tile_content[i] != NULL && lv_obj_get_parent(tile_content[i]) == act_tile) {
            active_tile = (tile_index_t)i;
            active_col_id = tile_col_ids[i];
            if (active_tile != TILE_HOME) {
                lv_obj_clean(tile_content[active_tile]);
                create_label(tile_content[active_tile], "Loading...");
                tile_refresh_pending = true;
            } else if (home_weather_label != NULL && lv_label_get_text(home_weather_label)[0] == '\0') {
                // Home became visible again with no weather text (e.g.
                // the very first fetch hadn't landed yet, or it failed)
                // -- request a retry on the next tick rather than
                // waiting up to 5 minutes. Deferred to ui_tick(), not
                // fetched here directly, for the same reason tile
                // population is deferred -- see "Swiping feels stuck".
                weather_refresh_countdown = 0;
            }
            break;
        }
    }
}


static lv_obj_t *build_tile(lv_obj_t *tileview, int col_id, tile_index_t index)
{
    lv_obj_t *tile = lv_tileview_add_tile(tileview, col_id, 0, LV_DIR_HOR);
    lv_obj_set_style_pad_all(tile, 10, 0);
    lv_obj_set_style_pad_row(tile, 8, 0);
    lv_obj_set_flex_flow(tile, LV_FLEX_FLOW_COLUMN);

    // Header: the tile name in white, a short violet bar under it (the
    // dashboard's section style) -- calm, and clear which screen you're on.
    lv_obj_t *title = create_label(tile, TILE_TITLES[index]);
    lv_obj_set_style_text_font(title, &lv_font_montserrat_20, 0);
    lv_obj_t *bar = lv_obj_create(tile);
    lv_obj_remove_style_all(bar);
    lv_obj_set_size(bar, 28, 3);
    lv_obj_set_style_radius(bar, 2, 0);
    lv_obj_set_style_bg_color(bar, lv_color_hex(UI_ACCENT_COLOR_HEX), 0);
    lv_obj_set_style_bg_opa(bar, LV_OPA_COVER, 0);

    lv_obj_t *content = lv_obj_create(tile);
    lv_obj_remove_style_all(content);
    lv_obj_set_size(content, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_flex_grow(content, 1);
    lv_obj_set_flex_flow(content, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_style_pad_row(content, 6, 0);
    lv_obj_set_scroll_dir(content, LV_DIR_VER);

    tile_content[index] = content;
    tile_objects[index] = tile;
    tile_col_ids[index] = col_id;
    return tile;
}

// Builds a fresh tileview containing only the tiles where keep[i] is
// true, at sequential column positions (no gaps). Deletes the previous
// tileview first if there was one.
//
// NOTE: this used to *delete individual tiles* from the already-built,
// already-on-screen tileview instead of rebuilding it whole. That broke
// swipe navigation entirely (LVGL's tileview appears to cache/derive its
// valid-scroll-position bookkeeping from the tile set at the time it was
// built, and removing children after the fact left it unable to find any
// tile to snap to). A full rebuild with sequential column ids is the
// robust approach -- see docs/en/troubleshooting.md "Swipe navigation
// breaks after tile pruning".
static void rebuild_tileview(const bool keep[TILE_COUNT])
{
    // Build and lv_scr_load() the new screen BEFORE deleting the old
    // one. Deleting the *active* screen (lv_obj_del on the object
    // lv_scr_act() currently points to) leaves LVGL's internal
    // "active screen" pointer dangling until the next lv_scr_load(),
    // and anything touched in between (even just constructing the new
    // tileview) crashed with a null/garbage-object dereference deep
    // inside LVGL -- see docs/en/troubleshooting.md "Tileview rebuild
    // crashes the device".
    lv_obj_t *old_screen = home_screen;

    home_screen = lv_tileview_create(NULL);
    style_screen_black(home_screen);
    lv_obj_add_event_cb(home_screen, tileview_value_changed_cb, LV_EVENT_VALUE_CHANGED, NULL);

    int col_id = 0;
    for (int i = 0; i < TILE_COUNT; i++) {
        if (keep[i]) {
            build_tile(home_screen, col_id++, (tile_index_t)i);
        } else {
            tile_content[i] = NULL;
            tile_objects[i] = NULL;
        }
    }
    last_col_id = col_id - 1;

    // Wrap-around sentinel -- see the comment above tileview_value_changed_cb.
    wrap_sentinel_tile = lv_tileview_add_tile(home_screen, col_id, 0, LV_DIR_HOR);
    lv_obj_set_style_bg_color(wrap_sentinel_tile, lv_color_hex(UI_BG_COLOR_HEX), 0);

    active_tile = TILE_HOME;
    active_col_id = 0;
    refresh_tile(TILE_HOME);
    lv_scr_load(home_screen);

    if (old_screen != NULL) {
        lv_obj_del(old_screen);
    }
}

// Rebuilds the tileview without domains Home Assistant reports zero
// entities for (e.g. no cover.* if the user has no covers), so swiping
// never lands on an empty "No X entities found" tile. Call once, after
// Wi-Fi/Home Assistant are up (app_main.c calls this right after
// ha_client_init()). Home and More are never pruned
// (PRUNABLE_TILE_DOMAINS[i] == NULL for them). A no-op (no rebuild) if
// every domain has at least one entity.
void ui_prune_empty_tiles(void)
{
    bool keep[TILE_COUNT];
    bool any_pruned = false;

    for (int i = 0; i < TILE_COUNT; i++) {
        if (i == TILE_CLIMATE_SENSORS) {
            // Special case: filtered query, not a plain domain string --
            // see ha_client_list_climate_sensors().
            size_t count = ha_client_list_climate_sensors(shared_entity_buffer, 1);
            bool empty = (count == 0 && ha_client_is_reachable());
            keep[i] = !empty;
            any_pruned = any_pruned || empty;
            continue;
        }
        const char *domain = PRUNABLE_TILE_DOMAINS[i];
        if (domain == NULL) {
            keep[i] = true;
            continue;
        }
        size_t count = ha_client_list_domain_entities(domain, shared_entity_buffer, 1);
        bool empty = (count == 0 && ha_client_is_reachable());
        keep[i] = !empty;
        any_pruned = any_pruned || empty;
        // Temporary diagnostic to distinguish "genuinely zero entities"
        // from "the request failed" while pruning -- both otherwise look
        // identical from the outside (the tile is just missing). See
        // docs/en/troubleshooting.md "Tiles missing that should exist".
        ESP_LOGI(TAG, "Prune check: domain='%s' count=%d reachable=%d -> keep=%d",
                 domain, (int)count, ha_client_is_reachable(), keep[i]);
    }

    if (any_pruned) {
        rebuild_tileview(keep);
    }
}

// --- Public API --------------------------------------------------------------

void ui_init(void)
{
    shared_entity_buffer = malloc(sizeof(ha_entity_ref_t) * UI_MAX_ENTITY_ROWS);

    // Accent the stock theme with the Mnemosyneum colors so built-in parts
    // (scrollbars, switch/slider indicators, pressed states) match.
    lv_disp_t *disp = lv_disp_get_default();
    lv_theme_t *theme = lv_theme_default_init(disp, lv_color_hex(UI_ACCENT_COLOR_HEX),
                                              lv_color_hex(UI_ACCENT_COLOR2_HEX), false, LV_FONT_DEFAULT);
    lv_disp_set_theme(disp, theme);

    bool keep_all[TILE_COUNT];
    for (int i = 0; i < TILE_COUNT; i++) {
        keep_all[i] = true;
    }
    rebuild_tileview(keep_all);

    ESP_LOGI(TAG, "UI initialized");
}

// Climate/Cover/Sensors tiles are otherwise only populated once, when
// the user first swipes to them (tile_refresh_pending) -- unlike
// Light/Switch/Humidifier, which already re-poll every tick via
// refresh_toggle_rows(). Left alone, a value shown there could go stale
// or stuck-on-error indefinitely if the user just leaves that tile open.
// This gives them the same "auto-recovery" on a slower cadence (full
// tile repopulation is heavier than a plain state poll) -- per direct
// user feedback asking for auto-recovery to cover more than just
// switches.
#define STATIC_TILE_REFRESH_INTERVAL_TICKS 15
static uint32_t static_tile_refresh_countdown;

void ui_tick(void)
{
    // The Home tile's clock/battery/Wi-Fi row is cheap to refresh and
    // harmless to update even while a different tile is visible.
    update_clock_labels();
    update_wifi_label();
    update_battery_label();
    update_ha_status_label();

    if (weather_refresh_countdown == 0) {
        weather_refresh_countdown = WEATHER_REFRESH_INTERVAL_TICKS;
        update_weather_label();
    } else {
        weather_refresh_countdown--;
    }

    if (tile_refresh_pending) {
        tile_refresh_pending = false;
        refresh_tile(active_tile);
        static_tile_refresh_countdown = STATIC_TILE_REFRESH_INTERVAL_TICKS;
    } else if (active_tile == TILE_LIGHT || active_tile == TILE_SWITCH || active_tile == TILE_HUMIDIFIER) {
        refresh_toggle_rows();
    } else if (active_tile == TILE_CLIMATE || active_tile == TILE_COVER || active_tile == TILE_CLIMATE_SENSORS) {
        if (static_tile_refresh_countdown == 0) {
            static_tile_refresh_countdown = STATIC_TILE_REFRESH_INTERVAL_TICKS;
            refresh_tile(active_tile);
        } else {
            static_tile_refresh_countdown--;
        }
    }
}

void ui_set_home_assistant_connected(bool connected)
{
    if (connected != home_assistant_connected) {
        ESP_LOGI(TAG, "Home Assistant %s", connected ? "connected" : "unreachable");
    }
    home_assistant_connected = connected;
}
