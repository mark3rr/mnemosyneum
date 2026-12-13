# =============================================================================
# netzscan discovery source: Zigbee (zigbee2mqtt) (ADR-0176)
# -----------------------------------------------------------------------------
# Lists the paired Zigbee devices from the local zigbee2mqtt database -- no MQTT,
# no secrets. database.db holds one JSON object per device (ieeeAddr, type,
# manufName, modelId, powerSource); configuration.yaml maps the address to a
# friendly name. Zigbee devices have no IP, so the IP-based checks skip them;
# they appear in the device list with vendor, model and type.
# =============================================================================
import json
from pathlib import Path

NAME = "zigbee"
TITEL = "Zigbee"
BESCHREIBUNG = "Gekoppelte Zigbee-Geräte aus zigbee2mqtt (Hersteller, Modell, Typ). Keine IP, daher keine Port-Prüfungen."
STANDARD = True

DATA = Path(__file__).resolve().parents[3] / "services" / "smarthome" / "zigbee2mqtt" / "data"


def verfuegbar():
    return (DATA / "database.db").exists()


def interfaces():
    if not verfuegbar():
        return []
    return [{"id": "zigbee", "titel": "Zigbee-Netz (zigbee2mqtt)", "scanbar": True, "standard": True}]


def _freundliche_namen():
    namen = {}
    cfg = DATA / "configuration.yaml"
    if not cfg.exists():
        return namen
    ieee = None
    for zeile in cfg.read_text(errors="replace").splitlines():
        s = zeile.strip()
        m = s.strip("'\"")
        if s.startswith("'0x") or s.startswith("0x"):
            ieee = m.rstrip(":").strip("'\"")
        elif ieee and s.startswith("friendly_name:"):
            namen[ieee] = s.split(":", 1)[1].strip().strip("'\"")
            ieee = None
    return namen


def finde(auswahl, z, melde):
    if "zigbee" not in set(auswahl) or not verfuegbar():
        return {}
    melde("Zigbee-Geräte aus zigbee2mqtt")
    namen = _freundliche_namen()
    hosts = {}
    for zeile in (DATA / "database.db").read_text(errors="replace").splitlines():
        try:
            d = json.loads(zeile)
        except ValueError:
            continue
        ieee = d.get("ieeeAddr")
        if not ieee:
            continue
        name = namen.get(ieee, "")
        hosts[ieee] = {"id": ieee, "quelle": "zigbee", "typ": "zigbee",
                       "name": name if name and name != ieee else "",
                       "vendor": d.get("manufName", ""), "modell": d.get("modelId", ""),
                       "rolle": d.get("type", ""), "strom": d.get("powerSource", "")}
    return hosts
