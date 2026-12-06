// =============================================================================
// Mnemosyneum -- dashboard tiles in collapsible groups for a native app (ADR-0163)
// -----------------------------------------------------------------------------
// File : DashboardGruppen.swift -- drop-in for the iPhone app's native
//        "Dashboard" tab (and any other SwiftUI app). Foundation + SwiftUI only.
// Data : GET <address>/v1/dashboard/kacheln (no key) -- the server returns the
//        tiles already sorted into the groups chosen on "Gruppen bearbeiten"
//        (scripts/jobs/dashboard_gruppen.py), plus "weitere" for tiles in no
//        group. Same order and rules as the web dashboard, so app and web never
//        differ (the owner missed the groups in the app, 2026-12-06).
// Use  : keep your own tile design and wrap it:
//
//          GruppierteKacheln(adresse: "https://mnemosyneum.fritz.box:1443") { kachel in
//              MeineKachelAnsicht(name: kachel.anzeigename, text: kachel.untertitel,
//                                 icon: kachel.icon, ziel: kachel.ziel(adresse: …))
//          }
//
//        Open/closed per group is remembered on the device (UserDefaults),
//        pull to refresh reloads.
// =============================================================================
import Foundation
import SwiftUI

// --- 1. Data (fields as the server sends them) ----------------------------------
struct DashboardKachel: Decodable, Identifiable, Hashable {
    let name: String
    let name_en: String?
    let description: String?
    let description_en: String?
    let icon: String?           // emoji fallback; the web uses line icons by name
    let app: String?            // path on the app origin, e.g. "/logo"
    let url: String?            // fixed address; "{host}" = host of the app origin
    let local: String?
    let vpn: String?
    let port: String?
    var id: String { name }

    private var englisch: Bool { Locale.current.language.languageCode?.identifier == "en" }
    var anzeigename: String { englisch ? (name_en ?? name) : name }
    var untertitel: String { (englisch ? description_en : nil) ?? description ?? "" }

    /// Where a tap leads -- the same rules as the web dashboard (index.html):
    /// "url" (with {host}) > "app" path on the app origin > port address > local name.
    func ziel(adresse: String) -> URL? {
        guard let basis = URL(string: adresse), let host = basis.host else { return nil }
        if let url { return URL(string: url.replacingOccurrences(of: "{host}", with: host)) }
        if let app { return URL(string: app, relativeTo: basis)?.absoluteURL }
        if let port { return URL(string: port.replacingOccurrences(of: "mnemosyneum.fritz.box", with: host)) }
        return URL(string: local ?? vpn ?? "")
    }
}

struct DashboardGruppe: Decodable, Identifiable, Hashable {
    let name: String
    let offen: Bool
    let kacheln: [DashboardKachel]
    var id: String { name }
}

private struct KachelAntwort: Decodable {
    let gruppen: [DashboardGruppe]
    let weitere: [DashboardKachel]
}

// --- 2. Loading ----------------------------------------------------------------
@MainActor final class DashboardKachelnModell: ObservableObject {
    @Published var gruppen: [DashboardGruppe] = []
    @Published var weitere: [DashboardKachel] = []
    @Published var fehler: String?

    func laden(adresse: String) async {
        let b = adresse.hasSuffix("/") ? String(adresse.dropLast()) : adresse
        guard let url = URL(string: b + "/v1/dashboard/kacheln") else { fehler = "Adresse ungültig."; return }
        do {
            let (daten, antwort) = try await URLSession.shared.data(from: url)
            if let h = antwort as? HTTPURLResponse, h.statusCode != 200 { fehler = "Server: Fehler \(h.statusCode)"; return }
            let a = try JSONDecoder().decode(KachelAntwort.self, from: daten)
            gruppen = a.gruppen; weitere = a.weitere; fehler = nil
        } catch { fehler = error.localizedDescription }
    }
}

// --- 3. View: collapsible groups around your own tile view ---------------------
struct GruppierteKacheln<Kachel: View>: View {
    let adresse: String
    @ViewBuilder let kachel: (DashboardKachel) -> Kachel
    @StateObject private var modell = DashboardKachelnModell()
    /// Groups the user closed/opened on this device (overrides the server's "offen").
    @AppStorage("dashboard_gruppen_zustand") private var zustandRoh = "{}"
    private let spalten = [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)]

    private var zustand: [String: Bool] {
        (try? JSONDecoder().decode([String: Bool].self, from: Data(zustandRoh.utf8))) ?? [:]
    }

    private func offen(_ name: String, standard: Bool) -> Binding<Bool> {
        Binding(get: { zustand[name] ?? standard },
                set: { neu in
                    var z = zustand; z[name] = neu
                    zustandRoh = String(data: (try? JSONEncoder().encode(z)) ?? Data("{}".utf8), encoding: .utf8) ?? "{}"
                })
    }

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 14) {
                if let f = modell.fehler { Text(f).font(.footnote).foregroundStyle(.red) }
                ForEach(modell.gruppen) { g in abschnitt(g.name, standardOffen: g.offen, kacheln: g.kacheln) }
                if !modell.weitere.isEmpty {
                    // No groups at all -> plain grid as before; otherwise "Weitere" like the web.
                    if modell.gruppen.isEmpty { raster(modell.weitere) }
                    else { abschnitt("Weitere", standardOffen: true, kacheln: modell.weitere) }
                }
            }
            .padding(.horizontal)
        }
        .task { await modell.laden(adresse: adresse) }
        .refreshable { await modell.laden(adresse: adresse) }
    }

    private func abschnitt(_ name: String, standardOffen: Bool, kacheln: [DashboardKachel]) -> some View {
        DisclosureGroup(isExpanded: offen(name, standard: standardOffen)) {
            raster(kacheln).padding(.top, 6)
        } label: {
            HStack {
                Text(name.uppercased()).font(.caption.weight(.semibold)).tracking(1.5).foregroundStyle(.secondary)
                Spacer()
                Text("\(kacheln.count)").font(.caption2).foregroundStyle(.secondary)
            }
        }
        .tint(Color(red: 0.28, green: 0.88, blue: 1.0))   // brand cyan #48e0ff, like the web chevrons
    }

    private func raster(_ kacheln: [DashboardKachel]) -> some View {
        LazyVGrid(columns: spalten, spacing: 12) {
            ForEach(kacheln) { k in kachel(k) }
        }
    }
}
