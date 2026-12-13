# =============================================================================
# netzscan check: open shares and anonymous access (ADR-0176)
# -----------------------------------------------------------------------------
# Safe, read-only probes with nmap's standard scripts: anonymous FTP login,
# SMB shares reachable via a null session, and SNMP with the default community
# "public". No password guessing, no writing -- just what a device hands out on
# its own to an unauthenticated client (which is exactly the risk being audited).
# =============================================================================
NAME = "offene-freigaben"
TITEL = "Offene Freigaben und anonymer Zugang"
BESCHREIBUNG = "Sucht nach Diensten, die ohne Anmeldung etwas preisgeben: anonymes FTP, SMB-Freigaben per Null-Sitzung, SNMP mit Standard-Community."
STANDARD = True


def _ports(host, nummern, dienste=()):
    return [p for p in host.get("ports", []) if p["port"] in nummern or p["dienst"] in dienste]


def pruefe(host, lauf):
    befunde = []
    # Anonymous FTP
    if _ports(host, {21}, {"ftp"}):
        w = lauf.nmap(host["ip"], ["-p", "21", "--script", "ftp-anon"], zeit=90)
        for s in (w.findall(".//script") if w is not None else []):
            if s.get("id") == "ftp-anon" and "Anonymous FTP login allowed" in s.get("output", ""):
                befunde.append({"stufe": "kritisch", "titel": "Anonymes FTP erlaubt",
                                "detail": "Jeder im Netz kann sich ohne Passwort anmelden. " + s.get("output", "")[:300]})
    # SMB shares via a null session
    if _ports(host, {445, 139}, {"microsoft-ds", "netbios-ssn"}):
        w = lauf.nmap(host["ip"], ["-p", "445", "--script", "smb-enum-shares"], zeit=120)
        for s in (w.findall(".//hostscript/script") if w is not None else []):
            if s.get("id") == "smb-enum-shares" and "access:" in s.get("output", "").lower():
                offen = [z.strip() for z in s.get("output", "").split("\n") if "READ" in z or "WRITE" in z]
                befunde.append({"stufe": "warnung", "titel": "SMB-Freigaben ohne Anmeldung sichtbar",
                                "detail": "Null-Sitzung möglich. " + ("; ".join(offen)[:300] if offen else s.get("output", "")[:300])})
    # SNMP with the default community
    if any(p["port"] == 161 for p in host.get("ports", [])):
        w = lauf.nmap(host["ip"], ["-sU", "-p", "161", "--script", "snmp-info"], zeit=90)
        for s in (w.findall(".//script") if w is not None else []):
            if s.get("id") == "snmp-info" and s.get("output", "").strip():
                befunde.append({"stufe": "warnung", "titel": "SNMP mit Standard-Community 'public' lesbar",
                                "detail": "Gerät gibt Systeminfos ohne eigenes Passwort preis – Community ändern oder SNMP abschalten."})
    return befunde
