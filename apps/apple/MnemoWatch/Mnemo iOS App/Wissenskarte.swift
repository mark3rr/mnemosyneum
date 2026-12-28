// =============================================================================
// Mnemosyneum -- iPhone app: the administrator key (Job API)
// -----------------------------------------------------------------------------
// Kept in the Keychain only and sent by native code only (header
// X-Mnemo-Api-Key). The name is from the knowledge map, the first page that
// needed it; like every dashboard page that one now gets a session instead
// (DashboardSitzung.swift, ADR-0222) and never sees the key.
// =============================================================================
import Foundation
import Security

// --- Schluesselbund ------------------------------------------------------------
enum Schluesselbund {
    private static let dienst = "de.mnemosyneum.Mnemo"

    static func lesen(_ konto: String) -> String {
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                kSecAttrService as String: dienst,
                                kSecAttrAccount as String: konto,
                                kSecReturnData as String: true,
                                kSecMatchLimit as String: kSecMatchLimitOne]
        var r: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &r) == errSecSuccess,
              let d = r as? Data, let s = String(data: d, encoding: .utf8) else { return "" }
        return s
    }

    static func schreiben(_ konto: String, _ wert: String) {
        let basis: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                    kSecAttrService as String: dienst,
                                    kSecAttrAccount as String: konto]
        SecItemDelete(basis as CFDictionary)
        guard !wert.isEmpty else { return }
        var neu = basis
        neu[kSecValueData as String] = Data(wert.utf8)
        neu[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(neu as CFDictionary, nil)
    }
}

enum Wissenskarte {
    private static let konto = "job_api_key"
    static var schluessel: String {
        get { Schluesselbund.lesen(konto) }
        set { Schluesselbund.schreiben(konto, newValue) }
    }
}
