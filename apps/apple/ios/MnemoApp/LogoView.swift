// =============================================================================
// Mnemosyneum -- iPhone app: tab "Logo" (ADR-0153, ADR-0154)
// -----------------------------------------------------------------------------
// File : LogoView.swift (iOS target; needs ../../shared/LogoClient.swift too)
// What : the "Logo & SVG" tile on the phone --
//          1. describe a logo, optionally with a sketch (photo library or camera)
//             and what to keep or change, and let the server draw it (~1 min),
//          2. see the picture (PNG) and the vector graphic (SVG) with the
//             sliders "Farben" and "Detail" and "Hintergrund transparent",
//          3. share/save SVG and PNG, redraw with a changed description.
// Needs: iOS 16 (PhotosPicker, ShareLink, NavigationStack). Info.plist:
//        NSCameraUsageDescription (sketch from the camera),
//        NSPhotoLibraryUsageDescription is not needed for PhotosPicker.
// Server: the picture is drawn on the Mnemosyneum; when it is done the server
//        pushes "Logo fertig" to the web app. This app additionally shows a
//        local notification if it is still running in the background.
// =============================================================================
import SwiftUI
import PhotosUI
import WebKit
import UserNotifications
import UIKit

// --- 1. Small helpers ----------------------------------------------------------
enum LogoBenachrichtigung {
    static func erlauben() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
    }
    static func melden(_ titel: String, _ text: String) {
        let inhalt = UNMutableNotificationContent()
        inhalt.title = titel
        inhalt.body = text
        inhalt.sound = .default
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: inhalt, trigger: nil))
    }
}

/// Sketch as JPEG at most 1600 px: phone photos are 12 MP, the server scales to 1600 anyway.
func skizzeAlsJPEG(_ bild: UIImage) -> Data? {
    let seite: CGFloat = 1600
    let faktor = min(1, seite / max(bild.size.width, bild.size.height))
    let groesse = CGSize(width: bild.size.width * faktor, height: bild.size.height * faktor)
    let klein = UIGraphicsImageRenderer(size: groesse).image { _ in bild.draw(in: CGRect(origin: .zero, size: groesse)) }
    return klein.jpegData(compressionQuality: 0.85)
}

/// File in the temporary folder, for ShareLink (save to Files, AirDrop, mail ...).
func teilbareDatei(_ daten: Data, name: String) -> URL? {
    let url = FileManager.default.temporaryDirectory.appendingPathComponent(name)
    return (try? daten.write(to: url)) != nil ? url : nil
}

/// Shows an SVG. SwiftUI has no SVG view; a WKWebView renders it as <img>
/// (scripts inside an SVG never run in an <img>).
struct SVGAnsicht: UIViewRepresentable {
    let daten: Data
    let kariert: Bool
    func makeUIView(context: Context) -> WKWebView {
        let w = WKWebView()
        w.isOpaque = false
        w.scrollView.isScrollEnabled = false
        return w
    }
    func updateUIView(_ w: WKWebView, context: Context) {
        let grund = kariert ? "repeating-conic-gradient(#d9dde6 0 25%,#fff 0 50%) 0 0/20px 20px" : "#fff"
        let html = "<html><head><meta name='viewport' content='width=device-width'></head>"
            + "<body style='margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:\(grund)'>"
            + "<img style='max-width:100%;max-height:100%' src='data:image/svg+xml;base64,\(daten.base64EncodedString())'>"
            + "</body></html>"
        w.loadHTMLString(html, baseURL: nil)
    }
}

/// Camera for sketches on paper (PhotosPicker covers the photo library).
struct KameraAnsicht: UIViewControllerRepresentable {
    let fertig: (UIImage?) -> Void
    func makeCoordinator() -> Koordinator { Koordinator(fertig: fertig) }
    func makeUIViewController(context: Context) -> UIImagePickerController {
        let p = UIImagePickerController()
        p.sourceType = .camera
        p.delegate = context.coordinator
        return p
    }
    func updateUIViewController(_ p: UIImagePickerController, context: Context) {}
    final class Koordinator: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        let fertig: (UIImage?) -> Void
        init(fertig: @escaping (UIImage?) -> Void) { self.fertig = fertig }
        func imagePickerController(_ p: UIImagePickerController, didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) {
            fertig(info[.originalImage] as? UIImage)
        }
        func imagePickerControllerDidCancel(_ p: UIImagePickerController) { fertig(nil) }
    }
}

// --- 2. Start: new logo + list -------------------------------------------------
struct LogoView: View {
    @State private var pfad: [LogoProjekt] = []
    @State private var projekte: [LogoProjekt] = []
    @State private var text = ""
    @State private var art = "logo"
    @State private var skizze: UIImage?
    @State private var auswahl: PhotosPickerItem?
    @State private var kameraOffen = false
    @State private var naehe = 3.0
    @State private var sendet = false
    @State private var fehler: String?
    private let client = LogoClient()

    var body: some View {
        NavigationStack(path: $pfad) {
            Form {
                if !LogoEinstellungen.eingerichtet {
                    Section { Text("Erst unter Einstellungen → Logo mit dem Code von der Logo-Seite koppeln.").font(.footnote) }
                }
                Section(skizze == nil ? "Neues Logo" : "Aus Skizze") {
                    TextField(skizze == nil ? "Motiv, Farben, Stil, Schriftzug in \"…\""
                                            : "Was übernehmen, was ändern? Farben, Stil, Schriftzug in \"…\"",
                              text: $text, axis: .vertical).lineLimit(2...5)
                    Picker("Art", selection: $art) {
                        Text("Logo").tag("logo")
                        Text("Illustration").tag("illustration")
                    }.pickerStyle(.segmented)
                    if let skizze {
                        HStack(alignment: .top) {
                            Image(uiImage: skizze).resizable().scaledToFit().frame(width: 84, height: 84)
                                .background(Color.white).clipShape(RoundedRectangle(cornerRadius: 8))
                            VStack(alignment: .leading) {
                                Text("Nähe zur Skizze: \(Int(naehe))").font(.footnote)
                                Slider(value: $naehe, in: 1...5, step: 1)
                                Text("1 = nur die Idee · 5 = nah an deinen Linien").font(.caption2).foregroundStyle(.secondary)
                                Button("Skizze entfernen", role: .destructive) { self.skizze = nil }.font(.footnote)
                            }
                        }
                    } else {
                        PhotosPicker(selection: $auswahl, matching: .images) { Label("Skizze aus Fotos", systemImage: "photo") }
                        if UIImagePickerController.isSourceTypeAvailable(.camera) {
                            Button { kameraOffen = true } label: { Label("Skizze fotografieren", systemImage: "camera") }
                        }
                    }
                    Button { Task { await starten() } } label: {
                        Label(skizze == nil ? "Bild zeichnen" : "Aus Skizze zeichnen", systemImage: "paintbrush.pointed.fill")
                    }.disabled(text.trimmingCharacters(in: .whitespaces).count < 3 || sendet)
                    if let fehler { Text(fehler).font(.footnote).foregroundStyle(.red) }
                }
                Section("Meine Logos") {
                    ForEach(projekte) { p in
                        NavigationLink(value: p) {
                            VStack(alignment: .leading) {
                                Text(p.beschreibung).lineLimit(2)
                                Text(p.laeuft ? "wird gezeichnet …" : p.status).font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }
                    if projekte.isEmpty { Text("Noch keine.").foregroundStyle(.secondary).font(.footnote) }
                }
            }
            .navigationTitle("Logo & SVG")
            .navigationDestination(for: LogoProjekt.self) { p in LogoDetailView(projekt: p) }
            .task { LogoBenachrichtigung.erlauben(); await listeLaden() }
            .refreshable { await listeLaden() }
            .onChange(of: auswahl) { neu in
                Task {
                    if let daten = try? await neu?.loadTransferable(type: Data.self), let bild = UIImage(data: daten) { skizze = bild }
                    auswahl = nil
                }
            }
            .sheet(isPresented: $kameraOffen) {
                KameraAnsicht { bild in if let bild { skizze = bild }; kameraOffen = false }.ignoresSafeArea()
            }
        }
    }

    private func listeLaden() async {
        guard LogoEinstellungen.eingerichtet else { return }
        do { projekte = try await client.projekte() } catch { fehler = error.localizedDescription }
    }

    private func starten() async {
        sendet = true; fehler = nil
        defer { sendet = false }
        do {
            let p: LogoProjekt
            if let skizze, let jpeg = skizzeAlsJPEG(skizze) {
                p = try await client.ausSkizze(jpeg, typ: "image/jpeg", beschreibung: text, art: art, naehe: Int(naehe))
            } else {
                p = try await client.anlegen(beschreibung: text, art: art)
            }
            text = ""; skizze = nil
            await listeLaden()
            pfad.append(p)
        } catch { fehler = error.localizedDescription }
    }
}

// --- 3. One project: PNG, SVG with sliders, redraw ------------------------------
struct LogoDetailView: View {
    @State var projekt: LogoProjekt
    @State private var png: Data?
    @State private var skizzeBild: UIImage?
    @State private var svg: Data?
    @State private var farben = 14.0
    @State private var detail = 3.0
    @State private var transparent = false
    @State private var vektorisiert = false
    @State private var neuText = ""
    @State private var neuNaehe = 3.0
    @State private var fehler: String?
    @State private var loeschenFragen = false
    @State private var aenderung = ""
    @State private var vorschau: [Int: UIImage] = [:]   // history thumbnails by version number
    @Environment(\.dismiss) private var schliessen
    private let client = LogoClient()

    private var flaechen: Int {
        guard let svg, let s = String(data: svg, encoding: .utf8) else { return 0 }
        return s.components(separatedBy: "<path").count - 1
    }

    var body: some View {
        Form {
            if let skizzeBild {
                Section(projekt.quelle == "aenderung" ? "Ausgangsbild" : "Deine Skizze") {
                    Image(uiImage: skizzeBild).resizable().scaledToFit().frame(maxHeight: 120)
                }
            }
            Section("Bild (PNG)") {
                if projekt.laeuft {
                    HStack { ProgressView(); Text("Wird gezeichnet (etwa 1 Minute) …").font(.footnote) }
                } else if let png, let bild = UIImage(data: png) {
                    Image(uiImage: bild).resizable().scaledToFit()
                    if let url = teilbareDatei(png, name: logoDateiname(projekt.beschreibung) + ".png") {
                        ShareLink(item: url) { Label("PNG teilen / sichern", systemImage: "square.and.arrow.up") }
                    }
                } else if let f = projekt.fehler, !f.isEmpty {
                    Text(f).foregroundStyle(.red).font(.footnote)
                }
            }
            if let liste = projekt.versionen, liste.count > 1, !projekt.laeuft {
                // ADR-0158: history -- tap a state to go back to it
                Section("Verlauf – antippen, um zurückzugehen") {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 10) {
                            ForEach(liste) { v in
                                Button { Task { await versionSetzen(v.nr) } } label: {
                                    VStack(spacing: 3) {
                                        Group {
                                            if let b = vorschau[v.nr] { Image(uiImage: b).resizable().scaledToFit() }
                                            else { Color.gray.opacity(0.2) }
                                        }
                                        .frame(width: 64, height: 64).background(Color.white)
                                        .clipShape(RoundedRectangle(cornerRadius: 8))
                                        .overlay(RoundedRectangle(cornerRadius: 8)
                                            .stroke(v.nr == projekt.aktuell ? Color.accentColor : .clear, lineWidth: 2))
                                        Text("V\(v.nr)").font(.caption2)
                                    }
                                }
                                .buttonStyle(.plain)
                                .task { await vorschauLaden(v.nr) }
                            }
                        }
                    }
                }
            }
            if projekt.fertig {
                Section("Vektorgrafik (SVG)") {
                    ZStack {
                        if let svg { SVGAnsicht(daten: svg, kariert: transparent).frame(height: 300) }
                        if vektorisiert { ProgressView("Vektorisiere …").padding().background(.thinMaterial).clipShape(RoundedRectangle(cornerRadius: 10)) }
                    }
                    VStack(alignment: .leading) {
                        Text("Farben: \(Int(farben))").font(.footnote)
                        Slider(value: $farben, in: 2...24, step: 1, onEditingChanged: { ziehen in if !ziehen { Task { await svgLaden() } } })
                        Text("Detail: \(Int(detail))  (1 = glatt · 5 = jedes Detail)").font(.footnote)
                        Slider(value: $detail, in: 1...5, step: 1, onEditingChanged: { ziehen in if !ziehen { Task { await svgLaden() } } })
                        Toggle("Hintergrund transparent", isOn: $transparent).onChange(of: transparent) { _ in Task { await svgLaden() } }
                    }
                    if let svg, let url = teilbareDatei(svg, name: logoDateiname(projekt.beschreibung) + "-\(Int(farben))f-d\(Int(detail)).svg") {
                        ShareLink(item: url) { Label("SVG teilen / sichern (\(flaechen) Flächen)", systemImage: "square.and.arrow.up") }
                    }
                }
            }
            if projekt.quelle != "upload" && !projekt.laeuft {
                Section("Nachbessern") {
                    TextField("Beschreibung", text: $neuText, axis: .vertical).lineLimit(2...5)
                    if projekt.hatSkizze {
                        Text("Nähe zur Skizze: \(Int(neuNaehe))").font(.footnote)
                        Slider(value: $neuNaehe, in: 1...5, step: 1)
                    }
                    Button { Task { await neuZeichnen() } } label: { Label("Neu zeichnen", systemImage: "arrow.clockwise") }
                }
            }
            if projekt.fertig {
                // ADR-0155: change this picture by text -> new project, original stays
                Section("Bild per Text ändern (frühere Stände bleiben im Verlauf)") {
                    TextField("z. B. Eis erdbeerrosa, Schriftzug dunkelblau", text: $aenderung, axis: .vertical).lineLimit(2...4)
                    Button { Task { await aendern() } } label: { Label("Bild ändern", systemImage: "wand.and.stars") }
                        .disabled(aenderung.trimmingCharacters(in: .whitespaces).count < 3)
                }
            }
            if let fehler { Section { Text(fehler).foregroundStyle(.red).font(.footnote) } }
            Section {
                Button("Projekt löschen", role: .destructive) { loeschenFragen = true }
            }
        }
        .navigationTitle(projekt.beschreibung)
        .navigationBarTitleDisplayMode(.inline)
        .confirmationDialog("Projekt mit Bild und allen SVG-Varianten löschen?", isPresented: $loeschenFragen, titleVisibility: .visible) {
            Button("Löschen", role: .destructive) { Task { try? await client.loeschen(projekt.id); schliessen() } }
        }
        .task { await laden() }
    }

    private func laden() async {
        neuText = projekt.beschreibung
        neuNaehe = Double(projekt.naehe ?? 3)
        if projekt.hatVorlage, let d = try? await client.skizze(projekt.id) { skizzeBild = UIImage(data: d) }
        do {
            if projekt.laeuft {
                projekt = try await client.warten(projekt.id)
                LogoBenachrichtigung.melden(projekt.fertig ? "Logo fertig" : "Logo fehlgeschlagen",
                                            projekt.fertig ? "Jetzt das SVG feinjustieren." : (projekt.fehler ?? ""))
            }
            if projekt.fertig {
                png = try await client.vorlage(projekt.id)
                await svgLaden()
            }
        } catch { fehler = error.localizedDescription }
    }

    private func svgLaden() async {
        vektorisiert = true; defer { vektorisiert = false }
        do { svg = try await client.svg(projekt.id, farben: Int(farben), detail: Int(detail), transparent: transparent) }
        catch { fehler = error.localizedDescription }
    }

    /// The change becomes a new version of this project (ADR-0158); wait for it.
    private func aendern() async {
        fehler = nil
        do {
            projekt = try await client.aendern(projekt.id, anweisung: aenderung)
            aenderung = ""; png = nil; svg = nil
            await laden()
        } catch { fehler = error.localizedDescription }
    }

    private func versionSetzen(_ nr: Int) async {
        guard nr != projekt.aktuell else { return }
        fehler = nil
        do {
            projekt = try await client.versionSetzen(projekt.id, nr: nr)
            png = try await client.vorlage(projekt.id)
            await svgLaden()
        } catch { fehler = error.localizedDescription }
    }

    private func vorschauLaden(_ nr: Int) async {
        guard vorschau[nr] == nil, let d = try? await client.versionBild(projekt.id, nr: nr) else { return }
        vorschau[nr] = UIImage(data: d)
    }

    private func neuZeichnen() async {
        fehler = nil
        do {
            try await client.neuZeichnen(projekt.id, beschreibung: neuText, naehe: projekt.hatSkizze ? Int(neuNaehe) : nil)
            png = nil; svg = nil
            projekt = try await client.status(projekt.id)
            await laden()
        } catch { fehler = error.localizedDescription }
    }
}

// --- 4. Settings section: pairing ----------------------------------------------
struct LogoKopplungView: View {
    @State private var basis = LogoEinstellungen.basis.isEmpty ? "https://mnemosyneum.fritz.box:1443" : LogoEinstellungen.basis
    @State private var code = ""
    @State private var meldung: String?
    @State private var gekoppelt = LogoEinstellungen.eingerichtet

    var body: some View {
        Section {
            TextField("Adresse  https://…:1443", text: $basis).textInputAutocapitalization(.never).autocorrectionDisabled()
            if gekoppelt {
                Label("Gekoppelt", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
                Button("Entkoppeln", role: .destructive) { LogoEinstellungen.schluessel = ""; gekoppelt = false }
            } else {
                TextField("6-stelliger Code von der Logo-Seite", text: $code).keyboardType(.numberPad)
                Button("Koppeln") {
                    Task {
                        do {
                            try await LogoClient().koppeln(basis: basis.trimmingCharacters(in: .whitespaces),
                                                           code: code, geraet: UIDevice.current.name)
                            gekoppelt = true; meldung = nil
                        } catch { meldung = error.localizedDescription }
                    }
                }.disabled(code.count != 6)
            }
            if let meldung { Text(meldung).font(.footnote).foregroundStyle(.red) }
        } header: { Text("Logo (Mnemosyneum)") } footer: {
            Text("Code: Kachel „Logo & SVG“ → „Kopplungscode erzeugen“. Die App bekommt einen eigenen Schlüssel, der nur Logos darf.")
        }
    }
}
