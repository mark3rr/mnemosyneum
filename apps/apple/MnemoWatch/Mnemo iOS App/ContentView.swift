// =============================================================================
// Mnemosyneum -- iPhone dashboard and tab views (ADR-0162/0163).
// The app shares networking, settings, model and theme with the watch through
// MnemoKern. MnemoDienste supplies the dashboard tiles and local service search.
// =============================================================================
import SwiftUI
import SafariServices
import Charts

// App-interner Browser fuer fremde Dienste (Chat, Wiki, ...; SFSafariViewController),
// die eigenen Seiten zeigt DashboardSeite.swift:
// man bleibt in der App, Cookies/Logins und System-Zertifikate (Caddy-Root-CA,
// falls auf dem iPhone installiert) verhalten sich wie in Safari.
struct InAppBrowser: UIViewControllerRepresentable {
    let url: URL
    func makeUIViewController(context: Context) -> SFSafariViewController {
        let c = SFSafariViewController.Configuration()
        c.barCollapsingEnabled = true
        let vc = SFSafariViewController(url: url, configuration: c)
        vc.preferredBarTintColor = UIColor(M.bg)
        vc.preferredControlTintColor = UIColor(M.cyan)
        vc.dismissButtonStyle = .close
        return vc
    }
    func updateUIViewController(_ vc: SFSafariViewController, context: Context) {}
}

extension URL: @retroactive Identifiable { public var id: String { absoluteString } }

// --- 1. Dienste: Shared/MnemoDienste.swift (gemeinsam mit der Watch-App) ---

// Formatierung exakt wie im Web-Dashboard (index.html: gb, tb, rate, dur, tempC).
enum W {
    static func gb(_ b: Double) -> String { String(format: b >= 1e12 ? "%.0f GB" : "%.1f GB", b / 1_073_741_824) }
    static func tb(_ b: Double) -> String { b >= 1e12 ? String(format: "%.2f TB", b / 1e12) : gb(b) }
    static func rate(_ b: Double) -> String { b >= 1_048_576 ? String(format: "%.1f MB/s", b / 1_048_576) : String(format: "%.0f KB/s", b / 1024) }
    static func dur(_ s: Double) -> String {
        let d = Int(s) / 86400, h = Int(s) % 86400 / 3600, m = Int(s) % 3600 / 60
        return (d > 0 ? "\(d)d " : "") + "\(h)h " + String(format: "%02dm", m)
    }
    /// Temperatur, ab `warn` in Warnfarbe; fehlt der Wert: "–".
    static func tempC(_ t: Double?, _ warn: Double) -> Text {
        guard let t else { return Text("–") }
        let txt = Text("\(Int(t.rounded()))°C")
        return t >= warn ? txt.foregroundColor(M.warn) : txt
    }
    /// Zahl wie JavaScript sie ausgibt (0 -> "0", 35.5 -> "35.5").
    static func zahl(_ v: Double) -> String { v == v.rounded() ? "\(Int(v))" : "\(v)" }
}

// Ring-Detail: Drehzahl ist mit "rpm" selbsterklaerend, Prozent/"–" mit Beschriftung.
func ringLuefter(_ g: Stats.GPU?) -> String {
    guard let g else { return mnemoT("Lüfter", "fan") + " –" }
    return g.fan == nil && g.fan_rpm != nil ? g.luefter : mnemoT("Lüfter", "fan") + " " + g.luefter
}

// SYSTEM: Schluessel/Wert-Liste + Plattenbalken (wie #kv und #disks im Web).
struct SystemPanel: View {
    let s: Stats
    var body: some View {
        Panel {
            VStack(alignment: .leading, spacing: 12) {
                MonoLabel(text: "System")
                VStack(spacing: 7) {
                    zeile("Host", Text(s.hostname ?? "–"))
                    zeile("Uptime", Text(W.dur(s.uptime ?? 0)))
                    zeile("CPU", Text((s.cpu?.model ?? "").replacingOccurrences(of: " with Radeon Graphics", with: "")))
                    zeile(mnemoT("Netz", "Network") + " ↓ / ↑", Text(W.rate(s.net?.rx ?? 0) + " / " + W.rate(s.net?.tx ?? 0)))
                    zeile("NVMe", W.tempC(s.temps?.nvme, 65))
                    // Luefter nach Rolle statt Platinen-Bezeichnung (wie im Web).
                    if let fans = s.fans, !fans.isEmpty {
                        zeile(mnemoT("Lüfter", "Fans"), Text(fans.map(luefterText).joined(separator: " · ")), zeilen: 3)
                    }
                    // Eine Zeile je Karte, so erscheint eine weitere ohne Layoutaenderung.
                    ForEach(Array((s.gpus ?? []).enumerated()), id: \.offset) { i, g in
                        zeile("GPU \(g.index ?? i)", gpuText(g), zeilen: 2)
                    }
                }
                ForEach(s.disks ?? [], id: \.name) { d in
                    let p = d.pct ?? 0
                    let farbe: Color? = p >= 85 ? M.crit : p >= 75 ? M.warn : nil
                    VStack(alignment: .leading, spacing: 6) {
                        HStack {
                            Text(d.name)
                            Spacer()
                            Text(W.tb(d.used ?? 0) + " / " + W.tb(d.total ?? 0) + " · \(Int(p.rounded()))%").foregroundStyle(M.muted)
                        }
                        .font(.system(size: 12, design: .monospaced)).foregroundStyle(M.fg)
                        GeometryReader { g in
                            ZStack(alignment: .leading) {
                                Capsule().fill(M.line)
                                Capsule().fill(farbe.map { AnyShapeStyle($0) } ?? AnyShapeStyle(M.cyan))
                                    .frame(width: g.size.width * min(max(p, 0), 100) / 100)
                            }
                        }.frame(height: 6)
                    }
                }
            }
        }
    }
    private func luefterText(_ f: Stats.Fan) -> String {
        let name = ["cpu": "CPU", "gpu": "GPU", "case": mnemoT("Gehäuse", "Case")][f.role ?? ""] ?? (f.label ?? "–")
        return name + " " + (f.rpm.map { "\(Int($0.rounded()))" } ?? "–") + " rpm"
            + (f.pwm_pct.map { " (" + W.zahl($0) + "%)" } ?? "")
    }
    private func gpuText(_ g: Stats.GPU) -> Text {
        let name = (g.name ?? "–").replacingOccurrences(of: "^NVIDIA ", with: "", options: .regularExpression)
        let watt = "\(Int((g.power ?? 0).rounded()))" + (g.power_limit.map { $0 > 0 ? "/\(Int($0.rounded()))" : "" } ?? "") + " W"
        let vram = (g.mem_total ?? 0) > 0 ? String(format: "%.1f/%.0f GB", (g.mem_used ?? 0) / 1024, (g.mem_total ?? 0) / 1024) : "–"
        return Text(name + " · ") + W.tempC(g.temp, 80)
            + Text(" · " + watt + " · " + g.luefter + " · " + vram + " · " + (g.pstate ?? ""))
    }
    private func zeile(_ k: String, _ v: Text, zeilen: Int = 1) -> some View {
        HStack(alignment: .firstTextBaseline) {
            Text(k).foregroundStyle(M.muted)
            Spacer(minLength: 12)
            v.foregroundStyle(M.fg).multilineTextAlignment(.trailing).lineLimit(zeilen).minimumScaleFactor(0.75)
        }
        .font(.system(size: 13, design: .monospaced))
    }
}

// LAUFZEIT: Chips wie im Web (Container, KI-Modelle, iCloud, Nachtschicht,
// "KI idle") und darunter laufende Jobs.
struct LaufzeitPanel: View {
    let s: Stats
    let oeffnen: (URL) -> Void
    var body: some View {
        Panel {
            VStack(alignment: .leading, spacing: 10) {
                MonoLabel(text: mnemoT("Laufzeit", "Runtime"))
                Fliess {
                    let c = s.containers
                    let h = c?.healthy ?? 0, t = c?.total ?? 0
                    LaufChip(punkt: t > 0 && h == t, fett: "\(h)/\(t)", danach: "Container")
                    ForEach(Array((s.models ?? []).enumerated()), id: \.offset) { _, m in
                        let wo = (m.vram ?? 0) > 0 ? ((m.vram ?? 0) >= (m.size ?? 0) ? "GPU" : "GPU+CPU") : "CPU"
                        LaufChip(vorher: mnemoT("KI", "AI"), fett: m.name.replacingOccurrences(of: ":latest", with: ""),
                                 danach: wo + " · ctx " + W.zahl(m.ctx ?? 0))
                    }
                    if let ic = s.icloud, ic.configured == true {
                        let schlecht = ic.needs_auth == true
                        LaufChip(punkt: !schlecht, vorher: "iCloud",
                                 fett: schlecht ? mnemoT("Anmeldung nötig", "login needed") : ic.photos_phase == "syncing" ? mnemoT("lädt", "syncing") : "ok",
                                 danach: ic.reauth_due_days.map { mnemoT("neu anmelden in ~", "re-login in ~") + W.zahl($0) + mnemoT(" T", " d") })
                    }
                    if let ns = s.nachtschicht, let st = ns.status {
                        let text = (mnemoEnglisch ? ["laeuft": "running", "pausiert": "paused", "wartet": "waiting", "fertig": "done", "aus": "off"]
                                                  : ["laeuft": "läuft", "pausiert": "pausiert", "wartet": "wartet", "fertig": "fertig", "aus": "aus"])[st] ?? st
                        let zusatz = st == "laeuft" && !(ns.aufgabe ?? "").isEmpty ? ns.aufgabe : (ns.grund?.isEmpty == false ? ns.grund : nil)
                        Button {
                            if let basis = DiensteClient.konfigURL, let u = URL(string: "/nachtschicht", relativeTo: basis) { oeffnen(u.absoluteURL) }
                        } label: {
                            // Waiting, paused, done and off are normal: grey, not red.
                            LaufChip(punkt: st == "laeuft", ruhig: true, vorher: mnemoT("Nachtschicht", "Night shift"), fett: text, danach: zusatz)
                        }
                        .buttonStyle(.plain)
                    }
                    if (s.models ?? []).isEmpty {
                        LaufChip(vorher: mnemoT("KI", "AI"), fett: "idle", danach: mnemoT("kein Modell geladen", "no model loaded"))
                    }
                }
                ForEach(Array((s.jobs ?? []).enumerated()), id: \.offset) { _, j in
                    VStack(alignment: .leading, spacing: 5) {
                        Text("▸ " + j.unit.replacingOccurrences(of: ".service", with: "") + ((j.progress ?? "").isEmpty ? "" : " — " + j.progress!))
                            .font(.system(size: 12, design: .monospaced)).foregroundStyle(M.muted)
                        JobBalken()
                    }
                }
            }
        }
    }
}

struct LaufChip: View {
    var punkt: Bool? = nil
    var ruhig = false
    var vorher: String? = nil
    let fett: String
    var danach: String? = nil
    var body: some View {
        HStack(spacing: 6) {
            if let punkt { LiveDot(live: punkt, ruhig: ruhig) }
            if let vorher { Text(vorher).foregroundStyle(M.muted) }
            Text(fett).fontWeight(.semibold).foregroundStyle(M.fg).lineLimit(1)
            if let danach { Text(danach).foregroundStyle(M.muted).lineLimit(1).truncationMode(.tail).layoutPriority(-1) }
        }
        .font(.system(size: 12, design: .monospaced))
        .padding(.horizontal, 10).padding(.vertical, 6)
        .background(M.bg2, in: RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(M.line2, lineWidth: 1))
    }
}

// Indeterminate progress for a running job.
struct JobBalken: View {
    @State private var x: CGFloat = -0.4
    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(M.line)
                Capsule().fill(M.cyan).frame(width: g.size.width * 0.4).offset(x: g.size.width * x)
            }
            .clipShape(Capsule())
        }
        .frame(height: 3)
        .onAppear { withAnimation(.linear(duration: 1.6).repeatForever(autoreverses: false)) { x = 1 } }
    }
}

struct Wertchip: View {
    let tag: String
    let wert: String
    var farbe: Color = M.fg
    var body: some View {
        HStack(spacing: 6) {
            Text(tag).foregroundStyle(M.muted)
            Text(wert).fontWeight(.semibold).foregroundStyle(farbe)
        }
        .font(.system(size: 12, design: .monospaced))
        .padding(.horizontal, 9).padding(.vertical, 5)
        .background(M.bg2, in: RoundedRectangle(cornerRadius: 9))
        .overlay(RoundedRectangle(cornerRadius: 9).stroke(M.line2, lineWidth: 1))
    }
}

// Einfaches Fliesslayout: Chips umbrechen in die naechste Zeile.
struct Fliess: Layout {
    var abstand: CGFloat = 6
    // Jedes Element hoechstens so breit wie die Zeile -- sonst machte ein langer
    // Chip (z. B. Nachtschicht-Grund) die ganze Seite breiter als den Bildschirm.
    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        anordnen(breite: proposal.width ?? .infinity, subviews).groesse
    }
    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let a = anordnen(breite: bounds.width, subviews)
        for (i, p) in a.punkte.enumerated() {
            subviews[i].place(at: CGPoint(x: bounds.minX + p.x, y: bounds.minY + p.y),
                              proposal: ProposedViewSize(width: a.breiten[i], height: nil))
        }
    }
    private func groesse(_ v: LayoutSubview, _ breite: CGFloat) -> CGSize {
        let ideal = v.sizeThatFits(.unspecified)
        return ideal.width <= breite ? ideal : v.sizeThatFits(ProposedViewSize(width: breite, height: nil))
    }
    private func anordnen(breite: CGFloat, _ subviews: Subviews) -> (punkte: [CGPoint], breiten: [CGFloat], groesse: CGSize) {
        var punkte: [CGPoint] = [], breiten: [CGFloat] = []
        var x: CGFloat = 0, y: CGFloat = 0, zeile: CGFloat = 0, maxX: CGFloat = 0
        for v in subviews {
            var g = groesse(v, breite)
            g.width = min(g.width, breite)
            breiten.append(g.width)
            if x > 0 && x + g.width > breite { x = 0; y += zeile + abstand; zeile = 0 }
            punkte.append(CGPoint(x: x, y: y))
            x += g.width + abstand; zeile = max(zeile, g.height); maxX = max(maxX, x - abstand)
        }
        return (punkte, breiten, CGSize(width: min(maxX, breite), height: y + zeile))
    }
}

// Live-Verlauf wie im Dashboard ("Verlauf · 3 min"): CPU + GPU mit Flaeche,
// RAM als Linie, Daten aus stats.history (Server haelt ~90 Punkte).
struct VerlaufChart: View {
    let history: [String: [Double]]
    private struct Punkt: Identifiable { let id = UUID(); let serie: String; let i: Int; let v: Double }
    private let serien: [(String, String, Color, Bool)] = [
        ("ram", "RAM", M.ok, false), ("gpu1", "GPU 2", Color(hex: 0xf472b6), false), ("gpu0", "GPU 1", M.violet, true), ("cpu", "CPU", M.cyan, true)
    ]
    var body: some View {
        let punkte = serien.flatMap { key, name, _, _ in
            let daten = history[key] ?? []
            let x0 = 89 - (daten.count - 1)          // rechtsbuendig wie im Dashboard
            return daten.enumerated().map { Punkt(serie: name, i: x0 + $0.offset, v: min(max($0.element, 0), 100)) }
        }
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                MonoLabel(text: mnemoT("Verlauf · 3 min", "History · 3 min"))
                Spacer()
                ForEach(serien.reversed(), id: \.1) { _, name, farbe, _ in
                    HStack(spacing: 4) {
                        Capsule().fill(farbe).frame(width: 10, height: 2)
                        Text(name).font(.system(size: 10, design: .monospaced)).foregroundStyle(M.muted)
                    }
                }
            }
            Chart {
                ForEach(serien, id: \.1) { _, name, farbe, flaeche in
                    ForEach(punkte.filter { $0.serie == name }) { p in
                        if flaeche {
                            AreaMark(x: .value("t", p.i), yStart: .value("0", 0), yEnd: .value("%", p.v),
                                     series: .value("S", name + "-f"))
                                .foregroundStyle(LinearGradient(colors: [farbe.opacity(0.2), farbe.opacity(0)],
                                                                startPoint: .top, endPoint: .bottom))
                                .interpolationMethod(.monotone)
                        }
                        LineMark(x: .value("t", p.i), y: .value("%", p.v), series: .value("S", name))
                            .foregroundStyle(farbe)
                            .lineStyle(StrokeStyle(lineWidth: 1.8, lineCap: .round))
                            .interpolationMethod(.monotone)
                    }
                }
            }
            .chartXScale(domain: 0...89)
            .chartYScale(domain: 0...100)
            .chartXAxis(.hidden)
            .chartYAxis {
                AxisMarks(values: [0, 25, 50, 75, 100]) { _ in
                    AxisGridLine(stroke: StrokeStyle(lineWidth: 1)).foregroundStyle(M.line)
                }
            }
            .chartLegend(.hidden)
            .frame(height: 120)
        }
    }
}

// --- 2. Bausteine ------------------------------------------------------------
struct Abschnitt: View {
    let titel: String
    var zusatz: String = ""
    /// Shown after the rule, like the web's .netz in the Telemetry title row.
    var rechts: AnyView? = nil
    var body: some View {
        HStack(spacing: 10) {
            MonoLabel(text: titel)
            if !zusatz.isEmpty {
                Text(zusatz).font(.system(size: 11, design: .monospaced)).foregroundStyle(M.muted)
            }
            M.line.frame(height: 1)
            if let rechts { rechts.fixedSize() }
        }
        .padding(.top, 18).padding(.bottom, 4)
    }
}

struct Ring: View {
    let titel: String
    let wert: Double?
    var detail: Text = Text(" ")
    /// Base colour below 60 %; warn and crit colours always apply. Nil = the default cyan.
    var basis: Color? = nil
    /// Optional inner ring (the second GPU): value and its base colour. Nil = no inner ring.
    var innerWert: Double? = nil
    var innerBasis: Color? = nil
    var body: some View {
        let p = min(max(wert ?? 0, 0), 100)
        let farbe = p >= 60 ? M.level(p) : (basis ?? M.level(p))
        VStack(spacing: 6) {
            MonoLabel(text: titel)
            ZStack {
                Circle().stroke(M.line, lineWidth: 8)
                Circle()
                    .trim(from: 0, to: p / 100)
                    .stroke(farbe, style: StrokeStyle(lineWidth: 8, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                    .animation(.timingCurve(0.2, 0.8, 0.2, 1, duration: 0.9), value: p)
                if let i = innerWert {
                    // Inner ring, 14 pt inside the outer one, thinner stroke.
                    let pi = min(max(i, 0), 100)
                    let fi = pi >= 60 ? M.level(pi) : (innerBasis ?? M.level(pi))
                    Circle().stroke(M.line, lineWidth: 5).padding(14)
                    Circle()
                        .trim(from: 0, to: pi / 100)
                        .stroke(fi, style: StrokeStyle(lineWidth: 5, lineCap: .round))
                        .rotationEffect(.degrees(-90))
                        .padding(14)
                        .animation(.timingCurve(0.2, 0.8, 0.2, 1, duration: 0.9), value: pi)
                }
                HStack(alignment: .firstTextBaseline, spacing: 1) {
                    Text(wert.map { "\(Int($0.rounded()))" } ?? "–")
                        .font(.system(size: 26, weight: .semibold, design: .monospaced))
                    Text("%").font(.system(size: 12, design: .monospaced)).foregroundStyle(M.muted)
                }
                .monospacedDigit().foregroundStyle(M.fg)
            }
            .frame(width: 100, height: 100)
            detail
                .font(.system(size: 11, design: .monospaced)).foregroundStyle(M.muted)
                .multilineTextAlignment(.center).lineLimit(2)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 6)
    }
}

struct LiveDot: View {
    let live: Bool
    /// Not running is nothing to worry about here: grey instead of red.
    var ruhig = false
    @State private var puls = false
    var body: some View {
        Circle()
            .fill(live ? M.ok : ruhig ? M.muted : M.crit)
            .frame(width: 7, height: 7)
            .background(Circle().stroke(M.ok.opacity(live ? (puls ? 0 : 0.6) : 0), lineWidth: 5).scaleEffect(puls ? 2.4 : 1))
            .onAppear { withAnimation(.easeOut(duration: 2).repeatForever(autoreverses: false)) { puls = true } }
    }
}

struct Pill: View {
    let live: Bool
    let text: String
    var body: some View {
        HStack(spacing: 7) {
            LiveDot(live: live)
            Text(text).font(.system(size: 11, design: .monospaced)).foregroundStyle(M.muted)
        }
        .padding(.horizontal, 10).padding(.vertical, 4)
        .background(M.bg2, in: Capsule())
        .overlay(Capsule().stroke(M.line2, lineWidth: 1))
    }
}

struct IconKachel: View {
    let inhalt: AnyView
    var gross: CGFloat = 42
    var body: some View {
        inhalt
            .frame(width: gross, height: gross)
            .background(M.tile, in: RoundedRectangle(cornerRadius: 12))
            .overlay(RoundedRectangle(cornerRadius: 12).stroke(M.line2, lineWidth: 1))
    }
}

struct Karte: View {
    let icon: AnyView
    let name: String
    let beschreibung: String
    var hervorgehoben = false
    var body: some View {
        HStack(spacing: 12) {
            IconKachel(inhalt: icon)
            VStack(alignment: .leading, spacing: 2) {
                // Ein langes Einzelwort ("Wissenskarte") lieber etwas verkleinern als
                // mitten im Wort umbrechen; mehrere Woerter duerfen auf zwei Zeilen.
                Text(name).font(.system(size: 15, weight: .semibold)).foregroundStyle(M.fg)
                    .lineLimit(name.contains(" ") ? 2 : 1).minimumScaleFactor(0.7)
                if !beschreibung.isEmpty {
                    Text(beschreibung).font(.system(size: 12)).foregroundStyle(M.muted).lineLimit(2)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(12)
        .frame(maxWidth: .infinity, minHeight: 68)
        .studioCard(radius: 18, border: hervorgehoben ? M.ok : M.line)
    }
}

struct PrimaryButton: View {
    let titel: String
    let symbol: String
    var laeuft = false
    var aktiv = true
    let aktion: () -> Void
    var body: some View {
        Button(action: aktion) {
            HStack(spacing: 8) {
                if laeuft { ProgressView().tint(M.buttonText) } else { Image(systemName: symbol) }
                Text(titel).fontWeight(.semibold)
            }
            .foregroundStyle(M.buttonText)
            .frame(maxWidth: .infinity, minHeight: 48)
            .background(M.cyan, in: RoundedRectangle(cornerRadius: 10))
        }
        .buttonStyle(.plain)
        .disabled(!aktiv || laeuft)
        .opacity(aktiv ? 1 : 0.45)
    }
}

// Seitengeruest: Kopf "MNEMOSYNEUM" + Seitentitel, darunter Inhalt.
struct Seite<Inhalt: View>: View {
    let titel: String
    var rechts: AnyView? = nil
    /// Replaces the default title block (the dashboard uses the hero card).
    var kopf: AnyView? = nil
    @ViewBuilder var inhalt: Inhalt
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                if let kopf { kopf } else {
                // Kopf wie die schmale Web-Ansicht: Titel ueber die volle Breite,
                // darunter links "node …", rechts Uhr + Live-Pille.
                VStack(alignment: .leading, spacing: 6) {
                    Text("MNEMOSYNEUM")
                        .font(.system(size: 14, weight: .bold))
                        .tracking(1.1)
                        .foregroundStyle(M.title)
                        .lineLimit(1).minimumScaleFactor(0.6)
                    HStack(alignment: .center) {
                        Text(titel)
                            .font(.system(size: 23, weight: .bold)).tracking(-0.5)
                            .foregroundStyle(M.fg)
                            .lineLimit(1).minimumScaleFactor(0.7)
                        Spacer(minLength: 8)
                        if let rechts { rechts.fixedSize() }
                    }
                }
                .padding(.bottom, 6)
                }
                inhalt
                Text("MNEMOSYNEUM · LOKAL · DOKUMENTIERT · PORTABEL")
                    .font(.system(size: 9, design: .monospaced)).tracking(1.2)
                    .foregroundStyle(M.dim)
                    .frame(maxWidth: .infinity)
                    .padding(.top, 24)
            }
            .padding(.horizontal, 16)
            .padding(.bottom, 20)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(Hintergrund())
    }
}

// --- 3. Tabs -----------------------------------------------------------------
struct ContentView: View {
    @StateObject private var modell = Modell()
    @ObservedObject private var sync = MnemoSync.shared
    @Environment(\.scenePhase) private var phase
    @State private var tab = 0
    init() {
        let a = UITabBarAppearance()
        a.configureWithTransparentBackground()
        a.backgroundColor = UIColor(M.bg.opacity(0.96))
        a.backgroundEffect = UIBlurEffect(style: .systemUltraThinMaterialDark)
        UITabBar.appearance().standardAppearance = a
        UITabBar.appearance().scrollEdgeAppearance = a
    }
    var body: some View {
        TabView(selection: $tab) {
            DashboardView(modell: modell).tabItem { Label("Dashboard", systemImage: "gauge.with.dots.needle.67percent") }.tag(0)
            FragenView(modell: modell).tabItem { Label("Fragen", systemImage: "sparkles") }.tag(1)
            AktionenView(modell: modell).tabItem { Label("Aktionen", systemImage: "square.grid.2x2") }.tag(2)
            // Messages among the first four tabs: in "More" iOS wraps a tab in its own
            // navigation bar, and NachrichtenView's NavigationStack then showed two back
            // arrows (2026-12-12). Sensoren and Einstellungen have no stack of their own.
            NachrichtenView().tabItem { Label(mnemoT("Nachrichten", "Messages"), systemImage: "bubble.left.and.bubble.right") }.tag(5)
            SensorenView(modell: modell).tabItem { Label("Sensoren", systemImage: "sensor") }.tag(3)
            EinstellungenView(modell: modell).tabItem { Label("Einstellungen", systemImage: "gearshape") }.tag(4)
        }
        .tint(M.cyan)
        // Dienst von der Uhr: zum Dashboard wechseln, dort oeffnet der In-App-Browser.
        .onReceive(sync.$oeffnen.compactMap { $0 }) { _ in tab = 0 }
        // Tap on a message notification (NachrichtenHinweis): straight to the messages.
        .onReceive(NotificationCenter.default.publisher(for: NachrichtenHinweis.geoeffnet)) { _ in tab = 5 }
        .onChange(of: phase) { _, p in if p == .active { sync.ausstehendeOeffnen() } }
        .onContinueUserActivity(MnemoSync.handoffTyp) { a in
            if let s = a.userInfo?["url"] as? String, let url = URL(string: s) { sync.oeffnen = url }
        }
    }
}

// Dashboard: Telemetrie + Speicher + Laufzeit + Dienste.
/// Network rate under the logo, at the right edge: two small glowing green columns
/// (down, up) whose height follows the rate, each with its white label.
// Live traffic as in the web's .netz line: "↑ up  ↓ down", in the Telemetry title row.
struct NetzAnzeige: View {
    let rx: Double?
    let tx: Double?
    var body: some View {
        HStack(spacing: 10) {
            kanal("↑", M.ok, tx ?? 0)      // sending (upload)
            kanal("↓", M.cyan, rx ?? 0)    // receiving (download)
        }
        .font(.system(size: 10.5, design: .monospaced))
        .monospacedDigit()
        .foregroundStyle(M.muted)
    }

    private func kanal(_ pfeil: String, _ farbe: Color, _ bytes: Double) -> some View {
        HStack(spacing: 4) {
            Text(pfeil).foregroundStyle(farbe)
            Text(W.rate(bytes))
        }
        .lineLimit(1)
    }
}

/// What the dashboard shows; chosen in Einstellungen -> Anzeige (stored on this device).
enum Anzeige {
    static let logo = "anzeige_logo", netz = "anzeige_netz", verlauf = "anzeige_verlauf", gpu2 = "anzeige_gpu2"
}

// Dashboard hero, 1:1 with the web <header> at phone width (index.html, max-width
// 640px): the landscape behind two dark veils, the small ASCII mark and the clock
// pill in the top row, then the title and the typed "node … · up …" line.
struct HeroKopf: View {
    let stats: Stats?
    let live: Bool
    var zeigeLogo = true
    @State private var getippt = ""
    @State private var cursorAn = true

    private var zeile: String {
        guard let s = stats else { return "" }
        let c = s.containers
        return "node \((s.hostname ?? "").lowercased()) · online · \(c?.healthy ?? 0)"
            + mnemoT(" dienste aktiv · up ", " services active · up ") + W.dur(s.uptime ?? 0)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .top) {
                if zeigeLogo {
                    // The logo field is 43 x 23 characters (0.62 x 1.05 of the font size), so
                    // 1.65 pt fits it whole into the 44 pt corner -- no clipping.
                    ASCIILogo(schrift: 1.65).frame(width: 44, height: 44).opacity(0.6)   // quiet, like the web .mark
                } else { Color.clear.frame(width: 44, height: 44) }
                Spacer(minLength: 8)
                HStack(spacing: 8) {
                    TimelineView(.periodic(from: .now, by: 1)) { ctx in
                        Text(ctx.date, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits).second(.twoDigits))
                            .font(.system(size: 14, design: .monospaced)).monospacedDigit()
                            .foregroundStyle(M.fg)
                    }
                    HStack(spacing: 6) {
                        LiveDot(live: live)
                        Text(live ? "live" : "offline").font(.system(size: 10.5, design: .monospaced)).foregroundStyle(M.muted)
                    }
                }
                .padding(.horizontal, 9).padding(.vertical, 5)
                .background(Color(hex: 0x0a1221, 0.75), in: RoundedRectangle(cornerRadius: 10))
            }
            VStack(alignment: .leading, spacing: 4) {
                Text("Mnemosyneum")
                    .font(.system(size: 27, weight: .bold)).tracking(-0.8)
                    .foregroundStyle(M.fg).lineLimit(1).minimumScaleFactor(0.7)
                (Text(getippt) + Text(cursorAn ? "▍" : " ").foregroundColor(M.cyan))
                    .font(.system(size: 11, design: .monospaced))
                    .foregroundStyle(Color(hex: 0xc8d6ed))
                    .shadow(color: Color(hex: 0x0a1125), radius: 2.5, y: 1)
                    .frame(maxWidth: .infinity, minHeight: 33, alignment: .topLeading)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(17)
        .frame(maxWidth: .infinity, minHeight: 140, alignment: .topLeading)
        .background {
            ZStack {
                Color(hex: 0x10192b)
                Image("hero-landscape").resizable().aspectRatio(contentMode: .fill)
                LinearGradient(stops: [.init(color: Color(hex: 0x121d33, 0.92), location: 0),
                                       .init(color: Color(hex: 0x121d33, 0.65), location: 0.38),
                                       .init(color: .clear, location: 0.84)], startPoint: .leading, endPoint: .trailing)
                LinearGradient(stops: [.init(color: Color(hex: 0x10192b), location: 0),
                                       .init(color: Color(hex: 0x10192b, 0.59), location: 0.42),
                                       .init(color: .clear, location: 0.79)], startPoint: .bottom, endPoint: .top)
            }
            .accessibilityHidden(true)
        }
        .clipShape(RoundedRectangle(cornerRadius: 20))
        .overlay(RoundedRectangle(cornerRadius: 20).stroke(M.line, lineWidth: 1))
        .task(id: zeile) { await tippen() }
        .task {
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 550_000_000)
                cursorAn.toggle()
            }
        }
    }

    // Types the status line once, like the web's typeLine(); later updates replace it.
    private func tippen() async {
        let ziel = zeile
        if ziel.isEmpty { return }
        if !getippt.isEmpty { getippt = ziel; return }
        for i in 1...ziel.count {
            if Task.isCancelled { return }
            getippt = String(ziel.prefix(i))
            try? await Task.sleep(nanoseconds: 22_000_000)
        }
    }
}

struct DashboardView: View {
    @ObservedObject var modell: Modell
    @AppStorage(Anzeige.logo) private var zeigeLogo = true
    @AppStorage(Anzeige.netz) private var zeigeNetz = true
    @AppStorage(Anzeige.verlauf) private var zeigeVerlauf = true
    @AppStorage(Anzeige.gpu2) private var zeigeGPU2 = true
    @State private var dienste: [Dienst] = []
    @State private var serviceQuery = ""
    @State private var gruppen: [DienstGruppe] = []       // ADR-0156/0163: as in the web dashboard
    @AppStorage("dienst_gruppen_zustand") private var gruppenZustand = "{}"   // open/closed on this device
    @State private var diensteFehler = false
    @State private var offen: URL?          // gerade im In-App-Browser geoeffneter Dienst
    @State private var karteErlaubt = false  // Job-API-Schluessel hinterlegt (nur Verwalter)
    @State private var macStatus: MacStatus?   // Mac agent, polled below (nil without administrator key)
    private let spalten = [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)]

    var body: some View {
        Seite(titel: "node \(modell.stats?.hostname?.lowercased() ?? "…")", rechts: AnyView(uhr),
              kopf: AnyView(HeroKopf(stats: modell.stats, live: modell.live, zeigeLogo: zeigeLogo))) {
            // Aufbau 1:1 wie render(s) im Web-Dashboard (index.html):
            // Telemetrie -> Verlauf+Kerne -> System -> Laufzeit -> Dienste.
            // Header: the animated logo (ASCIILogo, shared with the Mac app), kept small for the phone.
            // Search right under the hero, as on the web; results show here.
            let matches = Dienst.matches(in: dienste, query: serviceQuery)
            if !dienste.isEmpty {
                ServiceSearchField(query: $serviceQuery, resultCount: matches?.count)
                    .padding(.top, 2)
            }
            if let matches { kacheln(matches) }
            if karteErlaubt { TimerPanel() }             // Wecker.swift, only with the administrator key
            Abschnitt(titel: mnemoT("Telemetrie", "Telemetry"),
                      rechts: zeigeNetz ? AnyView(NetzAnzeige(rx: modell.stats?.net?.rx, tx: modell.stats?.net?.tx)) : nil)
            let s = modell.stats
            let gpu = s?.gpu, mem = s?.mem, t = s?.temps
            // One ring per card (Server: gpus); a single card keeps the plain "GPU" ring.
            let karten = s?.gpus ?? []
            let karte1 = karten.first ?? gpu, karte2 = karten.count > 1 ? karten[1] : nil
            LazyVGrid(columns: spalten, spacing: 12) {
                Panel(padding: 10) {
                    Ring(titel: "CPU", wert: s?.cpu?.pct,
                         detail: s == nil ? Text(" ") : W.tempC(t?.cpu, 80) + Text(" · load " + (s?.cpu?.load?.first.map { String(format: "%.2f", $0) } ?? "–")))
                }
                // One GPU tile: the first card is the outer ring, the second card the inner ring (violet).
                Panel(padding: 10) {
                    Ring(titel: "GPU", wert: karte1?.util,
                         detail: s == nil ? Text(" ") : karte1?.name == nil ? Text(mnemoT("keine Daten", "no data"))
                            : W.tempC(karte1?.temp, 80) + Text(" · \(Int((karte1?.power ?? 0).rounded())) W · " + ringLuefter(karte1))
                            + ((zeigeGPU2 ? karte2 : nil).map { k2 in
                                Text("\n").font(.system(size: 11, design: .monospaced))
                                + W.tempC(k2.temp, 80) + Text(" · \(Int((k2.power ?? 0).rounded())) W · " + ringLuefter(k2)) } ?? Text("")),
                         innerWert: zeigeGPU2 ? karte2?.util : nil, innerBasis: M.violet)
                }
                Panel(padding: 10) {
                    Ring(titel: "RAM", wert: mem?.pct,
                         detail: Text(s == nil ? " " : (mem?.total ?? 0) > 0 ? W.gb(mem?.used ?? 0) + " / " + W.gb(mem?.total ?? 0) : "–"))
                }
                Panel(padding: 10) {
                    Ring(titel: "VRAM", wert: (gpu?.mem_total ?? 0) > 0 ? s?.vramPct : (s == nil ? nil : 0),
                         detail: Text(s == nil ? " " : (gpu?.mem_total ?? 0) > 0
                            ? String(format: "%.1f / %.0f GB", (gpu?.mem_used ?? 0) / 1024, (gpu?.mem_total ?? 0) / 1024) : "–"))
                }
            }

            if let s {
                Panel {
                    VStack(alignment: .leading, spacing: 14) {
                        if zeigeVerlauf { VerlaufChart(history: s.history ?? [:]) }
                        if let kerne = s.cpu?.cores, !kerne.isEmpty {
                            MonoLabel(text: mnemoT("Kerne", "Cores"))
                            HStack(alignment: .bottom, spacing: 5) {
                                ForEach(Array(kerne.enumerated()), id: \.offset) { _, k in
                                    GeometryReader { g in
                                        ZStack(alignment: .bottom) {
                                            RoundedRectangle(cornerRadius: 3).fill(M.line)
                                            RoundedRectangle(cornerRadius: 3)
                                                .fill(M.cyan)
                                                .frame(height: g.size.height * min(max(3, k), 100) / 100)
                                                .animation(.easeOut(duration: 0.6), value: k)
                                        }
                                    }
                                }
                            }
                            .frame(height: 54)
                        }
                    }
                }
                SystemPanel(s: s)
                if let tk = s.tokens { TokenPanel(t: tk) }   // ADR-0164
                LaufzeitPanel(s: s) { offen = $0 }
                // Mac agent: status, messages and "run now" (MacPanel.swift), only with the administrator key.
                if let m = macStatus {
                    MacPanel(status: m) { Task { macStatus = await MacClient.laden() } }
                }
            }

            Abschnitt(titel: mnemoT("Dienste", "Services"))
            if diensteFehler && dienste.isEmpty {
                Text(mnemoT("Dienste nicht erreichbar.", "Services unreachable.")).font(.footnote).foregroundStyle(M.muted)
            }
            // The search (under the hero) covers the whole list, even collapsed
            // groups; the groups below keep their saved open/closed state.
            if gruppen.isEmpty {
                kacheln(dienste)
            } else {
                // Collapsible groups like the web dashboard (dashboard-gruppen.js)
                ForEach(gruppen) { g in
                    let auf = istOffen(g)
                    Button { umschalten(g) } label: {
                        HStack(spacing: 10) {
                            Image(systemName: "chevron.right")
                                .font(.system(size: 13, weight: .bold)).foregroundStyle(M.cyan)
                                .rotationEffect(.degrees(auf ? 90 : 0))
                            MonoLabel(text: g.name)
                            Spacer()
                            Text("\(g.dienste.count)").font(.system(size: 11, design: .monospaced)).foregroundStyle(M.muted)
                        }
                        .padding(.vertical, 8).contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    if auf { kacheln(g.dienste) }
                }
            }
        }
        .onReceive(MnemoSync.shared.$oeffnen.compactMap { $0 }) { url in
            if offen == nil { offen = url }
            else if offen != url {
                // anderer Dienst von der Uhr, waehrend noch einer offen ist:
                // erst schliessen, dann den neuen zeigen
                offen = nil
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { offen = url }
            }
            // zuruecksetzen (verzoegert, alle Beobachter sollen den Wert sehen),
            // damit derselbe Dienst spaeter erneut geoeffnet werden kann
            DispatchQueue.main.async { MnemoSync.shared.oeffnen = nil }
        }
        .onAppear { karteErlaubt = !Wissenskarte.schluessel.isEmpty }
        .fullScreenCover(item: $offen) { url in
            // .id: neue Adresse -> neuer Browser (SFSafariViewController kann
            // die URL nachtraeglich nicht wechseln, sonst bliebe der alte Dienst)
            // Own pages reach the bottom edge and are signed in (DashboardSeite.swift).
            if DashboardSitzung.eigene(url) { DashboardSeite(url: url).id(url) }
            else { InAppBrowser(url: url).id(url).ignoresSafeArea() }
        }
        .task { await modell.telemetrie() }
        // The Mac agent reports every ~30 s; the chip follows the same rhythm.
        .task {
            while !Task.isCancelled {
                macStatus = await MacClient.laden()
                try? await Task.sleep(nanoseconds: 30_000_000_000)
            }
        }
        .task {
            do { dienste = try await DiensteClient.laden(); diensteFehler = false } catch { diensteFehler = true }
            gruppen = await DiensteClient.gruppieren(dienste)
        }
        .refreshable {
            if let d = try? await DiensteClient.laden() { dienste = d }
            gruppen = await DiensteClient.gruppieren(dienste)
        }
    }

    private func kacheln(_ liste: [Dienst]) -> some View {
        LazyVGrid(columns: spalten, spacing: 12) {
            ForEach(liste) { d in
                Button { tippen(d) } label: {
                    Karte(icon: AnyView(DienstIcon.view(d)), name: d.name, beschreibung: d.beschreibung)
                }
                .buttonStyle(.plain)
            }
        }
    }

    // Open/closed per group on this device (JSON {name: bool}); default from the server.
    private var zustand: [String: Bool] {
        (try? JSONDecoder().decode([String: Bool].self, from: Data(gruppenZustand.utf8))) ?? [:]
    }
    private func istOffen(_ g: DienstGruppe) -> Bool { zustand[g.name] ?? g.offen }
    private func umschalten(_ g: DienstGruppe) {
        var z = zustand
        z[g.name] = !istOffen(g)
        if let d = try? JSONEncoder().encode(z), let s = String(data: d, encoding: .utf8) {
            withAnimation(.easeOut(duration: 0.2)) { gruppenZustand = s }
        }
    }

    private func tippen(_ d: Dienst) {
        offen = d.url
    }

    private var uhr: some View {
        VStack(alignment: .trailing, spacing: 4) {
            TimelineView(.periodic(from: .now, by: 1)) { ctx in
                Text(ctx.date, format: .dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits).second(.twoDigits))
                    .font(.system(size: 20, design: .monospaced)).monospacedDigit().tracking(1.5)
                    .foregroundStyle(M.fg)
            }
            Pill(live: modell.live, text: modell.live ? "live · 2 s" : "offline")
        }
    }

}

// Fragen: Text/Diktat -> lokale Antwort (Whisper -> Ollama -> Piper).
struct FragenView: View {
    @ObservedObject var modell: Modell
    @State private var eingabe = ""
    @State private var verlauf: [(frage: String, antwort: String)] = []
    @State private var laeuft = false
    @FocusState private var fokus: Bool
    var body: some View {
        Seite(titel: "lokale KI · \(Einstellungen.pipeline.isEmpty ? "Standard-Agent" : Einstellungen.pipeline)") {
            Abschnitt(titel: "Mnemo fragen")
            Panel {
                VStack(alignment: .leading, spacing: 12) {
                    TextField("Frage eingeben oder diktieren …", text: $eingabe, axis: .vertical)
                        .lineLimit(1...5)
                        .focused($fokus)
                        .font(.system(size: 16))
                        .padding(12)
                        .background(M.bg2, in: RoundedRectangle(cornerRadius: 12))
                        .overlay(RoundedRectangle(cornerRadius: 12).stroke(fokus ? M.cyan.opacity(0.6) : M.line2, lineWidth: 1))
                    PrimaryButton(titel: laeuft ? "denkt …" : "Fragen", symbol: "paperplane.fill",
                              laeuft: laeuft, aktiv: !eingabe.trimmingCharacters(in: .whitespaces).isEmpty, aktion: senden)
                }
            }
            if !verlauf.isEmpty { Abschnitt(titel: "Verlauf") }
            ForEach(Array(verlauf.enumerated().reversed()), id: \.offset) { _, e in
                Panel {
                    VStack(alignment: .leading, spacing: 8) {
                        Text(e.frage).font(.system(size: 13, design: .monospaced)).foregroundStyle(M.cyan)
                        Text(e.antwort).font(.system(size: 15)).foregroundStyle(M.fg).textSelection(.enabled)
                    }
                }
            }
        }
    }
    private func senden() {
        let f = eingabe.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !f.isEmpty, !laeuft else { return }
        laeuft = true; fokus = false
        Task {
            let a = await modell.fragen(f)
            verlauf.append((f, a)); eingabe = ""; laeuft = false
        }
    }
}

// Aktionen: HA-Szenen/-Skripte als Dashboard-Karten.
struct AktionenView: View {
    @ObservedObject var modell: Modell
    private let spalten = [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)]
    var body: some View {
        Seite(titel: "Home Assistant · Szenen & Skripte",
              rechts: AnyView(
                Button { Task { await modell.aktionenLaden() } } label: {
                    Image(systemName: "arrow.clockwise").foregroundStyle(M.muted)
                }.buttonStyle(.plain))) {
            if let f = modell.fehler {
                Panel { Text(f).font(.footnote).foregroundStyle(M.crit) }
            }
            ForEach(gruppen, id: \.titel) { g in
                Abschnitt(titel: g.titel, zusatz: "\(g.liste.count)")
                LazyVGrid(columns: spalten, spacing: 12) {
                    ForEach(g.liste) { a in
                        Button { Task { await modell.ausloesen(a) } } label: {
                            let fertig = modell.zuletzt == a.id
                            Karte(icon: AnyView(
                                    Image(systemName: fertig ? "checkmark" : (a.id.hasPrefix("scene.") ? "theatermasks" : "play"))
                                        .font(.system(size: 18, weight: .medium))
                                        .foregroundStyle(fertig ? M.ok : M.cyan)),
                                  name: a.name, beschreibung: "", hervorgehoben: fertig)
                            .animation(.easeOut(duration: 0.25), value: fertig)
                        }
                        .buttonStyle(.plain)
                        .sensoryFeedback(.success, trigger: modell.zuletzt == a.id)
                    }
                }
            }
            if modell.aktionen.isEmpty && !modell.ladeAktionen && modell.fehler == nil {
                Text(Einstellungen.eingerichtet ? "Keine Szenen/Skripte gefunden." : "Erst in Einstellungen den HA-Token eintragen.")
                    .font(.footnote).foregroundStyle(M.muted).padding(.top, 20)
            }
            if modell.ladeAktionen { ProgressView().frame(maxWidth: .infinity).padding(.top, 20) }
        }
        .task { if modell.aktionen.isEmpty { await modell.aktionenLaden() } }
        .refreshable { await modell.aktionenLaden() }
    }
    private var gruppen: [(titel: String, liste: [Aktion])] {
        let sz = modell.aktionen.filter { $0.id.hasPrefix("scene.") }
        let sk = modell.aktionen.filter { $0.id.hasPrefix("script.") }
        return [("Szenen", sz), ("Skripte", sk)].filter { !$0.1.isEmpty }
    }
}

// Sensoren: alle HA-Sensorwerte, durchsuchbar.
struct SensorenView: View {
    @ObservedObject var modell: Modell
    @State private var suche = ""
    private var gefiltert: [Wert] {
        suche.isEmpty ? modell.werte : modell.werte.filter {
            $0.name.localizedCaseInsensitiveContains(suche) || $0.id.localizedCaseInsensitiveContains(suche)
        }
    }
    var body: some View {
        Seite(titel: "Home Assistant · \(modell.werte.count) Sensoren") {
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass").foregroundStyle(M.muted)
                TextField("Sensor suchen", text: $suche)
                    .textInputAutocapitalization(.never).autocorrectionDisabled()
            }
            .padding(12)
            .background(M.bg2, in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(M.line2, lineWidth: 1))

            if let f = modell.werteFehler {
                Panel { Text(f).font(.footnote).foregroundStyle(M.crit) }
            }
            Panel(padding: 0) {
                LazyVStack(spacing: 0) {
                    ForEach(Array(gefiltert.enumerated()), id: \.element.id) { i, w in
                        HStack(alignment: .firstTextBaseline, spacing: 10) {
                            Text(w.name).font(.system(size: 14)).foregroundStyle(M.fg).lineLimit(2)
                            Spacer(minLength: 8)
                            Text(w.zustand + (w.einheit.isEmpty ? "" : " " + w.einheit))
                                .font(.system(size: 13, design: .monospaced)).monospacedDigit()
                                .foregroundStyle(M.cyan).lineLimit(1)
                        }
                        .padding(.horizontal, 14).padding(.vertical, 11)
                        if i < gefiltert.count - 1 { Rectangle().fill(M.line).frame(height: 1).padding(.leading, 14) }
                    }
                }
            }
        }
        .task { await modell.werteLaden() }
        .refreshable { await modell.werteLaden() }
    }
}

// Einstellungen.
struct EinstellungenView: View {
    @ObservedObject var modell: Modell
    @AppStorage(Anzeige.logo) private var zeigeLogo = true
    @AppStorage(Anzeige.netz) private var zeigeNetz = true
    @AppStorage(Anzeige.verlauf) private var zeigeVerlauf = true
    @AppStorage(Anzeige.gpu2) private var zeigeGPU2 = true
    @AppStorage(AppSperre.schalter) private var faceID = true
    @ObservedObject private var sync = MnemoSync.shared
    @ObservedObject private var ankunft = Ankunft.shared   // Geofence (Ankunft.swift)
    @State private var basis = Einstellungen.basis
    @State private var token = Einstellungen.token
    @State private var pipeline = Einstellungen.pipeline
    @State private var stats = Einstellungen.stats
    @State private var jobSchluessel = Wissenskarte.schluessel
    @State private var sprache = Einstellungen.antwortSprache
    @State private var gespeichert = false
    var body: some View {
        Seite(titel: "Verbindungen") {
            Abschnitt(titel: "Anzeige")
            Panel {
                VStack(alignment: .leading, spacing: 12) {
                    Toggle("ASCII-Logo", isOn: $zeigeLogo)
                    Toggle("Netzwerk unter dem Logo", isOn: $zeigeNetz)
                    Toggle("Verlauf (3 Minuten)", isOn: $zeigeVerlauf)
                    Toggle("Zweite Grafikkarte", isOn: $zeigeGPU2)
                }
                .font(.system(size: 13))
                .foregroundStyle(M.fg)
            }
            Abschnitt(titel: "Sicherheit")
            Panel {
                VStack(alignment: .leading, spacing: 8) {
                    Toggle("Face ID beim Öffnen", isOn: $faceID).font(.system(size: 13)).foregroundStyle(M.fg).tint(M.cyan)
                    Text("Fragt bei jedem Öffnen der App. Das Dashboard-Passwort tippst du einmal ein, danach liegt es hinter Face ID im Schlüsselbund dieses iPhones.")
                        .font(.system(size: 12)).foregroundStyle(M.muted)
                }
            }
            Abschnitt(titel: "Home Assistant")
            Panel {
                VStack(alignment: .leading, spacing: 14) {
                    feld("Adresse", "http://<HA-Adresse>:8123", $basis)
                    VStack(alignment: .leading, spacing: 4) {
                        MonoLabel(text: "Langzeit-Token")
                        SecureField("HA → Profil → Sicherheit", text: $token).modifier(Eingabe())
                    }
                    feld("Agent-ID", "conversation.mnemosyneum", $pipeline)
                }
            }
            Abschnitt(titel: "Dashboard")
            Panel {
                feld("Telemetrie-Adresse", "https://…/api/stats", $stats)
            }
            // ADR-0161: language of the answers ("Fragen" on iPhone and watch)
            Abschnitt(titel: "Sprache der Antworten")
            Panel {
                VStack(alignment: .leading, spacing: 8) {
                    Picker("Sprache", selection: $sprache) {
                        ForEach(Einstellungen.sprachauswahl, id: \.code) { Text($0.name).tag($0.code) }
                    }
                    .tint(M.cyan)
                    Text("Mnemosyneum antwortet in dieser Sprache. Für die Stimme in Home Assistant: Sprachpaket in der Kachel „Sprachen“ installieren.")
                        .font(.system(size: 12)).foregroundStyle(M.muted)
                }
            }
            Abschnitt(titel: "Wissenskarte")
            Panel {
                VStack(alignment: .leading, spacing: 8) {
                    MonoLabel(text: "Job-API-Schlüssel")
                    SecureField("nur für Verwalter", text: $jobSchluessel).modifier(Eingabe())
                    Text("Liegt im Schlüsselbund des iPhones. Die Wissenskarte erscheint im Dashboard erst, wenn ein Schlüssel hinterlegt ist.")
                        .font(.system(size: 12)).foregroundStyle(M.muted)
                }
            }
            PrimaryButton(titel: gespeichert ? "Gespeichert ✓" : "Speichern", symbol: "checkmark", aktion: speichern)
                .padding(.top, 10)
            // Karte: Ankunftsbenachrichtigungen (Geofence). Opt-in -- erst beim
            // Einschalten wird "Standort: Immer" angefragt; ohne diese Berechtigung
            // bleiben die Mitteilungen aus. Siehe Ankunft.swift.
            Abschnitt(titel: "Karte")
            Panel {
                VStack(alignment: .leading, spacing: 8) {
                    Toggle(isOn: Binding(get: { ankunft.aktiv },
                                         set: { $0 ? ankunft.einschalten() : ankunft.ausschalten() })) {
                        Text("Benachrichtigung bei Ankunft").foregroundStyle(M.fg)
                    }
                    .tint(M.cyan)
                    Text("Meldet beim Erreichen eines gespeicherten Ortes (mit gesetzter Flagge). Für Hintergrund-Meldungen die Berechtigung „Standort: Immer“ geben; ohne sie bleibt es aus. Braucht den Job-API-Schlüssel.")
                        .font(.system(size: 12)).foregroundStyle(M.muted)
                    if !ankunft.status.isEmpty {
                        Text(ankunft.status).font(.system(size: 12, design: .monospaced)).foregroundStyle(M.cyan)
                    }
                }
            }
            Abschnitt(titel: "Apple Watch")
            Panel {
                VStack(alignment: .leading, spacing: 10) {
                    Text("Beim Speichern gehen Adresse, Token und Agent-ID automatisch an Mnemo auf der Uhr -- dort muss nichts getippt werden.")
                        .font(.system(size: 13)).foregroundStyle(M.muted)
                    HStack {
                        Image(systemName: "applewatch").foregroundStyle(M.cyan)
                        Text(sync.uhrStatus).font(.system(size: 13, design: .monospaced)).foregroundStyle(M.fg)
                        Spacer()
                        Button("Erneut senden") { MnemoSync.shared.senden() }
                            .font(.system(size: 13, weight: .semibold)).foregroundStyle(M.cyan)
                    }
                }
            }
        }
        .onChange(of: basis) { gespeichert = false }
        .onChange(of: token) { gespeichert = false }
        .onChange(of: pipeline) { gespeichert = false }
        .onChange(of: stats) { gespeichert = false }
        .onChange(of: jobSchluessel) { gespeichert = false }
        .onChange(of: sprache) { Einstellungen.antwortSprache = sprache; MnemoSync.shared.senden() }
    }
    private func feld(_ titel: String, _ platzhalter: String, _ wert: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            MonoLabel(text: titel)
            TextField(platzhalter, text: wert).modifier(Eingabe())
        }
    }
    private func speichern() {
        let t: (String) -> String = { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
        Einstellungen.basis = t(basis); Einstellungen.token = t(token)
        Einstellungen.pipeline = t(pipeline); Einstellungen.stats = t(stats)
        Wissenskarte.schluessel = t(jobSchluessel)
        gespeichert = true
        MnemoSync.shared.senden()
        Ankunft.shared.aktualisieren()   // Geofence mit neuem Schlüssel/Server auffrischen
        Task { await modell.aktionenLaden(); await modell.werteLaden() }
    }
}

// --- Tokens of the local AI (ADR-0164) ------------------------------------------
// The same four fields as the web dashboard: live rate (glowing while an answer
// is written, else the last answer's), today, this week (from Monday), total.
// Big number = in + out; below: in, out, requests, embeddings of the knowledge search.
struct TokenPanel: View {
    let t: Stats.Tokens
    private let spalten = [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)]

    private func viel(_ n: Double?) -> String {
        let n = n ?? 0
        if n >= 1e9 { return String(format: "%.2f %@", n / 1e9, mnemoT("Mrd.", "bn")) }
        if n >= 1e6 { return String(format: n >= 1e7 ? "%.1f %@" : "%.2f %@", n / 1e6, mnemoT("Mio.", "M")) }
        if n >= 1e4 { return String(format: n >= 1e5 ? "%.0f k" : "%.1f k", n / 1e3) }
        return String(Int(n))
    }
    private func modell(_ m: String?) -> String { String((m ?? "").split(separator: ":").first ?? "") }

    var body: some View {
        LazyVGrid(columns: spalten, spacing: 12) {
            feld(mnemoT("Tokens / Sekunde", "Tokens / second"),
                 t.live.map { String(Int($0.rounded())) } ?? t.letzte?.tok_s.map { String(Int($0.rounded())) } ?? "–",
                 klein: "tok/s",
                 unter: t.live != nil ? mnemoT("läuft jetzt · ", "running now · ") + modell(t.live_modell)
                      : t.letzte != nil ? mnemoT("zuletzt · ", "last · ") + modell(t.letzte?.modell) : mnemoT("noch keine Antwort", "no answer yet"),
                 leuchtet: t.live != nil)
            summe(mnemoT("Heute", "Today"), t.heute, nil)
            summe(mnemoT("Diese Woche", "This week"), t.woche, nil)
            summe(mnemoT("Gesamt", "Total"), t.gesamt, t.seit.map { mnemoT(" · seit ", " · since ") + $0.split(separator: "-").reversed().joined(separator: ".") })
        }
    }

    private func summe(_ titel: String, _ w: Stats.Tokens.Summe?, _ zusatz: String?) -> some View {
        let ein = w?.ein ?? 0, aus = w?.aus ?? 0
        var unter = "↓ \(viel(ein))" + mnemoT(" rein", " in") + " · ↑ \(viel(aus))" + mnemoT(" raus", " out")
            + " · \(Int(w?.anfragen ?? 0))" + mnemoT(" Anfragen", " requests")
        if let e = w?.einbettung, e > 0 { unter += " · \(viel(e))" + mnemoT(" Suche", " search") }
        return feld(titel, viel(ein + aus), klein: nil, unter: unter + (zusatz ?? ""), leuchtet: false)
    }

    private func feld(_ titel: String, _ zahl: String, klein: String?, unter: String, leuchtet: Bool) -> some View {
        Panel(padding: 12) {
            VStack(alignment: .leading, spacing: 6) {
                MonoLabel(text: titel)
                HStack(alignment: .firstTextBaseline, spacing: 4) {
                    Text(zahl).font(.system(size: 24, weight: .semibold, design: .monospaced))
                        .foregroundStyle(leuchtet ? M.cyan : M.fg)
                        .lineLimit(1).minimumScaleFactor(0.6)
                    if let klein { Text(klein).font(.system(size: 11, design: .monospaced)).foregroundStyle(M.muted) }
                }
                Text(unter).font(.system(size: 10.5, design: .monospaced)).foregroundStyle(M.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

struct Eingabe: ViewModifier {
    func body(content: Content) -> some View {
        content
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .font(.system(size: 14, design: .monospaced))
            .padding(10)
            .background(M.bg2, in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(M.line2, lineWidth: 1))
    }
}

#Preview { ContentView() }
