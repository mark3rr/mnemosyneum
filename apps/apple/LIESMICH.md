# Mnemosyneum – iPhone- und Apple-Watch-App

🇩🇪 Deutsch · 🇬🇧 English below

Native App „Mnemo“ (SwiftUI) für iPhone und Apple Watch, plus eine kleine
Widget-Erweiterung. Quelle seit 2026-12-06: **`apps/apple/MnemoWatch/`** in
diesem Repository (ADR-0165). Gebaut wird auf dem Mac mit Xcode.

## macOS-App „Mnemosyneum“ (Mac-Agent, ADR-0172)

Eigene Menüleisten-App in `apps/apple/MnemoMac/`: führt Werkzeuge für das
Mnemosyneum ohne Beteiligung aus (iCloud Drive auf den Server, Fotos nach
Immich). Bauen und Einrichten: `MnemoMac/LIESMICH.txt`, Vertrag:
`docs/architecture/MAC-AGENT.md`.

## Ein Ordner, kein Abgleich

Derselbe Ordner erscheint auf der SMB-Freigabe als
`Archive/uebergabe/MnemoWatch` (Bind-Mount, Eintrag in `/etc/fstab`).
Xcode auf dem Mac öffnet `MnemoWatch.xcodeproj` dort und schreibt damit direkt
ins Repository. Es gibt keine zweite Kopie, die veralten könnte. Build-Ausgaben
bleiben am Xcode-Standardort (DerivedData), nicht auf der Freigabe.

## Aufbau

| Pfad | Inhalt |
|---|---|
| `Mnemo iOS App/` | iPhone: Dashboard (Telemetrie, Tokens, Laufzeit, Dienste in Gruppen), Fragen, Aktionen, Sensoren, Einstellungen; Wissenskarte |
| `Mnemo iOS App/Wecker.swift` | Timer und Wecker mit AlarmKit (ab iOS 26), Karte auf dem Dashboard, Kurzbefehl; Regeln in `WeckerPlan.swift` |
| `MnemoWatch Watch App/` | Uhr: Status (mit Tokens), Dienste (in Gruppen), Fragen, Aktionen, Einstellungen |
| `Mnemo/` | Widget-Erweiterung |
| `Shared/MnemoKern.swift` | Farben, Einstellungen, Zertifikatsprüfung (`MnemoTrust`), HA-Client, Telemetrie |
| `Shared/MnemoDienste.swift` | Dienste aus `dashboard-config.js`, Kachel-Gruppen, Icon-Regeln |
| `Shared/MnemoSync.swift` | Abgleich iPhone → Uhr (Einstellungen, Antwortsprache) |
| `Shared/mnemo-root.cer` | Root-Zertifikat **dieser** Installation (nicht im Paket) |
| `tools/icons-abgleichen.py` | übernimmt die Linien-Icons aus `mnemo-icons.js` |
| `project.yml` | XcodeGen-Beschreibung des Projekts |
| `../MnemoMac/Sources/` | macOS-App: ein Fenster (Hauptfenster.swift), Menüleisten-Eintrag (Oberflaeche.swift), Agent und Werkzeuge (iCloud Drive, Fotos nach Immich) |
| `../MnemoMac/project.yml` | XcodeGen-Beschreibung der Mac-App; nutzt `Shared/ASCIILogo.swift` mit |

## Bauen

1. `MnemoWatch.xcodeproj` aus dem Übergabe-Ordner öffnen, Schema „Mnemo iOS
   App“ (bettet die Uhr-App ein), Gerät wählen, ausführen.
2. Neue Swift-Dateien brauchen vorher `xcodegen generate`, denn das Projekt
   führt seine Dateien einzeln auf. Deshalb steht neuer Code bisher in den
   vorhandenen Dateien, als markierte Abschnitte.
3. Neue Icons auf dem Server: `python3 tools/icons-abgleichen.py
   ../../services/system/mnemo-tools/dashboard/mnemo-icons.js` (geht auch auf
   dem Server), dann neu bauen.
4. Andere Installation: eigenes Root-Zertifikat als `Shared/mnemo-root.cer`
   ablegen (Dashboard → Zertifikat herunterladen), `DEVELOPMENT_TEAM` in
   `project.yml` auf das eigene Apple-Team setzen.

### Alle 7 Tage neu installieren (kostenloses Apple-Konto)

Ohne bezahltes Apple-Entwicklerprogramm gilt eine aus Xcode installierte App
nur 7 Tage. Danach meldet iOS beim Start „nicht verfügbar“ (zuletzt am
2026-12-06). Abhilfe: in Xcode einmal neu bauen und installieren. Dafür muss in
Xcode → Settings → Accounts die Apple-ID angemeldet sein, sonst scheitert der
Build mit „No Accounts“. Dauerhaft ändert das nur das bezahlte
Apple-Entwicklerprogramm (99 €/Jahr, Signatur dann ein Jahr gültig).

## Einrichten (iPhone, Einstellungen)

- **Home Assistant:** Adresse und Langzeit-Token. Die Uhr übernimmt alles
  automatisch.
- **Dashboard:** Telemetrie-Adresse (`https://…:1443/api/stats`).
- **Sprache der Antworten:** Standard ist die Gerätesprache (ADR-0161).

## Regel

Ändert sich auf dem Server etwas, das die App zeigt oder aufruft, wird die App
im selben Zug angepasst (AGENTS.md, „Immer überall einbinden“, Punkt 9).

---

## English

Native app "Mnemo" (SwiftUI) for iPhone and Apple Watch plus a small widget
extension. Source since 2026-12-06: `apps/apple/MnemoWatch/` in this repository
(ADR-0165), built on a Mac with Xcode. The same folder appears on the SMB share as
`Archive/uebergabe/MnemoWatch` (bind mount), so Xcode edits the repository
directly. New Swift files need `xcodegen generate` first, because the project lists
its files. For another installation, put your own root certificate at
`Shared/mnemo-root.cer` and your Apple team in `project.yml`. Settings on the
iPhone (Home Assistant, telemetry, answer language) are synced to the
watch. Without the paid Apple developer program an app installed from Xcode runs
for 7 days only; then iOS says "not available" and it has to be rebuilt.
