import SwiftUI

struct DownloadsView: View {
    @Environment(Store.self) private var store
    @Environment(Ui.self) private var ui

    var body: some View {
        let waiting = store.jobs.filter { !$0.finished }, finished = store.jobs.filter(\.finished)
        List {
            if !waiting.isEmpty {
                HStack {
                    Text(store.activeJobs.isEmpty ? "\(waiting.count.songs()) waiting" : "\(store.activeJobs.count.songs()) to go").font(.headline)
                    Spacer()
                    Button(store.activeJobs.isEmpty ? "Resume all" : "Pause all") { act(store.activeJobs.isEmpty ? "resume" : "pause") }
                        .buttonStyle(.plain).foregroundStyle(.tint).font(.subheadline.weight(.semibold))
                }
                .plainRow()
                Text("Keep SoloQ open or let music play until it's done. iOS stops apps that are silent in the background; SoloQ continues when you come back.")
                    .font(.footnote).quiet().plainRow(top: 0)
                ForEach(waiting) { JobRow(job: $0) }
            }
            if !finished.isEmpty {
                HStack {
                    Text("Finished").font(.title3.bold())
                    Spacer()
                    Button("Clear") { act("clear") }.buttonStyle(.plain).foregroundStyle(.tint).font(.subheadline)
                }
                .plainRow(top: 16)
                ForEach(finished.reversed()) { JobRow(job: $0) }
            }
            if store.jobs.isEmpty {
                ContentUnavailableView {
                    Label("No downloads", systemImage: "arrow.down.circle")
                } description: {
                    Text("Tap the arrow next to a song in Search, or paste a link to a whole album or playlist there.")
                } actions: {
                    Button("Find music") { ui.page = .search }
                }
                .plainRow(top: 60)
            }
        }
        .listStyle(.plain)
        .backdrop()
        .navigationTitle("Downloads")
        .navigationBarTitleDisplayMode(.inline)
    }

    private func act(_ action: String) { ui.attempt { try await store.act(action) } }
}

private struct JobRow: View {
    @Environment(Store.self) private var store
    @Environment(Player.self) private var player
    @Environment(Ui.self) private var ui
    let job: Job

    var body: some View {
        HStack(spacing: 12) {
            CoverView(id: job.trackId.flatMap { store.byId[$0]?.cover } ?? job.thumb, side: 48, radius: 7)
            VStack(alignment: .leading, spacing: 4) {
                Text(job.title).lineLimit(1)
                Text(detail).font(.subheadline).quiet().lineLimit(job.status == "failed" ? 3 : 1)
                if job.active { ProgressView(value: min(1, job.progress ?? 0)).animation(.smooth, value: job.progress) }
            }
            Spacer(minLength: 4)
            switch job.status {
            case "paused": button("play.circle", "Resume", "resume")
            case "failed": button("arrow.clockwise.circle", "Try again", "retry")
            case "duplicate": button("arrow.down.circle", "Download anyway", "force")
            case "done": Image(systemName: "checkmark.circle.fill").foregroundStyle(.tint).padding(8).accessibilityLabel("Downloaded")
            default: button("pause.circle", "Pause", "pause")
            }
            if !job.finished { button("xmark.circle", "Cancel", "cancel") }
        }
        .contentShape(Rectangle())
        .onTapGesture { if let track = job.trackId.flatMap(store.track) { player.play([track], start: track, from: "Downloads") } }
        .plainRow()
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("job-\(job.status)")
    }

    private var detail: String {
        switch job.status {
        case "queued": return "Waiting"
        case "resolving": return "Getting ready"
        case "downloading":
            let done = "\(Int((job.progress ?? 0) * 100)) %"
            return job.speed.map { "\(done) · \(Int64($0).formatted(.byteCount(style: .file)))/s" } ?? done
        case "converting": return "Saving"
        case "paused": return "Paused"
        case "failed": return job.error ?? "It didn't work."
        case "duplicate": return "You have this song already"
        default: return job.artist ?? ""
        }
    }

    private func button(_ icon: String, _ label: String, _ action: String) -> some View {
        Button { ui.attempt { try await store.act(action, on: job) } } label: { Image(systemName: icon).font(.title2).frame(width: 36, height: 44) }
            .buttonStyle(.plain).foregroundStyle(.tint).accessibilityLabel(label)
    }
}

/// On Home, while songs are on their way.
struct DownloadsBanner: View {
    @Environment(Store.self) private var store
    @Environment(Prefs.self) private var prefs

    var body: some View {
        let active = store.activeJobs
        if !active.isEmpty {
            NavigationLink(value: Ui.Place.downloads) {
                HStack(spacing: 12) {
                    ProgressView()
                    Text(active.count == 1 ? "Downloading \(active[0].title)" : "Downloading \(active.count.songs())").font(.subheadline.weight(.medium)).lineLimit(1)
                    Spacer(minLength: 0)
                    Image(systemName: "chevron.right").font(.footnote.bold()).quiet()
                }
                .padding(14)
                .background(prefs.theme.textColor.opacity(0.08), in: .rect(cornerRadius: 14 * prefs.corners, style: .continuous))
            }
            .buttonStyle(.plain)
            .padding(.horizontal, 18)
        }
    }
}
