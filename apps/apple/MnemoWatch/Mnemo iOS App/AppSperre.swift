// =============================================================================
// Mnemosyneum -- iPhone app: Face ID when the app opens
// -----------------------------------------------------------------------------
// The whole app is covered until Face ID (or the device code) was accepted, and
// again as soon as it goes to the background. The cover is a window of its own:
// pages, sheets and dialogs lie above the app's view, but not above this.
//
// Also here: the dashboard password, typed once. It lies in the key chain of this
// iPhone, readable only after Face ID or the device code, and is used when the
// server asks for a new sign-in (DashboardSeite.swift, ADR-0222).
// =============================================================================
import LocalAuthentication
import Security
import SwiftUI

@MainActor
final class AppSperre: ObservableObject {
    static let shared = AppSperre()
    static let schalter = "mnemo.sperre"                     // on unless switched off under "Verbindungen"
    static var an: Bool { UserDefaults.standard.object(forKey: schalter) as? Bool ?? true }

    @Published private(set) var offen = !AppSperre.an
    @Published private(set) var fehler: String?
    /// The accepted Face ID: the key chain takes it, so it is not asked for twice.
    private(set) var kontext: LAContext?
    private var gefragt = false                              // once by itself per opening, then only on a tap
    private var laeuft = false
    private var decke: UIWindow?

    /// Face ID was accepted since the app was opened.
    var bestaetigt: Bool { offen && kontext != nil }

    func aktiv() {
        guard !offen else { return }
        guard Self.an else { return aufmachen(nil) }
        zudecken()
        if !gefragt { gefragt = true; Task { await entsperren() } }
    }

    func hintergrund() {
        gefragt = false
        kontext?.invalidate(); kontext = nil
        guard Self.an else { return }
        offen = false; fehler = nil
        UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
        zudecken()
    }

    func entsperren() async {
        guard !offen, !laeuft else { return }
        laeuft = true; fehler = nil
        defer { laeuft = false }
        let k = LAContext()
        // Without a device code there is nothing to ask for; then iOS protects nothing else either.
        guard k.canEvaluatePolicy(.deviceOwnerAuthentication, error: nil) else { return aufmachen(nil) }
        do {
            if try await k.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: mnemoT("Mnemo öffnen", "Open Mnemo")) {
                if UIApplication.shared.applicationState == .background { return }      // left meanwhile
                aufmachen(k)
            }
        } catch let e as LAError where [.userCancel, .systemCancel, .appCancel].contains(e.code) {
        } catch { fehler = mnemoT("Nicht entsperrt. Bitte noch einmal versuchen.", "Not unlocked. Please try again.") }
    }

    private func aufmachen(_ k: LAContext?) {
        kontext = k; offen = true; fehler = nil
        decke?.isHidden = true; decke = nil
    }

    private func zudecken() {
        guard decke == nil, let s = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }).first else { return }
        let w = UIWindow(windowScene: s)
        w.windowLevel = .alert + 1
        w.overrideUserInterfaceStyle = .dark
        w.rootViewController = UIHostingController(rootView: SperrAnsicht(sperre: self))
        w.isHidden = false
        decke = w
    }
}

struct SperrAnsicht: View {
    @ObservedObject var sperre: AppSperre
    var body: some View {
        ZStack {
            M.bg.ignoresSafeArea()
            VStack(spacing: 18) {
                Image(systemName: "faceid").font(.system(size: 52)).foregroundStyle(M.cyan)
                Text("Mnemosyneum").font(.title3.weight(.semibold)).foregroundStyle(M.fg)
                Button(mnemoT("Mnemo mit Face ID öffnen", "Open Mnemo with Face ID")) { Task { await sperre.entsperren() } }
                    .buttonStyle(.borderedProminent).tint(M.cyan).foregroundStyle(.black)
                if let f = sperre.fehler { Text(f).font(.footnote).foregroundStyle(M.crit).multilineTextAlignment(.center) }
            }
            .padding(30)
        }
    }
}

// --- The dashboard password, typed once ------------------------------------------
enum DashboardPasswort {
    private static let basis: [String: Any] = [kSecClass as String: kSecClassGenericPassword,
                                               kSecAttrService as String: "de.mnemosyneum.Mnemo.dashboard",
                                               kSecAttrAccount as String: "passwort"]

    static var vorhanden: Bool {
        let still = LAContext(); still.interactionNotAllowed = true         // only looks, never asks
        var q = basis; q[kSecUseAuthenticationContext as String] = still
        let s = SecItemCopyMatching(q as CFDictionary, nil)
        return s == errSecSuccess || s == errSecInteractionNotAllowed
    }

    /// False without a device code: then it is not kept at all.
    @discardableResult
    static func merken(_ wert: String) -> Bool {
        vergessen()
        guard let schutz = SecAccessControlCreateWithFlags(nil, kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly, .userPresence, nil) else { return false }
        var neu = basis
        neu[kSecValueData as String] = Data(wert.utf8)
        neu[kSecAttrAccessControl as String] = schutz
        return SecItemAdd(neu as CFDictionary, nil) == errSecSuccess
    }

    static func vergessen() { SecItemDelete(basis as CFDictionary) }

    /// Asks for Face ID unless `kontext` has just done so. nil = nothing there or not allowed.
    static func lesen(_ kontext: LAContext?) async -> String? {
        let k = kontext ?? LAContext()
        k.localizedReason = mnemoT("Am Dashboard anmelden", "Sign in to the dashboard")
        var q = basis
        q[kSecReturnData as String] = true
        q[kSecUseAuthenticationContext as String] = k
        let frage = q as CFDictionary
        return await Task.detached {                                        // waits for Face ID: not on the main thread
            var r: CFTypeRef?
            guard SecItemCopyMatching(frage, &r) == errSecSuccess, let d = r as? Data else { return nil }
            return String(data: d, encoding: .utf8)
        }.value
    }
}
