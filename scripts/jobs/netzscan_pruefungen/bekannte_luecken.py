# =============================================================================
# netzscan check: known weaknesses by service version (ADR-0176)
# -----------------------------------------------------------------------------
# Opt-in (INTRUSIV): nmap's "vulners" script looks up the detected service
# versions against a public CVE database by banner -- it does NOT exploit
# anything, but it takes longer and sends more probes, so it is never pre-selected.
# Needs the vulners script (ships with nmap >= 7.x). Read-only.
# =============================================================================
import re

NAME = "bekannte-luecken"
TITEL = "Bekannte Schwachstellen (nach Version)"
BESCHREIBUNG = "Gleicht die erkannten Dienstversionen mit einer öffentlichen CVE-Datenbank ab (nmap vulners). Nur Abgleich, kein Angriff. Dauert länger."
STANDARD = False
INTRUSIV = True


def pruefe(host, lauf):
    offene = [str(p["port"]) for p in host.get("ports", []) if p["protokoll"] == "tcp"]
    if not offene:
        return []
    w = lauf.nmap(host["ip"], ["-sV", "-p", ",".join(offene[:50]), "--script", "vulners",
                               "--script-args", "mincvss=7.0"], zeit=400)
    if w is None:
        return []
    befunde = []
    for port in w.findall(".//port"):
        pid = port.get("portid")
        for s in port.findall("script"):
            if s.get("id") != "vulners":
                continue
            cves = re.findall(r"(CVE-\d{4}-\d+)\s+([\d.]+)", s.get("output", ""))
            hoch = sorted({(c, float(v)) for c, v in cves if float(v) >= 7.0}, key=lambda x: -x[1])[:5]
            if hoch:
                befunde.append({"stufe": "kritisch" if hoch[0][1] >= 9 else "warnung",
                                "titel": f"Port {pid}: {len(hoch)} bekannte Schwachstelle(n) ab CVSS 7",
                                "detail": ", ".join(f"{c} ({v})" for c, v in hoch) + " – Dienst aktualisieren."})
    return befunde
