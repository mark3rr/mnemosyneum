#pragma once

#include <stdbool.h>
#include <stddef.h>
#include "cJSON.h"

#ifdef __cplusplus
extern "C" {
#endif

// Minimal Home Assistant REST API client. See docs/en/home-assistant.md
// and docs/en/decisions.md for why REST (polling) was chosen over the
// WebSocket API or MQTT.
//
// Call ha_client_init() once, after Wi-Fi is connected and the device
// config (base URL + long-lived access token) has been loaded.
void ha_client_init(const char *base_url, const char *access_token);

// Fetches GET /api/states/<entity_id>. On success, returns true and sets
// *out_json to a cJSON object the caller owns (must cJSON_Delete it).
// The object has at least "state" and "attributes" keys, matching Home
// Assistant's response shape.
bool ha_client_get_state(const char *entity_id, cJSON **out_json);

// Calls POST /api/services/<domain>/<service> with a JSON body of
// {"entity_id": entity_id, ...extra_fields}. extra_fields may be NULL;
// if non-NULL, its keys are merged into the request body and it is
// always freed (ownership transferred to this call) regardless of the
// HTTP outcome.
bool ha_client_call_service(const char *domain, const char *service, const char *entity_id, cJSON *extra_fields);

// True if the most recent request succeeded. Used to drive the
// "HOME ASSISTANT / OFFLINE / Retrying..." UI state -- see
// docs/en/home-assistant.md "Error states".
bool ha_client_is_reachable(void);

// 48 was too small for some real-world entity_ids (e.g. long
// integration-generated names like
// "switch.werkstatt_solarbank_2_e1600_pro_erlaube_entladung") -- got
// silently truncated by strlcpy, producing an entity_id that doesn't
// exist and made every state lookup 404. See
// docs/en/troubleshooting.md "Long entity_ids get truncated".
#define HA_ENTITY_ID_MAX_LEN 96
#define HA_FRIENDLY_NAME_MAX_LEN 64

typedef struct {
    char entity_id[HA_ENTITY_ID_MAX_LEN];
    char friendly_name[HA_FRIENDLY_NAME_MAX_LEN];
} ha_entity_ref_t;

// Discovers every entity in a given domain (e.g. "light", "climate")
// directly from Home Assistant -- nothing is hardcoded on the device
// side. Uses Home Assistant's template API (POST /api/template) rather
// than GET /api/states, because the latter dumps every entity in the
// whole system with full attributes, which is far too large to hold in
// RAM on a PSRAM-less ESP32-C6. The template asks Home Assistant to do
// the filtering server-side and return only "entity_id|name" lines.
//
// Writes up to max_entities results into out_entities and returns the
// count actually written. Returns 0 (not necessarily an error -- check
// ha_client_is_reachable()) if the domain has no entities or the
// request failed.
size_t ha_client_list_domain_entities(const char *domain, ha_entity_ref_t *out_entities, size_t max_entities);

// Same idea as ha_client_list_domain_entities(), but for sensor.*
// entities filtered to device_class "temperature" or "humidity" --
// a curated, genuinely small/useful subset, unlike an unfiltered sensor
// dump (which is typically dozens of auto-generated diagnostic values
// on a real Home Assistant install -- see docs/en/decisions.md "Sensors
// tile removed").
//
// NOTE: unlike ha_client_list_domain_entities(), out_entities[i].friendly_name
// here already contains "<name>: <state><unit>" (e.g. "Living Room:
// 21.3°C") -- the value is baked into the template response itself, so
// no separate ha_client_get_state() call per entity is needed to display
// it (this is a read-only tile; entity_id is kept for completeness but
// isn't currently used for anything).
size_t ha_client_list_climate_sensors(ha_entity_ref_t *out_entities, size_t max_entities);

#ifdef __cplusplus
}
#endif
