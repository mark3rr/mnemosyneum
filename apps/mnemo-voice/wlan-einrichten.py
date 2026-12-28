"""Set up the voice board over USB: Wi-Fi at home, further networks, relay access.

Secrets are typed hidden, sent to the board and neither shown nor saved on the Mac.
"--pruefen" only asks the board for its name, the visible networks and what is set up.
"""
import base64, getpass, glob, sys, time
import serial

RPC, STATE, ERROR, RESULT = 3, 1, 2, 4
FEHLER = {1: "ungültige Anfrage", 2: "unbekannter Befehl", 3: "Verbindung fehlgeschlagen (Name oder Passwort falsch?)"}


def paket(befehl, daten=b""):
    inhalt = bytes([befehl, len(daten)]) + daten
    p = b"IMPROV" + bytes([1, RPC, len(inhalt)]) + inhalt
    return p + bytes([sum(p) & 255]) + b"\n"


def antworten(s, dauer):
    """Yields (type, data) of every valid packet; the log lines in between are skipped."""
    ende, puffer = time.time() + dauer, b""
    while time.time() < ende:
        puffer += s.read(256)
        while True:
            i = puffer.find(b"IMPROV")
            if i < 0:
                puffer = puffer[-5:]
                break
            puffer = puffer[i:]
            if len(puffer) < 9 or len(puffer) < 10 + puffer[8]:
                break
            n = 9 + puffer[8]
            ok = sum(puffer[:n]) & 255 == puffer[n]
            typ, daten = puffer[7], puffer[9:n]
            puffer = puffer[n + 1:] if ok else puffer[6:]
            if ok:
                yield typ, daten


def texte(daten):
    out, i = [], 2
    while i < 2 + daten[1]:      # a filler byte may follow
        out.append(daten[i + 1:i + 1 + daten[i]].decode("utf-8", "replace"))
        i += 1 + daten[i]
    return out


def befehl(s, name, *werte):
    """One line of the board's own setup (components/mnemo_relay); returns its answer."""
    s.reset_input_buffer()
    s.write((" ".join([name] + [base64.b64encode(w.encode()).decode() for w in werte]) + "\n").encode())
    ende, puffer = time.time() + 5, b""
    while time.time() < ende:
        puffer += s.read(256)
        i = puffer.find(b"mnemo: ")
        if i >= 0 and b"\n" in puffer[i:]:
            return puffer[i + 7:].split(b"\n")[0].decode("utf-8", "replace").strip()
    return "fehler keine Antwort (zu alte Software auf dem Gerät?)"


def melden(antwort):
    print("Gespeichert." if antwort.startswith("ok") else "Nicht gespeichert: " + antwort.replace("fehler ", ""))


def main():
    ports = glob.glob("/dev/cu.usbmodem*")
    if len(ports) != 1:
        sys.exit("Bitte genau ein Gerät per USB anschließen (gefunden: %d)." % len(ports))
    s = serial.Serial(ports[0], 115200, timeout=0.2, write_timeout=5)
    time.sleep(1)
    info = None
    for _ in range(6):                   # opening the port may restart the board
        s.write(paket(3))
        info = next((texte(d) for t, d in antworten(s, 4) if t == RESULT and d[0] == 3), None)
        if info:
            break
    if not info or "ESPHome" not in info[0]:
        sys.exit("Das ist nicht das Sprachgerät, oder es antwortet nicht: %s" % info)
    print("Gerät:", info[-1])
    wahl = "1"
    if "--pruefen" in sys.argv:
        print("Eingerichtet:", befehl(s, "mnemo-info"))
    else:
        print("  1  WLAN zu Hause (ersetzt das bisherige)")
        print("  2  weiteres WLAN oder Hotspot dazu (bis zu 4)")
        print("  3  weitere WLANs löschen")
        print("  4  Relais-Zugang für unterwegs")
        wahl = input("Nummer: ").strip()
    if wahl == "2":
        name = input("Name des WLANs, genau geschrieben: ").strip()
        melden(befehl(s, "mnemo-netz", name, getpass.getpass("Passwort (bleibt unsichtbar): ")))
        return
    if wahl == "3":
        melden(befehl(s, "mnemo-netze-leeren"))
        return
    if wahl == "4":
        url = input("Adresse des Relais (https://.../api/terminal): ").strip()
        token = getpass.getpass("Token (bleibt unsichtbar): ").strip()
        melden(befehl(s, "mnemo-relais", url, token, getpass.getpass("Schlüssel (bleibt unsichtbar): ").strip()))
        return
    if wahl != "1":
        sys.exit("Nichts geändert.")
    s.write(paket(4))
    netze = {}
    for t, d in antworten(s, 15):
        if t == RESULT and d[0] == 4:
            n = texte(d)
            if not n:
                break
            netze[n[0]] = max(int(n[1]), netze.get(n[0], -999))
    if "--pruefen" in sys.argv:
        print("Sichtbare Netze:", len(netze))
        return
    namen = sorted(netze, key=netze.get, reverse=True)
    for i, n in enumerate(namen, 1):
        print("  %d  %s" % (i, n))
    wahl = input("Nummer oder Name des WLANs: ").strip()
    ssid = namen[int(wahl) - 1] if wahl.isdigit() and 0 < int(wahl) <= len(namen) else wahl
    a, b = ssid.encode(), getpass.getpass("WLAN-Passwort (bleibt unsichtbar): ").encode()
    s.write(paket(1, bytes([len(a)]) + a + bytes([len(b)]) + b))
    print("Verbinde ...")
    for t, d in antworten(s, 60):
        if t == ERROR and d[0]:
            sys.exit("Fehler: " + FEHLER.get(d[0], str(d[0])))
        if (t == STATE and d[0] == 4) or (t == RESULT and d[0] == 1):
            print("Fertig: Das Gerät ist im WLAN.")
            return
    sys.exit("Keine Antwort innerhalb von 60 Sekunden.")


main()
