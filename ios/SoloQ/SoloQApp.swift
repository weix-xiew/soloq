import SwiftUI

@main
struct SoloQApp: App {
    @State private var store: Store
    @State private var prefs: Prefs
    @State private var sync: Sync
    @State private var player: Player
    @State private var ui: Ui
    @Environment(\.scenePhase) private var phase

    init() {
        #if DEBUG
        if ProcessInfo.processInfo.arguments.contains("-fresh") { // the interface tests start from nothing
            try? FileManager.default.removeItem(at: URL.applicationSupportDirectory.appending(path: "SoloQ"))
            UserDefaults.standard.removePersistentDomain(forName: Bundle.main.bundleIdentifier!)
        }
        #endif
        let store = Store(), prefs = Prefs()
        _store = State(initialValue: store)
        _prefs = State(initialValue: prefs)
        _sync = State(initialValue: Sync(store))
        _player = State(initialValue: Player(store, prefs))
        _ui = State(initialValue: Ui(store, start: .init(rawValue: prefs.startPage) ?? .home))
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(store).environment(prefs).environment(sync).environment(player).environment(ui)
                .preferredColorScheme(prefs.theme.light ? .light : .dark)
                .onOpenURL { link in // the Camera app opens the code, too
                    if sync.pair(link.absoluteString) { ui.page = .home }
                }
                .onChange(of: store.tracks.count) { player.libraryChanged() }
                .onChange(of: store.activeJobs.isEmpty) { _, idle in UIApplication.shared.isIdleTimerDisabled = !idle } // downloads stop when the screen locks
                .task { await store.run() }
                .onChange(of: store.ready) { if prefs.autoCopy { sync.startIfDue() } }
        }
        .onChange(of: phase, initial: true) {
            if phase == .active {
                if prefs.autoCopy, store.ready { sync.startIfDue() }
                Background.returned(store)
            } else {
                store.saveNow()
                player.save()
                if phase == .background { Background.left(store) }
            }
        }
    }
}

/// Downloads go on for as long as iOS lets the app run after it was left: about half a minute, or while music plays.
@MainActor
enum Background {
    private static var paused = false
    private static var watch: Task<Void, Never>?

    static func left(_ store: Store) {
        guard !store.activeJobs.isEmpty else { return }
        let more = UIApplication.shared.beginBackgroundTask()
        watch?.cancel()
        watch = Task {
            while !Task.isCancelled, !store.activeJobs.isEmpty {
                if UIApplication.shared.backgroundTimeRemaining < 6 { // better paused than cut off in the middle
                    paused = (try? await store.act("pause")) != nil
                    break
                }
                try? await Task.sleep(for: .seconds(1))
            }
            UIApplication.shared.endBackgroundTask(more)
        }
    }

    static func returned(_ store: Store) {
        watch?.cancel()
        guard paused else { return }
        paused = false
        Task { try? await store.act("resume") }
    }
}
