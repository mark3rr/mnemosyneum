# Mnemosyneum Fire-TV-App (MnemoTV)

Eine schlanke **Vollbild-WebView**, die das Mnemosyneum-Dashboard auf dem
Fernseher zeigt — derselbe Inhalt wie Browser/PWA, für den 10-Fuß-Blick und die
Fernbedienung (D-Pad). Entscheidung: **ADR-0199**.

## Was sie tut
- Lädt `strings.dashboard_url` (Standard `https://mnemosyneum.fritz.box:1443/`).
- Vertraut dem **gebündelten Root-Zertifikat** (`app/src/main/res/raw/mnemo_root_ca.pem`,
  öffentlich) über `network_security_config.xml` — keine Zertifikatswarnung,
  kein System-Zertifikat nötig.
- Bildschirm bleibt an (Dauer-Statusanzeige). Zurück = Seite zurück bzw. App
  beenden auf der Startseite. Menü-Taste = neu laden.

## Bauen (auf dem Mnemosyneum-Server)
Im öffentlichen Paket ist kein lokales Stammzertifikat enthalten. Lege vor
dem ersten Build das öffentliche CA-Zertifikat deiner eigenen Installation
unter `app/src/main/res/raw/mnemo_root_ca.pem` ab. Erstelle den Ordner
`raw` bei Bedarf. Prüfe die Dashboard-Adresse in `res/values/strings.xml`.
Private Schlüssel gehören nie in die App.

The public package excludes installation-specific trust material. Create
`app/src/main/res/raw` if needed and place your own installation's public CA
certificate there as `mnemo_root_ca.pem`. Check the dashboard URL in
`res/values/strings.xml` before building. Never bundle a private key.

Die Toolchain richtet `scripts/install/android-toolchain.sh` ein (JDK 17,
Android-SDK, Gradle 8.7). Danach:

```bash
source /etc/profile.d/android.sh
cd apps/android/MnemoTV
gradle assembleDebug          # -> app/build/outputs/apk/debug/app-debug.apk
```

`local.properties` (SDK-Pfad) wird beim ersten Lauf angelegt bzw. aus
`ANDROID_SDK_ROOT` gelesen; sie ist gitignored.

## Aufs Fire TV bringen (Sideload)
1. Fire TV: Einstellungen → My Fire TV → Entwickleroptionen → **Apps unbekannter
   Herkunft** erlauben + **ADB-Debugging** an. IP notieren (Einstellungen → Netzwerk).
2. Vom Server:
   ```bash
   source /etc/profile.d/android.sh
   adb connect <FireTV-IP>:5555
   adb install -r apps/android/MnemoTV/app/build/outputs/apk/debug/app-debug.apk
   ```
   Beim ersten `adb connect` am Fernseher die Verbindung bestätigen.
3. App „Mnemosyneum" erscheint auf dem Fire-TV-Startbildschirm.

## Anpassen
- **Andere Adresse** (z. B. IP statt Hostname): `app/src/main/res/values/strings.xml`
  → `dashboard_url`. Das Zertifikat deckt Hostname und IP ab.
- **Signierte Release-APK**: in `app/build.gradle` einen `signingConfig` ergänzen.
