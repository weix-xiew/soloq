import SwiftUI

/// Everything about how the app looks.
struct LookView: View {
    @Environment(Prefs.self) private var prefs
    @Environment(Ui.self) private var ui
    @State private var editing: Look?

    var body: some View {
        @Bindable var prefs = prefs
        List {
            Section {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 78), spacing: 12)], spacing: 14) {
                    ForEach(prefs.looks) { look in
                        swatch(look).contextMenu {
                            Button { editing = look } label: { Label("Edit", systemImage: "pencil") }
                            Button(role: .destructive) { remove(look) } label: { Label("Delete", systemImage: "trash") }
                        }
                    }
                    ForEach(Look.all) { swatch($0) }
                    Button { editing = fresh } label: {
                        VStack(spacing: 6) {
                            Image(systemName: "plus").font(.title2).frame(width: 74, height: 84)
                                .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(style: .init(lineWidth: 1.5, dash: [5])).opacity(0.5))
                            Text("Your own").font(.caption)
                        }
                    }
                    .buttonStyle(.plain).accessibilityIdentifier("own-look")
                }
                .padding(.vertical, 6)
                if prefs.looks.contains(where: { $0.id == prefs.look }) {
                    Button("Edit “\(prefs.look)”") { editing = prefs.theme }.foregroundStyle(.tint)
                }
            }
            .listRowBackground(row)

            Section("Colours") {
                Toggle("Colours from the cover", isOn: $prefs.coverAccent)
                Picker("Behind the pages", selection: $prefs.behind) { ForEach(Prefs.Behind.allCases) { Text($0.rawValue).tag($0) } }
                if prefs.behind != .plain { slider("Strength", $prefs.glow, 0.2...1.6) }
            }
            .listRowBackground(row)

            Section("Shapes and text") {
                Picker("Font", selection: $prefs.font) { ForEach(Prefs.Font.allCases) { Text($0.rawValue).tag($0) } }
                slider("Round corners", $prefs.corners, 0...2)
            }
            .listRowBackground(row)

            Section("Page of the song") {
                Toggle("Cover behind the page", isOn: $prefs.coverBackground)
                Toggle("Round cover", isOn: $prefs.round)
                Toggle("Spin the cover", isOn: $prefs.spin).disabled(!prefs.round)
                if prefs.round, prefs.spin {
                    LabeledContent("One turn, \(Int(prefs.turn)) s") { Slider(value: $prefs.turn, in: 4...60, step: 1).frame(maxWidth: 170) }
                }
                Toggle("Rays move with the music", isOn: $prefs.rays)
                if prefs.rays { slider("Length of the rays", $prefs.beams, 0.4...2) }
            }
            .listRowBackground(row)

            Section("Lyrics") {
                Toggle("Open songs with lyrics", isOn: $prefs.openLyrics)
                Picker("Size", selection: $prefs.lyricsSize) { ForEach(Prefs.LyricsSize.allCases) { Text($0.rawValue).tag($0) } }
                Toggle("In the middle", isOn: $prefs.centredLyrics)
                Toggle("Blur the other lines", isOn: $prefs.blurLyrics)
                Toggle("Words glow while they are sung", isOn: $prefs.glowingWords)
            }
            .listRowBackground(row)

            Section("Home") {
                Picker("Open the app on", selection: $prefs.startPage) { ForEach(Ui.Page.allCases.filter { $0 != .settings }, id: \.rawValue) { Text($0.rawValue).tag($0.rawValue) } }
                ForEach(Prefs.Shelf.allCases) { shelf in
                    Toggle(shelf.rawValue, isOn: .init(get: { prefs.shows(shelf) }, set: { shown in
                        if shown { prefs.hiddenShelves.remove(shelf.rawValue) } else { prefs.hiddenShelves.insert(shelf.rawValue) }
                    }))
                }
            }
            .listRowBackground(row)

            Section { Button("Back to the standard look") { withAnimation(.smooth) { prefs.reset() } }.foregroundStyle(.tint) } footer: { Text("Your own looks stay.") }
                .listRowBackground(row)
        }
        .backdrop()
        .navigationTitle("Look")
        .navigationBarTitleDisplayMode(.inline)
        .sheet(item: $editing) { look in LookEditor(look: look, before: look.id) }
    }

    private var row: some View { prefs.theme.textColor.opacity(0.07) }

    /// A copy of the current look under a new name.
    private var fresh: Look {
        var look = prefs.theme, number = 1
        repeat { look.id = number == 1 ? "My look" : "My look \(number)"; number += 1 } while prefs.looks.contains(where: { $0.id == look.id })
        return look
    }

    private func remove(_ look: Look) {
        prefs.looks.removeAll { $0.id == look.id }
        if prefs.look == look.id { prefs.look = Look.all[0].id }
    }

    private func slider(_ title: String, _ value: Binding<Double>, _ range: ClosedRange<Double>) -> some View {
        LabeledContent(title) { Slider(value: value, in: range).frame(maxWidth: 170).accessibilityLabel(title) }
    }

    private func swatch(_ look: Look) -> some View {
        let chosen = prefs.look == look.id
        return Button { withAnimation(.smooth) { prefs.look = look.id } } label: {
            VStack(spacing: 6) {
                LookSample(look: look)
                    .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(chosen ? AnyShapeStyle(.tint) : AnyShapeStyle(prefs.theme.textColor.opacity(0.15)), lineWidth: chosen ? 3 : 1))
                Text(look.id).font(.caption.weight(chosen ? .bold : .regular)).lineLimit(1)
            }
        }
        .buttonStyle(.plain)
        .accessibilityLabel(look.id)
        .accessibilityAddTraits(chosen ? .isSelected : [])
    }
}

private struct LookSample: View {
    let look: Look

    var body: some View {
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
    }
}

/// Mixes the three colours of an own look. The app shows them at once.
private struct LookEditor: View {
    @Environment(Prefs.self) private var prefs
    @Environment(\.dismiss) private var dismiss
    @State var look: Look
    let before: String

    var body: some View {
        NavigationStack {
            List {
                Section {
                    HStack { Spacer(); LookSample(look: look).scaleEffect(1.5).padding(.vertical, 32); Spacer() }
                    TextField("Name", text: $look.id)
                }
                .listRowBackground(row)
                Section {
                    ColorPicker("Background", selection: colour(\.background), supportsOpacity: false)
                    ColorPicker("Accent", selection: colour(\.accent), supportsOpacity: false)
                    ColorPicker("Text", selection: colour(\.text), supportsOpacity: false)
                } footer: {
                    if abs(Look.brightness(look.background) - Look.brightness(look.text)) < 0.4 {
                        Text("The text will be hard to read on this background.").foregroundStyle(.orange)
                    }
                }
                .listRowBackground(row)
            }
            .backdrop()
            .navigationTitle("Your own look")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Save", action: save).disabled(look.id.trimmingCharacters(in: .whitespaces).isEmpty) }
            }
        }
        .foregroundStyle(prefs.theme.textColor)
    }

    private var row: some View { prefs.theme.textColor.opacity(0.07) }

    private func colour(_ part: WritableKeyPath<Look, String>) -> Binding<Color> {
        Binding { Color(hex: look[keyPath: part]) } set: { look[keyPath: part] = $0.hex }
    }

    private func save() {
        look.light = Look.brightness(look.background) > 0.55
        let taken = { (name: String) in (Look.all + prefs.looks).contains { $0.id == name && name != before } }
        while taken(look.id) || Look.all.contains(where: { $0.id == look.id }) { look.id += " 2" }
        withAnimation(.smooth) {
            if let at = prefs.looks.firstIndex(where: { $0.id == before }) { prefs.looks[at] = look } else { prefs.looks.insert(look, at: 0) }
            prefs.look = look.id
        }
        dismiss()
    }
}
