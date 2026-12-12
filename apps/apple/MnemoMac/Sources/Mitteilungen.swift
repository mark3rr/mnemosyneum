// =============================================================================
// Mitteilungen.swift -- notifications for new messages, Dock icon, window opener
// (ADR-0173 message module, ADR-0172 Mac app)
// -----------------------------------------------------------------------------
// Three small pieces that belong together:
//   1. Mitteilungen: asks the server every MITTEILUNG_TAKT seconds for the newest
//      message to "mac" (GET /v1/nachrichten/hinweis/mac, app key only, no text)
//      and shows a macOS notification "Neue Nachricht – von X" when it changed.
//      The text itself stays behind Touch ID; a click on the notification opens
//      the window and asks for Touch ID right away.
//   2. DockSymbol: the app is a menu bar app (LSUIElement). While its window
//      exists -- open or minimised -- it also shows in the Dock, so a minimised
//      window can be brought back from there; closing the window removes it again.
//   3. FensterBefehl: notifications that ask the menu bar label (MenueSymbol in
//      Oberflaeche.swift, always alive) to open the window. Code outside a view
//      has no openWindow, so it posts one of these instead.
// Started by: MnemoMacApp.init. Used by: Hauptfenster.swift, Postfach.swift.
// =============================================================================
import AppKit
import SwiftUI
import UserNotifications

// --- 3. Opening the window from outside a view ----------------------------------------
enum FensterBefehl {
    /// Open (or bring to the front) the one window.
    static let oeffnen = Notification.Name("mnemo.fenster.oeffnen")
    /// Open the window and unlock the mailboxes (Touch ID).
    static let postfachEntsperren = Notification.Name("mnemo.postfach.entsperren")

    /// Set when the unlock was asked for before the window (and PostfachView) existed;
    /// PostfachView picks it up when it appears.
    @MainActor static var entsperrenAusstehend = false

    @MainActor static func fensterZeigen(entsperren: Bool = false) {
        if entsperren { entsperrenAusstehend = true }
        NSApp.activate(ignoringOtherApps: true)
        NotificationCenter.default.post(name: entsperren ? postfachEntsperren : oeffnen, object: nil)
    }
}

// --- 2. Dock icon while the window exists ------------------------------------------------
enum DockSymbol {
    /// The window appeared: show the app in the Dock (a minimised window lands there too).
    @MainActor static func zeigen() {
        guard NSApp.activationPolicy() != .regular else { return }
        NSApp.setActivationPolicy(.regular)
        // Switching the policy does not activate the app; without this the window
        // would open behind the frontmost app.
        NSApp.activate(ignoringOtherApps: true)
    }

    /// The window was closed (not minimised): back to a pure menu bar app.
    @MainActor static func verstecken() {
        NSApp.setActivationPolicy(.accessory)
    }
}

// --- 1. Notifications for new messages -----------------------------------------------------
@MainActor
final class Mitteilungen: NSObject, UNUserNotificationCenterDelegate {
    static let shared = Mitteilungen()

    /// Seconds between two questions to the server; same rhythm as the agent's report.
    private static let takt: UInt64 = 30
    /// Last message id already announced, kept across restarts so nothing is announced twice.
    private static let letzteKennungSchluessel = "mitteilung_letzte_nachricht"

    private var laeuft = false

    func starten() {
        guard !laeuft else { return }
        laeuft = true
        let zentrale = UNUserNotificationCenter.current()
        zentrale.delegate = self
        zentrale.requestAuthorization(options: [.alert, .sound]) { _, _ in }
        Task { [weak self] in
            while let self {
                await self.pruefen()
                try? await Task.sleep(nanoseconds: Self.takt * 1_000_000_000)
            }
        }
    }

    /// One question to the server; a notification only if the newest message is new.
    private func pruefen() async {
        guard Einstellungen.eingerichtet,
              let url = URL(string: Einstellungen.server + "/v1/nachrichten/hinweis/" + PostfachModell.eigeneAdresse),
              url.scheme == "https" else { return }
        var anfrage = URLRequest(url: url, timeoutInterval: 15)
        anfrage.setValue(Einstellungen.appSchluessel, forHTTPHeaderField: "X-Mnemo-Api-Key")
        struct Antwort: Decodable {
            struct Neueste: Decodable { let id: String; let name: String }
            let neueste: Neueste?
        }
        guard let (daten, antwort) = try? await MnemoVertrauen.shared.session.data(for: anfrage),
              (antwort as? HTTPURLResponse)?.statusCode == 200,
              let neueste = (try? JSONDecoder().decode(Antwort.self, from: daten))?.neueste else { return }
        let speicher = UserDefaults.standard
        let bekannt = speicher.string(forKey: Self.letzteKennungSchluessel)
        guard bekannt != neueste.id else { return }
        speicher.set(neueste.id, forKey: Self.letzteKennungSchluessel)
        // First run after installing: remember the current state, do not announce old messages.
        guard bekannt != nil else { return }
        anzeigen(von: neueste.name)
    }

    private func anzeigen(von name: String) {
        let inhalt = UNMutableNotificationContent()
        inhalt.title = "Neue Nachricht"
        inhalt.body = "von \(name) – mit Touch ID öffnen"
        inhalt.sound = .default
        inhalt.threadIdentifier = "nachrichten"
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: inhalt, trigger: nil))
    }

    // Show the banner also while the app is frontmost (default would swallow it).
    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                            withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .sound])
    }

    // A click on the notification: open the window and ask for Touch ID.
    nonisolated func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                            withCompletionHandler completionHandler: @escaping () -> Void) {
        Task { @MainActor in FensterBefehl.fensterZeigen(entsperren: true) }
        completionHandler()
    }
}
