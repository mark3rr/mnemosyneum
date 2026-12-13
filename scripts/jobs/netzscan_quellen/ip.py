# =============================================================================
# netzscan discovery source: IP network (LAN/Wi-Fi), IPv4 and IPv6 (ADR-0176)
# -----------------------------------------------------------------------------
# Finds hosts on this server's own directly connected subnets: an nmap ping/ARP
# sweep (small subnets), the kernel's ARP/ND table (ip neigh) and mDNS (avahi).
# Each interface entry is one subnet. The security rail (own subnets only) lives
# in netzscan.py; this source reads `ip addr` itself to list the subnets.
# =============================================================================
import ipaddress
import subprocess
import xml.etree.ElementTree as ET

NAME = "ip"
TITEL = "IP-Netzwerk (LAN/WLAN)"
BESCHREIBUNG = "Geräte in den eigenen IP-Subnetzen – über nmap-Suche, ARP-/Nachbartabelle und mDNS (IPv4 und IPv6)."
STANDARD = True

MAX_SWEEP_HOSTS = 1024   # subnets larger than this (e.g. docker /16) are only read from the ARP table


def _subnetze():
    out = []
    for fam in ("-4", "-6"):
        r = subprocess.run(["ip", "-o", fam, "addr", "show", "scope", "global"], capture_output=True, text=True)
        for zeile in r.stdout.splitlines():
            t = zeile.split()
            if len(t) < 4:
                continue
            iface, cidr = t[1], t[3]
            try:
                netz = ipaddress.ip_network(cidr, strict=False)
            except ValueError:
                continue
            out.append((iface, netz))
    return out


def interfaces():
    out = []
    for iface, netz in _subnetze():
        docker = iface.startswith(("docker", "br-", "veth"))
        gross = netz.num_addresses > MAX_SWEEP_HOSTS
        out.append({"id": str(netz), "titel": f"{netz} ({iface})" + (" · zu groß zum Durchsuchen" if gross else (" · Docker" if docker else "")),
                    "scanbar": not gross, "standard": not docker and not gross})
    return out


def _sweep(cidr):
    r = subprocess.run(["nmap", "-sn", "-n", "-oX", "-", "-T4", cidr], capture_output=True, text=True, timeout=600)
    hosts = {}
    try:
        wurzel = ET.fromstring(r.stdout)
    except ET.ParseError:
        return hosts
    for host in wurzel.findall("host"):
        st = host.find("status")
        if st is not None and st.get("state") != "up":
            continue
        ip = mac = vendor = ""
        for adr in host.findall("address"):
            if adr.get("addrtype") in ("ipv4", "ipv6"):
                ip = adr.get("addr")
            elif adr.get("addrtype") == "mac":
                mac, vendor = adr.get("addr"), adr.get("vendor", "")
        if ip:
            hosts[ip] = {"ip": ip, "mac": mac, "vendor": vendor}
    return hosts


def _neigh(erlaubt):
    hosts = {}
    r = subprocess.run(["ip", "-o", "neigh"], capture_output=True, text=True)
    for zeile in r.stdout.split("\n"):
        t = zeile.split()
        if len(t) >= 5 and "lladdr" in t and t[-1] not in ("FAILED", "INCOMPLETE"):
            ip = t[0]
            if erlaubt(ip):
                hosts[ip] = {"ip": ip, "mac": t[t.index("lladdr") + 1]}
    return hosts


def _mdns():
    namen = {}
    try:
        r = subprocess.run(["avahi-browse", "-alrptk"], capture_output=True, text=True, timeout=25)
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return namen
    for zeile in r.stdout.split("\n"):
        f = zeile.split(";")
        if len(f) >= 9 and f[0] == "=":
            ip, name, typ, port = f[7], f[3].replace("\\032", " "), f[4], f[8]
            e = namen.setdefault(ip, {"name": name, "dienste": []})
            e["dienste"].append(f"{typ}:{port}")
    return namen


def finde(auswahl, z, melde):
    from ipaddress import ip_address, ip_network
    gewaehlt = set(auswahl)
    hosts = {}
    for iface, netz in _subnetze():
        if str(netz) not in gewaehlt or netz.num_addresses > MAX_SWEEP_HOSTS:
            continue
        melde(f"Suche in {netz} ({iface})")
        for ip, d in _sweep(str(netz)).items():
            hosts.setdefault(ip, {"ip": ip, "quelle": "ip"}).update({k: v for k, v in d.items() if v})

    def erlaubt(ip):
        try:
            a = ip_address(ip)
        except ValueError:
            return False
        return any(a in n and str(n) in gewaehlt for _, n in _subnetze())

    melde("ARP-/Nachbartabelle und mDNS")
    for ip, d in _neigh(erlaubt).items():
        hosts.setdefault(ip, {"ip": ip, "quelle": "ip"}).update({k: v for k, v in d.items() if v and not hosts.get(ip, {}).get(k)})
    for ip, d in _mdns().items():
        if ip in hosts:
            hosts[ip].update(d)
    return hosts
