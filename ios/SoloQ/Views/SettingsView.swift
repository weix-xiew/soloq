import SwiftUI

struct SettingsView: View {
    @Environment(Store.self) private var store
    @Environment(Sync.self) private var sync
    @Environment(Player.self) private var player
    @Environment(Prefs.self) private var prefs
    @State private var scanning = false
    @State private var asking: Question?

    private enum Question { case music, computer }

    var body: some View {
        @Bindable var prefs = prefs
        List {
            Section {
                VStack(alignment: .leading, spacing: 3) {
                    Text(store.connection?.name ?? "").font(.headline).lineLimit(1)
                    Text(status).font(.subheadline).quiet().fixedSize(horizontal: false, vertical: true)
                }
                if sync.running {
                    Button("Stop copying") { sync.cancel() }.foregroundStyle(.tint)
                } else {
                    Button("Copy new music now") { sync.start() }.foregroundStyle(.tint).accessibilityIdentifier("sync-now")
                }
                Button("Scan a new code") { scanning = true }.foregroundStyle(.tint)
            } header: {
                Text("Computer")
            } footer: {
                Text("SoloQ also looks for new music when you open it. Hearts and plays from this iPhone go to the computer.")
            }
            .listRowBackground(row)

            Section("Look") {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 14) { ForEach(Look.all) { swatch($0) } }.padding(.horizontal, 18).padding(.vertical, 4)
                }
                .listRowInsets(.init(top: 8, leading: 0, bottom: 8, trailing: 0))
                Toggle("Colours from the cover", isOn: $prefs.coverAccent)
                Toggle("Cover behind the song page", isOn: $prefs.coverBackground)
            }
            .listRowBackground(row)

            Section("Page of the song") {
                Toggle("Round cover", isOn: $prefs.round)
                Toggle("Spin the cover", isOn: $prefs.spin).disabled(!prefs.round)
                Toggle("Rays move with the music", isOn: $prefs.rays)
            }
            .listRowBackground(row)

            Section("Lyrics") {
                Toggle("Open songs with lyrics", isOn: $prefs.openLyrics)
                Toggle("Blur the other lines", isOn: $prefs.blurLyrics)
                Picker("Size", selection: $prefs.lyricsSize) { ForEach(Prefs.LyricsSize.allCases) { Text($0.rawValue).tag($0) } }
            }
            .listRowBackground(row)

            Section("Playback") {
                Stepper(value: $prefs.crossfade, in: 0...12) {
                    LabeledContent("Crossfade", value: prefs.crossfade == 0 ? "Off" : "\(prefs.crossfade) s")
                }
            }
            .listRowBackground(row)

            Section {
                LabeledContent("Music on this iPhone", value: "\(store.tracks.count.songs()), \(Int64(store.bytes).formatted(.byteCount(style: .file)))")
                LabeledContent("Free space", value: Disk.freeBytes.formatted(.byteCount(style: .file)))
                Button("Remove the music from this iPhone", role: .destructive) { asking = .music }.foregroundStyle(.red).disabled(store.tracks.isEmpty)
                Button("Disconnect from the computer", role: .destructive) { asking = .computer }.foregroundStyle(.red)
            } header: {
                Text("Storage")
            } footer: {
                Text("SoloQ \(Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "")")
            }
            .listRowBackground(row)
        }
        .backdrop()
        .navigationTitle("Settings")
        .sheet(isPresented: $scanning) { ScanView() }
        .confirmationDialog(
            asking == .computer ? "Disconnect and remove everything?" : "Remove the music?",
            isPresented: .init(get: { asking != nil }, set: { if !$0 { asking = nil } }), titleVisibility: .visible, presenting: asking
        ) { question in
            Button(question == .computer ? "Disconnect" : "Remove", role: .destructive) {
                sync.cancel()
                if question == .computer { store.forget() } else { store.removeMusic() }
                player.libraryChanged()
            }
        } message: { _ in
            Text("Nothing changes on your computer. You can copy the music again at any time.")
        }
    }

    private var row: some View { prefs.theme.textColor.opacity(0.07) }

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

    private func swatch(_ look: Look) -> some View {
        let chosen = prefs.look == look.id
        return Button { withAnimation(.smooth) { prefs.look = look.id } } label: {
            VStack(spacing: 6) {
                ZStack(alignment: .bottomLeading) {
                    look.backgroundColor
                    VStack(alignment: .leading, spacing: 5) {
                        Circle().fill(Color(hex: look.accent)).frame(width: 22)
                        Capsule().fill(look.textColor).frame(width: 34, height: 5)
                        Capsule().fill(look.textColor.opacity(0.4)).frame(width: 22, height: 5)
                    }
                    .padding(10)
                }
                .frame(width: 74, height: 84)
                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(chosen ? AnyShapeStyle(.tint) : AnyShapeStyle(prefs.theme.textColor.opacity(0.15)), lineWidth: chosen ? 3 : 1))
                Text(look.id).font(.caption.weight(chosen ? .bold : .regular))
            }
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }
}
