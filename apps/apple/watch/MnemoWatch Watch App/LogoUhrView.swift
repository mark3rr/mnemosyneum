// =============================================================================
// Mnemosyneum -- Apple Watch app: page "Logo" (ADR-0153, ADR-0154)
// -----------------------------------------------------------------------------
// File : LogoUhrView.swift (watchOS target; needs ../../shared/LogoClient.swift too)
// What : dictate a logo idea on the wrist, the Mnemosyneum draws it (~1 min),
//        the watch taps when it is done and shows the picture. Fine-tuning
//        (colours, detail, SVG) happens on the iPhone or in the tile "Logo & SVG"
//        -- an SVG slider on a 45 mm screen helps nobody.
//        Plus the pairing (address + 6-digit code from the logo page), because
//        typing the full API key on the watch is not realistic.
// =============================================================================
import SwiftUI
import WatchKit

struct LogoUhrView: View {
    @State private var text = ""
    @State private var laeuft = false
    @State private var bild: UIImage?
    @State private var meldung: String?
    private let client = LogoClient()

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                Text("Logo").font(.headline)
                if !LogoEinstellungen.eingerichtet {
                    Text("Erst unten unter „Logo koppeln“ einrichten.").font(.footnote).foregroundStyle(.secondary)
                } else {
                    TextField("Idee diktieren …", text: $text)
                    Button {
                        Task { await zeichnen() }
                    } label: { Label("Zeichnen", systemImage: "paintbrush.pointed.fill").frame(maxWidth: .infinity) }
                    .disabled(text.trimmingCharacters(in: .whitespaces).count < 3 || laeuft)
                    if laeuft {
                        ProgressView()
                        Text("Wird gezeichnet (etwa 1 Minute) …").font(.footnote).foregroundStyle(.secondary)
                    }
                    if let bild {
                        Image(uiImage: bild).resizable().scaledToFit().clipShape(RoundedRectangle(cornerRadius: 8))
                        Text("Farben und SVG: am iPhone oder in der Kachel „Logo & SVG“.").font(.caption2).foregroundStyle(.secondary)
                    }
                }
                if let meldung { Text(meldung).font(.footnote).foregroundStyle(.red) }
                Divider()
                LogoKopplungUhrView()
            }.padding(.horizontal, 4)
        }
        .task { await letztesZeigen() }
    }

    private func zeichnen() async {
        laeuft = true; meldung = nil; bild = nil
        defer { laeuft = false }
        do {
            let p = try await client.warten(try await client.anlegen(beschreibung: text, art: "logo").id)
            if p.fertig {
                bild = UIImage(data: try await client.vorlage(p.id))
                WKInterfaceDevice.current().play(.success)
                text = ""
            } else {
                meldung = p.fehler ?? "Zeichnen fehlgeschlagen."
                WKInterfaceDevice.current().play(.failure)
            }
        } catch {
            meldung = error.localizedDescription
            WKInterfaceDevice.current().play(.failure)
        }
    }

    /// The newest finished project, so the page is not empty after a restart.
    private func letztesZeigen() async {
        guard LogoEinstellungen.eingerichtet, bild == nil,
              let p = try? await client.projekte().first(where: { $0.fertig }) else { return }
        if let d = try? await client.vorlage(p.id) { bild = UIImage(data: d) }
    }
}

// Pairing on the watch: address + 6-digit code (Scribble/dictation work for digits).
struct LogoKopplungUhrView: View {
    @State private var basis = LogoEinstellungen.basis.isEmpty ? "https://mnemosyneum.fritz.box:1443" : LogoEinstellungen.basis
    @State private var code = ""
    @State private var gekoppelt = LogoEinstellungen.eingerichtet
    @State private var meldung: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Logo koppeln").font(.caption).foregroundStyle(.secondary)
            if gekoppelt {
                Text("Gekoppelt ✓").font(.footnote).foregroundStyle(.green)
                Button("Entkoppeln", role: .destructive) { LogoEinstellungen.schluessel = ""; gekoppelt = false }
            } else {
                TextField("https://…:1443", text: $basis)
                TextField("Code (6 Ziffern)", text: $code)
                Button("Koppeln") {
                    Task {
                        do {
                            try await LogoClient().koppeln(basis: basis.trimmingCharacters(in: .whitespaces),
                                                           code: code.trimmingCharacters(in: .whitespaces),
                                                           geraet: WKInterfaceDevice.current().name)
                            gekoppelt = true; meldung = nil
                        } catch { meldung = error.localizedDescription }
                    }
                }
                if let meldung { Text(meldung).font(.footnote).foregroundStyle(.red) }
            }
        }
    }
}
