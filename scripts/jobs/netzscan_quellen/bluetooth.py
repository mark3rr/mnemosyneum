# =============================================================================
# netzscan discovery source: Bluetooth -- placeholder (ADR-0176)
# -----------------------------------------------------------------------------
# Bluetooth discovery is planned ("kommt noch"). The entry is shown so it is
# visible as an upcoming source, but it is not selectable yet (scanbar=False) and
# finds nothing. To implement later: a BLE scan (bluetoothctl / bleak) listing
# nearby devices with address, name and company (manufacturer) -- read-only.
# =============================================================================
NAME = "bluetooth"
TITEL = "Bluetooth"
BESCHREIBUNG = "Bluetooth-Geräte in Reichweite finden. Kommt noch – noch nicht wählbar."
STANDARD = False


def interfaces():
    return [{"id": "bluetooth", "titel": "Bluetooth (kommt noch)", "scanbar": False, "standard": False}]


def finde(auswahl, z, melde):
    return {}
