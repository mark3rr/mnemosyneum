# =============================================================================
# Template for a netzscan check module (ADR-0176). Copy this file, rename it,
# and netzscan.py picks it up automatically (files starting with "_" are ignored).
# -----------------------------------------------------------------------------
# A module must define NAME, TITEL, BESCHREIBUNG and pruefe(host, lauf). Optional:
#   STANDARD  (bool) -- run by default when the caller makes no explicit choice
#   INTRUSIV  (bool) -- slower/louder; the page warns and never pre-selects it
#
# pruefe(host, lauf) is called once per discovered device and returns a list of
# findings. Each finding is a dict:
#   {"stufe": "info" | "warnung" | "kritisch", "titel": "...", "detail": "..."}
# netzscan.py adds ip / geraet / pruefung. Stay non-destructive: read-only probes
# only. `host` holds ip, mac, vendor, name, os and ports (list of {port, protokoll,
# dienst, produkt}). lauf.nmap(ip, ["-p", "443", "--script", "ssl-cert"]) runs a
# safe nmap against THIS host and returns the parsed XML root (or None); the target
# is checked, so it can never leave the own subnets.
# =============================================================================
NAME = "vorlage"
TITEL = "Vorlage"
BESCHREIBUNG = "Beispiel -- wird von netzscan ignoriert (Dateiname beginnt mit _)."
STANDARD = False


def pruefe(host, lauf):
    return []
