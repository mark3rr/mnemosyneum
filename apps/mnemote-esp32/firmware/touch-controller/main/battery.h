#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

void battery_init(void);

// Raw battery voltage in volts, read via the on-board 1/3 divider on
// GPIO0. See docs/en/hardware.md for the divider ratio and its source.
float battery_read_voltage(void);

// Coarse 1S Li-ion charge estimate from voltage alone (no fuel gauge IC
// on this board). This is intentionally approximate -- see
// docs/en/hardware.md "Battery percentage caveats" -- so treat it as a
// rough indicator, not a precise reading.
uint8_t battery_voltage_to_percent(float voltage);

#ifdef __cplusplus
}
#endif
