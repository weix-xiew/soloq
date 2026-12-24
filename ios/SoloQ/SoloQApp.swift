import SwiftUI

@main
struct SoloQApp: App {
    @State private var store: Store
    @State private var prefs: Prefs
    @State private var sync: Sync
    @State private var player: Player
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
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(store).environment(prefs).environment(sync).environment(player)
                .preferredColorScheme(prefs.theme.light ? .light : .dark)
                .onOpenURL { sync.pair($0.absoluteString) } // the Camera app opens the code, too
                .onChange(of: store.tracks.count) { player.libraryChanged() }
        }
        .onChange(of: phase, initial: true) {
            if phase == .active { sync.startIfDue() } else { store.saveNow(); player.save() }
        }
    }
}
