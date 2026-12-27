// =============================================================================
// Vorlesen.swift -- read a long answer aloud piece by piece (ADR-0192)
// -----------------------------------------------------------------------------
// The server voice needs about a third of the speaking time. Asking for a long
// answer in one go would mean up to a minute of silence, so the text is cut at
// sentence ends: the first piece is short and starts quickly, the next one is
// loaded while the current one plays.
// The pieces GROW instead of being single sentences: /tts shares the server's
// allowance of 10 requests per minute with the app's other requests.
// =============================================================================
import Foundation

enum Vorlesen {
    /// The first piece ends at the first sentence end after this many characters.
    static let ersteLaenge = 60
    /// Later pieces: about 25 s of speech. The server accepts at most 2000 characters.
    static let maxLaenge = 350

    /// Cuts the text at sentence ends. Each piece is at most 2.5 times as long as the
    /// one before, so it is loaded before that one has been played.
    static func teile(_ text: String) -> [String] {
        var saetze: [String] = []
        text.enumerateSubstrings(in: text.startIndex..., options: [.bySentences, .localized]) { satz, _, _, _ in
            let s = (satz ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            // Pieces without a letter or digit ("---") would only be a failed request.
            if s.contains(where: { $0.isLetter || $0.isNumber }) { saetze += kuerzen(s) }
        }
        var teile: [String] = []
        var stueck = ""
        var grenze = ersteLaenge
        for satz in saetze {
            if !stueck.isEmpty && stueck.count + 1 + satz.count > grenze {
                teile.append(stueck)
                grenze = min(maxLaenge, max(ersteLaenge, stueck.count) * 5 / 2)
                stueck = satz
            } else {
                stueck += (stueck.isEmpty ? "" : " ") + satz
            }
        }
        if !stueck.isEmpty { teile.append(stueck) }
        return teile
    }

    /// A sentence longer than one piece (a list without full stops) is cut between words.
    private static func kuerzen(_ satz: String) -> [String] {
        var rest = Substring(satz)
        var stuecke: [String] = []
        while rest.count > maxLaenge {
            let ende = rest.index(rest.startIndex, offsetBy: maxLaenge)
            let schnitt = rest[..<ende].lastIndex(where: \.isWhitespace) ?? ende
            stuecke.append(rest[..<schnitt].trimmingCharacters(in: .whitespacesAndNewlines))
            rest = rest[schnitt...].drop(while: \.isWhitespace)
        }
        if !rest.isEmpty { stuecke.append(String(rest)) }
        return stuecke
    }

    /// Plays all pieces in order and loads one ahead. Returns the text that could not be
    /// spoken because loading or playing failed (nil = everything was read, or cancelled).
    @MainActor
    static func abspielen(_ teile: [String],
                          laden: @escaping (String) async throws -> Data,
                          spielen: @MainActor (Data) async -> Bool) async -> String? {
        guard let erster = teile.first else { return nil }
        var naechster = Task { try await laden(erster) }
        for i in teile.indices {
            let jetzt = naechster
            let audio = try? await withTaskCancellationHandler { try await jetzt.value } onCancel: { jetzt.cancel() }
            if Task.isCancelled { return nil }
            guard let audio else { return teile[i...].joined(separator: " ") }
            if i + 1 < teile.count {
                let text = teile[i + 1]
                naechster = Task { try await laden(text) }
            }
            let gespielt = await spielen(audio)
            if Task.isCancelled { naechster.cancel(); return nil }
            if !gespielt { naechster.cancel(); return teile[i...].joined(separator: " ") }
        }
        return nil
    }
}
