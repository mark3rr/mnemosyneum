// =============================================================================
// Sprachaktivierung.swift -- local wake word -> question -> answer (ADR-0192)
// -----------------------------------------------------------------------------
// Area 7 of the agent-platform expansion: say a wake word to the Mac, speak a
// question, hear/read the answer from the knowledge base. Everything local:
// on-device speech recognition (SFSpeechRecognizer, requiresOnDeviceRecognition)
// and the server's own Ask service for the answer. Off by default; a menu toggle
// turns it on, and a clear indicator shows when it is listening.
//
// Status 2026-12-21: builds on the Mac (Xcode, Release); the runtime path (mic and
// speech prompts, wake word, answer) is NOT yet tested with a real voice. The
// draft's lifecycle bugs found in review are fixed below (one tap at a time,
// stale task callbacks ignored, listening resumes after speaking, the question
// is only the text after the wake word). See
// developer-kit/runbooks/mac-sprachaktivierung.md.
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
import AppKit          // NSWorkspace: screen sleep/wake, session active/resign
import CoreGraphics    // CGSessionCopyCurrentDictionary: lock/console state at launch
import AVFoundation
import Speech
import SwiftUI

// --- Where the owner flips it on (off by default) ----------------------------
extension FensterAnzeige {
    /// AppStorage key for the voice-activation toggle.
    static let sprache = "sprachaktivierung_aktiv"
}

@MainActor
final class SprachModell: NSObject, ObservableObject, AVSpeechSynthesizerDelegate, AVAudioPlayerDelegate {
    enum Zustand: Equatable {
        case aus                 // listening disabled
        case bereit              // on, waiting for the wake word
        case hoert               // wake word heard, capturing the question
        case fragt               // question sent, waiting for the answer
        case pausiert            // switched on, but paused: screen off or locked
        case keineBerechtigung   // mic or speech permission missing
        case fehler(String)
    }

    @Published private(set) var zustand: Zustand = .aus
    @Published private(set) var letzteFrage = ""
    @Published private(set) var letzteAntwort = ""

    /// The wake phrase shown in the menu. "Nemo" is the Mnemosyneum wake word
    /// (also on the Voice-PE device) and far easier for speech recognition to hit
    /// than "Mnemosyneum", which the recognizer almost never transcribes exactly.
    var weckwort = "Nemo"
    /// Variants the recognizer commonly produces for the wake word; any of them
    /// (plus `weckwort`) counts, matched case/diacritic-insensitively as a
    /// substring. Tolerant on purpose -- a missed wake word is the main failure.
    private static let weckwortVarianten = ["nemo", "hey nemo", "nemo,", "mnemo",
                                            "mnemosyneum", "mnemosyne", "nämo", "nehmo"]
    /// Speak the answer aloud as well as showing it.
    var sprichAntwort = true

    // The injected answer provider (set by MnemoMacApp); returns the answer text.
    private let antwortGeber: (String) async throws -> String
    /// Optional server text-to-speech: returns audio (the voice chosen on the
    /// server, the same as Assist) for the answer. Set by MnemoMacApp. When nil or
    /// it fails, we fall back to a local macOS voice.
    var stimmeGeber: ((String) async throws -> Data)?
    private var spieler: AVAudioPlayer?
    private var vorleseTask: Task<Void, Never>?
    // Waiting for the current piece of audio to end; resumed exactly once.
    private var stueckEnde: CheckedContinuation<Bool, Never>?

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
    // Counts listening sessions; a callback from an older (cancelled) task carries
    // an older number and is ignored, so our own cancel() never triggers a restart.
    private var sitzung = 0
    // Whether our tap is installed; inputNode is only touched when needed.
    private var tapAktiv = false

    // --- Availability gate (ADR-0192): only listen while a user is actually at
    // the Mac. `gewuenscht` = the owner's menu toggle; the three system flags mean
    // the screen is unlocked, the login session is active (not fast-user-switched)
    // and the displays are awake. We listen only when ALL of them hold, so the
    // microphone is never open on a locked or sleeping machine.
    private var gewuenscht = false
    private var entsperrt = true
    private var sessionAktiv = true
    private var displaysAn = true
    private var systemErlaubt: Bool { entsperrt && sessionAktiv && displaysAn }

    init(antwortGeber: @escaping (String) async throws -> String) {
        self.antwortGeber = antwortGeber
        super.init()
        stimme.delegate = self
        // Start from the real state: a launch while already locked or switched
        // away (login item, agent restart) must not listen until the next unlock.
        (entsperrt, sessionAktiv) = Self.konsoleZustand()
        systembeobachtung()
    }

    /// Lock/console state at launch, read from the window-server session.
    private static func konsoleZustand() -> (entsperrt: Bool, aktiv: Bool) {
        // Both keys are C macros not imported into Swift, so use the string names;
        // both values bridge to Bool (NSCFBoolean).
        guard let d = CGSessionCopyCurrentDictionary() as? [String: Any] else { return (true, true) }
        let gesperrt = (d["CGSSessionScreenIsLocked"] as? Bool) ?? false
        let aufKonsole = (d["kCGSSessionOnConsoleKey"] as? Bool) ?? true
        return (!gesperrt, aufKonsole)
    }

    // Watch lock/unlock, session switch and display sleep; re-evaluate on each.
    private func systembeobachtung() {
        let setze: (@escaping () -> Void) -> (Notification) -> Void = { aktion in
            { _ in Task { @MainActor in aktion(); self.anwenden() } }
        }
        let d = DistributedNotificationCenter.default()
        d.addObserver(forName: .init("com.apple.screenIsLocked"), object: nil, queue: .main,
                      using: setze { [weak self] in self?.entsperrt = false })
        d.addObserver(forName: .init("com.apple.screenIsUnlocked"), object: nil, queue: .main,
                      using: setze { [weak self] in self?.entsperrt = true })
        let w = NSWorkspace.shared.notificationCenter
        w.addObserver(forName: NSWorkspace.screensDidSleepNotification, object: nil, queue: .main,
                      using: setze { [weak self] in self?.displaysAn = false })
        w.addObserver(forName: NSWorkspace.screensDidWakeNotification, object: nil, queue: .main,
                      using: setze { [weak self] in self?.displaysAn = true })
        w.addObserver(forName: NSWorkspace.sessionDidResignActiveNotification, object: nil, queue: .main,
                      using: setze { [weak self] in self?.sessionAktiv = false })
        w.addObserver(forName: NSWorkspace.sessionDidBecomeActiveNotification, object: nil, queue: .main,
                      using: setze { [weak self] in self?.sessionAktiv = true })
    }

    // --- Turn listening on/off (the menu toggle calls this) ------------------
    func setzen(aktiv: Bool) {
        gewuenscht = aktiv
        anwenden()
    }

    func starten() { setzen(aktiv: true) }     // MnemoMacApp autostart

    // Reconcile desired state + system gate with what is actually running.
    private func anwenden() {
        if gewuenscht && systemErlaubt {
            switch zustand {
            case .aus, .pausiert, .keineBerechtigung, .fehler: lauschenAnfordern()
            default: break                      // already bereit/hoert/fragt
            }
        } else {
            // Not wanted, or the machine is locked/asleep: release the microphone.
            pausenTimer?.invalidate(); pausenTimer = nil
            lauschenBeenden()
            stimme.stopSpeaking(at: .immediate)
            vorleseTask?.cancel(); vorleseTask = nil
            spieler?.stop(); stueckFertig(true)      // stop() calls no delegate
            imFrageModus = false; frageBisher = ""
            zustand = gewuenscht ? .pausiert : .aus
        }
    }

    private func lauschenAnfordern() {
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
                    // The permission dialog is async: the machine may have locked or
                    // the owner switched off while it was open. Re-check the gate
                    // before opening the mic, so we never listen on a locked screen.
                    guard self.gewuenscht, self.systemErlaubt else {
                        self.zustand = self.gewuenscht ? .pausiert : .aus; return
                    }
                    self.lauschenStarten()
                }
            }
        }
    }

    func stoppen() {
        gewuenscht = false
        anwenden()
    }

    /// Ends the current recognition task and releases the microphone. Always called
    /// before a new session: AVAudioEngine allows only ONE tap per bus, a second
    /// installTap on a still-tapped bus raises an exception and ends the app.
    private func lauschenBeenden() {
        sitzung += 1                       // callbacks of the old task are now stale
        aufgabe?.cancel(); aufgabe = nil
        anfrage?.endAudio(); anfrage = nil
        if motor.isRunning { motor.stop() }
        if tapAktiv { motor.inputNode.removeTap(onBus: 0); tapAktiv = false }
    }

    // --- The continuous on-device listening loop -----------------------------
    private func lauschenStarten() {
        lauschenBeenden()
        let meine = sitzung
        do {
            // A fresh request per listening session; interim results drive both the
            // wake-word check and the question capture.
            let req = SFSpeechAudioBufferRecognitionRequest()
            req.shouldReportPartialResults = true
            req.requiresOnDeviceRecognition = true
            anfrage = req

            let eingang = motor.inputNode
            let format = eingang.outputFormat(forBus: 0)
            // The tap runs on the audio thread: append to this session's request
            // directly instead of reading main-actor state from there.
            eingang.installTap(onBus: 0, bufferSize: 1024, format: format) { puffer, _ in
                req.append(puffer)
            }
            tapAktiv = true
            motor.prepare()
            try motor.start()

            aufgabe = erkenner?.recognitionTask(with: req) { [weak self] ergebnis, fehler in
                Task { @MainActor in
                    guard let self, meine == self.sitzung else { return }   // stale task
                    self.verarbeiten(ergebnis, fehler)
                }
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
            // unless the owner switched us off or a question is being answered.
            if zustand == .bereit || zustand == .hoert {
                if imFrageModus { frageAbschliessen() } else { neuStarten() }
            }
            return
        }
        guard let text = ergebnis?.bestTranscription.formattedString else { return }
        let norm = Self.normalisieren(text)

        // Which wake-word variant appears latest in the transcript (if any)?
        let treffer = Self.weckwortTreffer(norm, Self.normalisieren(weckwort))
        if !imFrageModus {
            // Still waiting for the wake word.
            if let wort = treffer {
                imFrageModus = true
                zustand = .hoert
                frageBisher = Self.nachWeckwort(text, norm, wort)
                pauseNeu()
            }
        } else {
            // In question mode: take what follows the (last) wake word. The
            // recognizer sometimes REVISES the wake word out of a later partial
            // ("Nemo viele" -> "Wie viele gibt es"); then the whole current
            // transcript is the question, so don't keep the old shorter rest.
            if let wort = treffer {
                frageBisher = Self.nachWeckwort(text, norm, wort)
            } else {
                frageBisher = text.trimmingCharacters(in: .whitespacesAndNewlines.union(.punctuationCharacters))
            }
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
        lauschenBeenden()

        Task { @MainActor in
            do {
                let antwort = try await antwortGeber(frage)
                guard zustand == .fragt else { return }     // switched off meanwhile
                letzteAntwort = antwort
                if sprichAntwort { sprechen(antwort); return }   // resumes in didFinish
            } catch {
                guard zustand == .fragt else { return }
                letzteAntwort = ""
                zustand = .fehler(error.localizedDescription)
            }
            neuStarten()
        }
    }

    // Listening resumes only after the answer has been spoken (or was cut off) --
    // whether via the server voice (AVAudioPlayer) or the local voice (synthesizer).
    @MainActor private func nachDemSprechen() {
        if zustand == .fragt { neuStarten() }
    }
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didFinish u: AVSpeechUtterance) {
        Task { @MainActor in self.nachDemSprechen() }
    }
    nonisolated func speechSynthesizer(_ s: AVSpeechSynthesizer, didCancel u: AVSpeechUtterance) {
        Task { @MainActor in self.nachDemSprechen() }
    }
    nonisolated func audioPlayerDidFinishPlaying(_ p: AVAudioPlayer, successfully flag: Bool) {
        let wer = ObjectIdentifier(p)
        Task { @MainActor in self.stueckFertig(true, von: wer) }
    }
    // A decode error mid-MP3 calls only this, not didFinish -- resume anyway.
    nonisolated func audioPlayerDecodeErrorDidOccur(_ p: AVAudioPlayer, error: Error?) {
        let wer = ObjectIdentifier(p)
        Task { @MainActor in self.stueckFertig(true, von: wer) }
    }
    /// Ends the wait for the current piece. A late call of an older player is ignored.
    private func stueckFertig(_ ok: Bool, von wer: ObjectIdentifier? = nil) {
        if let wer, spieler.map(ObjectIdentifier.init) != wer { return }
        spieler = nil
        stueckEnde?.resume(returning: ok); stueckEnde = nil
    }

    // Speak the answer in the server voice (same as Assist), piece by piece
    // (Vorlesen.swift). Only what the server cannot deliver is read by a local voice.
    private func sprechen(_ text: String) {
        let teile = Vorlesen.teile(text)
        guard let geber = stimmeGeber, !teile.isEmpty else { return lokalSprechen(text) }
        vorleseTask = Task { @MainActor in
            let rest = await Vorlesen.abspielen(teile, laden: geber, spielen: { await self.spielen($0) })
            guard !Task.isCancelled else { return }     // switched off meanwhile
            if let rest { lokalSprechen(rest) } else { nachDemSprechen() }
        }
    }

    /// Plays one piece and waits for its end; false when it cannot be played.
    private func spielen(_ audio: Data) async -> Bool {
        guard let p = try? AVAudioPlayer(data: audio) else { return false }
        p.delegate = self
        spieler = p
        return await withCheckedContinuation { warten in
            stueckEnde = warten
            // play() can fail (e.g. no output device) with NO delegate call.
            if !p.play() { stueckFertig(false) }
        }
    }

    private func lokalSprechen(_ text: String) {
        let aeusserung = AVSpeechUtterance(string: text)
        aeusserung.voice = Self.besteDeutscheStimme()
        stimme.speak(aeusserung)
    }

    /// Pick the best-sounding installed German voice: an explicit voice id in
    /// UserDefaults ("sprachaktivierung_stimme") wins, otherwise the highest
    /// quality (premium > enhanced > compact). macOS's default de-DE voice is the
    /// compact one and sounds tinny; a better (enhanced/premium) voice is a
    /// one-time download in Systemeinstellungen → Bedienungshilfen → Gesprochene
    /// Inhalte → Systemstimme. Evaluated per answer, so a newly installed voice is
    /// used without restarting the app.
    private static func besteDeutscheStimme() -> AVSpeechSynthesisVoice? {
        if let id = UserDefaults.standard.string(forKey: "sprachaktivierung_stimme"),
           !id.isEmpty, let v = AVSpeechSynthesisVoice(identifier: id) {
            return v
        }
        func rang(_ q: AVSpeechSynthesisVoiceQuality) -> Int {
            switch q {
            case .premium: return 3
            case .enhanced: return 2
            default: return 1
            }
        }
        let de = AVSpeechSynthesisVoice.speechVoices().filter { $0.language.hasPrefix("de") }
        return de.sorted {
            rang($0.quality) != rang($1.quality) ? rang($0.quality) > rang($1.quality)
                                                 : $0.identifier < $1.identifier
        }.first ?? AVSpeechSynthesisVoice(language: "de-DE")
    }

    private func neuStarten() {
        // Don't resume if switched off, or the machine locked/slept meanwhile.
        guard gewuenscht, systemErlaubt else {
            zustand = gewuenscht ? .pausiert : .aus
            return
        }
        pausenTimer?.invalidate(); pausenTimer = nil
        lauschenStarten()
    }

    // --- Helpers -------------------------------------------------------------
    private static func normalisieren(_ s: String) -> String {
        s.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: nil)
    }

    /// The wake-word variant that occurs LAST in the normalized transcript, or nil.
    /// Latest-wins so the question is taken after the real wake word, even when an
    /// earlier variant also appears.
    private static func weckwortTreffer(_ norm: String, _ primaer: String) -> String? {
        var beste: (wort: String, ende: String.Index)?
        for w in ([primaer] + weckwortVarianten) where !w.isEmpty {
            if let r = norm.range(of: w, options: .backwards),
               beste == nil || r.upperBound > beste!.ende {
                beste = (w, r.upperBound)
            }
        }
        return beste?.wort
    }

    /// The original text after the LAST occurrence of the wake word. Folding keeps
    /// the character count for Latin scripts; the min() keeps it safe otherwise.
    private static func nachWeckwort(_ orig: String, _ norm: String, _ wort: String) -> String {
        guard let r = norm.range(of: wort, options: .backwards) else { return "" }
        let abstand = min(norm.distance(from: norm.startIndex, to: r.upperBound), orig.count)
        return String(orig[orig.index(orig.startIndex, offsetBy: abstand)...])
            .trimmingCharacters(in: .whitespacesAndNewlines.union(.punctuationCharacters))
    }
}
