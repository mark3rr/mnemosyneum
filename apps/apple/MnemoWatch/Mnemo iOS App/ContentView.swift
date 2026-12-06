// =============================================================================
// Mnemosyneum -- iPhone-App: Oberflaeche
// -----------------------------------------------------------------------------
// Datei : ContentView.swift
// Design: wie das Browser-Dashboard (mnemo-start): dunkler Grund mit
//         Gitter-Glow, Cyan/Violett-Neon, Mono-Labels, Ringe, Dienst-Karten.
// Aufbau:
//   1. Dienste aus dashboard-config.js (live vom Server, nichts fest verdrahtet)
//   2. Bausteine (Hintergrund, Panel, Label, Ring, Karte)
//   3. Tabs: Dashboard, Fragen, Aktionen, Sensoren, Einstellungen
// Netzwerk, Einstellungen, Modell und Farben: Shared/MnemoKern.swift
// =============================================================================
import SwiftUI
import SafariServices
import Charts
import PhotosUI           // Logo tab: sketch from the photo library
import WebKit             // Logo tab: SVG preview
import UserNotifications  // Logo tab: local notice when a picture is done

// App-interner Browser fuer die Dienst-Karten (SFSafariViewController):
// man bleibt in der App, Cookies/Logins und System-Zertifikate (Caddy-Root-CA,
// falls auf dem iPhone installiert) verhalten sich wie in Safari.
struct InAppBrowser: UIViewControllerRepresentable {
    let url: URL
    func makeUIViewController(context: Context) -> SFSafariViewController {
        let c = SFSafariViewController.Configuration()
        c.barCollapsingEnabled = true
        let vc = SFSafariViewController(url: url, configuration: c)
        vc.preferredBarTintColor = UIColor(red: 6/255, green: 9/255, blue: 18/255, alpha: 1)
        vc.preferredControlTintColor = UIColor(red: 72/255, green: 224/255, blue: 1, alpha: 1)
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
                                Capsule().fill(farbe.map { AnyShapeStyle($0) } ?? AnyShapeStyle(M.neon))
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
                            LaufChip(punkt: st == "laeuft", vorher: mnemoT("Nachtschicht", "Night shift"), fett: text, danach: zusatz)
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
    var vorher: String? = nil
    let fett: String
    var danach: String? = nil
    var body: some View {
        HStack(spacing: 6) {
            if let punkt { LiveDot(live: punkt) }
            if let vorher { Text(vorher).foregroundStyle(M.muted) }
            Text(fett).fontWeight(.semibold).foregroundStyle(M.fg).lineLimit(1)
            if let danach { Text(danach).foregroundStyle(M.muted).lineLimit(1).truncationMode(.tail).layoutPriority(-1) }
        }
        .font(.system(size: 12, design: .monospaced))
        .padding(.horizontal, 10).padding(.vertical, 6)
        .background(Color(hex: 0x080e1c, 0.55), in: RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(M.line2, lineWidth: 1))
    }
}

// Laufender Job: wandernder Neon-Streifen (wie .job .bar im Web).
struct JobBalken: View {
    @State private var x: CGFloat = -0.4
    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(M.line)
                Capsule().fill(M.neon).frame(width: g.size.width * 0.4).offset(x: g.size.width * x)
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
        .background(Color(hex: 0x080e1c, 0.55), in: RoundedRectangle(cornerRadius: 9))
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
        ("ram", "RAM", M.ok, false), ("gpu", "GPU", M.violet, true), ("cpu", "CPU", M.cyan, true)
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
                            .shadow(color: farbe.opacity(0.8), radius: 4)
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
struct Hintergrund: View {
    @State private var drift: CGFloat = 0
    var body: some View {
        GeometryReader { g in
            ZStack {
                M.bg
                // Perspektiv-Gitter wie im Dashboard, langsam wandernd
                Canvas { ctx, size in
                    let schritt: CGFloat = 46
                    var pfad = Path()
                    var y = size.height * 0.45 + drift.truncatingRemainder(dividingBy: schritt)
                    while y < size.height { pfad.move(to: CGPoint(x: 0, y: y)); pfad.addLine(to: CGPoint(x: size.width, y: y)); y += schritt }
                    let mitte = size.width / 2
                    for i in -12...12 {
                        let x = mitte + CGFloat(i) * schritt
                        pfad.move(to: CGPoint(x: mitte + CGFloat(i) * schritt * 0.25, y: size.height * 0.45))
                        pfad.addLine(to: CGPoint(x: x + (x - mitte) * 1.5, y: size.height))
                    }
                    ctx.stroke(pfad, with: .color(M.line), lineWidth: 1)
                }
                .mask(LinearGradient(colors: [.clear, .black.opacity(0.9)], startPoint: .init(x: 0.5, y: 0.45), endPoint: .bottom))
                RadialGradient(colors: [M.cyan.opacity(0.16), .clear], center: .init(x: 0.15, y: -0.05), startRadius: 0, endRadius: g.size.width * 1.1)
                RadialGradient(colors: [M.violet.opacity(0.16), .clear], center: .init(x: 0.95, y: 0.08), startRadius: 0, endRadius: g.size.width)
            }
        }
        .ignoresSafeArea()
        .onAppear { withAnimation(.linear(duration: 9).repeatForever(autoreverses: false)) { drift = 46 } }
    }
}

struct Panel<Inhalt: View>: View {
    var padding: CGFloat = 16
    @ViewBuilder var inhalt: Inhalt
    var body: some View {
        inhalt
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.ultraThinMaterial.opacity(0.35), in: RoundedRectangle(cornerRadius: 18))
            .background(M.panel, in: RoundedRectangle(cornerRadius: 18))
            .overlay(RoundedRectangle(cornerRadius: 18).stroke(M.line, lineWidth: 1))
            .overlay(alignment: .top) {
                LinearGradient(colors: [.clear, M.cyan.opacity(0.55), M.violet.opacity(0.55), .clear],
                               startPoint: .leading, endPoint: .trailing)
                    .frame(height: 1).padding(.horizontal, 16)
            }
    }
}

struct MonoLabel: View {
    let text: String
    var body: some View {
        Text(text.uppercased())
            .font(.system(size: 11, weight: .medium, design: .monospaced))
            .tracking(2)
            .foregroundStyle(M.muted)
    }
}

struct Abschnitt: View {
    let titel: String
    var zusatz: String = ""
    var body: some View {
        HStack(spacing: 10) {
            MonoLabel(text: titel)
            if !zusatz.isEmpty {
                Text(zusatz).font(.system(size: 11, design: .monospaced)).foregroundStyle(M.muted)
            }
            LinearGradient(colors: [M.line2, .clear], startPoint: .leading, endPoint: .trailing).frame(height: 1)
        }
        .padding(.top, 18).padding(.bottom, 4)
    }
}

struct Ring: View {
    let titel: String
    let wert: Double?
    var detail: Text = Text(" ")
    var body: some View {
        let p = min(max(wert ?? 0, 0), 100)
        let farbe = M.level(p)
        VStack(spacing: 6) {
            MonoLabel(text: titel)
            ZStack {
                Circle().stroke(M.line, lineWidth: 8)
                Circle()
                    .trim(from: 0, to: p / 100)
                    .stroke(farbe, style: StrokeStyle(lineWidth: 8, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                    .shadow(color: farbe.opacity(0.7), radius: 5)
                    .animation(.timingCurve(0.2, 0.8, 0.2, 1, duration: 0.9), value: p)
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
    @State private var puls = false
    var body: some View {
        Circle()
            .fill(live ? M.ok : M.crit)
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
        .background(Color(hex: 0x0a101e, 0.6), in: Capsule())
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
        .background(M.panel, in: RoundedRectangle(cornerRadius: 16))
        .overlay(
            RoundedRectangle(cornerRadius: 16)
                .stroke(hervorgehoben ? AnyShapeStyle(M.ok.opacity(0.8)) : AnyShapeStyle(M.line), lineWidth: 1)
        )
    }
}

struct NeonKnopf: View {
    let titel: String
    let symbol: String
    var laeuft = false
    var aktiv = true
    let aktion: () -> Void
    var body: some View {
        Button(action: aktion) {
            HStack(spacing: 8) {
                if laeuft { ProgressView().tint(M.bg) } else { Image(systemName: symbol) }
                Text(titel).fontWeight(.semibold)
            }
            .foregroundStyle(M.bg)
            .frame(maxWidth: .infinity, minHeight: 48)
            .background(M.neon, in: Capsule())
            .shadow(color: M.cyan.opacity(0.35), radius: 10)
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
    @ViewBuilder var inhalt: Inhalt
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                // Kopf wie die schmale Web-Ansicht: Titel ueber die volle Breite,
                // darunter links "node …", rechts Uhr + Live-Pille.
                VStack(alignment: .leading, spacing: 6) {
                    Text("MNEMOSYNEUM")
                        .font(.system(size: 26, weight: .bold))
                        .tracking(26 * 0.32)
                        .foregroundStyle(M.title)
                        .lineLimit(1).minimumScaleFactor(0.6)
                    HStack(alignment: .center) {
                        Text(titel)
                            .font(.system(size: 12, design: .monospaced)).tracking(0.8)
                            .foregroundStyle(M.muted)
                            .lineLimit(1).minimumScaleFactor(0.7)
                        Spacer(minLength: 8)
                        if let rechts { rechts.fixedSize() }
                    }
                }
                .padding(.bottom, 6)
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
        a.backgroundColor = UIColor(red: 6/255, green: 9/255, blue: 18/255, alpha: 0.88)
        a.backgroundEffect = UIBlurEffect(style: .systemUltraThinMaterialDark)
        UITabBar.appearance().standardAppearance = a
        UITabBar.appearance().scrollEdgeAppearance = a
    }
    var body: some View {
        TabView(selection: $tab) {
            DashboardView(modell: modell).tabItem { Label("Dashboard", systemImage: "gauge.with.dots.needle.67percent") }.tag(0)
            FragenView(modell: modell).tabItem { Label("Fragen", systemImage: "sparkles") }.tag(1)
            AktionenView(modell: modell).tabItem { Label("Aktionen", systemImage: "square.grid.2x2") }.tag(2)
            SensorenView(modell: modell).tabItem { Label("Sensoren", systemImage: "sensor") }.tag(3)
            // ADR-0153: Logo & SVG (section "Tab Logo" below)
            LogoView().tabItem { Label("Logo", systemImage: "paintbrush.pointed") }.tag(5)
            EinstellungenView(modell: modell).tabItem { Label("Einstellungen", systemImage: "gearshape") }.tag(4)
        }
        .tint(M.cyan)
        // Dienst von der Uhr: zum Dashboard wechseln, dort oeffnet der In-App-Browser.
        .onReceive(sync.$oeffnen.compactMap { $0 }) { _ in tab = 0 }
        .onChange(of: phase) { _, p in if p == .active { sync.ausstehendeOeffnen() } }
        .onContinueUserActivity(MnemoSync.handoffTyp) { a in
            if let s = a.userInfo?["url"] as? String, let url = URL(string: s) { sync.oeffnen = url }
        }
    }
}

// Dashboard: Telemetrie + Speicher + Laufzeit + Dienste.
struct DashboardView: View {
    @ObservedObject var modell: Modell
    @State private var dienste: [Dienst] = []
    @State private var gruppen: [DienstGruppe] = []       // ADR-0156/0163: as in the web dashboard
    @AppStorage("dienst_gruppen_zustand") private var gruppenZustand = "{}"   // open/closed on this device
    @State private var diensteFehler = false
    @State private var offen: URL?          // gerade im In-App-Browser geoeffneter Dienst
    @State private var karteErlaubt = false  // Job-API-Schluessel hinterlegt (nur Verwalter)
    @State private var karteOffen = false
    private let spalten = [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)]

    var body: some View {
        Seite(titel: "node \(modell.stats?.hostname?.lowercased() ?? "…")", rechts: AnyView(uhr)) {
            // Aufbau 1:1 wie render(s) im Web-Dashboard (index.html):
            // Telemetrie -> Verlauf+Kerne -> System -> Laufzeit -> Dienste.
            Abschnitt(titel: mnemoT("Telemetrie", "Telemetry"))
            let s = modell.stats
            let gpu = s?.gpu, mem = s?.mem, t = s?.temps
            LazyVGrid(columns: spalten, spacing: 12) {
                Panel(padding: 10) {
                    Ring(titel: "CPU", wert: s?.cpu?.pct,
                         detail: s == nil ? Text(" ") : W.tempC(t?.cpu, 80) + Text(" · load " + (s?.cpu?.load?.first.map { String(format: "%.2f", $0) } ?? "–")))
                }
                Panel(padding: 10) {
                    Ring(titel: "GPU", wert: gpu?.util,
                         detail: s == nil ? Text(" ") : gpu?.name == nil ? Text(mnemoT("keine Daten", "no data"))
                            : W.tempC(gpu?.temp, 80) + Text(" · \(Int((gpu?.power ?? 0).rounded())) W · " + ringLuefter(gpu)))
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
                        VerlaufChart(history: s.history ?? [:])
                        if let kerne = s.cpu?.cores, !kerne.isEmpty {
                            MonoLabel(text: mnemoT("Kerne", "Cores"))
                            HStack(alignment: .bottom, spacing: 5) {
                                ForEach(Array(kerne.enumerated()), id: \.offset) { _, k in
                                    GeometryReader { g in
                                        ZStack(alignment: .bottom) {
                                            RoundedRectangle(cornerRadius: 3).fill(M.line)
                                            RoundedRectangle(cornerRadius: 3)
                                                .fill(LinearGradient(colors: [M.cyan, M.violet], startPoint: .bottom, endPoint: .top))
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
            }

            Abschnitt(titel: mnemoT("Dienste", "Services"))
            if diensteFehler && dienste.isEmpty {
                Text(mnemoT("Dienste nicht erreichbar.", "Services unreachable.")).font(.footnote).foregroundStyle(M.muted)
            }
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
            // Wissenskarte (nur mit Job-API-Schluessel): eigene Ansicht, die den
            // Schluessel mitgibt -- siehe Wissenskarte.swift.
            .fullScreenCover(isPresented: $karteOffen) { WissenskarteView() }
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
            InAppBrowser(url: url).id(url).ignoresSafeArea()
        }
        .task { await modell.telemetrie() }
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
        if karteErlaubt && d.url.path.hasSuffix("/wissenskarte.html") { karteOffen = true } else { offen = d.url }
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
                        .background(Color(hex: 0x080e1c, 0.7), in: RoundedRectangle(cornerRadius: 12))
                        .overlay(RoundedRectangle(cornerRadius: 12).stroke(fokus ? M.cyan.opacity(0.6) : M.line2, lineWidth: 1))
                    NeonKnopf(titel: laeuft ? "denkt …" : "Fragen", symbol: "paperplane.fill",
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
                                        .foregroundStyle(fertig ? M.ok : M.cyan)
                                        .shadow(color: M.cyan.opacity(0.45), radius: 4)),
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
            .background(M.panel, in: RoundedRectangle(cornerRadius: 14))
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
    @ObservedObject private var sync = MnemoSync.shared
    @State private var basis = Einstellungen.basis
    @State private var token = Einstellungen.token
    @State private var pipeline = Einstellungen.pipeline
    @State private var stats = Einstellungen.stats
    @State private var jobSchluessel = Wissenskarte.schluessel
    @State private var sprache = Einstellungen.antwortSprache
    @State private var logoBasis = Einstellungen.logoBasis
    @State private var logoCode = ""
    @State private var logoMeldung: String?
    @State private var logoGekoppelt = logoEingerichtet
    @State private var gespeichert = false
    var body: some View {
        Seite(titel: "Verbindungen") {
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
            // ADR-0154: pairing for the tab "Logo" -- code from the tile "Logo & SVG"
            Abschnitt(titel: "Logo & SVG")
            Panel {
                VStack(alignment: .leading, spacing: 10) {
                    feld("Adresse", "https://mnemosyneum.fritz.box:1443", $logoBasis)
                    if logoGekoppelt {
                        HStack {
                            Label("Gekoppelt", systemImage: "checkmark.circle.fill").foregroundStyle(M.ok)
                            Spacer()
                            Button("Entkoppeln") { Einstellungen.logoSchluessel = ""; logoGekoppelt = false; MnemoSync.shared.senden() }
                                .foregroundStyle(M.crit)
                        }.font(.system(size: 13, weight: .semibold))
                    } else {
                        HStack {
                            TextField("6-stelliger Code", text: $logoCode).keyboardType(.numberPad).modifier(Eingabe())
                            Button("Koppeln") { Task { await logoKoppeln() } }
                                .font(.system(size: 14, weight: .semibold)).foregroundStyle(M.cyan)
                                .disabled(logoCode.count != 6)
                        }
                        Text("Code: Kachel „Logo & SVG“ → „Kopplungscode erzeugen“. Die App bekommt einen eigenen Schlüssel, der nur Logos darf; die Uhr übernimmt ihn.")
                            .font(.system(size: 12)).foregroundStyle(M.muted)
                    }
                    if let logoMeldung { Text(logoMeldung).font(.system(size: 12)).foregroundStyle(M.crit) }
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
            NeonKnopf(titel: gespeichert ? "Gespeichert ✓" : "Speichern", symbol: "checkmark", aktion: speichern)
                .padding(.top, 10)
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
    private func logoKoppeln() async {
        do {
            try await LogoClient().koppeln(basis: logoBasis.trimmingCharacters(in: .whitespaces),
                                           code: logoCode, geraet: UIDevice.current.name)
            logoGekoppelt = true; logoMeldung = nil; logoCode = ""
            MnemoSync.shared.senden()      // the watch gets the key too
        } catch { logoMeldung = error.localizedDescription }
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
                        .shadow(color: leuchtet ? M.cyan.opacity(0.45) : .clear, radius: 6)
                        .lineLimit(1).minimumScaleFactor(0.6)
                    if let klein { Text(klein).font(.system(size: 11, design: .monospaced)).foregroundStyle(M.muted) }
                }
                Text(unter).font(.system(size: 10.5, design: .monospaced)).foregroundStyle(M.muted)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
    }
}

// =============================================================================
// Tab "Logo" -- Logo & SVG on the phone (ADR-0153/0154/0155/0158)
// -----------------------------------------------------------------------------
// Describe a logo, optionally with a sketch (photo library or camera) and what
// to keep or change; the server draws it (~1 min, push when done). Then the
// picture, the SVG with the sliders "Farben"/"Detail"/"transparent", share/save,
// change by text, history of every state. Client: LogoClient (Shared/MnemoKern.swift).
// Pairing: Einstellungen -> "Logo & SVG". Info.plist needs NSCameraUsageDescription
// (project.yml) for the camera button.
// =============================================================================
// Small helpers ----------------------------------------------------------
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

// Start: new logo + list -------------------------------------------------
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
                if !logoEingerichtet {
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
        guard logoEingerichtet else { return }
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

// One project: PNG, SVG with sliders, redraw, history ------------------------------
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


struct Eingabe: ViewModifier {
    func body(content: Content) -> some View {
        content
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .font(.system(size: 14, design: .monospaced))
            .padding(10)
            .background(Color(hex: 0x080e1c, 0.7), in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(M.line2, lineWidth: 1))
    }
}

#Preview { ContentView() }
