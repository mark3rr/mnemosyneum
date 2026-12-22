#include "battery.h"

#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_log.h"

static const char *TAG = "battery";

// GPIO0 / ADC1_CH0, verified against the official schematic
// (docs/en/hardware.md). Divider is R21=200k/R22=100k -> VBAT = 3 * Vadc.
#define BATTERY_ADC_UNIT ADC_UNIT_1
#define BATTERY_ADC_CHANNEL ADC_CHANNEL_0
#define BATTERY_ADC_ATTENUATION ADC_ATTEN_DB_12
#define BATTERY_VOLTAGE_DIVIDER_RATIO 3.0f

// Typical 1S Li-ion range. Voltage sags under load and isn't linear, so
// this mapping is a coarse approximation -- see battery.h.
#define BATTERY_EMPTY_VOLTAGE 3.3f
#define BATTERY_FULL_VOLTAGE 4.2f

static adc_oneshot_unit_handle_t adc_handle;
static adc_cali_handle_t adc_cali_handle;
static bool adc_calibrated;

void battery_init(void)
{
    adc_oneshot_unit_init_cfg_t unit_cfg = {
        .unit_id = BATTERY_ADC_UNIT,
    };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit_cfg, &adc_handle));

    adc_oneshot_chan_cfg_t chan_cfg = {
        .bitwidth = ADC_BITWIDTH_DEFAULT,
        .atten = BATTERY_ADC_ATTENUATION,
    };
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc_handle, BATTERY_ADC_CHANNEL, &chan_cfg));

    adc_cali_curve_fitting_config_t cali_cfg = {
        .unit_id = BATTERY_ADC_UNIT,
        .chan = BATTERY_ADC_CHANNEL,
        .atten = BATTERY_ADC_ATTENUATION,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    adc_calibrated = (adc_cali_create_scheme_curve_fitting(&cali_cfg, &adc_cali_handle) == ESP_OK);
    if (!adc_calibrated) {
        ESP_LOGW(TAG, "ADC calibration unavailable, voltage readings will be less accurate");
    }
}

// A single one-shot ADC read is noisy enough (WiFi TX bursts sag the
// supply rail momentarily; plain ADC/quantization noise) that the
// displayed battery percentage visibly jumped up and down between
// updates -- found via direct user feedback while running on battery.
// Two layers of smoothing:
//  1. Average several back-to-back raw samples per call (cheap, cancels
//     out single-sample spikes).
//  2. An exponential moving average across *calls* (persists in
//     `smoothed_voltage`), so a batch of noisy samples still can't move
//     the displayed value far in one update.
// This trades a little responsiveness to genuine voltage changes for a
// stable-looking indicator -- the right tradeoff for a coarse battery
// icon, not a precision measurement (see battery.h).
#define BATTERY_SAMPLES_PER_READ 16
#define BATTERY_EMA_ALPHA 0.2f

float battery_read_voltage(void)
{
    if (!adc_calibrated) {
        return 0.0f;
    }

    int64_t raw_sum = 0;
    for (int i = 0; i < BATTERY_SAMPLES_PER_READ; i++) {
        int raw;
        ESP_ERROR_CHECK(adc_oneshot_read(adc_handle, BATTERY_ADC_CHANNEL, &raw));
        raw_sum += raw;
    }
    int raw_avg = (int)(raw_sum / BATTERY_SAMPLES_PER_READ);

    int millivolts;
    ESP_ERROR_CHECK(adc_cali_raw_to_voltage(adc_cali_handle, raw_avg, &millivolts));
    float voltage = (millivolts / 1000.0f) * BATTERY_VOLTAGE_DIVIDER_RATIO;

    static float smoothed_voltage = -1.0f;
    if (smoothed_voltage < 0.0f) {
        smoothed_voltage = voltage; // first read: no history to blend with yet
    } else {
        smoothed_voltage = BATTERY_EMA_ALPHA * voltage + (1.0f - BATTERY_EMA_ALPHA) * smoothed_voltage;
    }
    return smoothed_voltage;
}

uint8_t battery_voltage_to_percent(float voltage)
{
    if (voltage <= BATTERY_EMPTY_VOLTAGE) {
        return 0;
    }
    if (voltage >= BATTERY_FULL_VOLTAGE) {
        return 100;
    }
    float fraction = (voltage - BATTERY_EMPTY_VOLTAGE) / (BATTERY_FULL_VOLTAGE - BATTERY_EMPTY_VOLTAGE);
    return (uint8_t)(fraction * 100.0f);
}
