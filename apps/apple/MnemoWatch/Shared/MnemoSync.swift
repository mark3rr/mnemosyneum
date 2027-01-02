// =============================================================================
// Mnemosyneum -- Einstellungs-Abgleich iPhone -> Watch (WatchConnectivity)
// -----------------------------------------------------------------------------
// Datei : Shared/MnemoSync.swift
// Zweck : Den HA-Token (und Adresse, Agent-ID, Telemetrie-Adresse) nur einmal
//         in der iPhone-App eintragen; das iPhone schiebt sie an die Uhr, die
//         Watch-App uebernimmt sie automatisch. Auf der Uhr muss nichts
//         getippt werden.
// Weg   : iPhone sendet bei jedem Speichern und bei jedem App-Start
//         - updateApplicationContext (kommt an, sobald die Uhr-App laeuft,
//           auch wenn sie gerade geschlossen ist -- der letzte Stand gewinnt)
//         - zusaetzlich sendMessage, falls die Uhr-App gerade offen ist
//           (sofortige Uebernahme).
// Dienste: Die Uhr zeigt die Dienstliste; Antippen schickt die Adresse per
//         sendMessage ans iPhone (Fallback transferUserInfo), das iPhone
//         oeffnet sie im In-App-Browser. Ist die iPhone-App im Hintergrund,
//         wird der Wunsch gemerkt (max. 5 min) und beim naechsten Oeffnen
//         ausgefuehrt; zusaetzlich bietet die Uhr ihn per Handoff an
//         (Aktivitaet MnemoSync.handoffTyp).
// Voraussetzung: Watch-App ist Begleit-App der iPhone-App (gleiche Bundle-ID-
//         Wurzel, WKCompanionAppBundleIdentifier, siehe project.yml).
// =============================================================================
import Foundation
import WatchConnectivity
#if os(iOS)
import UIKit
#endif

extension Notification.Name {
    static let mnemoEinstellungenGeaendert = Notification.Name("mnemoEinstellungenGeaendert")
}

final class MnemoSync: NSObject, WCSessionDelegate, ObservableObject {
    static let shared = MnemoSync()

    // Nur fuer die Anzeige im iPhone (Einstellungen): Zustand der Uhr.
    @Published var uhrStatus = "–"

    // + answer language (ADR-0161): set once on the iPhone, the watch takes it over.
    // (The logo pairing keys were removed with the app's logo tab, ADR-0168.)
    private static let schluessel = ["ha_basis", "ha_token", "ha_pipeline", "stats_url",
                                     "antwort_sprache"]
    /// Handoff-Aktivitaet "Dienst oeffnen" (iPhone: NSUserActivityTypes in project.yml).
    static let handoffTyp = "de.mnemosyneum.Mnemo.dienst"

    func starten() {
        guard WCSession.isSupported() else { return }
        WCSession.default.delegate = self
        WCSession.default.activate()
    }

    // MARK: iPhone -> Uhr
    #if os(iOS)
    /// Aktuelle Einstellungen an die Uhr schicken. Gibt eine kurze Rueckmeldung.
    @discardableResult
    func senden() -> String {
        let s = WCSession.default
        guard WCSession.isSupported(), s.activationState == .activated else { return melden("Uhr-Verbindung startet …") }
        guard s.isPaired else { return melden("Keine Apple Watch gekoppelt") }
        // iOS only knows a watch app that came with this iPhone app. One put on the watch directly from
        // Xcode runs there, but counts as missing here, and nothing can be sent to it (2027-01-02).
        guard s.isWatchAppInstalled else {
            return melden(mnemoT("Das iPhone erkennt Mnemo auf der Uhr nicht. Öffne Mnemo auf der Uhr und tippe auf „Erneut senden“. Hilft das nicht, installiere Mnemo in der Watch-App des iPhones neu.",
                                 "The iPhone does not recognise Mnemo on the watch. Open Mnemo on the watch and tap “Send again”. If that does not help, install Mnemo again in the Watch app of the iPhone."))
        }
        guard !Einstellungen.token.isEmpty else { return melden("Erst Token eintragen") }
        var kontext: [String: Any] = ["ts": Date().timeIntervalSince1970]
        for k in Self.schluessel { kontext[k] = UserDefaults.standard.string(forKey: k) ?? "" }
        // Leere Werte nicht schicken, sonst wuerden Standardwerte auf der Uhr ueberschrieben.
        kontext = kontext.filter { !(($0.value as? String)?.isEmpty ?? false) }
        do { try s.updateApplicationContext(kontext) } catch { return melden("Senden fehlgeschlagen: \(error.localizedDescription)") }
        if s.isReachable { s.sendMessage(kontext, replyHandler: nil, errorHandler: nil) }
        return melden(s.isReachable ? "An Uhr übertragen ✓" : "Uhr übernimmt beim nächsten Öffnen ✓")
    }

    // MARK: Dienst von der Uhr oeffnen
    /// Vom iPhone-Dashboard beobachtet: diese Adresse im In-App-Browser zeigen.
    @Published var oeffnen: URL?
    private var ausstehend: (url: URL, zeit: Date)?

    /// Wunsch von der Uhr (oder per Handoff): sofort oeffnen, wenn die App
    /// vorne ist, sonst merken. Gibt zurueck, ob sofort geoeffnet wurde.
    @MainActor @discardableResult
    func oeffnenWunsch(_ url: URL) -> Bool {
        if UIApplication.shared.applicationState == .active { oeffnen = url; return true }
        ausstehend = (url, Date())
        return false
    }

    /// Beim Wechsel in den Vordergrund: frischen Wunsch (< 5 min) ausfuehren.
    @MainActor func ausstehendeOeffnen() {
        if let a = ausstehend, Date().timeIntervalSince(a.zeit) < 300 { oeffnen = a.url }
        ausstehend = nil
    }

    private func dienstEmpfangen(_ nachricht: [String: Any], antwort: (([String: Any]) -> Void)? = nil) {
        guard let s = nachricht["oeffnen"] as? String, let url = URL(string: s) else { antwort?([:]); return }
        DispatchQueue.main.async {
            let sofort = self.oeffnenWunsch(url)
            antwort?(["sofort": sofort])
        }
    }

    func session(_ session: WCSession, didReceiveMessage nachricht: [String: Any], replyHandler: @escaping ([String: Any]) -> Void) {
        dienstEmpfangen(nachricht, antwort: replyHandler)
    }
    func session(_ session: WCSession, didReceiveUserInfo info: [String: Any]) { dienstEmpfangen(info) }

    private func melden(_ t: String) -> String {
        DispatchQueue.main.async { self.uhrStatus = t }
        return t
    }

    func sessionDidBecomeInactive(_ session: WCSession) {}
    func sessionDidDeactivate(_ session: WCSession) { session.activate() }
    func sessionWatchStateDidChange(_ session: WCSession) { senden() }
    #endif

    func session(_ session: WCSession, activationDidCompleteWith state: WCSessionActivationState, error: Error?) {
        #if os(iOS)
        senden()   // beim App-Start den aktuellen Stand nachschieben
        #else
        uebernehmen(session.receivedApplicationContext)
        #endif
    }

    // MARK: Uhr: empfangen + uebernehmen
    #if os(watchOS)
    func session(_ session: WCSession, didReceiveApplicationContext kontext: [String: Any]) { uebernehmen(kontext) }
    func session(_ session: WCSession, didReceiveMessage nachricht: [String: Any]) { uebernehmen(nachricht) }

    /// Handoff-Angebot fuer genau diesen Dienst. Jedes Mal eine neue Aktivitaet:
    /// SwiftUIs .userActivity aktualisierte den Inhalt nicht zuverlaessig, das
    /// iPhone bekam dann immer den ersten gewaehlten Dienst.
    private var handoff: NSUserActivity?
    func handoffAnbieten(_ d: Dienst) {
        handoff?.invalidate()
        let a = NSUserActivity(activityType: Self.handoffTyp)
        a.title = d.name
        a.userInfo = ["url": d.url.absoluteString]
        a.isEligibleForHandoff = true
        a.becomeCurrent()
        handoff = a
    }

    /// Dienst auf dem iPhone oeffnen. Rueckmeldung als kurzer Text fuer die Uhr.
    func dienstAufIPhoneOeffnen(_ d: Dienst, fertig: @escaping (String) -> Void) {
        let s = WCSession.default
        let nachricht: [String: Any] = ["oeffnen": d.url.absoluteString]
        let melde: (String) -> Void = { t in DispatchQueue.main.async { fertig(t) } }
        guard WCSession.isSupported(), s.activationState == .activated else { return melde("iPhone-Verbindung startet …") }
        // Nur der juengste Wunsch zaehlt: noch nicht zugestellte aeltere verwerfen.
        s.outstandingUserInfoTransfers.forEach { $0.cancel() }
        guard s.isReachable else {
            s.transferUserInfo(nachricht)
            return melde("Mnemo auf dem iPhone öffnen")
        }
        s.sendMessage(nachricht, replyHandler: { a in
            melde((a["sofort"] as? Bool) == true ? "Auf iPhone geöffnet ✓" : "Mnemo auf dem iPhone öffnen")
        }, errorHandler: { _ in
            s.transferUserInfo(nachricht)
            melde("Mnemo auf dem iPhone öffnen")
        })
    }
    #endif

    private func uebernehmen(_ kontext: [String: Any]) {
        var geaendert = false
        for k in Self.schluessel {
            guard let v = kontext[k] as? String, !v.isEmpty else { continue }
            if UserDefaults.standard.string(forKey: k) != v {
                UserDefaults.standard.set(v, forKey: k); geaendert = true
            }
        }
        if geaendert {
            DispatchQueue.main.async { NotificationCenter.default.post(name: .mnemoEinstellungenGeaendert, object: nil) }
        }
    }
}
