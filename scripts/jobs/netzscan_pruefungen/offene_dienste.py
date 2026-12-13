# =============================================================================
# netzscan check: risky open services (ADR-0176)
# -----------------------------------------------------------------------------
# Flags open ports that are unencrypted, remote-access or often left unprotected,
# based on the identify phase (no extra network traffic). Non-destructive.
# =============================================================================
NAME = "offene-dienste"
TITEL = "Riskante offene Dienste"
BESCHREIBUNG = "Meldet offene Ports, die unverschlüsselt, Fernzugriff oder häufig ungeschützt sind (Telnet, FTP, RDP, VNC, Datenbanken …)."
STANDARD = True

# port -> (level, what it is)
RISIKO = {
    23: ("kritisch", "Telnet (Anmeldedaten im Klartext)"),
    21: ("warnung", "FTP (meist unverschlüsselt)"),
    3389: ("warnung", "RDP (Windows-Fernzugriff)"),
    5900: ("warnung", "VNC (Fernzugriff, oft ohne gute Absicherung)"),
    445: ("warnung", "SMB-Dateifreigabe"),
    139: ("info", "NetBIOS/SMB"),
    3306: ("warnung", "MySQL/MariaDB im Netz erreichbar"),
    5432: ("warnung", "PostgreSQL im Netz erreichbar"),
    6379: ("kritisch", "Redis (oft ganz ohne Passwort)"),
    9200: ("kritisch", "Elasticsearch (oft ohne Anmeldung)"),
    27017: ("kritisch", "MongoDB (oft ohne Anmeldung)"),
    11211: ("warnung", "Memcached (kann für Angriffe missbraucht werden)"),
    5000: ("info", "HTTP-Dienst (Entwicklungsserver?)"),
    8080: ("info", "HTTP auf 8080"),
    161: ("warnung", "SNMP (oft mit Standard-Community 'public')"),
}


def pruefe(host, lauf):
    befunde = []
    for p in host.get("ports", []):
        if p["protokoll"] != "tcp" and p["port"] not in (161,):
            continue
        risiko = RISIKO.get(p["port"])
        if not risiko:
            continue
        stufe, was = risiko
        produkt = f" – {p['produkt']}" if p.get("produkt") else ""
        befunde.append({"stufe": stufe, "titel": f"Port {p['port']} offen: {was}",
                        "detail": f"{p['dienst'] or 'unbekannt'}{produkt}. Prüfen, ob dieser Dienst im Netz erreichbar sein muss."})
    return befunde
