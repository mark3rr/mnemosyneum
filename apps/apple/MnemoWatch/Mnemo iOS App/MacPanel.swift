// =============================================================================
// MacPanel.swift -- the Mac agent panel on the iPhone dashboard (ADR-0172)
// -----------------------------------------------------------------------------
// Same functions as the menu of the Mac app, from the phone:
//   - connection and version of the app;
//   - the messages of the last 24 hours in both directions (at most three, long ones
//     cut; the page /mac shows them all), and a box to send one to the app;
//   - "run now" for iCloud Drive and, when photos are switched on, for Immich.
// Shown only when the administrator key is set (MacStatus.swift); the data comes
// from the dashboard's 30-second poll. Layout follows LaufzeitPanel (ContentView.swift).
// =============================================================================
import SwiftUI

struct MacPanel: View {
    let status: MacStatus
    /// Called after an action, so the dashboard reloads the status at once.
    let aktualisieren: () -> Void

    @State private var text = ""
    @State private var sendet = false
    @State private var hinweis = ""

    var body: some View {
        Panel {
            VStack(alignment: .leading, spacing: 12) {
                MonoLabel(text: "Mac-Agent")
                HStack(spacing: 6) {
                    LiveDot(live: status.online)
                    Text(status.online ? mnemoT("verbunden", "connected") : mnemoT("nicht verbunden", "offline"))
                        .fontWeight(.semibold).foregroundStyle(M.fg)
                    if let v = status.mac?.version, !v.isEmpty {
                        Text("· Agent " + v).foregroundStyle(M.muted)
                    }
                }
                .font(.system(size: 12, design: .monospaced))

                ForEach(Self.aktuelle(status.nachrichten ?? [])) { n in
                    VStack(alignment: .leading, spacing: 2) {
                        Text((n.richtung == "server" ? mnemoT("An die App", "To the app") : mnemoT("Von der App", "From the app"))
                             + " · " + Self.zeit(n.zeit))
                            .font(.system(size: 10, design: .monospaced)).foregroundStyle(M.muted)
                        Text(n.text).font(.system(size: 13)).foregroundStyle(M.fg).lineLimit(3)
                    }
                }

                HStack(spacing: 8) {
                    TextField(mnemoT("Nachricht an die App", "Message to the app"), text: $text)
                        .modifier(Eingabe())
                    Button(action: senden) {
                        Image(systemName: "paperplane.fill").foregroundStyle(M.cyan)
                    }
                    .disabled(sendet || text.trimmingCharacters(in: .whitespaces).isEmpty)
                }

                PrimaryButton(titel: mnemoT("iCloud Drive jetzt abgleichen", "Sync iCloud Drive now"),
                          symbol: "icloud", laeuft: false, aktiv: status.online) {
                    jetzt(MacWerkzeug.icloud)
                }
                if status.fotos?.aktiv == true {
                    PrimaryButton(titel: mnemoT("Fotos jetzt nach Immich", "Photos to Immich now"),
                              symbol: "photo", laeuft: false, aktiv: status.online) {
                        jetzt(MacWerkzeug.fotos)
                    }
                }

                if !hinweis.isEmpty {
                    Text(hinweis).font(.system(size: 11)).foregroundStyle(M.muted)
                }
            }
        }
    }

    private func senden() {
        let eingabe = text
        sendet = true
        Task {
            let ok = await MacClient.senden(eingabe)
            sendet = false
            if ok { text = ""; hinweis = mnemoT("Gesendet.", "Sent.") }
            else { hinweis = mnemoT("Nicht gesendet.", "Not sent.") }
            aktualisieren()
        }
    }

    private func jetzt(_ werkzeug: String) {
        Task {
            let ok = await MacClient.jetzt(werkzeug)
            hinweis = ok ? mnemoT("Auftrag angelegt – der Mac holt ihn in Kürze.", "Job queued – the Mac fetches it shortly.")
                         : mnemoT("Nicht angelegt.", "Not queued.")
            aktualisieren()
        }
    }

    /// Newest first, at most three. Older ones are left out: a message from days ago
    /// looked like a current problem on the dashboard.
    static func aktuelle(_ alle: [MacStatus.Nachricht], jetzt: Date = Date()) -> [MacStatus.Nachricht] {
        Array(alle.filter { jetzt.timeIntervalSince1970 - $0.zeit < 24 * 3600 }.prefix(3))
    }

    /// The time, with the day in front unless it is today.
    static func zeit(_ s: Double, jetzt: Date = Date()) -> String {
        let d = Date(timeIntervalSince1970: s)
        return Calendar.current.isDate(d, inSameDayAs: jetzt)
            ? d.formatted(date: .omitted, time: .shortened)
            : d.formatted(.dateTime.day().month(.abbreviated).hour().minute())
    }
}
