# Netzwerk-Scan

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/02-dienste/netzwerk-scan.md)

Findet die Geräte in deinem Netz, zeigt was sie anbieten, und prüft sie auf typische
Schwachstellen – nur in deinem eigenen Netz und ohne etwas kaputtzumachen.

---

## Ziel

Nach diesem Artikel startest du einen Scan, verstehst die Geräteliste und die Befunde und
weißt, welche Prüfungen es gibt.

---

## Voraussetzungen

- Du bist Verwalter (API-Schlüssel für die Seite).
- Du scannst dein **eigenes** Netz. Fremde Netze sind technisch ausgeschlossen: Es werden
  nur die Subnetze gescannt, in denen der Server selbst steckt.

---

## Schritt-für-Schritt-Anleitung

1. Kachel **„Netzwerk-Scan“** öffnen (Gruppe System), Schlüssel eintragen.
2. **Quellen wählen:** nach Quelle gruppiert.
   - **IP-Netzwerk:** das Heimnetz (z. B. `192.168.1.0/24`) ist vorausgewählt; große
     Netze (Docker) sind zu groß zum Durchsuchen.
   - **Zigbee:** die gekoppelten zigbee2mqtt-Geräte (Hersteller, Modell, Typ). Keine IP,
     daher keine Port-Prüfungen.
   - **Bluetooth:** kommt noch (noch nicht wählbar).
3. **Prüfungen wählen:**
   - **Riskante offene Dienste** – unverschlüsselte oder offene Dienste (Telnet, FTP, RDP,
     Datenbanken …).
   - **TLS-Zertifikate** – abgelaufen, läuft bald ab, selbst signiert, veraltete TLS-Versionen.
   - **Offene Freigaben** – anonymes FTP, SMB ohne Anmeldung, SNMP mit Standard-Community.
   - **Bekannte Schwachstellen** (⚠) – gleicht Versionen mit einer CVE-Datenbank ab; dauert
     länger, sendet mehr Anfragen, ist aber nur ein Abgleich.
4. **„Scan starten“.** Der Fortschritt steht in der Karte (Suche → Dienste/OS → Prüfungen).
5. Ergebnis: Geräteliste (IP, Name/Hersteller, Betriebssystem, offene Ports) und die
   Befunde nach Schwere (kritisch, Warnung, Info). Du bekommst eine Push-Mitteilung, wenn
   der Scan fertig ist.

---

## Erfolgskontrolle

Die Karte zeigt „fertig“ und „N Geräte, M Befunde“; die Geräteliste lässt sich aufklappen.

---

## Typische Fehler

- **„Es läuft bereits ein Scan“:** Es läuft immer nur einer. Warten oder abbrechen.
- **Ein Gerät fehlt:** Es war offline, blockt Pings, oder liegt in einem zu großen Netz,
  das nicht durchsucht wird. Beim nächsten Mal oder nach einem Zugriff taucht es auf.
- **Viele „selbst signiert“-Hinweise:** Bei internen Diensten normal (eigene CA).

---

## Rückgängig machen

Entfällt – ein Scan verändert nichts an den Geräten. Ergebnisse liegen privat unter
`generated/netzscan/<id>/`; zum Löschen den Ordner entfernen.

---

## Eigene Prüfung oder Quelle hinzufügen

- **Prüfung:** eine Datei in `scripts/jobs/netzscan_pruefungen/` (Vorlage `_VORLAGE.py`) mit
  `NAME`, `TITEL`, `BESCHREIBUNG`, `pruefe(host, lauf)`.
- **Quelle** (neue Art von Netz, z. B. Bluetooth): eine Datei in
  `scripts/jobs/netzscan_quellen/` (Vorlage `_VORLAGE.py`) mit `interfaces()` und
  `finde(auswahl, z, melde)`.

Beide erscheinen automatisch in der Auswahl. Nur lesende, nicht zerstörende Aktionen.

---

## Weiterführende Artikel

- Technisch: `scripts/jobs/netzscan.py`, ADR-0176
