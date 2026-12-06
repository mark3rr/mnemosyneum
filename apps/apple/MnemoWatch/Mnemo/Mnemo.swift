// =============================================================================
// Mnemosyneum -- App Intent "Mnemo" (target "Mnemo", App Intents extension)
// -----------------------------------------------------------------------------
// File : Mnemo/Mnemo.swift
// What : placeholder intent from the Xcode template -- makes the app visible to
//        Shortcuts/Siri; it does nothing yet. Real actions (e.g. "Frag Mnemo")
//        would go here.
// =============================================================================

import AppIntents

struct Mnemo: AppIntent {
    static var title: LocalizedStringResource { "Mnemo" }
    
    func perform() async throws -> some IntentResult {
        return .result()
    }
}
