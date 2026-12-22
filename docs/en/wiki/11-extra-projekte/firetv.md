<!--
  firetv.md -- User doc "Mnemosyneum on the Fire TV" (ADR-0199).
  Mirror of: docs/wiki/11-extra-projekte/firetv.md (check-uebersetzungen.py).
  Project: apps/android/MnemoTV. Build/internals: its README + ADR-0199.
-->
# Mnemosyneum on the Fire TV

The Fire TV app shows the **dashboard on your television** — the same content as
in the browser or the phone app (hero, telemetry, all services), just for the big
screen and the **remote**. Technically it is a lightweight full-screen WebView;
the D-pad moves between the tiles.

## What it does
- Shows `https://mnemosyneum.fritz.box:1443/` full screen, screen stays on.
- **Back** = go back one page (on the start page: exit the app).
- **Menu button** = reload (handy after network hiccups).
- Trusts the Mnemosyneum certificate on its own (it is bundled into the app) —
  **no certificate warning, no system certificate needed**.

## Install (sideload)
The app is not in the Amazon Appstore; it is installed via ADB.

1. **Prepare the Fire TV:** Settings → *My Fire TV* → *Developer options* → allow
   **Apps from Unknown Sources** and turn on **ADB debugging**. The device IP is
   under Settings → *Network*.
2. **Install from the server** (toolchain see ADR-0199):
   ```
   source /etc/profile.d/android.sh
   adb connect <FireTV-IP>:5555
   adb install -r apps/android/MnemoTV/app/build/outputs/apk/debug/app-debug.apk
   ```
   Confirm the prompt on the television when connecting the first time.
3. The **"Mnemosyneum"** app appears on the Fire TV home screen.

## If it says "not reachable"
Almost always network/DNS, not the server. Check that the Fire TV is on the home
network and resolves `mnemosyneum.fritz.box`. If needed, set the **IP**
`https://192.168.178.10:1443/` instead of the name in
`apps/android/MnemoTV/.../strings.xml` and rebuild — the bundled certificate
covers both.
