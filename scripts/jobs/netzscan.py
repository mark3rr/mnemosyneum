#!/usr/bin/env python3
# =============================================================================
# netzscan.py -- find and identify devices on your OWN network and run
# selectable, non-destructive security checks (ADR-0176)
# -----------------------------------------------------------------------------
# Tile "Netzwerk-Scan", page /netzscan (Job API, administrators only). The Job API
# starts a scan as a transient unit ("netzscan-<id>"), this script writes its
# progress and results into generated/netzscan/<id>/ so the page can poll.
#
# What it does, in three phases:
#   1. Discovery  -- every directly connected subnet of this server's interfaces:
#      nmap ping/ARP sweep (small subnets), the kernel's ARP/ND table (ip neigh)
#      and mDNS (avahi-browse). IPv4 and IPv6.
#   2. Identify   -- one nmap -sV (service/version) + -O (OS guess) over the found
#      hosts; MAC vendor, hostname.
#   3. Checks     -- the pentest modules the caller selected (netzscan_pruefungen/),
#      each a small, extensible Python module with a pruefe(host, lauf) function.
#
# SAFETY (this is the owner auditing their OWN network):
#   - Targets are limited to THIS server's own directly connected subnets
#     (computed from `ip addr`). Any address outside them is refused -- the tool
#     cannot be aimed at the internet or a third party.
#   - Non-destructive only: discovery, version/OS detection and safe nmap scripts
#     (ftp-anon, smb null-session enumeration, ssl-cert ...). No flooding, no DoS,
#     no password brute force. The "known weaknesses" module (nmap vulners) is
#     slower and only runs when it is explicitly selected.
#   - Results are local and private (generated/netzscan/, 0600, not in git).
#
# Usage (root; the Job API starts these):
#   netzscan.py interfaces            print the scannable interfaces/subnets (JSON)
#   netzscan.py pruefungen            print the available check modules (JSON)
#   netzscan.py start <id>            run the scan described in <dir>/auftrag.json
# =============================================================================
from __future__ import annotations

import importlib.util
import ipaddress
import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ZUSTAND = REPO / "generated" / "netzscan"
PRUEFUNGEN_DIR = Path(__file__).resolve().parent / "netzscan_pruefungen"
MAX_SWEEP_HOSTS = 1024     # subnets larger than this (e.g. docker /16) are not swept, only read from the ARP table
NMAP_TIMEOUT = 1800        # seconds for the identify nmap over all hosts
MODUL_TIMEOUT = 600        # seconds per check module and host


# --- Interfaces and the allowed target subnets ------------------------------------------
def interfaces() -> list[dict]:
    """Every directly connected global subnet of this server. 'rolle' marks the physical
    home network vs. the local docker bridges; both are own subnets and may be scanned."""
    out = []
    for fam in ("-4", "-6"):
        r = subprocess.run(["ip", "-o", fam, "addr", "show", "scope", "global"], capture_output=True, text=True)
        for zeile in r.stdout.splitlines():
            teile = zeile.split()
            if len(teile) < 4:
                continue
            iface, cidr = teile[1], teile[3]
            try:
                netz = ipaddress.ip_network(cidr, strict=False)
            except ValueError:
                continue
            docker = iface.startswith(("docker", "br-", "veth"))
            out.append({"interface": iface, "cidr": str(netz), "version": netz.version,
                        "hosts": netz.num_addresses, "rolle": "docker" if docker else "heimnetz",
                        "scanbar": netz.num_addresses <= MAX_SWEEP_HOSTS})
    return out


def erlaubte_netze() -> list:
    return [ipaddress.ip_network(i["cidr"]) for i in interfaces()]


def erlaubt(ip: str) -> bool:
    try:
        adr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(adr in n for n in erlaubte_netze())


# --- Check modules (extensible) ---------------------------------------------------------
def module_laden() -> dict:
    """Loads every netzscan_pruefungen/<name>.py with NAME/TITEL/BESCHREIBUNG/STANDARD/pruefe."""
    mods = {}
    if not PRUEFUNGEN_DIR.is_dir():
        return mods
    for datei in sorted(PRUEFUNGEN_DIR.glob("*.py")):
        if datei.name.startswith("_"):
            continue
        spec = importlib.util.spec_from_file_location("netzpruef_" + datei.stem, datei)
        m = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(m)
            if hasattr(m, "pruefe") and hasattr(m, "NAME"):
                mods[m.NAME] = m
        except Exception as exc:  # noqa: BLE001 -- a broken module must not stop the scan
            sys.stderr.write(f"[netzscan] Modul {datei.name} nicht ladbar: {exc}\n")
    return mods


def pruefungen() -> list[dict]:
    return [{"name": m.NAME, "titel": getattr(m, "TITEL", m.NAME),
             "beschreibung": getattr(m, "BESCHREIBUNG", ""), "standard": getattr(m, "STANDARD", True),
             "intrusiv": getattr(m, "INTRUSIV", False)}
            for m in module_laden().values()]


# --- nmap helper, safe (only allowed targets) -------------------------------------------
class Lauf:
    """Passed to the check modules: run nmap against ONE already-discovered host, parse the XML.
    Targets are re-checked here, so a module cannot aim nmap outside the own subnets."""

    def nmap(self, ziel: str, args: list, zeit: int = MODUL_TIMEOUT) -> ET.Element | None:
        if not erlaubt(ziel):
            raise ValueError(f"Ziel {ziel} liegt nicht in einem eigenen Subnetz")
        verboten = {"-sS", "-sF", "-sX", "-sN", "--min-rate", "-T5", "-f", "-D", "-S", "--spoof-mac"}
        if any(a in verboten or a.startswith("--min-rate") for a in args):
            raise ValueError("unerlaubte nmap-Option")
        cmd = ["nmap", "-oX", "-", "-n", "-T4"] + args + [ziel]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=zeit)
        except subprocess.TimeoutExpired:
            return None
        try:
            return ET.fromstring(r.stdout)
        except ET.ParseError:
            return None


# --- Phase 1: discovery ------------------------------------------------------------------
def _nmap_sweep(cidr: str) -> dict:
    """nmap -sn (ARP for a local subnet, else ping). Returns ip -> {mac, vendor}."""
    r = subprocess.run(["nmap", "-sn", "-n", "-oX", "-", "-T4", cidr], capture_output=True, text=True, timeout=600)
    gefunden = {}
    try:
        wurzel = ET.fromstring(r.stdout)
    except ET.ParseError:
        return gefunden
    for host in wurzel.findall("host"):
        if (host.find("status") is not None) and host.find("status").get("state") != "up":
            continue
        ip = mac = vendor = ""
        for adr in host.findall("address"):
            if adr.get("addrtype") in ("ipv4", "ipv6"):
                ip = adr.get("addr")
            elif adr.get("addrtype") == "mac":
                mac, vendor = adr.get("addr"), adr.get("vendor", "")
        if ip:
            gefunden[ip] = {"mac": mac, "vendor": vendor}
    return gefunden


def _ip_neigh() -> dict:
    """The kernel's ARP/ND table -- devices this server already talked to (also in big subnets)."""
    gefunden = {}
    r = subprocess.run(["ip", "-o", "neigh"], capture_output=True, text=True)
    for zeile in r.stdout.split("\n"):
        t = zeile.split()
        if len(t) >= 5 and t[0] not in ("", "FAILED") and "lladdr" in t and t[-1] not in ("FAILED", "INCOMPLETE"):
            ip = t[0]
            mac = t[t.index("lladdr") + 1]
            if erlaubt(ip):
                gefunden[ip] = {"mac": mac, "vendor": ""}
    return gefunden


def _mdns() -> dict:
    """mDNS names and advertised services (avahi). ip -> {name, dienste[]}."""
    namen = {}
    r = subprocess.run(["avahi-browse", "-alrptk"], capture_output=True, text=True, timeout=25)
    for zeile in r.stdout.split("\n"):
        f = zeile.split(";")
        if len(f) >= 9 and f[0] == "=":
            ip, name, typ, port = f[7], f[3].replace("\\032", " "), f[4], f[8]
            eintrag = namen.setdefault(ip, {"name": name, "dienste": []})
            eintrag["dienste"].append(f"{typ}:{port}")
    return namen


def discovery(auswahl: list, z: dict) -> dict:
    """Runs the sweeps on the chosen interfaces plus the ARP table and mDNS. Returns ip -> host."""
    hosts = {}
    netze = [i for i in interfaces() if not auswahl or i["cidr"] in auswahl]
    for i in netze:
        if i["scanbar"]:
            z["phase"] = f"Suche in {i['cidr']} ({i['interface']})"
            _schreiben(z)
            for ip, d in _nmap_sweep(i["cidr"]).items():
                hosts.setdefault(ip, {"ip": ip}).update({k: v for k, v in d.items() if v})
    z["phase"] = "ARP-/ND-Tabelle und mDNS"
    _schreiben(z)
    for ip, d in _ip_neigh().items():
        if not auswahl or any(ipaddress.ip_address(ip) in ipaddress.ip_network(c) for c in auswahl):
            hosts.setdefault(ip, {"ip": ip}).update({k: v for k, v in d.items() if v and not hosts.get(ip, {}).get(k)})
    for ip, d in _mdns().items():
        if ip in hosts or erlaubt(ip):
            hosts.setdefault(ip, {"ip": ip}).update(d)
    return hosts


# --- Phase 2: identify -------------------------------------------------------------------
def identify(hosts: dict, os_erkennung: bool, z: dict) -> None:
    """One nmap -sV (+ -O) over all hosts; fills ports/services/os/hostname per host."""
    ziele = [ip for ip in hosts if erlaubt(ip)]
    if not ziele:
        return
    z["phase"] = f"Dienste und Betriebssysteme ({len(ziele)} Geräte)"
    _schreiben(z)
    args = ["nmap", "-oX", "-", "-n", "-T4", "-sV", "--version-light", "--top-ports", "100"]
    if os_erkennung:
        args.append("-O")
    args += ziele
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=NMAP_TIMEOUT)
        wurzel = ET.fromstring(r.stdout)
    except (subprocess.TimeoutExpired, ET.ParseError):
        return
    for host in wurzel.findall("host"):
        ip = next((a.get("addr") for a in host.findall("address") if a.get("addrtype") in ("ipv4", "ipv6")), "")
        if ip not in hosts:
            continue
        h = hosts[ip]
        hn = host.find("hostnames/hostname")
        if hn is not None and not h.get("name"):
            h["name"] = hn.get("name")
        osm = host.find("os/osmatch")
        if osm is not None:
            h["os"] = osm.get("name")
        ports = []
        for port in host.findall("ports/port"):
            st = port.find("state")
            if st is None or st.get("state") != "open":
                continue
            sv = port.find("service")
            ports.append({"port": int(port.get("portid")), "protokoll": port.get("protocol"),
                          "dienst": (sv.get("name") if sv is not None else "") or "",
                          "produkt": " ".join(x for x in [sv.get("product"), sv.get("version")] if x) if sv is not None else ""})
        h["ports"] = ports


# --- Phase 3: selected checks ------------------------------------------------------------
def pruefen(hosts: dict, gewaehlt: list, z: dict) -> None:
    mods = module_laden()
    lauf = Lauf()
    z["befunde"] = []
    for name in gewaehlt:
        m = mods.get(name)
        if not m:
            continue
        z["phase"] = f"Prüfung: {getattr(m, 'TITEL', name)}"
        _schreiben(z)
        for ip, h in list(hosts.items()):
            if not erlaubt(ip):
                continue
            try:
                for b in m.pruefe(h, lauf) or []:
                    b.update({"ip": ip, "pruefung": name, "geraet": h.get("name") or h.get("vendor") or ip})
                    z["befunde"].append(b)
            except Exception as exc:  # noqa: BLE001
                sys.stderr.write(f"[netzscan] {name} @ {ip}: {exc}\n")
        _schreiben(z)


# --- State ------------------------------------------------------------------------------
_ID = ""


def _schreiben(z: dict) -> None:
    z["aktualisiert"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    d = ZUSTAND / _ID
    d.mkdir(parents=True, exist_ok=True)
    (d / "status.json").write_text(json.dumps(z, ensure_ascii=False, indent=2))


def main(argv: list) -> int:
    global _ID
    if len(argv) == 2 and argv[1] == "interfaces":
        print(json.dumps(interfaces(), ensure_ascii=False)); return 0
    if len(argv) == 2 and argv[1] == "pruefungen":
        print(json.dumps(pruefungen(), ensure_ascii=False)); return 0
    if len(argv) != 3 or argv[1] != "start":
        print(__doc__ or "netzscan.py interfaces|pruefungen|start <id>"); return 2
    _ID = argv[2]
    if not re.fullmatch(r"[0-9a-f]{8,32}", _ID):
        print("ungültige id"); return 2
    auftrag = json.loads((ZUSTAND / _ID / "auftrag.json").read_text())
    z = {"id": _ID, "phase": "Start", "start": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
         "auswahl": auftrag.get("interfaces", []), "pruefungen": auftrag.get("pruefungen", [])}
    _schreiben(z)
    try:
        hosts = discovery(auftrag.get("interfaces", []), z)
        identify(hosts, auftrag.get("os", True), z)
        z["geraete"] = sorted(hosts.values(), key=lambda h: ipaddress.ip_address(h["ip"]).packed)
        _schreiben(z)
        pruefen(hosts, auftrag.get("pruefungen", []), z)
        z["phase"] = "fertig"
        z["zusammenfassung"] = {"geraete": len(hosts), "befunde": len(z.get("befunde", []))}
    except Exception as exc:  # noqa: BLE001
        z["phase"] = f"Fehler: {exc.__class__.__name__}"
        z["fehler"] = str(exc)[:300]
        _schreiben(z)
        raise
    _schreiben(z)
    try:
        import push_notify
        b = z["zusammenfassung"]
        push_notify.send_all("Netzwerk-Scan fertig", f"{b['geraete']} Geräte, {b['befunde']} Befunde.",
                             url="/netzscan", tag="netzscan")
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
