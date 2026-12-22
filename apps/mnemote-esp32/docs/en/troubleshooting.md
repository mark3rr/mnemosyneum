# Troubleshooting

## `idf.py: command not found`

The ESP-IDF environment is per-shell and not persistent. Run
`. $HOME/esp/esp-idf/export.sh` (directly, not through a pipe — see
below) in the current terminal before using `idf.py`.

## Sourcing `export.sh` through a pipe doesn't set env vars

`source ~/esp/esp-idf/export.sh | tail -50` looks like it worked (prints
"Done!") but `idf.py` is still not found afterwards. Piping runs the left
side of the pipe in a subshell, so any variables it exports (`PATH`,
`IDF_PATH`, ...) disappear when the subshell exits. Always run
`source .../export.sh` directly, redirecting to a file if you want to
capture the log: `source .../export.sh > /tmp/idf_export.log 2>&1`.

## Board not found / wrong serial port

The ESP32-C6 enumerates via native USB-Serial-JTAG as
`/dev/cu.usbmodemXXXX` on macOS — no external driver needed. The exact
number can change between USB reconnects/reboots/cable swaps. Run
`ls /dev/cu.usbmodem*` right before flashing rather than hardcoding a
port. If nothing shows up: check the USB-C cable is a data cable (not
charge-only), and check `system_profiler SPUSBDataType | grep -A5 JTAG`
for an entry with Vendor ID `0x303a` (Espressif).

## Home Assistant shows OFFLINE but Wi-Fi is connected

Check, in order:
1. Is the base URL reachable from the same network the panel is on
   (`http://<host>:8123` — try it from a browser on the same Wi-Fi)?
   `homeassistant.local` mDNS names sometimes don't resolve from
   embedded devices — prefer a plain IP address if mDNS is unreliable.
2. Is the long-lived access token still valid (not revoked/regenerated)?
3. Is the entity_id spelled exactly as in Home Assistant (case-sensitive,
   full `domain.object_id`)?

## A media player button does nothing

Home Assistant integrations vary in which services they implement for a
given `media_player` entity. Check the entity's `supported_features`
attribute in Developer Tools → States before assuming a missing button is
a firmware bug — see `home-assistant.md`.

## Media/TV control buttons overlapped on screen

Seen once a real TV entity with many `supported_features` bits set at
once was available to test against (previously only stub entities). The
original layout put up to six fixed-70px buttons (power on, power off,
prev, pause, play, next) in a single non-wrapping flex row — more than
fit in the 172px screen width, so they rendered on top of each other
instead of just running off-screen. Fixed by redesigning the screen as a
remote-control-style layout (one row per function group: power / D-pad /
transport / volume / apps), with 44px buttons (3 per row fits
comfortably) and a single Power/Play-Pause button per row that switches
icon and target service based on the entity's *current* state, instead of
separate always-shown on/off or play/pause buttons. See
`docs/en/decisions.md` "Media/TV remote".

## D-pad / Home / Back / Menu buttons don't appear (or do nothing) for a TV entity

The generic `media_player` domain has no concept of D-pad navigation at
all — those buttons only appear when the firmware detects a supported
integration from the entity's own attributes (`adb_response` present →
Android TV/Fire TV via `androidtv.adb_command`; `sound_output` present →
LG webOS via `webostv.button`/`webostv.command`). If neither attribute is
present, the entity's integration isn't one of the two currently
supported, and only the generic power/transport/volume/source controls
show. Check the entity's attributes in Developer Tools → States to
confirm which one applies. See `docs/en/decisions.md` "Media/TV remote"
for why this is attribute-detected rather than user-configured.

## Fire TV: power on, volume, and mute don't work

Three distinct causes, found via live testing against a real Fire TV
Stick entity:

- **Volume doesn't work at all**: confirmed in home-assistant/core's
  androidtv `media_player.py` -- `FireTVDevice` (as opposed to
  `AndroidTVDevice`) simply doesn't implement volume control. An
  ADB-keyevent fallback (`androidtv.adb_command` with `VOLUME_UP`/
  `VOLUME_DOWN`/`MUTE`) is used, but even that often has no audible effect
  since Fire TV sticks typically route hardware volume to the TV over
  HDMI-CEC rather than handling it in Fire OS software.
- **Power on doesn't work (power off does)**: `androidtv.adb_command`
  needs ADB to already be reachable over the network. `turn_off` sends
  its command while the device is still awake and reachable; by the time
  you press "on", a sleeping Fire TV has usually dropped its ADB
  connection, so there's nothing to send the wake command to. This is a
  well-known limitation of ADB-based control, not specific to this panel.
- **Fix used here**: if a paired LG webOS TV entity exists in the same
  Home Assistant instance (detected the same way as the D-pad flavor,
  see below), Power and Volume on the Fire TV screen are sent to *that*
  entity instead of the Fire TV's own -- mirroring how a real Fire TV
  remote's power/volume buttons go straight to the TV over HDMI-CEC while
  D-pad/apps go to the streaming stick. See `docs/en/decisions.md`
  "Media/TV remote".

## Mute button did nothing

`media_player.volume_mute` is not like `volume_up`/`volume_down` --
Home Assistant requires an `is_volume_muted` (boolean) field in the
service call, and silently rejects the call without it. The initial
implementation only sent `entity_id`, so every mute press failed. Fixed
by reading the entity's current `is_volume_muted` attribute and sending
its inverse.

## Crash inside LVGL (`lv_obj_set_x` / `lv_obj_get_local_style_prop`, Load access fault, MTVAL near 0x20)

Seen during initial UI bring-up, a few hundred ms after boot (right as
Wi-Fi setup mode started, though Wi-Fi was not the cause). Root cause:
LVGL's internal memory pool (`CONFIG_LV_MEM_SIZE_KILOBYTES`, inherited as
48 from the official demo) was sized for that demo's much simpler UI.
Our Home screen (status row + 2x2 grid of tiles + labels) got close to
filling it; once LVGL couldn't allocate, later heap operations corrupted
the allocator's internal metadata (`lv_tlsf`), causing a null-pointer
style crash on an unrelated object shortly after.

Fix: raised `CONFIG_LV_MEM_SIZE_KILOBYTES` to 128 in `sdkconfig.defaults`
and the LVGL port task stack from 8 KB to 10 KB (matching the official
demo's value) in `app_main.c`. If UI complexity grows further and this
recurs, raise the pool size again rather than trying to shrink the UI to
fit — 512 KB SRAM total leaves plenty of headroom.

## Wi-Fi setup page: password/SSID silently wrong after submitting

Symptom: the device connects to `Mnemote-Setup`, the form is submitted
successfully ("Saved. Restarting..."), but the device falls back to
setup mode again with `Wi-Fi disconnected, reason code 201` (SSID not
found) or `reason code 15` (4-way handshake timeout, i.e. wrong
password) — even though the values entered looked correct.

Root cause found in this project: `application/x-www-form-urlencoded`
form submissions percent-encode spaces (`+`) and special characters
(`%XX`) — a password containing `!` is sent as `%21`, a network name
with a space is sent with `+`. The firmware's form handler wasn't
decoding this, so it stored the literal encoded text as the "password"/
"SSID", which obviously doesn't match the real network. Fixed by adding
`url_decode()` in `wifi_provisioning.c` (`+` → space, `%XX` → byte) and
applying it to every field.

Also check for a case mismatch: Wi-Fi SSIDs are case-sensitive
(`Waldkauz` ≠ `waldkauz`) — verify the exact spelling from the phone's
own Wi-Fi settings screen, not from memory. The setup form intentionally
shows the password in plain text (not masked) and disables
autocapitalize/autocorrect on every field specifically so what you see
is what gets sent.

## Setup page: HTTP 405 "Method not allowed" for `/save`

Seen once in the server log (`Method '1' not allowed for URI '/save'` —
method `1` = GET in ESP-IDF's http_parser enum). Likely cause: a phone's
automatic captive-portal-detection browser (iOS Captive Network
Assistant / Android's equivalent) probed the page in a way that didn't
properly POST the form. If this happens: open a normal browser tab to
`http://192.168.4.1` manually (after joining `Mnemote-Setup`) instead of
relying on any auto-popped-up captive portal prompt, then submit the
form from there.

## Setup page: device crashes (Guru Meditation, Stack protection fault) right after submitting

Two distinct stack-overflow bugs hit this project, both with the same
underlying cause: a buffer big enough to hold a real long-lived Home
Assistant token (or a real, non-placeholder Wi-Fi password) that was
declared as a local (stack) variable in a function running on a task
with a small default stack:

1. `setup_page_post_handler()` (`wifi_provisioning.c`) — runs on the
   httpd worker task. A 2KB `char body[2048]` plus a ~740-byte
   `device_config_t` on that task's stack overflowed it the first time a
   full-length token was actually submitted (placeholder/short test
   values never triggered it). Fixed by heap-allocating both
   (`malloc`/`free`) instead of stack-allocating them, and raising the
   httpd task's `stack_size` to 8192 as extra headroom.
2. `ha_client_get_state()` / `ha_client_call_service()` (`ha_client.c`)
   — a 4KB `char response[HTTP_RESPONSE_BUFFER_SIZE]` stack buffer,
   fine on the LVGL task (10KB stack) but not on the main/`app_main`
   task (much smaller default stack), which is what actually runs
   `ui_tick()` → tile population. Fixed the same way: heap-allocated,
   plus `CONFIG_ESP_MAIN_TASK_STACK_SIZE=8192` in `sdkconfig.defaults`
   as a safety margin.

General lesson for this codebase: any buffer sized for "the largest
realistic input" (tokens, long entity_ids, HTTP response bodies) should
be heap-allocated, not a local array, unless you've specifically checked
the stack size of every task that might call that function — this
project has at least three different task stack sizes in play (LVGL
~10KB, main/app_main 8KB after the fix above, httpd worker 8KB after the
fix above) and a function doesn't know which one it's running on.

## Home Assistant returns HTTP 400 for entity discovery (`Template query for domain 'X' failed`)

The template used to discover entities per domain
(`ha_client_list_domain_entities()`) originally sliced Home Assistant's
`states.<domain>` object directly: `states.light[:60]`. That object is a
proxy, not a plain Python list, and doesn't support slice syntax —
rendering the template raises an error, which Home Assistant reports as
HTTP 400 (not a more specific error). Every domain query failed
identically. Fixed by converting to a real list first:
`(states.light | list)[:60]`.

If you see this again with a different template, the general lesson is
the same: Home Assistant template errors surface only as a 400 with no
detail via the REST API — check the exact template syntax against a
working example in Developer Tools → Template in the Home Assistant UI
itself, which shows the actual Jinja error message.

## Some entities always return 404 (long entity_ids)

`ha_entity_ref_t.entity_id` was originally sized at 48 characters, which
silently truncated longer real-world entity_ids from certain
integrations (seen with an Anker Solarbank integration generating names
like `switch.werkstatt_solarbank_2_e1600_pro_erlaube_entladung`, well
over 48 chars). The truncated string doesn't match any real entity, so
every subsequent state lookup 404s. Raised `HA_ENTITY_ID_MAX_LEN` to 96
in `ha_client.h` (and the URL buffers in `ha_client.c` to 256 to match).
If this recurs with an even longer entity_id from some other
integration, raise it again rather than assuming 96 is a hard ceiling.

## Weather widget (or anything else on the Home tile) crashes right at boot

`ha_client_*` functions must not be called before `ha_client_init()` has
run. `populate_home_tile()` runs once during `ui_init()`, which happens
*before* Wi-Fi/Home Assistant setup in `app_main.c` — calling an
`ha_client_*` function from there uses an empty `base_url`, which
produces a malformed URL (`/api/template` instead of
`http://host:8123/api/template`), makes `esp_http_client_init()` return
NULL, and crashes the next call on that NULL handle. This is now guarded
against in `ha_client.c` (`is_configured()` returns false / a no-op
early return instead of proceeding with an empty `base_url`), but the
real fix is still: don't call `ha_client_*` functions from code that
runs during `ui_init()` — only from `ui_tick()` or later, once the main
loop (and therefore Wi-Fi/HA setup) has actually run.

## Swiping between tiles feels stuck / unresponsive

If a tile's `populate_*` function makes its Home Assistant HTTP call(s)
directly inside the tileview's swipe/gesture event handler, the LVGL
task is blocked for the duration of that call — worst case, the full
`HTTP_TIMEOUT_MS` if Home Assistant is slow or unreachable, which feels
exactly like the touchscreen has stopped responding. Fixed by deferring
the actual fetch to the next `ui_tick()` cycle (`tile_refresh_pending` in
`ui.c`): the swipe itself always completes instantly and shows
"Loading..." until the next tick (≤1s later) replaces it with real data.
If you add a new gesture-triggered action that talks to Home Assistant,
follow the same pattern rather than calling `ha_client_*` synchronously
inside an LVGL event callback.

## Tile pruning (or any screen swap) crashes the device (Guru Meditation, Load access fault in LVGL layout code)

If you delete the currently *active* screen (`lv_obj_del()` on the
object `lv_scr_act()` currently points to) before loading its
replacement, LVGL's internal active-screen pointer is left dangling
until the next `lv_scr_load()` -- and anything touched in between (even
just constructing the new screen) can crash with a null/garbage-object
dereference deep inside LVGL's layout code (`lv_obj_set_x` /
`lv_obj_get_local_style_prop`). This hit `ui.c`'s tileview-rebuild
function (used for pruning empty domain tiles): it deleted the old
tileview, built the new one, *then* loaded it. Fixed by reordering:
build the new screen, `lv_scr_load()` it, *then* delete the old one.
General rule: never delete a screen object without first loading a
different screen to replace it as the active one.

## Wrap-around / edge-swipe gestures don't do anything on a tileview

`LV_EVENT_GESTURE` does not fire for a swipe that a scrollable widget
(like `lv_tileview`) already consumes as its own scrolling -- it only
fires for gestures on objects that *aren't* handling the drag as scroll
themselves. An attempt to wrap swipe-past-the-last-tile back to Home by
listening for `LV_EVENT_GESTURE` on the tileview silently did nothing.
Fixed by using the tileview's own, already-working snap mechanism
instead: an invisible extra tile placed right after the last real tile
immediately (`LV_ANIM_OFF`) redirects to Home once landed on via a
normal `LV_EVENT_VALUE_CHANGED` (which *does* fire reliably for
tile-to-tile snapping) -- see `wrap_sentinel_tile` in `ui.c`.

## German umlauts (ä/ö/ü/ß) render as empty boxes

LVGL's built-in Montserrat fonts only include Basic Latin plus a small
number of individually-added extra glyphs (e.g. the degree sign, used
for temperatures) -- not the broader Latin-1 Supplement block that
covers accented Latin characters. Text from Home Assistant (entity
friendly names) containing umlauts rendered as missing-glyph boxes.
Fixed pragmatically by transliterating to the common German ASCII
spelling (ä→ae, ö→oe, ü→ue, ß→ss) in `ha_client.c`
(`transliterate_german_umlauts()`) rather than building a custom LVGL
font with full Latin-1 coverage, which is more than this v1 UI needs. If
other accented characters (e.g. French, Spanish) become relevant later,
either extend that function or invest in a custom font build.

## A value displays with a literal "None" appended (e.g. "45.2None")

A Jinja expression like `{{ s.attributes.unit_of_measurement }}` renders
the literal text `None` if that attribute is missing on a given entity
-- some sensors (even ones matching a device_class filter) don't report
a unit. Always guard optional attributes with `| default('')` in
Home-Assistant-side templates used by this firmware, e.g.
`{{ s.attributes.unit_of_measurement | default('') }}`.

## Temp/Humidity tile shows unrelated equipment sensors (e.g. solar inverter data)

Filtering `sensor.*` by `device_class: temperature` (or `humidity`)
catches *any* matching sensor, including equipment that happens to
report its own internal temperature -- solar inverters and batteries
are common examples. Home Assistant has no device_class distinguishing
"room climate" from "equipment telemetry". Worked around with a
pragmatic entity_id keyword exclusion list in `ha_client.c`
(`CLIMATE_SENSOR_EXCLUDE_KEYWORDS`) -- not a generalizable solution, but
directly addresses the specific noise found via live testing. If new
unrelated equipment shows up here again, add its keyword to that list.

## General approach when something doesn't work

1. Read the actual error / serial log output, don't guess.
2. Check official ESP-IDF / Waveshare / Home Assistant documentation for
   the specific symptom.
3. Check the official Waveshare example code for how they solved it.
4. If still stuck, note it here with the exact symptom and what was
   tried, even if unresolved — a documented "known issue" is more useful
   than a silently repeated failed attempt.

## Dark background shows as bright blue

A very dark navy (e.g. `#060912`) that looks near-black on a monitor shows
as a bright, saturated blue on this LCD. Cause: the panel's response to
low blue values; not an RGB/BGR or byte-swap bug (black, white and the
accents render correctly). Fix: use pure black (`#000000`) for large areas
and keep color for small accents. See `decisions.md` (2026-12-22).
