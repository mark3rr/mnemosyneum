<!--
  firetv.md -- Benutzerdoku „Mnemosyneum auf dem Fire TV" (ADR-0199).
  Spiegel: docs/en/wiki/11-extra-projekte/firetv.md (check-uebersetzungen.py).
  Projekt: apps/android/MnemoTV. Technik/Build: dessen README + ADR-0199.
-->
# Mnemosyneum auf dem Fire TV

Die Fire-TV-App zeigt das **Dashboard auf dem Fernseher** — dieselben Inhalte wie
im Browser oder der Handy-App (Hero, Telemetrie, alle Dienste), nur für den
großen Schirm und die **Fernbedienung**. Technisch ist es eine schlanke
Vollbild-WebView; mit dem D-Pad springst du zwischen den Kacheln.

## Was sie kann
- Zeigt `https://mnemosyneum.fritz.box:1443/` im Vollbild, Bildschirm bleibt an.
- **Zurück** = eine Seite zurück (auf der Startseite: App beenden).
- **Menü-Taste** = neu laden (praktisch nach Netz-Hängern).
- Vertraut dem Mnemosyneum-Zertifikat von sich aus (es ist in der App
  eingebaut) — **keine Zertifikatswarnung, kein System-Zertifikat nötig**.

## Installieren (Sideload)
Die App liegt nicht im Amazon-Appstore, sie wird per ADB aufgespielt.

1. **Fire TV vorbereiten:** Einstellungen → *Mein Fire TV* → *Entwickleroptionen*
   → **Apps unbekannter Herkunft** erlauben und **ADB-Debugging** einschalten.
   Die IP des Geräts steht unter Einstellungen → *Netzwerk*.
2. **Vom Server aufspielen** (Toolchain siehe ADR-0199):
   ```
   source /etc/profile.d/android.sh
   adb connect <FireTV-IP>:5555
   adb install -r apps/android/MnemoTV/app/build/outputs/apk/debug/app-debug.apk
   ```
   Beim ersten Verbinden am Fernseher die Anfrage bestätigen.
3. Die App **„Mnemosyneum"** erscheint auf dem Fire-TV-Startbildschirm.

## Wenn „nicht erreichbar" erscheint
Fast immer Netz/DNS, nicht der Server. Prüfe, ob der Fire TV im Heimnetz ist und
`mnemosyneum.fritz.box` auflöst. Notfalls in `apps/android/MnemoTV/.../strings.xml`
statt des Namens die **IP** `https://192.168.178.10:1443/` eintragen und neu bauen —
das eingebaute Zertifikat deckt beide ab.
