# GPU-Lüfter nach GPU-Temperatur regeln

🇩🇪 **Deutsch** · 🇬🇧 [English](../../en/wiki/04-betrieb/gpu-luefter.md)

Wie ein Lüfter am Mainboard nach der Temperatur der Grafikkarte geregelt
wird statt nach der des Prozessors. Gedacht für passiv gekühlte
Rechenzentrumskarten, die einen Lüfteraufsatz am Mainboard-Anschluss haben.

---

## Ziel

Nach diesem Artikel regelt der Dienst `mnemosyneum-gpu-fan` einen
Lüfteranschluss deines Mainboards nach der GPU-Temperatur: leise im
Leerlauf, volle Drehzahl, wenn die Karte heiß wird.

---

## Voraussetzungen

- Eine NVIDIA-Grafikkarte, `nvidia-smi` funktioniert.
- Der Lüfter hängt an einem PWM-Anschluss des Mainboards (4-polig).
- Linux kann diesen Anschluss **regeln**, nicht nur auslesen. Bei manchen
  Mainboards kann der mitgelieferte Sensortreiber nur lesen. Dann braucht
  es einen zusätzlichen Treiber (oft als DKMS-Paket) für den Lüfterchip.

---

## Schritt-für-Schritt-Anleitung

1. **Lüfterchip finden:**
   ```
   grep . /sys/class/hwmon/hwmon*/name
   ```
   Gesucht ist der Chip mit Einträgen wie `fan1_input` und `pwm1`.
2. **Prüfen, ob er regeln kann:** `ls -l /sys/class/hwmon/hwmonN/pwm1`
   muss `-rw-` zeigen. Steht dort nur `-r--`, fehlt ein regelfähiger Treiber.
3. **Anschluss bestimmen:** Einen Kanal kurz voll aufdrehen und schauen,
   welcher Lüfter schneller wird (danach zurück an das BIOS):
   ```
   H=/sys/class/hwmon/hwmonN
   echo 1 > $H/pwm3_enable; echo 255 > $H/pwm3; sleep 8; grep . $H/fan*_input
   echo 2 > $H/pwm3_enable
   ```
4. **Konfiguration anlegen** in `/etc/mnemosyneum/gpu-fan.conf`:
   ```
   GPU_FAN_HWMON=<Chipname aus Schritt 1>
   GPU_FAN_PWM=<Kanalnummer aus Schritt 3>
   # optional: GPU_FAN_MODULE=<Kernelmodul>  GPU_FAN_TEMP_LOW=45
   #           GPU_FAN_TEMP_HIGH=75          GPU_FAN_PWM_MIN=90
   ```
5. **Dienst starten:** `systemctl enable --now mnemosyneum-gpu-fan`
   (der Installer richtet die Unit ein, sie startet aber erst, wenn die
   Konfiguration existiert).

**Kurve:** Bis 45 °C läuft der Lüfter mit etwa 35 %, darüber steigt die
Drehzahl gleichmäßig an, ab 75 °C volle Drehzahl.

**Mehrere GPUs:** Mit einem Kanal (`GPU_FAN_PWM=3`) folgt der Lüfter der
heißesten Karte. Mit einem Kanal je Karte (`GPU_FAN_PWM="3 2"`) folgt Kanal 3
der GPU 0 und Kanal 2 der GPU 1. Das Dashboard zeigt bei Karten ohne eigenen
Lüfter die Drehzahl dieses Anschlusses an (U/min).

**Gehäuselüfter mitregeln:** Mit `GPU_FAN_CASE_PWM=2` (Kanal der
Gehäuselüfter) drehen diese mit, sobald die GPU warm wird. Weil sie auch die
CPU kühlen, zählt der höhere Bedarf von GPU (45–75 °C) und CPU (50–80 °C).
Sie laufen nie unter `GPU_FAN_CASE_MIN` (Standard 110 ≈ 43 %).

**Reicht der Luftstrom nicht** (die Karte erreicht trotz voller Drehzahl
85 °C oder mehr und drosselt), kann man in `/etc/mnemosyneum/gpu.conf` die
Leistung begrenzen. Der Dienst `mnemosyneum-gpu-persistence` setzt die Werte
bei jedem Start:

```
GPU_POWER_LIMIT=55    # Watt für alle GPUs
GPU_CLOCK_MAX=1500    # MHz; manche Karten halten mit geladenem Modell sonst Höchsttakt
```

Danach: `systemctl restart mnemosyneum-gpu-persistence`.

---

## Erfolgskontrolle

- `systemctl is-active mnemosyneum-gpu-fan` zeigt `active`.
- `nvidia-smi --query-gpu=temperature.gpu --format=csv` und
  `cat /sys/class/hwmon/hwmonN/fanM_input` passen zusammen: wärmere Karte,
  schnellerer Lüfter.

---

## Typische Fehler

- **„is not writable (read-only driver?)“:** Der Sensortreiber kann nur
  lesen. Einen regelfähigen Treiber für den Lüfterchip installieren.
- **„hwmon '…' not found“:** Chipname falsch oder Modul nicht geladen,
  dann `GPU_FAN_MODULE` setzen.
- **Falscher Lüfter dreht:** Kanalnummer in Schritt 3 neu bestimmen.

**Sicherheitsnetz:** Liefert die Karte keinen Temperaturwert, läuft der
Lüfter auf voller Drehzahl.

---

## Rückgängig machen

`systemctl disable --now mnemosyneum-gpu-fan`. Beim Beenden übernimmt
wieder die BIOS-Kurve.

---

## Weiterführende Artikel

- [Monitoring](monitoring.md)
- [Ollama](../02-dienste/ollama.md)
