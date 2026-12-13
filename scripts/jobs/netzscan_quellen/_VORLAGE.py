# =============================================================================
# Template for a netzscan discovery source (ADR-0176). Copy this file, rename it,
# and netzscan.py picks it up (files starting with "_" are ignored).
# -----------------------------------------------------------------------------
# A source finds devices on one kind of network (IP, Zigbee, Bluetooth ...). It
# defines NAME, TITEL, BESCHREIBUNG and two functions:
#   interfaces() -> list of selectable entries of this source. Each:
#       {"id": "<unique>", "titel": "...", "scanbar": bool, "standard": bool}
#     id must be unique across ALL sources (prefix it if unsure). scanbar=False
#     shows the entry but cannot be picked (e.g. "coming soon" / too large).
#   finde(auswahl, z, melde) -> {key: host}
#     auswahl: the ids of THIS source the caller selected. melde(text): set the
#     status line. A host is a dict; for IP devices it has "ip", for other kinds
#     at least "id", "name" and "quelle". netzscan adds "quelle" = NAME.
# Stay non-destructive and read local sources only. The IP security rail
# (own subnets only) in netzscan.py is independent of this file.
# =============================================================================
NAME = "vorlage"
TITEL = "Vorlage"
BESCHREIBUNG = "Beispiel -- wird von netzscan ignoriert (Dateiname beginnt mit _)."
STANDARD = False


def interfaces():
    return []


def finde(auswahl, z, melde):
    return {}
