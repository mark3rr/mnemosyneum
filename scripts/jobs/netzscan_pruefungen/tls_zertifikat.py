# =============================================================================
# netzscan check: TLS certificates (ADR-0176)
# -----------------------------------------------------------------------------
# For each open TLS port, nmap's safe ssl-cert / ssl-enum-ciphers scripts: an
# expired or soon-expiring certificate, a self-signed one, and weak SSL/TLS.
# Read-only (a normal TLS handshake), non-destructive.
# =============================================================================
import re
import time

NAME = "tls-zertifikat"
TITEL = "TLS-Zertifikate und Verschlüsselung"
BESCHREIBUNG = "Prüft bei verschlüsselten Diensten das Zertifikat (abgelaufen, läuft bald ab, selbst signiert) und schwache SSL/TLS-Versionen."
STANDARD = True

TLS_DIENSTE = {"https", "ssl", "imaps", "pop3s", "smtps", "ftps", "ldaps"}


def _ist_tls(p):
    return p["protokoll"] == "tcp" and (p["dienst"] in TLS_DIENSTE or "ssl" in p["dienst"] or p["port"] in (443, 8443, 993, 995, 465, 990, 636))


def pruefe(host, lauf):
    befunde = []
    for p in host.get("ports", []):
        if not _ist_tls(p):
            continue
        wurzel = lauf.nmap(host["ip"], ["-p", str(p["port"]), "--script", "ssl-cert,ssl-enum-ciphers"], zeit=120)
        if wurzel is None:
            continue
        for skript in wurzel.findall(".//port/script"):
            sid, out = skript.get("id"), skript.get("output", "")
            if sid == "ssl-cert":
                m = re.search(r"Not valid after:\s*([0-9T:\-]+)", out)
                if m:
                    try:
                        rest = (time.mktime(time.strptime(m.group(1)[:19], "%Y-%m-%dT%H:%M:%S")) - time.time()) / 86400
                        if rest < 0:
                            befunde.append({"stufe": "kritisch", "titel": f"Port {p['port']}: Zertifikat abgelaufen",
                                            "detail": f"Gültig bis {m.group(1)} ({int(-rest)} Tage her)."})
                        elif rest < 21:
                            befunde.append({"stufe": "warnung", "titel": f"Port {p['port']}: Zertifikat läuft bald ab",
                                            "detail": f"Noch {int(rest)} Tage (bis {m.group(1)})."})
                    except ValueError:
                        pass
                if re.search(r"Issuer:.*(commonName=.*)\n.*Subject:.*\1", out) or "self-signed" in out.lower():
                    befunde.append({"stufe": "info", "titel": f"Port {p['port']}: selbst signiertes Zertifikat",
                                    "detail": "Für interne Dienste in Ordnung; Browser warnen, bis die eigene CA vertraut wird."})
            elif sid == "ssl-enum-ciphers":
                schwach = [v for v in ("SSLv3", "TLSv1.0", "TLSv1.1") if v in out]
                if schwach:
                    befunde.append({"stufe": "warnung", "titel": f"Port {p['port']}: veraltete TLS-Versionen",
                                    "detail": "Unterstützt " + ", ".join(schwach) + " – nach Möglichkeit abschalten."})
    return befunde
