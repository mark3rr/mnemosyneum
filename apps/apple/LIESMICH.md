# Mnemosyneum – iPhone- und Apple-Watch-App

🇩🇪 Deutsch · 🇬🇧 English below

Quellcode der beiden nativen Apps (SwiftUI). Gebaut wird auf dem Mac mit
Xcode; der Server baut nichts. Bis 2026-12-06 lagen die Dateien nur unter
`/opt/mnemo-ios-build` und `/opt/mnemo-watch-build`; jetzt sind sie hier im
Repository und damit im Installationspaket (ADR-0154). Die Ordner unter `/opt`
sind nur noch Kopien.

| Ordner | Inhalt |
|---|---|
| `ios/MnemoApp/` | iPhone-App: **Start** (Dashboard mit Kachel-Gruppen), Fragen, Aktionen, Status, **Logo**, Einstellungen |
| `watch/MnemoWatch Watch App/` | Watch-App: Fragen, Aktionen, **Logo**, Einstellungen |
| `shared/LogoClient.swift` | Logo-Schnittstelle zur Job API – **in beide Targets aufnehmen** |
| `shared/Antwortsprache.swift` | Sprache der Antworten (Einstellungen) – **in beide Targets aufnehmen** |
| `shared/DashboardGruppen.swift` | Kacheln in aufklappbaren Gruppen für ein natives Dashboard (iPhone) |
| `ios/AppIcon-1024.png` | App-Symbol |

## Bauen

1. Xcode → neues Projekt: iOS → App (Name „Mnemo“) bzw. watchOS → App
   („MnemoWatch“), Interface SwiftUI.
2. Die Swift-Dateien des jeweiligen Ordners ins Target ziehen (die erzeugten
   `ContentView.swift`/`…App.swift` ersetzen) **und beide Dateien aus `shared/`
   (`LogoClient.swift`, `Antwortsprache.swift`) in beide Targets**.
3. iPhone: In der Info.plist `NSCameraUsageDescription` eintragen (z. B.
   „Skizze fotografieren“). Ohne Eintrag stürzt die App beim Kamera-Knopf ab.
4. Signing mit der eigenen Apple-ID, auf Gerät ausführen. Mindestens iOS 16 und
   watchOS 9.

## Einrichten

- **Home Assistant** (Fragen, Aktionen, Status): Einstellungen → Adresse und
  Langzeit-Token wie bisher.
- **Logo:** Im Dashboard die Kachel „Logo & SVG“ öffnen und auf
  **Kopplungscode erzeugen** tippen. In der App unter Einstellungen → Logo die
  angezeigte Adresse (z. B. `https://mnemosyneum.fritz.box:1443`) und den
  6-stelligen Code eintragen, dann **Koppeln**. Der Code gilt 10 Minuten und nur
  einmal. Die App bekommt einen eigenen Schlüssel, der nur Logos darf.
  Entkoppeln: in der App; endgültig sperren lässt sich der Schlüssel auf der
  Job-Seite unter Nutzer (`logo-…`).

## Wichtig: Stand der Quellen

Die iPhone-App auf dem Gerät des Eigentümers (Tabs Dashboard, Fragen, Aktionen,
Sensoren, Einstellungen; natives Kachel-Dashboard) ist auf dem Mac entstanden
und **nicht** in diesem Ordner. Hier liegt ein älterer Stand mit den Teilen, die
der Server dazu liefert (Logo, Antwortsprache, Dashboard-Gruppen). Die
Mac-Quellen gehören nach `apps/apple/` (TODO), damit sie im Paket sind und bei
jeder Änderung mitgezogen werden können.

**Kachel-Gruppen ins native Dashboard einbauen:** `shared/DashboardGruppen.swift`
ins Target aufnehmen und die bisherige Kachel-Liste damit umschließen:

```swift
GruppierteKacheln(adresse: "https://mnemosyneum.fritz.box:1443") { kachel in
    BisherigeKachel(titel: kachel.anzeigename, text: kachel.untertitel,
                    ziel: kachel.ziel(adresse: "https://mnemosyneum.fritz.box:1443"))
}
```

Die Daten kommen fertig sortiert von `GET /v1/dashboard/kacheln` (ohne
Schlüssel): dieselben Gruppen, dieselbe Reihenfolge und dieselbe „Weitere“-Regel
wie im Web-Dashboard.

## Tab „Start“ (Dashboard)

Zeigt das Mnemosyneum-Dashboard mit allen Kacheln, Live-Werten und den
Kachel-Gruppen, immer auf dem Stand des Servers. Adresse: die unter
Einstellungen → Logo eingetragene (sonst `https://mnemosyneum.fritz.box:1443`).
Eigene Seiten bleiben in der App, Chat, Fotos und Home Assistant öffnen extern.
Voraussetzung wie bei der Web-App: das Mnemosyneum-Root-Zertifikat ist auf dem
iPhone installiert und vertraut.

## Sprache der Antworten

Einstellungen → „Sprache der Antworten“ (Standard: Gerätesprache).
Mnemosyneum antwortet beim Fragen in dieser Sprache; die gesprochene Stimme in
Home Assistant braucht das passende Sprachpaket (Kachel „Sprachen“, ADR-0157).

## Push-Nachricht

Ist ein Bild fertig, schickt der Server „Logo fertig“ als Web-Push an die
Mnemosyneum-Web-App (zum Home-Bildschirm hinzugefügt, Benachrichtigungen an).
Die Uhr zeigt sie über das iPhone mit. Native Push-Nachrichten an diese Apps
bräuchten das kostenpflichtige Apple-Developer-Programm. Solange die App läuft,
meldet sie sich zusätzlich selbst (iPhone: Mitteilung, Uhr: Vibration).

---

## English

Source of the native apps (SwiftUI), built on a Mac with Xcode. Add the files of
`ios/MnemoApp/` resp. `watch/MnemoWatch Watch App/` to the target and
**both files of `shared/` (`LogoClient.swift`, `Antwortsprache.swift`) to both targets**. iPhone: add
`NSCameraUsageDescription` to Info.plist. Minimum iOS 16 and watchOS 9.

Logo pairing: tile "Logo & SVG" → **Kopplungscode erzeugen** (create pairing
code). Enter the address and the 6-digit code in the app under Settings → Logo.
The code is valid for 10 minutes and works once. The app gets its own key that
may only use logos.

Note: the iPhone app on the owner's device (native tile dashboard, tabs
Dashboard/Fragen/Aktionen/Sensoren/Einstellungen) was built on the Mac and is
not in this folder yet. For the tile groups in a native dashboard, add
`shared/DashboardGruppen.swift` and wrap the existing tile view in
`GruppierteKacheln(adresse:) { kachel in … }`; the data comes pre-sorted from
`GET /v1/dashboard/kacheln` (no key).

Tab "Start": the Mnemosyneum dashboard with all tiles, live values and tile
groups, always as on the server (address from Settings → Logo). Needs the root
certificate trusted on the iPhone, like the web app.

Answer language: Settings → "Sprache der Antworten" (default: device language);
Mnemosyneum answers in it. The spoken voice in Home Assistant needs the language
pack (tile "Sprachen").

Push: when a picture is done, the server sends "Logo fertig" as a web push to the
Mnemosyneum web app, and the watch mirrors it from the iPhone. Native push to
these apps would need the paid Apple Developer Program.
