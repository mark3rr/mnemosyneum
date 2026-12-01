# Controlling a GPU fan by GPU temperature

🇬🇧 **English** · 🇩🇪 [Deutsch](../../../wiki/04-betrieb/gpu-luefter.md)

How to drive a mainboard fan by the graphics card's temperature instead of
the CPU's. Meant for passively cooled data-centre cards that get their
airflow from a fan shroud on a mainboard header.

---

## Goal

After this article the `mnemosyneum-gpu-fan` service drives one fan header
of your mainboard by GPU temperature: quiet at idle, full speed when the
card gets hot.

---

## Prerequisites

- An NVIDIA graphics card, `nvidia-smi` works.
- The fan sits on a PWM header of the mainboard (4-pin).
- Linux can **control** that header, not just read it. On some boards the
  bundled sensor driver is read-only; then an additional driver for the fan
  chip is needed (often a DKMS package).

---

## Step-by-step guide

1. **Find the fan chip:**
   ```
   grep . /sys/class/hwmon/hwmon*/name
   ```
   You want the chip with entries such as `fan1_input` and `pwm1`.
2. **Check it can control:** `ls -l /sys/class/hwmon/hwmonN/pwm1` must show
   `-rw-`. If it only shows `-r--`, a controlling driver is missing.
3. **Identify the header:** spin one channel up briefly and see which fan
   speeds up (then hand it back to the BIOS):
   ```
   H=/sys/class/hwmon/hwmonN
   echo 1 > $H/pwm3_enable; echo 255 > $H/pwm3; sleep 8; grep . $H/fan*_input
   echo 2 > $H/pwm3_enable
   ```
4. **Create the config** in `/etc/mnemosyneum/gpu-fan.conf`:
   ```
   GPU_FAN_HWMON=<chip name from step 1>
   GPU_FAN_PWM=<channel number from step 3>
   # optional: GPU_FAN_MODULE=<kernel module>  GPU_FAN_TEMP_LOW=45
   #           GPU_FAN_TEMP_HIGH=75            GPU_FAN_PWM_MIN=90
   ```
5. **Start the service:** `systemctl enable --now mnemosyneum-gpu-fan`
   (the installer sets up the unit, but it only starts once the config
   exists).

**Curve:** up to 45 °C the fan runs at about 35 %, above that the speed
rises evenly, from 75 °C full speed.

**Several GPUs:** with one channel (`GPU_FAN_PWM=3`) the fan follows the
hottest card. With one channel per card (`GPU_FAN_PWM="3 2"`) channel 3
follows GPU 0 and channel 2 follows GPU 1. For cards without their own fan
the dashboard shows that header's speed (rpm).

**Case fans too:** with `GPU_FAN_CASE_PWM=2` (the case fans' channel)
they speed up as soon as the GPU gets warm. Because they also cool the CPU,
the higher demand of GPU (45–75 °C) and CPU (50–80 °C) wins. They never run
below `GPU_FAN_CASE_MIN` (default 110 ≈ 43 %).

**If the airflow is not enough** (the card reaches 85 °C or more at full
fan speed and throttles), you can cap its power in
`/etc/mnemosyneum/gpu.conf`. The `mnemosyneum-gpu-persistence` service applies
the values on every start:

```
GPU_POWER_LIMIT=55    # watts for all GPUs
GPU_CLOCK_MAX=1500    # MHz; some cards otherwise hold their top clock while a model is loaded
```

Then: `systemctl restart mnemosyneum-gpu-persistence`.

---

## Verification

- `systemctl is-active mnemosyneum-gpu-fan` shows `active`.
- `nvidia-smi --query-gpu=temperature.gpu --format=csv` and
  `cat /sys/class/hwmon/hwmonN/fanM_input` match: warmer card, faster fan.

---

## Common errors

- **"is not writable (read-only driver?)":** the sensor driver can only
  read. Install a controlling driver for the fan chip.
- **"hwmon '…' not found":** wrong chip name or module not loaded; set
  `GPU_FAN_MODULE`.
- **Wrong fan spins:** redo step 3 to find the right channel.

**Safety net:** if the card returns no temperature, the fan runs at full
speed.

---

## Undo

`systemctl disable --now mnemosyneum-gpu-fan`. On stop, the BIOS curve takes
over again.

---

## Further reading

- [Monitoring](monitoring.md)
- [Ollama](../02-dienste/ollama.md)
