// =============================================================================
// KontakteLokal.swift -- pick iMessage recipients from the Mac's contacts
// (ADR-0197; decision 2026-12-22: contacts stay on the Mac)
// -----------------------------------------------------------------------------
// The owner decided that the address book never leaves this Mac: contacts are
// other people's data. This view only READS them locally, in the settings
// window, to
//   - find a person by name and add one of their numbers/e-mails to the
//     iMessage allow-list (IMessageFreigabe), and
//   - show the owner's own card ("Meine Nummer") to copy or allow it.
// Nothing here talks to the server; only what the owner adds to the allow-list
// is stored (UserDefaults, this Mac). macOS asks once for Contacts access.
// =============================================================================
import AppKit
import Contacts
import SwiftUI

/// One person with the reachable handles we need (no photos, addresses, notes).
struct LokalerKontakt: Identifiable {
    let id: String
    let name: String
    let handles: [String]          // phone numbers and e-mails as stored
}

enum KontakteLeser {
    private static let schluessel: [CNKeyDescriptor] = [
        CNContactFormatter.descriptorForRequiredKeys(for: .fullName),
        CNContactPhoneNumbersKey as CNKeyDescriptor,
        CNContactEmailAddressesKey as CNKeyDescriptor,
    ]

    /// Asks once (system dialog the owner answers); false = no access.
    static func zugriff() async -> Bool {
        switch CNContactStore.authorizationStatus(for: .contacts) {
        case .authorized: return true
        case .notDetermined: return (try? await CNContactStore().requestAccess(for: .contacts)) ?? false
        default: return false
        }
    }

    private static func umwandeln(_ c: CNContact) -> LokalerKontakt {
        let name = CNContactFormatter.string(from: c, style: .fullName) ?? ""
        let handles = c.phoneNumbers.map { $0.value.stringValue } + c.emailAddresses.map { String($0.value) }
        return LokalerKontakt(id: c.identifier, name: name.isEmpty ? "–" : name, handles: handles)
    }

    /// Contacts whose name matches, at most 12 (only people with a handle).
    static func suchen(_ text: String) throws -> [LokalerKontakt] {
        let t = text.trimmingCharacters(in: .whitespaces)
        guard t.count >= 2 else { return [] }
        let treffer = try CNContactStore().unifiedContacts(matching: CNContact.predicateForContacts(matchingName: t),
                                                            keysToFetch: schluessel)
        return treffer.map(umwandeln).filter { !$0.handles.isEmpty }.prefix(12).map { $0 }
    }

    /// The owner's own card ("Me" in Contacts), if set.
    static func ich() throws -> LokalerKontakt? {
        try umwandeln(CNContactStore().unifiedMeContactWithKeys(toFetch: schluessel))
    }
}

/// Settings block under "iMessage": search contacts, add handles to the allow-list.
struct KontakteAuswahl: View {
    @Binding var freigabe: String          // the allow-list text (one per line)
    @State private var suche = ""
    @State private var treffer: [LokalerKontakt] = []
    @State private var ich: LokalerKontakt?
    @State private var hinweis = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                TextField("Aus Kontakten hinzufügen – Name suchen", text: $suche)
                    .onSubmit { Task { await laden() } }
                Button("Suchen") { Task { await laden() } }
                Button("Meine Nummer") { Task { await meine() } }
            }
            if let ich { zeile(ich, titel: "Ich: \(ich.name)") }
            ForEach(treffer) { zeile($0, titel: $0.name) }
            if !hinweis.isEmpty { Text(hinweis).font(.caption).foregroundStyle(.secondary) }
            Text("Kontakte werden nur hier auf dem Mac gelesen und nie an den Server geschickt; gespeichert wird nur, was du freigibst.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }

    private func zeile(_ k: LokalerKontakt, titel: String) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(titel).font(.system(size: 12, weight: .semibold))
            ForEach(k.handles, id: \.self) { h in
                HStack(spacing: 8) {
                    Text(h).font(.system(size: 12, design: .monospaced)).textSelection(.enabled)
                    Spacer()
                    Button("Kopieren") {
                        NSPasteboard.general.clearContents(); NSPasteboard.general.setString(h, forType: .string)
                        hinweis = "Kopiert."
                    }
                    Button(IMessageFreigabe.erlaubt(h) ? "Freigegeben" : "Freigeben") { freigeben(h) }
                        .disabled(IMessageFreigabe.erlaubt(h))
                }
            }
        }
        .padding(.vertical, 2)
    }

    private func freigeben(_ h: String) {
        let liste = freigabe.split(whereSeparator: \.isNewline).map(String.init).filter { !$0.isEmpty }
        freigabe = (liste + [h]).joined(separator: "\n")
        hinweis = "\(h) freigegeben."
    }

    private func laden() async {
        guard await KontakteLeser.zugriff() else { hinweis = keinZugriff; treffer = []; return }
        do {
            treffer = try KontakteLeser.suchen(suche)
            hinweis = treffer.isEmpty ? "Keine Treffer mit Nummer oder E-Mail." : ""
        } catch { hinweis = "Kontakte nicht lesbar: \(error.localizedDescription)" }
    }

    private func meine() async {
        guard await KontakteLeser.zugriff() else { hinweis = keinZugriff; return }
        do { ich = try KontakteLeser.ich(); hinweis = ich == nil ? "Keine eigene Karte gesetzt." : "" }
        catch { hinweis = "Keine eigene Karte (Kontakte → Karte → „Diese Karte als meine Karte festlegen“)." }
    }

    private var keinZugriff: String {
        "Kein Zugriff auf Kontakte (Systemeinstellungen → Datenschutz & Sicherheit → Kontakte → Mnemosyneum)."
    }
}
