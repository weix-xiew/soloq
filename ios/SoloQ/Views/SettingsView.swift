import SwiftUI

struct SettingsView: View {
    @Environment(Store.self) private var store
    @Environment(Sync.self) private var sync
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @Environment(Ui.self) private var ui
    @State private var scanning = false
    @State private var tool: Tool?
    @State private var checking = false

    /// The part that understands YouTube. YouTube changes often, so it is updated apart from the app.
    private struct Tool: Decodable {
        let current: String
        let latest: String?
        let restartNeeded: Bool
    }

    private struct System: Decodable { let engine: Tool }

    var body: some View {
        @Bindable var prefs = prefs
        List {
            Section {
                NavigationLink(value: Ui.Place.look) { LabeledContent { Text(prefs.look) } label: { Label("Look", systemImage: "paintpalette") } }
                    .accessibilityIdentifier("look")
            }
            .listRowBackground(row)

            Section("Playback") {
                Stepper(value: $prefs.crossfade, in: 0...12) {
                    LabeledContent("Crossfade", value: prefs.crossfade == 0 ? "Off" : "\(prefs.crossfade) s")
                }
                Button("Forget what I have listened to") {
                    ui.question = .init(title: "Forget your listening history?", text: "Play counts and recommendations start again from nothing.", button: "Forget") {
                        ui.attempt { try await Engine.send("POST", "/api/history/clear") }
                    }
                }
                .foregroundStyle(.tint)
            }
            .listRowBackground(row)

            Section {
                NavigationLink(value: Ui.Place.downloads) { LabeledContent("Downloads", value: store.activeJobs.isEmpty ? "" : "\(store.activeJobs.count) to go") }
                Stepper(value: .init(get: { store.settings.parallel_downloads }, set: { new in ui.attempt { try await store.change(["parallel_downloads": new]) } }), in: 1...4) {
                    LabeledContent("At the same time", value: "\(store.settings.parallel_downloads)")
                }
                if !store.lost.isEmpty {
                    Button("Download \(store.lost.count.songs()) whose file is missing") { ui.attempt { try await store.findLost(); ui.go(Ui.Place.downloads) } }.foregroundStyle(.tint)
                }
            } header: {
                Text("Downloads")
            } footer: {
                Text("Songs are saved exactly as YouTube sends them, without converting.")
            }
            .listRowBackground(row)

            computer

            Section {
                LabeledContent("Music", value: "\(store.tracks.count.songs()), \(Int64(store.bytes).formatted(.byteCount(style: .file)))")
                LabeledContent("Free space", value: Disk.freeBytes.formatted(.byteCount(style: .file)))
                Button("Remove all music from this iPhone") {
                    ui.question = .init(title: "Remove all \(store.tracks.count.songs())?", text: "The files are deleted from this iPhone. The names of your playlists stay.", button: "Remove") {
                        sync.cancel()
                        ui.attempt { try await store.delete(store.tracks.map(\.id)) }
                    }
                }
                .foregroundStyle(.red).disabled(store.tracks.isEmpty)
            } header: {
                Text("Storage")
            }
            .listRowBackground(row)

            Section {
                if let tool {
                    LabeledContent("YouTube support", value: tool.current)
                    if tool.restartNeeded {
                        Text("The new version is used after you close SoloQ and open it again.").font(.subheadline).quiet()
                    } else {
                        Button { update() } label: { HStack { Text("Check for a newer version"); if checking { Spacer(); ProgressView() } } }.foregroundStyle(.tint).disabled(checking)
                    }
                }
                Link("New versions of SoloQ", destination: URL(string: "https://github.com/weix-xiew/soloq/releases/latest")!).foregroundStyle(.tint)
            } header: {
                Text("Updates")
            } footer: {
                Text("If songs from YouTube stop playing, a newer YouTube support usually helps.\n\nSoloQ \(Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")")
            }
            .listRowBackground(row)
        }
        .backdrop()
        .navigationTitle("Settings")
        .sheet(isPresented: $scanning) { ScanView() }
        .task { tool = (try? await Engine.get("/api/system") as System)?.engine }
    }

    @ViewBuilder
    private var computer: some View {
        @Bindable var prefs = prefs
        if let connection = store.connection {
            Section {
                VStack(alignment: .leading, spacing: 3) {
                    Text(connection.name).font(.headline).lineLimit(1)
                    Text(status).font(.subheadline).quiet().fixedSize(horizontal: false, vertical: true)
                }
                if sync.running {
                    Button("Stop copying") { sync.cancel() }.foregroundStyle(.tint)
                } else {
                    Button("Copy new music now") { sync.start() }.foregroundStyle(.tint).accessibilityIdentifier("sync-now")
                    Button("Also copy songs I deleted here") { sync.start(again: true) }.foregroundStyle(.tint)
                }
                Toggle("Look for new music by itself", isOn: $prefs.autoCopy)
                Button("Scan a new code") { scanning = true }.foregroundStyle(.tint)
                Button("Disconnect") {
                    ui.question = .init(title: "Disconnect from \(connection.name)?", text: "The music stays on this iPhone.", button: "Disconnect") {
                        sync.cancel()
                        store.connect(nil)
                    }
                }
                .foregroundStyle(.red)
            } header: {
                Text("Computer")
            } footer: {
                Text("Copies what is new there. Songs and playlists you changed here stay as they are. Hearts and plays go both ways.")
            }
            .listRowBackground(row)
        } else {
            Section {
                NavigationLink(value: Ui.Place.computer) { Label("Copy music from a computer", systemImage: "desktopcomputer") }.accessibilityIdentifier("from-computer")
            }
            .listRowBackground(row)
        }
    }

    private var row: some View { prefs.theme.textColor.opacity(0.07) }

    private func update() {
        checking = true
        ui.attempt {
            defer { checking = false }
            let before = tool?.current
            let new: Tool = try await Engine.ask("POST", "/api/system/engine", json: ["action": "update"])
            tool = new
            if !new.restartNeeded, new.current == before { ui.say("YouTube support is up to date") }
        }
    }

    private var status: String {
        switch sync.stage {
        case .connecting: "Looking for it…"
        case .songs(let done, let total): "Copying songs: \(done) of \(total)"
        case .lyrics(let done, let total): "Copying lyrics: \(done) of \(total)"
        case .failed(let message): message
        case .idle, .done:
            store.synced.map { "Last copied \($0.formatted(.relative(presentation: .named)))." } ?? "Not copied yet."
        }
    }
}
