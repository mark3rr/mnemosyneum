// =============================================================================
// Mnemosyneum -- iPhone-App: Benachrichtigung bei Ankunft an einem Ort (Geofence)
// -----------------------------------------------------------------------------
// Datei : Ankunft.swift
// Zweck : Lokale Mitteilung, wenn der Nutzer einen gespeicherten Kartenort
//         erreicht -- auch wenn die App geschlossen ist. Gegenstueck zur
//         Vordergrund-Variante der Karten-Seite (karte_ui.html), die nur meldet,
//         solange die Seite offen ist.
// Wie   : CoreLocation-Region-Monitoring (CLCircularRegion). iOS weckt die App
//         beim Betreten einer Region im Hintergrund kurz auf; es laeuft KEIN
//         Dauer-Ortungs-Hintergrundmodus (akkuschonend, kein staendiger
//         Standort-Pfeil). Die Orte kommen aus GET /karte (Job-API, nur
//         Verwalter) -- es werden nur Orte mit benachrichtigen==true ueberwacht.
// Opt-in: Standardmaessig AUS. Erst wenn der Nutzer es einschaltet, wird die
//         Berechtigung "Standort: Immer" angefragt. Ohne dauerhaft erteilte
//         "Immer"-Berechtigung bleiben die Benachrichtigungen aus (Wunsch des
//         Nutzers, 2026-12-14). Einstellung: Einstellungen -> Karte.
// Grenze: iOS ueberwacht hoechstens 20 Regionen je App -> es werden die ersten
//         20 aktiven Orte genommen (Hinweis im Status, falls mehr vorhanden).
// Auth  : Job-API-Schluessel aus dem Schluesselbund (Wissenskarte.schluessel),
//         Header X-Mnemo-Api-Key; TLS ueber die private Caddy-CA (MnemoTrust).
// Zugehoerig: ADR-0177 (Karte), Nachtrag 2026-12-14; Shared/MnemoKern.swift.
// =============================================================================
import SwiftUI
import CoreLocation
import UserNotifications

// --- Einstellung (opt-in, lokal) ---------------------------------------------
extension Einstellungen {
    /// Ankunftsbenachrichtigungen aktiviert? Standard: false (opt-in).
    static var ankunftAktiv: Bool {
        get { UserDefaults.standard.bool(forKey: "ankunft_aktiv") }
        set { UserDefaults.standard.set(newValue, forKey: "ankunft_aktiv") }
    }
    /// Name+Notiz je ueberwachtem Ort, damit die Mitteilung auch nach einem
    /// Neustart (App im Hintergrund geweckt, evtl. ohne Netz) den Namen kennt.
    static var ankunftOrte: [String: [String: String]] {
        get {
            guard let d = UserDefaults.standard.data(forKey: "ankunft_orte"),
                  let j = try? JSONSerialization.jsonObject(with: d) as? [String: [String: String]] else { return [:] }
            return j
        }
        set {
            UserDefaults.standard.set(try? JSONSerialization.data(withJSONObject: newValue), forKey: "ankunft_orte")
        }
    }
}

// --- Geofence-Verwalter -------------------------------------------------------
// Kein @MainActor: CoreLocation ruft die Delegate-Methoden auf dem Thread auf,
// auf dem der Manager erzeugt wurde (hier Main, da ueber MnemoApp.init beim
// Start angelegt). @Published wird nur auf dem Main-Thread geaendert.
final class Ankunft: NSObject, ObservableObject {
    static let shared = Ankunft()

    private let manager = CLLocationManager()
    @Published private(set) var aktiv = Einstellungen.ankunftAktiv
    @Published private(set) var status = ""

    // --- Lebenszyklus ---------------------------------------------------------
    /// Beim App-Start (auch wenn iOS die App wegen eines Region-Ereignisses
    /// im Hintergrund neu startet): Delegate setzen und ggf. weiter ueberwachen.
    func starten() {
        manager.delegate = self
        UNUserNotificationCenter.current().delegate = self
        if Einstellungen.ankunftAktiv { aktualisieren() }
        else { setzeStatus(mnemoT("aus", "off")) }
    }

    // --- Ein-/Ausschalten (vom Toggle in den Einstellungen) -------------------
    /// Einschalten: Mitteilungs- und "Immer"-Berechtigung anfragen, dann die
    /// Orte laden und ueberwachen. Ohne "Immer" bleibt es faktisch aus (der
    /// Status weist darauf hin).
    func einschalten() {
        Einstellungen.ankunftAktiv = true
        aktiv = true
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        // Loest zuerst (falls noch nie gefragt) den "Beim Verwenden"-Dialog aus,
        // danach bietet iOS die Erweiterung auf "Immer" an.
        manager.requestAlwaysAuthorization()
        aktualisieren()
    }

    /// Ausschalten: alle Regionen vergessen, nichts mehr ueberwachen.
    func ausschalten() {
        Einstellungen.ankunftAktiv = false
        aktiv = false
        for r in manager.monitoredRegions { manager.stopMonitoring(for: r) }
        Einstellungen.ankunftOrte = [:]
        setzeStatus(mnemoT("aus", "off"))
    }

    // --- Orte laden und Regionen setzen --------------------------------------
    /// Vom Einschalten, vom Start und nach dem Speichern eines neuen
    /// Job-API-Schluessels. Prueft die Berechtigung und spiegelt die aktiven
    /// Orte auf hoechstens 20 ueberwachte Regionen.
    func aktualisieren() {
        guard Einstellungen.ankunftAktiv else { return }

        // Nur "Immer" liefert Region-Ereignisse zuverlaessig im Hintergrund.
        let auth = manager.authorizationStatus
        switch auth {
        case .notDetermined:
            setzeStatus(mnemoT("warte auf Berechtigung …", "waiting for permission …")); return
        case .denied, .restricted:
            setzeStatus(mnemoT("aus – Standort nicht erlaubt (in Einstellungen ‚Immer‘ geben)",
                               "off – location not allowed (set to ‘Always’ in Settings)")); return
        case .authorizedWhenInUse:
            setzeStatus(mnemoT("nur im Vordergrund – für Hintergrund in Einstellungen ‚Immer‘ geben",
                               "foreground only – set to ‘Always’ in Settings for background")); return
        case .authorizedAlways:
            break
        @unknown default:
            return
        }
        guard !Wissenskarte.schluessel.isEmpty else {
            setzeStatus(mnemoT("kein Job-API-Schlüssel hinterlegt", "no Job API key set")); return
        }
        Task { await ortePruefenUndSetzen() }
    }

    /// GET /karte holen, aktive Orte herausfiltern, Regionen neu setzen.
    private func ortePruefenUndSetzen() async {
        guard let url = karteURL else { return }
        var r = URLRequest(url: url)
        r.setValue(Wissenskarte.schluessel, forHTTPHeaderField: "X-Mnemo-Api-Key")
        r.timeoutInterval = 20
        do {
            let (daten, antwort) = try await MnemoTrust.session.data(for: r)
            if let h = antwort as? HTTPURLResponse, !(200...299).contains(h.statusCode) {
                setzeStatus(mnemoT("Server-Fehler \(h.statusCode)", "server error \(h.statusCode)")); return
            }
            let j = try JSONSerialization.jsonObject(with: daten) as? [String: Any]
            let orte = (j?["orte"] as? [[String: Any]]) ?? []
            // Nur Orte mit Flagge "benachrichtigen" und gueltiger Lage.
            let aktive = orte.compactMap { o -> (id: String, name: String, notiz: String, lat: Double, lng: Double, radius: Double)? in
                guard (o["benachrichtigen"] as? Bool) == true,
                      let lat = (o["lat"] as? Double) ?? (o["lat"] as? NSNumber)?.doubleValue,
                      let lng = (o["lng"] as? Double) ?? (o["lng"] as? NSNumber)?.doubleValue else { return nil }
                let id = (o["id"] as? String) ?? "\(lat),\(lng)"
                let name = (o["name"] as? String) ?? mnemoT("Ort", "Place")
                let notiz = (o["notiz"] as? String) ?? ""
                let radius = ((o["radius"] as? Double) ?? (o["radius"] as? NSNumber)?.doubleValue) ?? 150
                return (id, name, notiz, lat, lng, radius)
            }
            await MainActor.run { self.regionenSetzen(aktive) }
        } catch {
            setzeStatus(mnemoT("Orte nicht erreichbar", "places unavailable") + ": " + error.localizedDescription)
        }
    }

    /// Die ueberwachten Regionen durch die uebergebenen Orte ersetzen (max. 20).
    private func regionenSetzen(_ orte: [(id: String, name: String, notiz: String, lat: Double, lng: Double, radius: Double)]) {
        for r in manager.monitoredRegions { manager.stopMonitoring(for: r) }
        let max = min(orte.count, 20)               // iOS: hoechstens 20 Regionen je App
        var namen: [String: [String: String]] = [:]
        for ort in orte.prefix(max) {
            // Radius auf das vom System erlaubte Maximum begrenzen.
            let rad = Swift.min(ort.radius, manager.maximumRegionMonitoringDistance)
            let region = CLCircularRegion(center: CLLocationCoordinate2D(latitude: ort.lat, longitude: ort.lng),
                                          radius: rad, identifier: ort.id)
            region.notifyOnEntry = true
            region.notifyOnExit = false
            manager.startMonitoring(for: region)
            namen[ort.id] = ["name": ort.name, "notiz": ort.notiz]
        }
        Einstellungen.ankunftOrte = namen           // Namen fuer die Mitteilung merken
        if orte.count > 20 {
            setzeStatus(mnemoT("aktiv – 20 von \(orte.count) Orten (iOS-Grenze)",
                               "active – 20 of \(orte.count) places (iOS limit)"))
        } else {
            setzeStatus(mnemoT("aktiv – \(max) Ort(e) überwacht", "active – \(max) place(s) monitored"))
        }
    }

    // --- Mitteilung --------------------------------------------------------------
    private func mitteilung(fuer id: String) {
        let o = Einstellungen.ankunftOrte[id]
        let name = o?["name"] ?? mnemoT("Ort", "Place")
        let notiz = o?["notiz"] ?? ""
        let inhalt = UNMutableNotificationContent()
        inhalt.title = mnemoT("Ort erreicht: ", "Arrived: ") + name
        inhalt.body = notiz.isEmpty ? mnemoT("Du bist an einem gespeicherten Ort angekommen.",
                                             "You have reached a saved place.") : notiz
        inhalt.sound = .default
        let anfrage = UNNotificationRequest(identifier: "ankunft-" + id, content: inhalt, trigger: nil)
        UNUserNotificationCenter.current().add(anfrage)
    }

    // --- Hilfen ------------------------------------------------------------------
    /// GET-URL der Karten-Daten: gleicher Server wie die Telemetrie, Pfad /karte.
    private var karteURL: URL? {
        guard var c = URLComponents(string: Einstellungen.stats) else { return nil }
        c.path = "/karte"; c.query = nil
        return c.url
    }

    private func setzeStatus(_ s: String) {
        if Thread.isMainThread { status = s } else { DispatchQueue.main.async { self.status = s } }
    }
}

// --- CoreLocation-Delegate ----------------------------------------------------
extension Ankunft: CLLocationManagerDelegate {
    /// Betreten einer Region -> Mitteilung.
    func locationManager(_ manager: CLLocationManager, didEnterRegion region: CLRegion) {
        mitteilung(fuer: region.identifier)
    }
    /// Berechtigung geaendert (z. B. der Nutzer hat spaeter "Immer" erteilt oder
    /// wieder entzogen) -> Ueberwachung passend neu aufsetzen.
    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        aktualisieren()
    }
    func locationManager(_ manager: CLLocationManager, monitoringDidFailFor region: CLRegion?, withError error: Error) {
        setzeStatus(mnemoT("Überwachung fehlgeschlagen", "monitoring failed") + ": " + error.localizedDescription)
    }
}

// --- Mitteilungen auch im Vordergrund zeigen ----------------------------------
extension Ankunft: UNUserNotificationCenterDelegate {
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .sound])
    }
}
