// =============================================================================
// WeckerPlan.swift -- which timers and alarms have to ring on this iPhone (ADR-0218)
// -----------------------------------------------------------------------------
// Pure rules without network and without AlarmKit, checked by Tests/WeckerPlanTests.swift:
// the server's list in, what to schedule and what to cancel out.
//   - Only entries with klingelt = true ring; other reminders arrive as notifications.
//   - The server's clock decides: `versatz` is server time minus the phone's time.
//   - An entry that is gone was stopped, so its alarm is cancelled -- unless its time has
//     come: then it is ringing or has rung, and cancelling would silence it.
//   - A repeated alarm is scheduled as a weekly one, so it also rings if the app is not
//     opened in between. Exception: if its next time is not the next matching one, it is
//     scheduled once and becomes a weekly one with the next sync.
// Used by: Wecker.swift.
// =============================================================================
import Foundation

struct ZeitEintrag: Decodable, Identifiable, Equatable {
    let id: String
    let text: String
    let zeit: Double            // seconds since 1970, server clock
    let timer: Bool
    let klingelt: Bool
    let wdh: String             // "", "täglich", "werktags" or a weekday
    let wann: String            // ready-made text
}

/// When one alarm rings, on the phone's clock.
struct WeckerZiel: Codable, Equatable {
    var text: String
    var feuert: Double          // the next time, seconds since 1970
    var tage: [Int] = []        // weekdays as in Calendar (1 = Sunday); empty = once
    var stunde = 0
    var minute = 0

    func gleich(_ b: WeckerZiel) -> Bool {
        guard text == b.text, tage == b.tage else { return false }
        // The clock difference is measured anew each time and varies a little.
        return tage.isEmpty ? abs(feuert - b.feuert) < 3 : stunde == b.stunde && minute == b.minute
    }
}

struct GeplanterWecker: Codable, Equatable {
    var uuid: UUID
    var ziel: WeckerZiel
}

enum WeckerPlan {
    static func tage(_ wdh: String) -> [Int] {
        switch wdh.lowercased() {
        case "täglich": return Array(1...7)
        case "werktags": return Array(2...6)
        default:
            let namen = ["sonntag", "montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag"]
            return namen.firstIndex(of: wdh.lowercased()).map { [$0 + 1] } ?? []
        }
    }

    static func ziele(_ eintraege: [ZeitEintrag], versatz: Double, jetzt: Date, kalender: Calendar = .current) -> [String: WeckerZiel] {
        var aus: [String: WeckerZiel] = [:]
        for e in eintraege where e.klingelt {
            var ziel = WeckerZiel(text: e.text, feuert: e.zeit - versatz)
            guard ziel.feuert > jetzt.timeIntervalSince1970 + 1 else { continue }     // too late to schedule
            let tage = Self.tage(e.wdh)
            if !tage.isEmpty {
                let uhr = kalender.dateComponents([.hour, .minute], from: Date(timeIntervalSince1970: e.zeit))
                let naechste = tage.compactMap {
                    kalender.nextDate(after: jetzt, matching: DateComponents(hour: uhr.hour, minute: uhr.minute, weekday: $0), matchingPolicy: .nextTime)
                }.min()
                if let naechste, abs(naechste.timeIntervalSince1970 - e.zeit) < 90 {
                    ziel.tage = tage; ziel.stunde = uhr.hour ?? 0; ziel.minute = uhr.minute ?? 0
                }
            }
            aus[e.id] = ziel
        }
        return aus
    }

    struct Schritte: Equatable {
        var planen: [String] = []       // new, or changed: the old alarm is cancelled after the new one stands
        var abbrechen: [String] = []
        var vergessen: [String] = []    // its time has come: leave the alarm alone
    }

    /// `vorhanden`: the alarms iOS still knows. One that is missing there is scheduled again.
    static func schritte(alt: [String: GeplanterWecker], soll: [String: WeckerZiel], vorhanden: Set<UUID>, jetzt: Date) -> Schritte {
        var s = Schritte()
        for (id, ziel) in soll {
            if let a = alt[id], a.ziel.gleich(ziel), vorhanden.contains(a.uuid) { continue }
            s.planen.append(id)
        }
        for (id, a) in alt where soll[id] == nil {
            if a.ziel.tage.isEmpty && a.ziel.feuert <= jetzt.timeIntervalSince1970 + 2 { s.vergessen.append(id) } else { s.abbrechen.append(id) }
        }
        s.planen.sort(); s.abbrechen.sort(); s.vergessen.sort()
        return s
    }

    /// "4:59", "1:05:00"
    static func rest(_ sekunden: Double) -> String {
        let s = max(0, Int(sekunden.rounded(.up)))
        return s >= 3600 ? String(format: "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60) : String(format: "%d:%02d", s / 60, s % 60)
    }
}
