"""Keeps the last seconds of microphone audio in PSRAM and, once a wake word turned
out to be real, sends that short clip to the wake word recorder in the home network."""

import esphome.codegen as cg
from esphome.components import microphone
from esphome.components.esp32 import include_builtin_idf_component
import esphome.config_validation as cv
from esphome.const import CONF_DURATION, CONF_ID, CONF_MICROPHONE, CONF_URL

DEPENDENCIES = ["microphone", "psram", "network"]
AUTO_LOAD = ["audio"]

wake_clips_ns = cg.esphome_ns.namespace("wake_clips")
WakeClips = wake_clips_ns.class_("WakeClips", cg.Component)

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(WakeClips),
        cv.Required(CONF_MICROPHONE): microphone.microphone_source_schema(),
        # Empty = never send anything.
        cv.Optional(CONF_URL, default=""): cv.string,
        cv.Optional(CONF_DURATION, default="2s"): cv.All(
            cv.positive_time_period_milliseconds,
            cv.Range(min=cv.TimePeriod(seconds=1), max=cv.TimePeriod(seconds=4)),
        ),
    }
).extend(cv.COMPONENT_SCHEMA)

FINAL_VALIDATE_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_MICROPHONE): microphone.final_validate_microphone_source_schema(
            "wake_clips", sample_rate=16000
        )
    },
    extra=cv.ALLOW_EXTRA,
)


async def to_code(config):
    include_builtin_idf_component("esp_http_client")
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    source = await microphone.microphone_source_to_code(config[CONF_MICROPHONE], passive=True)
    cg.add(var.set_source(source))
    cg.add(var.set_url(config[CONF_URL]))
    cg.add(var.set_duration_ms(config[CONF_DURATION].total_milliseconds))
