#!/usr/bin/env python3
"""Long-lived TLS certificate for the server's bare IP address (ADR-0159).

Usage:  python3 scripts/proxy-ip-zertifikat.py [--neustart]
Called: hourly by mnemosyneum-tls-warmup.service (scripts/tls-warmup.sh, with
        --neustart) and by the installer once the proxy has created its CA.
Needs:  python3-cryptography (installer), the proxy's internal CA under
        services/system/proxy/data/caddy/pki/authorities/local/, the host IP in
        config/mnemo/proxy.env (MNEMO_HOST_IP, written by the installer).

The problem (found 2026-12-06): every 1-2 days, connections to
https://<IP>:<port>/ hung for 1-2 minutes, always right after Caddy renewed the
IP address's certificate (logs 12-02 22:04, 12-03 07:02 and 16:04, 12-06 11:03);
named addresses (dashboard, app, *.local) never hung.

Why it is the IP address only: a connection to the bare IP carries no server
name (SNI). Caddy (certmagic) then does not look in its certificate cache under
the default name (default_sni) but goes through the ON-DEMAND path on every
such handshake -- load from storage, check, and when the certificate is in its
renewal window (last third of its 12 h life), renew it during the handshake.
That path is where connections hung. Tested: with SNI = the IP, a certificate
loaded via "tls { load }" was served; without SNI, Caddy ignored it and issued
its own. (The log line "certificate is in configured renewal window ...
subjects: []" is that empty-name lookup.)

The fix: this script puts a 90-day certificate exactly where that on-demand
path loads from -- Caddy's own storage (certificates/local/<IP>/). Caddy's
renewal window for it would only start at 30 days left; the script replaces it
at 45 days left and restarts the proxy (a few seconds) so the new file is read.
So Caddy never renews the IP certificate inside a handshake again. Names keep
Caddy's normal on-demand certificates.

Certificate: signed directly by the proxy's root CA (devices already trust it;
the intermediate is replaced weekly by Caddy and would break the chain),
EC P-256, CN and SAN = the IP, 90 days.
"""
from __future__ import annotations

import argparse
import datetime
import ipaddress
import json
import re
import subprocess
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

# --- Configuration -----------------------------------------------------------
REPO = Path(__file__).resolve().parents[1]
CADDY = REPO / "services" / "system" / "proxy" / "data" / "caddy"
CA_DIR = CADDY / "pki" / "authorities" / "local"
SPEICHER = CADDY / "certificates" / "local"      # Caddy's storage for the "internal" issuer
PROXY_ENV = REPO / "config" / "mnemo" / "proxy.env"
CONTAINER = "mnemo-proxy"
LAUFZEIT = datetime.timedelta(days=90)
ERNEUERN_UNTER = datetime.timedelta(days=45)     # Caddy's own window starts at 30 days (last third)
RUECKDATIERT = datetime.timedelta(minutes=10)    # tolerate slightly wrong clocks on devices


def host_ip() -> str:
    try:
        m = re.search(r"^MNEMO_HOST_IP=(\S+)", PROXY_ENV.read_text(), re.M)
    except OSError:
        m = None
    if not m:
        sys.exit("proxy-ip-zertifikat: MNEMO_HOST_IP fehlt in config/mnemo/proxy.env")
    return str(ipaddress.ip_address(m.group(1).strip('"\'')))


# --- Check -------------------------------------------------------------------
def grund_fuer_neues(crt: Path, root: x509.Certificate) -> str:
    """Reason for a new certificate, or "" if the stored one is ours and fresh."""
    if not crt.exists():
        return "noch keins"
    cert = x509.load_pem_x509_certificate(crt.read_bytes())
    # Issued by THIS root? Compared by key id, not by name: a re-created root CA
    # can carry the same name (python3-cryptography 38 on Debian 12 has no
    # verify_directly_issued_by yet).
    try:
        aki = cert.extensions.get_extension_for_class(x509.AuthorityKeyIdentifier).value.key_identifier
    except x509.ExtensionNotFound:
        aki = None
    if aki != x509.SubjectKeyIdentifier.from_public_key(root.public_key()).digest:
        return "nicht von dieser Root-CA (z. B. Caddys eigenes 12-Stunden-Zertifikat)"
    rest = cert.not_valid_after.replace(tzinfo=datetime.timezone.utc) - datetime.datetime.now(datetime.timezone.utc)
    return f"läuft in {rest.days} Tagen ab" if rest < ERNEUERN_UNTER else ""


# --- Issue -------------------------------------------------------------------
def ausstellen(ip: str, root: x509.Certificate, root_key) -> tuple[bytes, bytes]:
    key = ec.generate_private_key(ec.SECP256R1())
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ip)]))
            .issuer_name(root.subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(jetzt - RUECKDATIERT)
            .not_valid_after(jetzt + LAUFZEIT)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, key_encipherment=False, content_commitment=False,
                                         data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                         crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root.public_key()), critical=False)
            .sign(root_key, hashes.SHA256()))
    # Same encodings Caddy itself stores (EC key in "traditional" PEM).
    return (cert.public_bytes(serialization.Encoding.PEM),
            key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                              serialization.NoEncryption()))


def schreiben(datei: Path, inhalt: bytes) -> None:
    tmp = datei.with_suffix(datei.suffix + ".tmp")
    tmp.write_bytes(inhalt)
    tmp.chmod(0o600)
    tmp.replace(datei)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--neustart", action="store_true", help="restart the proxy after a new certificate")
    args = parser.parse_args()
    if not (CA_DIR / "root.crt").exists():
        print("proxy-ip-zertifikat: interne CA des Proxys noch nicht angelegt -- übersprungen")
        return 0
    ip = host_ip()
    root = x509.load_pem_x509_certificate((CA_DIR / "root.crt").read_bytes())
    ordner = SPEICHER / ip
    grund = grund_fuer_neues(ordner / f"{ip}.crt", root)   # the folder is per IP: a new IP gets a new one
    if not grund:
        print(f"proxy-ip-zertifikat: {ip} gültig, nichts zu tun")
        return 0
    root_key = serialization.load_pem_private_key((CA_DIR / "root.key").read_bytes(), None)
    crt, key = ausstellen(ip, root, root_key)
    ordner.mkdir(mode=0o700, parents=True, exist_ok=True)
    schreiben(ordner / f"{ip}.key", key)          # key first: a crt without its key must never be read
    schreiben(ordner / f"{ip}.crt", crt)
    schreiben(ordner / f"{ip}.json", json.dumps({"sans": [ip], "issuer_data": None}, indent="\t").encode())
    print(f"proxy-ip-zertifikat: neues 90-Tage-Zertifikat für {ip} ({grund})")
    if args.neustart:
        # Caddy keeps certificates in memory; a restart (a few seconds) makes it read the new one.
        r = subprocess.run(["docker", "restart", CONTAINER], capture_output=True, text=True)
        if r.returncode != 0:
            print("proxy-ip-zertifikat: Neustart des Proxys fehlgeschlagen: " + r.stderr[-300:], file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
