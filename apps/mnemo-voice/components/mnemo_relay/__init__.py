"""The way to Mnemosyneum without Home Assistant: records a question, sends it encrypted over
the relay on the web space (same protocol as the Mnemo-Terminal) and plays the spoken answer.
Relay access and further Wi-Fi networks are entered over USB and stay in the device's NVS."""

from esphome import automation
import esphome.codegen as cg
from esphome.components import microphone, speaker
from esphome.components.esp32 import include_builtin_idf_component
from esphome.components.wifi import request_wifi_network_slots
import esphome.config_validation as cv
from esphome.const import CONF_ID, CONF_MICROPHONE, CONF_SPEAKER

DEPENDENCIES = ["microphone", "speaker", "psram", "wifi", "improv_serial", "captive_portal"]
AUTO_LOAD = ["audio"]

ns = cg.esphome_ns.namespace("mnemo_relay")
MnemoRelay = ns.class_("MnemoRelay", cg.Component)

MAX_EXTRA_NETWORKS = 4
EVENTS = {
    "on_thinking": [],
    "on_text": [(cg.std_string, "x")],  # the question as it was understood, "" = nothing
    "on_reply": [],
    "on_error": [(cg.std_string, "x")],
    "on_end": [],
}

CONFIG_SCHEMA = cv.Schema(
    {
        cv.GenerateID(): cv.declare_id(MnemoRelay),
        cv.Required(CONF_MICROPHONE): microphone.microphone_source_schema(),
        cv.Required(CONF_SPEAKER): cv.use_id(speaker.Speaker),
        **{cv.Optional(e): automation.validate_automation(single=True) for e in EVENTS},
    }
).extend(cv.COMPONENT_SCHEMA)

FINAL_VALIDATE_SCHEMA = cv.Schema(
    {
        cv.Required(CONF_MICROPHONE): microphone.final_validate_microphone_source_schema(
            "mnemo_relay", sample_rate=16000
        )
    },
    extra=cv.ALLOW_EXTRA,
)


async def to_code(config):
    include_builtin_idf_component("esp_http_client")
    request_wifi_network_slots(MAX_EXTRA_NETWORKS + 1)
    cg.add_define("MNEMO_RELAY_MAX_NETWORKS", MAX_EXTRA_NETWORKS)
    var = cg.new_Pvariable(config[CONF_ID])
    await cg.register_component(var, config)
    source = await microphone.microphone_source_to_code(config[CONF_MICROPHONE], passive=True)
    cg.add(var.set_source(source))
    cg.add(var.set_speaker(await cg.get_variable(config[CONF_SPEAKER])))
    for event, args in EVENTS.items():
        if event in config:
            await automation.build_automation(getattr(var, f"get_{event}")(), args, config[event])
