// =============================================================================
// Mnemosyneum -- Apple Watch views (ADR-0156/0163).
// The watch app uses the shared MnemoKern model and theme, MnemoDienste for
// services and local search, and MnemoSync for opening links on the iPhone.
// =============================================================================
import SwiftUI
import Security

// --- 5. Bausteine ------------------------------------------------------------
struct Hintergrund: View {
    var body: some View {
        ZStack {
            LinearGradient(colors: [M.bg2, M.bg], startPoint: .top, endPoint: .bottom)
            RadialGradient(colors: [M.cyan.opacity(0.18), .clear], center: .topLeading, startRadius: 0, endRadius: 160)
            RadialGradient(colors: [M.violet.opacity(0.18), .clear], center: .topTrailing, startRadius: 0, endRadius: 160)
        }.ignoresSafeArea()
    }
}

struct Panel<Inhalt: View>: View {
    @ViewBuilder var inhalt: Inhalt
    var body: some View {
        inhalt
            .padding(10)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(M.panel, in: RoundedRectangle(cornerRadius: 14))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(M.line, lineWidth: 1))
            .overlay(alignment: .top) {   // feine Neon-Kante oben wie im Dashboard
                LinearGradient(colors: [.clear, M.cyan.opacity(0.55), M.violet.opacity(0.55), .clear],
                               startPoint: .leading, endPoint: .trailing)
                    .frame(height: 1).padding(.horizontal, 12)
            }
    }
}

struct MonoLabel: View {
    let text: String
    var body: some View {
        Text(text.uppercased())
            .font(.system(size: 10, weight: .medium, design: .monospaced))
            .tracking(1.6)
            .foregroundStyle(M.muted)
    }
}

struct Ring: View {
    let titel: String
    let wert: Double?        // 0...100
    var detail: String = ""
    /// Optional inner ring (the second GPU card), violet below 60 %. Nil = no inner ring.
    var innerWert: Double? = nil
    var body: some View {
        let p = min(max(wert ?? 0, 0), 100)
        let farbe = M.level(p)
        VStack(spacing: 3) {
            ZStack {
                Circle().stroke(M.line, lineWidth: 5)
                Circle()
                    .trim(from: 0, to: p / 100)
                    .stroke(farbe, style: StrokeStyle(lineWidth: 5, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                    .shadow(color: farbe.opacity(0.7), radius: 3)
                    .animation(.easeOut(duration: 0.9), value: p)
                if let i = innerWert {
                    let pi = min(max(i, 0), 100)
                    let fi = pi >= 60 ? M.level(pi) : M.violet
                    Circle().stroke(M.line, lineWidth: 3).padding(9)
                    Circle()
                        .trim(from: 0, to: pi / 100)
                        .stroke(fi, style: StrokeStyle(lineWidth: 3, lineCap: .round))
                        .rotationEffect(.degrees(-90))
                        .padding(9)
                        .animation(.easeOut(duration: 0.9), value: pi)
                }
                Text(wert.map { "\(Int($0.rounded()))" } ?? "–")
                    .font(.system(size: 17, weight: .semibold, design: .monospaced))
                    .monospacedDigit()
                    .foregroundStyle(M.fg)
            }
            .frame(width: 54, height: 54)
            MonoLabel(text: titel)
            if !detail.isEmpty {
                Text(detail).font(.system(size: 9, design: .monospaced)).foregroundStyle(M.dim)
            }
        }
        .frame(maxWidth: .infinity)
    }
}

struct LiveDot: View {
    let live: Bool
    @State private var puls = false
    var body: some View {
        Circle()
            .fill(live ? M.ok : M.crit)
            .frame(width: 6, height: 6)
            .background(Circle().stroke(M.ok.opacity(live ? (puls ? 0 : 0.6) : 0), lineWidth: 4).scaleEffect(puls ? 2.2 : 1))
            .onAppear { withAnimation(.easeOut(duration: 2).repeatForever(autoreverses: false)) { puls = true } }
    }
}

// --- 6. Seiten ---------------------------------------------------------------
struct ContentView: View {
    @StateObject private var modell = Modell()
    var body: some View {
        TabView {
            StatusView(modell: modell)
            DiensteView()
            FragenView(modell: modell)
            AktionenView(modell: modell)
            EinstellungenView()
        }
        .tabViewStyle(.verticalPage)
        .background(Hintergrund())
        .tint(M.cyan)
        // Neue Einstellungen vom iPhone -> Aktionen neu laden.
        .onReceive(NotificationCenter.default.publisher(for: .mnemoEinstellungenGeaendert)) { _ in
            Task { await modell.aktionenLaden() }
        }
    }
}

// Status: Kopf wie im Dashboard + vier Ringe + Kurzinfos.
struct StatusView: View {
    @ObservedObject var modell: Modell
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                Text("MNEMOSYNEUM")
                    .font(.system(size: 14, weight: .bold))
                    .tracking(2.4)
                    .foregroundStyle(M.title)
                    .lineLimit(1).minimumScaleFactor(0.6)
                HStack(spacing: 5) {
                    LiveDot(live: modell.live)
                    Text(modell.live ? "live" : "offline")
                        .font(.system(size: 10, design: .monospaced)).foregroundStyle(M.muted)
                    if let s = modell.stats?.containers, let h = s.healthy, let t = s.total {
                        Text("· \(h)/\(t) Dienste")
                            .font(.system(size: 10, design: .monospaced))
                            .foregroundStyle(h == t ? M.ok : M.warn)
                    }
                }
                Panel {
                    let s = modell.stats
                    VStack(spacing: 8) {
                        HStack {
                            Ring(titel: "CPU", wert: s?.cpu?.pct, detail: grad(s?.temps?.cpu))
                            // Outer ring: first card; inner violet ring: second card (if there is one).
                            let karten = s?.gpus ?? []
                            Ring(titel: "GPU", wert: karten.first?.util ?? s?.gpu?.util,
                                 detail: grad(karten.first?.temp ?? s?.gpu?.temp),
                                 innerWert: karten.count > 1 ? karten[1].util : nil)
                        }
                        HStack {
                            Ring(titel: "RAM", wert: s?.mem?.pct, detail: gb(s?.mem?.used))
                            Ring(titel: "VRAM", wert: s?.vramPct)
                        }
                    }
                }
                if let disks = modell.stats?.disks, !disks.isEmpty {
                    Panel {
                        VStack(alignment: .leading, spacing: 6) {
                            MonoLabel(text: "Speicher")
                            ForEach(disks, id: \.name) { d in
                                VStack(alignment: .leading, spacing: 3) {
                                    HStack {
                                        Text(d.name).font(.system(size: 11, design: .monospaced))
                                        Spacer()
                                        Text("\(Int(d.pct ?? 0))%").font(.system(size: 11, design: .monospaced))
                                            .foregroundStyle((d.pct ?? 0) >= 85 ? M.crit : (d.pct ?? 0) >= 75 ? M.warn : M.muted)
                                    }
                                    GeometryReader { g in
                                        ZStack(alignment: .leading) {
                                            Capsule().fill(M.line)
                                            Capsule().fill(M.neon).frame(width: g.size.width * (d.pct ?? 0) / 100)
                                        }
                                    }.frame(height: 4)
                                }
                            }
                        }
                    }
                }
                // ADR-0164: tokens of the local AI -- rate and today, compact
                if let tk = modell.stats?.tokens {
                    Panel {
                        VStack(alignment: .leading, spacing: 4) {
                            MonoLabel(text: "Tokens")
                            HStack(alignment: .firstTextBaseline, spacing: 3) {
                                Text(String(Int((tk.live ?? tk.letzte?.tok_s ?? 0).rounded())))
                                    .font(.system(size: 18, weight: .semibold, design: .monospaced))
                                    .foregroundStyle(tk.live != nil ? M.cyan : M.fg)
                                Text(tk.live != nil ? "tok/s jetzt" : "tok/s zuletzt")
                                    .font(.system(size: 9, design: .monospaced)).foregroundStyle(M.muted)
                            }
                            Text("heute \(kurz((tk.heute?.ein ?? 0) + (tk.heute?.aus ?? 0))) · Woche \(kurz((tk.woche?.ein ?? 0) + (tk.woche?.aus ?? 0)))")
                                .font(.system(size: 10, design: .monospaced)).foregroundStyle(M.muted)
                        }
                    }
                }
                if let up = modell.stats?.uptime {
                    Text("Laufzeit \(laufzeit(up))")
                        .font(.system(size: 9, design: .monospaced)).foregroundStyle(M.dim)
                        .frame(maxWidth: .infinity)
                }
            }
            .padding(.horizontal, 2)
        }
        .task { await modell.telemetrie() }
    }
    private func grad(_ t: Double?) -> String { t.map { "\(Int($0.rounded()))°C" } ?? "" }
    private func kurz(_ n: Double) -> String {
        n >= 1e6 ? String(format: "%.1f Mio.", n / 1e6) : n >= 1e4 ? String(format: "%.0f k", n / 1e3) : String(Int(n))
    }
    private func gb(_ b: Double?) -> String { b.map { String(format: "%.1f GB", $0 / 1_073_741_824) } ?? "" }
    private func laufzeit(_ s: Double) -> String {
        let t = Int(s) / 86400, h = Int(s) % 86400 / 3600
        return t > 0 ? "\(t) T \(h) h" : "\(h) h"
    }
}

// Fragen: Diktat -> Antwort von der lokalen Pipeline.
struct FragenView: View {
    @ObservedObject var modell: Modell
    @State private var eingabe = ""
    @State private var antwort = ""
    @State private var laeuft = false
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 8) {
                MonoLabel(text: "Mnemo fragen")
                TextField("Frage …", text: $eingabe)
                    .submitLabel(.send)
                    .onSubmit(senden)
                Button(action: senden) {
                    HStack(spacing: 6) {
                        if laeuft { ProgressView().tint(M.bg) } else { Image(systemName: "sparkles") }
                        Text(laeuft ? "denkt …" : "Fragen").fontWeight(.semibold)
                    }
                    .foregroundStyle(M.bg)
                    .frame(maxWidth: .infinity, minHeight: 40)
                    .background(M.neon, in: Capsule())
                    .shadow(color: M.cyan.opacity(0.4), radius: 6)
                }
                .buttonStyle(.plain)
                .disabled(eingabe.isEmpty || laeuft)
                .opacity(eingabe.isEmpty ? 0.5 : 1)
                if !antwort.isEmpty {
                    Panel {
                        VStack(alignment: .leading, spacing: 4) {
                            MonoLabel(text: "Antwort")
                            Text(antwort).font(.system(size: 14)).foregroundStyle(M.fg)
                        }
                    }
                }
            }
            .padding(.horizontal, 2)
        }
    }
    private func senden() {
        guard !eingabe.isEmpty, !laeuft else { return }
        laeuft = true
        Task { antwort = await modell.fragen(eingabe); laeuft = false }
    }
}

// The watch shows the same tiles as the phone. Tapping one offers Handoff
// as well, so it remains accessible when the iPhone app is closed.
struct DiensteView: View {
    @State private var dienste: [Dienst] = []
    @State private var serviceQuery = ""
    @State private var gruppen: [DienstGruppe] = []     // ADR-0156/0163: same groups as the dashboard
    @State private var laedt = false
    @State private var fehler = false
    @State private var gewaehlt: Dienst?
    @State private var meldung: String?
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    MonoLabel(text: mnemoT("Dienste", "Services"))
                    Spacer()
                    if laedt { ProgressView().scaleEffect(0.6).frame(height: 12) }
                    else {
                        Button { Task { await laden() } } label: {
                            Image(systemName: "arrow.clockwise").font(.system(size: 11)).foregroundStyle(M.muted)
                        }.buttonStyle(.plain)
                        .accessibilityLabel(mnemoT("Dienste neu laden", "Reload services"))
                    }
                }
                if let m = meldung {
                    Text(m).font(.system(size: 11)).foregroundStyle(m.hasSuffix("✓") ? M.ok : M.warn)
                }
                if fehler && dienste.isEmpty {
                    Text(mnemoT("Dienste nicht erreichbar.", "Services unreachable."))
                        .font(.footnote).foregroundStyle(M.crit)
                }
                let matches = Dienst.matches(in: dienste, query: serviceQuery)
                if !dienste.isEmpty {
                    ServiceSearchField(query: $serviceQuery, resultCount: matches?.count)
                }
                if matches != nil || gruppen.isEmpty {
                    ForEach(matches ?? dienste) { d in
                        Button { oeffnen(d) } label: { karte(d) }.buttonStyle(.plain)
                    }
                } else {
                    // On the watch all groups stay open: tapping headers on a small
                    // screen costs more than scrolling past a heading.
                    ForEach(gruppen) { g in
                        MonoLabel(text: g.name).padding(.top, 6)
                        ForEach(g.dienste) { d in
                            Button { oeffnen(d) } label: { karte(d) }.buttonStyle(.plain)
                        }
                    }
                }
            }
            .padding(.horizontal, 2)
        }
        .task { if dienste.isEmpty { await laden() } }
    }

    private func laden() async {
        laedt = true
        do { dienste = try await DiensteClient.laden(); fehler = false } catch { fehler = true }
        gruppen = await DiensteClient.gruppieren(dienste)
        laedt = false
    }

    private func oeffnen(_ d: Dienst) {
        gewaehlt = d
        MnemoSync.shared.handoffAnbieten(d)
        meldung = "\(d.name) …"
        MnemoSync.shared.dienstAufIPhoneOeffnen(d) { t in
            meldung = "\(d.name): \(t)"
        }
    }

    private func karte(_ d: Dienst) -> some View {
        HStack(spacing: 9) {
            DienstIcon.view(d, groesse: 18)
                .frame(width: 32, height: 32)
                .background(M.tile, in: RoundedRectangle(cornerRadius: 9))
                .overlay(RoundedRectangle(cornerRadius: 9).stroke(gewaehlt?.id == d.id ? M.cyan : M.line2, lineWidth: 1))
            VStack(alignment: .leading, spacing: 1) {
                Text(d.name).font(.system(size: 14, weight: .semibold)).foregroundStyle(M.fg).lineLimit(2)
                if d.url.path == "/studio.html" {
                    Label(mnemoT("Auf iPhone öffnen", "Open on iPhone"), systemImage: "iphone")
                        .font(.system(size: 10)).foregroundStyle(M.muted).lineLimit(2)
                } else if !d.beschreibung.isEmpty {
                    Text(d.beschreibung).font(.system(size: 10)).foregroundStyle(M.muted).lineLimit(1)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(6)
        .background(M.panel, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).stroke(M.line, lineWidth: 1))
    }
}

struct AktionenView: View {
    @ObservedObject var modell: Modell
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    MonoLabel(text: "Aktionen")
                    Spacer()
                    if modell.ladeAktionen { ProgressView().scaleEffect(0.6).frame(height: 12) }
                    else {
                        Button { Task { await modell.aktionenLaden() } } label: {
                            Image(systemName: "arrow.clockwise").font(.system(size: 11)).foregroundStyle(M.muted)
                        }.buttonStyle(.plain)
                    }
                }
                if let f = modell.fehler {
                    Text(f).font(.system(size: 11)).foregroundStyle(M.crit)
                }
                ForEach(modell.aktionen) { a in
                    Button { Task { await modell.ausloesen(a) } } label: { karte(a) }
                        .buttonStyle(.plain)
                }
                if modell.aktionen.isEmpty && !modell.ladeAktionen && modell.fehler == nil {
                    Text(Einstellungen.eingerichtet ? "Keine Szenen/Skripte gefunden." : "Erst in Einstellungen einrichten.")
                        .font(.system(size: 11)).foregroundStyle(M.muted)
                }
            }
            .padding(.horizontal, 2)
        }
        .task { if modell.aktionen.isEmpty { await modell.aktionenLaden() } }
    }

    private func karte(_ a: Aktion) -> some View {
        let fertig = modell.zuletzt == a.id
        let szene = a.id.hasPrefix("scene.")
        return HStack(spacing: 9) {
            Image(systemName: fertig ? "checkmark" : (szene ? "theatermasks" : "play"))
                .font(.system(size: 15, weight: .medium))
                .foregroundStyle(fertig ? M.ok : M.cyan)
                .shadow(color: M.cyan.opacity(0.45), radius: 3)
                .frame(width: 32, height: 32)
                .background(M.tile, in: RoundedRectangle(cornerRadius: 9))
                .overlay(RoundedRectangle(cornerRadius: 9).stroke(M.line2, lineWidth: 1))
            VStack(alignment: .leading, spacing: 1) {
                Text(a.name).font(.system(size: 14, weight: .semibold)).foregroundStyle(M.fg).lineLimit(2)
                Text(szene ? "Szene" : "Skript").font(.system(size: 10)).foregroundStyle(M.muted)
            }
            Spacer(minLength: 0)
        }
        .padding(8)
        .frame(maxWidth: .infinity)
        .background(M.panel, in: RoundedRectangle(cornerRadius: 13))
        .overlay(RoundedRectangle(cornerRadius: 13).stroke(fertig ? M.ok.opacity(0.7) : M.line, lineWidth: 1))
        .animation(.easeOut(duration: 0.25), value: fertig)
    }
}

// Einstellungen: HA-Adresse, Token, Agent, Telemetrie-Adresse.
struct EinstellungenView: View {
    @State private var basis = Einstellungen.basis
    @State private var token = Einstellungen.token
    @State private var pipeline = Einstellungen.pipeline
    @State private var stats = Einstellungen.stats
    @State private var gespeichert = false
    @State private var vomIPhone = false
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 6) {
                MonoLabel(text: "Einstellungen")
                Text(vomIPhone ? "Vom iPhone übernommen ✓" : "Wird automatisch aus der iPhone-App übernommen.")
                    .font(.system(size: 10)).foregroundStyle(vomIPhone ? M.ok : M.dim)
                feld("HA-Adresse", "http://…:8123", $basis)
                feld("HA-Token", "Langzeit-Token", $token)
                feld("Agent-ID", "conversation.mnemosyneum", $pipeline)
                feld("Telemetrie", "https://…/api/stats", $stats)
                Button {
                    let t: (String) -> String = { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
                    Einstellungen.basis = t(basis)
                    Einstellungen.token = t(token)
                    Einstellungen.pipeline = t(pipeline)
                    Einstellungen.stats = t(stats)
                    gespeichert = true
                } label: {
                    Text(gespeichert ? "Gespeichert ✓" : "Speichern").fontWeight(.semibold)
                        .foregroundStyle(M.bg)
                        .frame(maxWidth: .infinity, minHeight: 36)
                        .background(gespeichert ? AnyShapeStyle(M.ok) : AnyShapeStyle(M.neon), in: Capsule())
                }
                .buttonStyle(.plain)
                .padding(.top, 4)
            }
            .padding(.horizontal, 2)
        }
        .onReceive(NotificationCenter.default.publisher(for: .mnemoEinstellungenGeaendert)) { _ in
            basis = Einstellungen.basis; token = Einstellungen.token
            pipeline = Einstellungen.pipeline; stats = Einstellungen.stats
            vomIPhone = true
        }
    }
    private func feld(_ titel: String, _ platzhalter: String, _ wert: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(titel).font(.system(size: 10, design: .monospaced)).foregroundStyle(M.muted)
            TextField(platzhalter, text: wert)
                .textContentType(nil)
                .onChange(of: wert.wrappedValue) { gespeichert = false }
        }
    }
}

#Preview { ContentView() }
