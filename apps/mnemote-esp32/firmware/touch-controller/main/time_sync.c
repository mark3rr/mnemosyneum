#include "time_sync.h"

#include <time.h>
#include "esp_netif_sntp.h"
#include "esp_log.h"

static const char *TAG = "time_sync";

// No reliable way to auto-detect the user's timezone without a location
// service (out of scope -- see CLAUDE.md "explicitly out of scope").
// Defaults to Central European Time; change this if the panel is used
// outside that timezone.
#define DEFAULT_TIMEZONE "CET-1CEST,M3.5.0,M10.5.0/3"

void time_sync_start(void)
{
    setenv("TZ", DEFAULT_TIMEZONE, 1);
    tzset();

    esp_sntp_config_t config = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
    esp_netif_sntp_init(&config);
    ESP_LOGI(TAG, "SNTP time sync started");
}
