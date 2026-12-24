import PhotosUI
import SwiftUI

/// The frame of every sheet.
private struct SheetFrame<Content: View>: View {
    @Environment(\.dismiss) private var dismiss
    let title: String
    let done: String
    var ready = true
    let action: () -> Void
    @ViewBuilder let content: Content

    var body: some View {
        NavigationStack {
            List { content }
                .backdrop()
                .navigationTitle(title)
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                    ToolbarItem(placement: .confirmationAction) {
                        Button(done) { action(); dismiss() }.disabled(!ready).accessibilityIdentifier("sheet-done")
                    }
                }
        }
    }
}

private extension String {
    var trimmed: String { trimmingCharacters(in: .whitespacesAndNewlines) }
}

struct AddSheet: View {
    @Environment(Store.self) private var store
    @Environment(Ui.self) private var ui
    @Environment(Prefs.self) private var prefs
    @Environment(\.dismiss) private var dismiss
    let tracks: [Track]

    var body: some View {
        NavigationStack {
            List {
                Button { ui.sheet = .newPlaylist(tracks) } label: { Label("New playlist", systemImage: "plus").font(.headline).padding(.vertical, 6) }
                    .foregroundStyle(.tint).listRowBackground(Color.clear)
                ForEach(store.playlists) { playlist in
                    Button {
                        ui.add(tracks, to: playlist)
                        dismiss()
                    } label: {
                        HStack(spacing: 14) {
                            PlaylistCover(playlist: playlist, side: 48, radius: 7)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(playlist.name).lineLimit(1)
                                Text(playlist.trackIds.count.songs()).font(.subheadline).quiet()
                            }
                            Spacer()
                            if tracks.allSatisfy({ playlist.trackIds.contains($0.id) }) { Image(systemName: "checkmark").foregroundStyle(.tint) }
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain).listRowBackground(Color.clear)
                }
            }
            .listStyle(.plain)
            .backdrop()
            .navigationTitle(tracks.count == 1 ? "Add to playlist" : "Add \(tracks.count.songs())")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
        .presentationDetents([.medium, .large])
    }
}

struct NewPlaylistSheet: View {
    @Environment(Store.self) private var store
    @Environment(Ui.self) private var ui
    @Environment(Prefs.self) private var prefs
    @State private var name = ""
    @FocusState private var typing: Bool
    let tracks: [Track]

    var body: some View {
        SheetFrame(title: "New playlist", done: "Create", ready: !name.trimmed.isEmpty) {
            let name = self.name.trimmed
            ui.attempt {
                let playlist = try await store.createPlaylist(name, tracks.filter { !$0.online }.map(\.id))
                let songs = tracks.filter(\.online)
                if songs.isEmpty { ui.say("Created \(name)") } else { ui.add(songs, to: playlist) }
            }
        } content: {
            TextField("Name", text: $name).font(.title3).focused($typing).accessibilityIdentifier("playlist-name")
                .listRowBackground(prefs.theme.textColor.opacity(0.07))
        }
        .presentationDetents([.medium])
        .onAppear { typing = true }
    }
}

/// Title, artists and album of a song. They are also written into its file.
struct EditSheet: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Ui.self) private var ui
    @Environment(Prefs.self) private var prefs
    @State private var title = ""
    @State private var artists = ""
    @State private var album = ""
    let track: Track

    private var names: [String] { artists.split(separator: ",").map { String($0).trimmed }.filter { !$0.isEmpty } }

    var body: some View {
        SheetFrame(title: "Edit details", done: "Save", ready: !title.trimmed.isEmpty && !names.isEmpty) {
            let title = self.title.trimmed, names = self.names, album = self.album.trimmed
            ui.attempt {
                defer { player.refresh(track.id) }
                try await store.edit(track.id, title: title, artists: names, album: album.isEmpty ? nil : album)
            }
        } content: {
            Section("Title") { TextField("Title", text: $title) }.listRowBackground(row)
            Section { TextField("Artists", text: $artists) } header: { Text("Artists") } footer: { Text("Separate several artists with commas.") }.listRowBackground(row)
            Section("Album") { TextField("None", text: $album) }.listRowBackground(row)
        }
        .onAppear {
            let names = track.artistIds.compactMap { store.artist($0)?.name }
            (title, artists, album) = (track.title, names.isEmpty ? track.artist : names.joined(separator: ", "), store.album(track.albumId)?.title ?? "")
        }
    }

    private var row: some View { prefs.theme.textColor.opacity(0.07) }
}

/// Name, cover and order of a playlist.
struct ArrangeSheet: View {
    @Environment(Store.self) private var store
    @Environment(Ui.self) private var ui
    @Environment(Prefs.self) private var prefs
    @State private var name = ""
    @State private var tracks: [Track] = []
    @State private var gone: [Int] = []
    @State private var picked: PhotosPickerItem?
    @State private var picture: Data?
    @State private var plain = false
    let playlist: Playlist

    var body: some View {
        SheetFrame(title: "Edit playlist", done: "Save", ready: !name.trimmed.isEmpty, action: save) {
            Section {
                HStack(spacing: 16) {
                    PhotosPicker(selection: $picked, matching: .images) {
                        cover.overlay(alignment: .bottomTrailing) {
                            Image(systemName: "camera.fill").font(.caption).padding(7).background(.ultraThickMaterial, in: .circle).padding(5)
                        }
                    }
                    .buttonStyle(.plain).accessibilityLabel("Choose a cover")
                    VStack(alignment: .leading, spacing: 10) {
                        TextField("Name", text: $name).font(.title3.bold())
                        if picture != nil || (playlist.cover != nil && !plain) {
                            Button("Use the covers of the songs") { (picture, picked, plain) = (nil, nil, true) }.font(.subheadline).buttonStyle(.plain).foregroundStyle(.tint)
                        }
                    }
                }
            }
            .listRowBackground(prefs.theme.textColor.opacity(0.07))
            Section("Songs") {
                ForEach(tracks) { track in
                    HStack(spacing: 12) {
                        CoverView(id: track.cover, color: track.color, side: 40, radius: 6)
                        VStack(alignment: .leading, spacing: 1) {
                            Text(track.title).lineLimit(1)
                            Text(track.artist).font(.caption).quiet().lineLimit(1)
                        }
                    }
                }
                .onMove { tracks.move(fromOffsets: $0, toOffset: $1) }
                .onDelete { offsets in
                    gone += offsets.map { tracks[$0].id }
                    tracks.remove(atOffsets: offsets)
                }
            }
            .listRowBackground(Color.clear)
        }
        .environment(\.editMode, .constant(.active))
        .onAppear { if name.isEmpty { (name, tracks) = (playlist.name, store.tracks(of: playlist)) } }
        .task(id: picked) { if let data = try? await picked?.loadTransferable(type: Data.self) { picture = data } }
    }

    @ViewBuilder
    private var cover: some View {
        if let image = picture.flatMap({ UIImage(data: $0) }) {
            Image(uiImage: image).resizable().scaledToFill().frame(width: 92, height: 92).clipShape(RoundedRectangle(cornerRadius: 12 * prefs.corners, style: .continuous))
        } else {
            PlaylistCover(playlist: plain ? Playlist(id: playlist.id, name: playlist.name, trackIds: playlist.trackIds) : playlist, side: 92, radius: 12)
        }
    }

    private func save() {
        let name = self.name.trimmed, order = tracks.map(\.id), gone = self.gone, picture = self.picture.flatMap(jpeg), plain = self.plain
        ui.attempt {
            if name != playlist.name { try await store.rename(playlist, name) }
            if !gone.isEmpty { try await store.remove(gone, from: playlist) }
            if order != store.tracks(of: playlist).map(\.id).filter({ !gone.contains($0) }) { try await store.arrange(playlist, order) }
            if let picture { try await store.setCover(playlist, picture) } else if plain, playlist.cover != nil { try await store.setCover(playlist, nil) }
        }
    }

    /// Photos can be large and in a format only Apple reads.
    private func jpeg(_ data: Data) -> Data? {
        guard let image = UIImage(data: data) else { return nil }
        let scale = min(1, 1200 / max(image.size.width, image.size.height))
        let size = CGSize(width: image.size.width * scale, height: image.size.height * scale)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(size: size, format: format).jpegData(withCompressionQuality: 0.9) { _ in image.draw(in: CGRect(origin: .zero, size: size)) }
    }
}
