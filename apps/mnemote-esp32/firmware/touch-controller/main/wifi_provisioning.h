#pragma once

#ifdef __cplusplus
extern "C" {
#endif

// Connects to Wi-Fi using the credentials stored in NVS. If none are
// stored, or the stored ones fail to connect, this opens a temporary
// setup access point ("Mnemote-Setup", open network) serving a small
// configuration page at http://192.168.4.1/ where Wi-Fi and Home
// Assistant details can be entered. See docs/en/installation.md.
//
// Returns once connected as a Wi-Fi station. In the setup-AP case, this
// function does not return: submitting the form saves the new config and
// restarts the device (see device_config.c), so it reconnects fresh.
//
// on_status_change (optional, may be NULL) is called with a short
// human-readable status string whenever provisioning reaches a new stage
// (e.g. entering setup mode) -- lets the caller reflect it in the UI
// without this module needing to know anything about LVGL.
void wifi_provisioning_connect(void (*on_status_change)(const char *status_text));

#ifdef __cplusplus
}
#endif
