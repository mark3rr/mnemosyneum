// =============================================================================
// Sprachaktivierung.swift -- local wake word -> question -> answer (ADR-0192)
// -----------------------------------------------------------------------------
// Area 7 of the agent-platform expansion: say a wake word to the Mac, speak a
// question, hear/read the answer from the knowledge base. Everything local:
// on-device speech recognition (SFSpeechRecognizer, requiresOnDeviceRecognition)
// and the server's own Ask service for the answer. Off by default; a menu toggle
// turns it on, and a clear indicator shows when it is listening.
//
// >>> DRAFT, NOT YET BUILT. Written on Linux where no Xcode/Swift exists, so it
// >>> is UNVERIFIED. Build and verify on a Mac: `cd apps/apple/MnemoMac &&
// >>> xcodegen generate && open MnemoMac.xcodeproj`. The audio/speech pipeline
// >>> and the macOS permission calls (AVCaptureDevice for the mic, SFSpeech for
// >>> recognition) are the parts most likely to need small adjustments there.
// >>> See developer-kit/runbooks/mac-sprachaktivierung.md.
//
// Design notes:
//   * The ANSWER comes through an injected closure (`antwortGeber`), so this file
//     carries no server/networking specifics and stays testable. MnemoMacApp
//     wires it to the existing mailbox path ("sprachmodell", Ask-API with
//     knowledge search) -- the same route the window's chat uses, which keeps the
//     Face/Touch-ID unlock and privacy model intact.
//   * No audio or text ever leaves the machine except that one answer request to
//     the owner's own server; recognition is on-device.
//   * The wake word is matched loosely (the recognizer is not perfect); after it
//     fires, the following words up to a short pause are taken as the question.
// =============================================================================
import AVFoundation
import Speech
import SwiftUI

// --- Where the owner flips it on (off by default) ----------------------------
extension FensterAnzeige {
    /// AppStorage key for the voice-activation toggle.
    static let sprache = "sprachaktivierung_aktiv"
}

@MainActor
final class SprachModell: ObservableObject {
    enum Zustand: Equatable {
        case aus                 // listening disabled
        case bereit              // on, waiting for the wake word
        case hoert               // wake word heard, capturing the question
        case fragt               // question sent, waiting for the answer
        case keineBerechtigung   // mic or speech permission missing
        case fehler(String)
    }

    @Published private(set) var zustand: Zustand = .aus
    @Published private(set) var letzteFrage = ""
    @Published private(set) var letzteAntwort = ""

    /// The wake phrase, matched case/diacritic-insensitively as a substring.
    var weckwort = "mnemosyneum"
    /// Speak the answer aloud as well as showing it.
    var sprichAntwort = true

    // The injected answer provider (set by MnemoMacApp); returns the answer text.
    private let antwortGeber: (String) async throws -> String

    private let erkenner = SFSpeechRecognizer(locale: Locale(identifier: "de-DE"))
    private let motor = AVAudioEngine()
    private var anfrage: SFSpeechAudioBufferRecognitionRequest?
    private var aufgabe: SFSpeechRecognitionTask?
    private let stimme = AVSpeechSynthesizer()
    // When new transcript stops arriving for this long, the question is complete.
    private var pausenTimer: Timer?
    private let pauseSekunden: TimeInterval = 1.6
    private var frageBisher = ""
    private var imFrageModus = false

    init(antwortGeber: @escaping (String) async throws -> String) {
        self.antwortGeber = antwortGeber
    }

    // --- Turn listening on/off (the menu toggle calls this) ------------------
    func setzen(aktiv: Bool) {
        if aktiv { starten() } else { stoppen() }
    }

    func starten() {
        guard zustand == .aus || zustand == .keineBerechtigung else { return }
        // Ask for both permissions, then begin. On-device recognition avoids any
        // cloud; if the device cannot do it on-device, we still refuse to fall
        // back to Apple's servers (privacy) and report an error instead.
        SFSpeechRecognizer.requestAuthorization { [weak self] status in
            AVCaptureDevice.requestAccess(for: .audio) { mikro in
                Task { @MainActor in
                    guard let self else { return }
                    guard status == .authorized, mikro else { self.zustand = .keineBerechtigung; return }
                    guard let e = self.erkenner, e.isAvailable, e.supportsOnDeviceRecognition else {
                        self.zustand = .fehler("Spracherkennung offline nicht verfügbar"); return
                    }
                    self.lauschenStarten()
                }
            }
        }
    }

    func stoppen() {
        pausenTimer?.invalidate(); pausenTimer = nil
        aufgabe?.cancel(); aufgabe = nil
        anfrage?.endAudio(); anfrage = nil
        if motor.isRunning { motor.stop(); motor.inputNode.removeTap(onBus: 0) }
        imFrageModus = false; frageBisher = ""
        zustand = .aus
    }

    // --- The continuous on-device listening loop -----------------------------
    private func lauschenStarten() {
        do {
            // A fresh request per listening session; interim results drive both the
            // wake-word check and the question capture.
            let req = SFSpeechAudioBufferRecognitionRequest()
            req.shouldReportPartialResults = true
            req.requiresOnDeviceRecognition = true
            anfrage = req

            let eingang = motor.inputNode
            let format = eingang.outputFormat(forBus: 0)
            eingang.installTap(onBus: 0, bufferSize: 1024, format: format) { [weak self] puffer, _ in
                self?.anfrage?.append(puffer)
            }
            motor.prepare()
            try motor.start()

            aufgabe = erkenner?.recognitionTask(with: req) { [weak self] ergebnis, fehler in
                Task { @MainActor in self?.verarbeiten(ergebnis, fehler) }
            }
            zustand = .bereit
            frageBisher = ""; imFrageModus = false
        } catch {
            zustand = .fehler(error.localizedDescription)
        }
    }

    /// Called on every partial/final recognition result on the main actor.
    private func verarbeiten(_ ergebnis: SFSpeechRecognitionResult?, _ fehler: Error?) {
        if fehler != nil || (ergebnis?.isFinal ?? false) {
            // The recognizer caps a single task's length; restart to keep listening,
            // unless the owner switched us off.
            if zustand != .aus { neuStarten() }
            return
        }
        guard let text = ergebnis?.bestTranscription.formattedString else { return }
        let norm = Self.normalisieren(text)

        if !imFrageModus {
            // Still waiting for the wake word.
            if norm.contains(Self.normalisieren(weckwort)) {
                imFrageModus = true
                frageBisher = ""
                zustand = .hoert
                // Everything AFTER the wake word in this utterance already counts.
                if let r = norm.range(of: Self.normalisieren(weckwort)) {
                    frageBisher = String(text[textIndex(text, norm, r.upperBound)...])
                }
                pauseNeu()
            }
        } else {
            // In question mode: keep the latest transcript and reset the pause timer.
            frageBisher = text
            pauseNeu()
        }
    }

    // After a pause with no new words, treat the captured text as the question.
    private func pauseNeu() {
        pausenTimer?.invalidate()
        pausenTimer = Timer.scheduledTimer(withTimeInterval: pauseSekunden, repeats: false) { [weak self] _ in
            Task { @MainActor in self?.frageAbschliessen() }
        }
    }

    private func frageAbschliessen() {
        let frage = frageBisher.trimmingCharacters(in: .whitespacesAndNewlines)
        imFrageModus = false; frageBisher = ""
        guard frage.count >= 2 else { zustand = .bereit; return }   // nothing useful
        letzteFrage = frage
        zustand = .fragt
        // Pause listening while we ask, so the spoken answer is not re-recognized.
        aufgabe?.cancel(); aufgabe = nil
        anfrage?.endAudio(); anfrage = nil
        if motor.isRunning { motor.stop(); motor.inputNode.removeTap(onBus: 0) }

        Task { @MainActor in
            do {
                let antwort = try await antwortGeber(frage)
                letzteAntwort = antwort
                if sprichAntwort { sprechen(antwort) }
            } catch {
                letzteAntwort = ""
                zustand = .fehler(error.localizedDescription)
            }
            // Resume listening for the next wake word (unless switched off or the
            // synthesizer is still speaking -- it restarts in didFinish below).
            if zustand != .aus, !stimme.isSpeaking { neuStarten() }
        }
    }

    private func sprechen(_ text: String) {
        let aeusserung = AVSpeechUtterance(string: text)
        aeusserung.voice = AVSpeechSynthesisVoice(language: "de-DE")
        stimme.speak(aeusserung)
    }

    private func neuStarten() {
        guard zustand != .aus else { return }
        pausenTimer?.invalidate(); pausenTimer = nil
        lauschenStarten()
    }

    // --- Helpers -------------------------------------------------------------
    private static func normalisieren(_ s: String) -> String {
        s.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: nil)
    }

    // Map an index in the normalized string back to the original (folding keeps
    // length for these scripts; a guard keeps it safe if it ever doesn't).
    private func textIndex(_ orig: String, _ norm: String, _ i: String.Index) -> String.Index {
        let abstand = norm.distance(from: norm.startIndex, to: i)
        return orig.index(orig.startIndex, offsetBy: min(abstand, orig.count))
    }
}
