// =============================================================================
// Konfiguration.swift -- settings, keychain, paths (ADR-0172)
// -----------------------------------------------------------------------------
// What the owner enters once in the settings window:
//   server address  e.g. https://mnemosyneum.fritz.box:9443 (UserDefaults)
//   app key         scope "mac", created on the server page /mac (Keychain)
//   Immich API key  the person's own Immich key, for fotos_sync (Keychain) --
//                   never sent to the Mnemosyneum server
// Everything else (target folder, exclusions, Immich address, schedule) comes
// from the server with every report, so it is configured per installation on
// the page /mac and not here.
// =============================================================================
import Foundation
import Security

// --- Settings ----------------------------------------------------------------
enum Einstellungen {
    private static let standard = UserDefaults.standard

    /// Base address of the Mnemosyneum (Job API origin), without a trailing slash.
    static var server: String {
        get { standard.string(forKey: "server") ?? "" }
        set { standard.set(newValue.trimmingCharacters(in: .whitespacesAndNewlines).trimmingCharacters(in: CharacterSet(charactersIn: "/")), forKey: "server") }
    }

    /// Host name of the server -- also the SSH host for the file transfer.
    static var serverHost: String { URL(string: server)?.host ?? "" }

    /// Adresse des Dashboards (ADR-0172-Nachtrag): in der Mac-App als eigenes
    /// Fenster (Dashboard.swift). Der Server (`server`) zeigt auf die Job-API
    /// (z. B. Port 9443); das Dashboard liegt am Proxy (Port 1443). Standard:
    /// gleicher Host wie der Server, Port 1443 -- genau der Host, den der Agent
    /// erreicht (umgeht so auch ein lokales DNS-/CA-Problem des Browsers). Frei
    /// überschreibbar in den Einstellungen.
    static var dashboard: String {
        get {
            let eigen = (standard.string(forKey: "dashboard") ?? "").trimmingCharacters(in: .whitespaces)
            if !eigen.isEmpty { return eigen }
            if let u = URL(string: server), let host = u.host {
                return "\(u.scheme ?? "https")://\(host):1443/"
            }
            return "https://mnemosyneum.fritz.box:1443/"
        }
        set { standard.set(newValue.trimmingCharacters(in: .whitespacesAndNewlines), forKey: "dashboard") }
    }

    static var appSchluessel: String {
        get { Schluesselbund.lesen("app-schluessel") ?? "" }
        set { Schluesselbund.schreiben("app-schluessel", newValue.trimmingCharacters(in: .whitespacesAndNewlines)) }
    }

    static var immichSchluessel: String {
        get { Schluesselbund.lesen("immich-schluessel") ?? "" }
        set { Schluesselbund.schreiben("immich-schluessel", newValue.trimmingCharacters(in: .whitespacesAndNewlines)) }
    }

    static var eingerichtet: Bool { !server.isEmpty && !appSchluessel.isEmpty }
}

// --- Paths -------------------------------------------------------------------
enum Pfade {
    /// iCloud Drive's local root (files may be dataless placeholders, see ICloudSync).
    static let icloudDrive: URL = {
        let wurzel = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Mobile Documents/com~apple~CloudDocs", isDirectory: true)
        #if DEBUG
        // Debug builds only: limit icloud_sync to one subfolder for a safe test,
        // e.g. `defaults write de.mnemosyneum.mac icloud_testordner MnemoTest`.
        if let test = UserDefaults.standard.string(forKey: "icloud_testordner"), !test.isEmpty,
           !test.contains("..") {
            return wurzel.appendingPathComponent(test, isDirectory: true)
        }
        #endif
        return wurzel
    }()

    /// The app's own folder for state (which photos are done, last runs).
    static var appOrdner: URL {
        let url = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("Mnemosyneum", isDirectory: true)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    /// SSH key for the transfer. In ~/.ssh on purpose: the path must not contain
    /// spaces, because rsync's -e option splits its argument at spaces.
    static let sshSchluessel = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".ssh/mnemosyneum-mac")
}

// --- Keychain ----------------------------------------------------------------
enum Schluesselbund {
    private static let dienst = "de.mnemosyneum.mac"

    static func lesen(_ konto: String) -> String? {
        let anfrage: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: dienst,
                                      kSecAttrAccount as String: konto, kSecReturnData as String: true]
        var ergebnis: AnyObject?
        guard SecItemCopyMatching(anfrage as CFDictionary, &ergebnis) == errSecSuccess,
              let daten = ergebnis as? Data else { return nil }
        return String(data: daten, encoding: .utf8)
    }

    static func schreiben(_ konto: String, _ wert: String) {
        let suche: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: dienst,
                                    kSecAttrAccount as String: konto]
        SecItemDelete(suche as CFDictionary)
        guard !wert.isEmpty else { return }
        var neu = suche
        neu[kSecValueData as String] = Data(wert.utf8)
        neu[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock   // also for runs after a restart
        SecItemAdd(neu as CFDictionary, nil)
    }
}
