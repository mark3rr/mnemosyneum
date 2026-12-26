// Values of your installation: copy this file to site.h and fill it in. site.h is not in Git.
#pragma once

// Home first. The device uses the host name, not an IP address, because the server's
// certificate is issued for the name.
static const char *STATS_URL = "https://<server>:1443/api/stats";
static const char *API_HOME = "https://<server>:1443/v1/terminal";
// The router's remote port, only used without a relay.
static const char *API_AWAY = "https://<remote name>:13443/v1/terminal";

// Root certificate of your server (download on the dashboard), as PEM text.
static const char MNEMO_ROOT_CA[] =
    "-----BEGIN CERTIFICATE-----\n"
    "...\n"
    "-----END CERTIFICATE-----\n";
