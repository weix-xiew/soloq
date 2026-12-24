import AVFoundation
import MediaPlayer
import Observation
import UIKit

/// Plays the queue, also with the screen locked, and answers the lock screen and headphones.
@MainActor @Observable
final class Player: NSObject {
    enum Repeating: String, Codable, CaseIterable { case off, all, one }

    private struct Saved: Codable {
        var queue = PlayQueue()
        var repeating = Repeating.off
        var context = ""
        var position = 0.0
        var online: [OnlineTrack]? // songs from YouTube in the queue
        var onlineIds: [Int]?
    }

    private(set) var queue = PlayQueue()
    private(set) var playing = false
    /// The sound is still on its way from YouTube.
    private(set) var waiting = false
    private(set) var repeating = Repeating.off
    /// What is being played from, for example a playlist's name.
    private(set) var context = ""
    private(set) var sleepAt: Date?
    private(set) var sleepAfterSong = false
    var problem: String?

    private let store: Store
    private let prefs: Prefs
    @ObservationIgnored private var audio: AVAudioPlayer?
    @ObservationIgnored private var fading: AVAudioPlayer?
    @ObservationIgnored private var timer: Timer?
    @ObservationIgnored private var heard = 0.0
    @ObservationIgnored private var counted = false
    @ObservationIgnored private var interrupted = false
    @ObservationIgnored private var startAt = 0.0
    @ObservationIgnored private var loading: Task<Void, Never>?
    @ObservationIgnored private var ahead: Int?
    @ObservationIgnored private var clock = Clock()
    @ObservationIgnored private(set) var spectrum: Spectrum?

    init(_ store: Store, _ prefs: Prefs) {
        (self.store, self.prefs) = (store, prefs)
        super.init()
        if let data = try? Data(contentsOf: Disk.player), let saved = try? JSONDecoder().decode(Saved.self, from: data) {
            (queue, repeating, context, startAt) = (saved.queue, saved.repeating, saved.context, saved.position)
            store.restore(saved.online ?? [], ids: saved.onlineIds ?? [])
        }
        listenToSystem()
        prepare()
    }

    var current: Track? { queue.current.flatMap { store.track($0.track) } }
    var shuffled: Bool { queue.shuffled }
    var upcoming: [PlayQueue.Entry] { queue.upcoming.filter { store.playable($0.track) } }
    var duration: Double { audio?.duration ?? current?.duration ?? 0 }
    var entry: UUID? { queue.current?.uid }
    var position: Double { audio?.currentTime ?? startAt }

    /// The position that is heard right now, running evenly. For everything that moves with the music.
    var moment: Double {
        guard let audio, playing else { return position }
        return max(0, clock.read(audio.currentTime) - AVAudioSession.sharedInstance().outputLatency)
    }

    // MARK: - What the user does

    func play(_ tracks: [Track], start: Track? = nil, shuffle: Bool = false, from context: String) {
        let ids = tracks.map(\.id).filter(store.playable)
        guard !ids.isEmpty else { return }
        let at = start.flatMap { ids.firstIndex(of: $0.id) } ?? (shuffle ? Int.random(in: ids.indices) : 0)
        queue = PlayQueue(ids, start: at, shuffled: shuffle || (start != nil && shuffled), after: queue)
        self.context = context
        load(play: true)
    }

    func toggle() { playing ? pause() : resume() }

    func resume() {
        if audio == nil {
            if waiting { playing = true; tell() } else { load(play: true, at: startAt) }
            return
        }
        begin()
    }

    func pause() {
        endFade()
        audio?.pause()
        playing = false
        stopTimer()
        tell()
        save()
    }

    func next() {
        if queue.advance(wrap: repeating != .off, playable: store.playable) { load(play: true) } else { stopAtEnd() }
    }

    func previous() {
        if position > 3 || !queue.goBack(playable: store.playable) { seek(0) } else { load(play: playing) }
    }

    func seek(_ seconds: Double) {
        let to = min(max(0, seconds), max(0, duration - 0.3))
        endFade()
        audio?.currentTime = to
        startAt = to
        clock.reset()
        tell()
    }

    func jump(to entry: PlayQueue.Entry) {
        queue.jump(to: entry.uid)
        load(play: true)
    }

    func toggleShuffle() {
        if shuffled { queue.unshuffle() } else { queue.shuffle() }
        save()
    }

    func cycleRepeat() {
        let all = Repeating.allCases
        repeating = all[(all.firstIndex(of: repeating)! + 1) % all.count]
        save()
    }

    func playNext(_ tracks: [Track]) { change { $0.playNext(tracks.map(\.id)) } }
    func add(_ tracks: [Track]) { change { $0.add(tracks.map(\.id)) } }
    func remove(_ entries: [PlayQueue.Entry]) { change { $0.remove(Set(entries.map(\.uid))) } }
    func clearUpcoming() { change { $0.clearUpcoming() } }

    /// Offsets are those of `upcoming`, which leaves out songs that aren't on the phone.
    func move(_ from: IndexSet, to: Int) {
        let shown = upcoming, all = queue.upcoming
        let place = { (at: Int) in at < shown.count ? all.firstIndex { $0.uid == shown[at].uid } ?? all.count : all.count }
        change { $0.move(IndexSet(from.map(place)), to: place(to)) }
    }

    private func change(_ work: (inout PlayQueue) -> Void) {
        let idle = queue.current == nil
        work(&queue)
        if idle, queue.current != nil { load(play: true) }
        save()
    }

    func sleep(after minutes: Int?) {
        sleepAfterSong = false
        sleepAt = minutes.map { Date.now + Double($0) * 60 }
    }

    func sleepAtEndOfSong() {
        sleepAt = nil
        sleepAfterSong = true
    }

    // MARK: - Sound

    private func prepare() {
        // One from YouTube is only fetched when it is played: opening the app asks nobody for anything.
        guard let current, store.file(current) != nil else { return }
        load(play: false, at: startAt)
    }

    private func load(play: Bool, at: Double = 0, fade: Double = 0) {
        endFade()
        loading?.cancel()
        (loading, waiting, ahead) = (nil, false, nil)
        let old = audio
        audio = nil
        spectrum = nil
        startAt = at
        (heard, counted) = (0, false)
        clock.reset()
        guard let current else { playing = false; old?.stop(); return }
        guard let file = store.file(current) else {
            old?.stop()
            playing = play
            stopTimer()
            if play { fetch(current, at) }
            tell()
            save()
            return
        }
        do {
            let new = try AVAudioPlayer(contentsOf: file)
            new.delegate = self
            new.prepareToPlay()
            if at > 0, at < new.duration { new.currentTime = at }
            audio = new
            spectrum = Spectrum(file)
            if play {
                if fade > 0, let old, old.isPlaying {
                    new.volume = 0
                    fading = old
                    begin()
                    new.setVolume(1, fadeDuration: fade)
                    old.setVolume(0, fadeDuration: fade)
                } else {
                    old?.stop()
                    begin()
                }
            } else {
                old?.stop()
                playing = false
                stopTimer()
            }
        } catch {
            old?.stop()
            playing = false
            stopTimer()
            problem = "“\(current.title)” can't be played. Delete it and download it again."
        }
        tell()
        save()
    }

    /// The whole song is fetched before it starts, which takes a second or two.
    private func fetch(_ track: Track, _ at: Double) {
        waiting = true
        let more = UIApplication.shared.beginBackgroundTask()
        loading = Task {
            defer { UIApplication.shared.endBackgroundTask(more) }
            do {
                _ = try await store.fetch(track)
                guard !Task.isCancelled else { return }
                load(play: playing, at: at)
            } catch {
                guard !Task.isCancelled else { return }
                (waiting, playing, loading) = (false, false, nil)
                problem = "“\(track.title)” can't be played. \(error.localizedDescription)"
                tell()
            }
        }
        Task { await store.findColor(track) }
    }

    /// The next song from YouTube is fetched while this one plays, so that it follows without a gap.
    private func lookAhead() {
        guard let id = queue.following(playable: store.playable), id != ahead, let next = store.track(id) else { return }
        ahead = id
        guard store.file(next) == nil else { return }
        Task {
            _ = try? await store.fetch(next)
            await store.findColor(next)
        }
    }

    /// The file of this song has changed.
    func refresh(_ id: Int) {
        if current?.id == id, audio != nil { load(play: playing, at: position) }
    }

    private func begin() {
        do {
            try AVAudioSession.sharedInstance().setCategory(.playback)
            try AVAudioSession.sharedInstance().setActive(true)
        } catch {
            problem = "Another app is using the sound. Try again when it has finished."
            playing = false
            return
        }
        playing = audio?.play() == true
        interrupted = false
        clock.reset()
        startTimer()
        tell()
    }

    private func endFade() {
        fading?.stop()
        fading = nil
        audio?.volume = 1
    }

    private func startTimer() {
        guard timer == nil else { return }
        let timer = Timer(timeInterval: 0.25, repeats: true) { [weak self] _ in MainActor.assumeIsolated { self?.tick() } }
        RunLoop.main.add(timer, forMode: .common) // also while a finger is scrolling
        self.timer = timer
    }

    private func stopTimer() {
        timer?.invalidate()
        timer = nil
    }

    private func tick() {
        guard playing, let audio, let current else { return }
        heard += 0.25
        if heard >= 3 { lookAhead() }
        if !counted, heard >= min(30, audio.duration / 2) {
            counted = true
            store.played(current.id)
        }
        if let sleepAt, sleepAt <= .now {
            sleep(after: nil)
            pause()
            return
        }
        let fade = Double(prefs.crossfade), left = audio.duration - audio.currentTime
        if fade > 0, left <= fade, left > 0.5, audio.duration > fade * 3, repeating != .one, !sleepAfterSong, fading == nil,
           let next = queue.following(playable: store.playable).flatMap(store.track), store.file(next) != nil, queue.advance(playable: store.playable) {
            load(play: true, fade: left)
        }
    }

    private func finished(_ which: ObjectIdentifier) {
        if let fading, ObjectIdentifier(fading) == which { self.fading = nil; return }
        guard let audio, ObjectIdentifier(audio) == which else { return }
        if sleepAfterSong {
            sleepAfterSong = false
            if queue.advance(wrap: repeating != .off, playable: store.playable) { load(play: false) } else { stopAtEnd() }
        } else if repeating == .one {
            load(play: true)
        } else {
            next()
        }
    }

    /// The queue is over: back to its first song, paused.
    private func stopAtEnd() {
        _ = queue.rewind(playable: store.playable)
        load(play: false)
    }

    /// Songs were removed or arrived; the current one may be gone.
    func libraryChanged() {
        guard let entry = queue.current else { return }
        if !store.playable(entry.track) {
            endFade()
            loading?.cancel()
            (loading, waiting) = (nil, false)
            audio?.stop()
            audio = nil
            spectrum = nil
            playing = false
            stopTimer()
            queue = PlayQueue()
            tell()
            save()
        } else if audio == nil, !waiting {
            prepare()
        }
    }

    func save() {
        let ids = queue.entries.map(\.track).filter { $0 < 0 && store.song($0) != nil }.unique(.max)
        let saved = Saved(
            queue: queue, repeating: repeating, context: context, position: position, online: ids.compactMap(store.song), onlineIds: ids
        )
        try? JSONEncoder().encode(saved).write(to: Disk.player, options: .atomic)
    }

    // MARK: - Lock screen, headphones, calls

    private func listenToSystem() {
        let center = MPRemoteCommandCenter.shared()
        func on(_ command: MPRemoteCommand, _ action: @escaping @MainActor (Player, MPRemoteCommandEvent) -> Void) {
            command.addTarget { [weak self] event in
                MainActor.assumeIsolated {
                    guard let self, self.current != nil else { return .noActionableNowPlayingItem }
                    action(self, event)
                    return .success
                }
            }
        }
        on(center.playCommand) { player, _ in player.resume() }
        on(center.pauseCommand) { player, _ in player.pause() }
        on(center.togglePlayPauseCommand) { player, _ in player.toggle() }
        on(center.nextTrackCommand) { player, _ in player.next() }
        on(center.previousTrackCommand) { player, _ in player.previous() }
        on(center.changePlaybackPositionCommand) { player, event in
            if let event = event as? MPChangePlaybackPositionCommandEvent { player.seek(event.positionTime) }
        }

        let notes = NotificationCenter.default
        notes.addObserver(forName: AVAudioSession.interruptionNotification, object: nil, queue: .main) { [weak self] note in
            let type = (note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt).flatMap(AVAudioSession.InterruptionType.init)
            let options = AVAudioSession.InterruptionOptions(rawValue: note.userInfo?[AVAudioSessionInterruptionOptionKey] as? UInt ?? 0)
            MainActor.assumeIsolated {
                guard let self else { return }
                if type == .began {
                    let was = self.playing
                    self.pause()
                    self.interrupted = was
                } else if type == .ended, self.interrupted, options.contains(.shouldResume) {
                    self.resume()
                }
            }
        }
        notes.addObserver(forName: AVAudioSession.routeChangeNotification, object: nil, queue: .main) { [weak self] note in
            let reason = (note.userInfo?[AVAudioSessionRouteChangeReasonKey] as? UInt).flatMap(AVAudioSession.RouteChangeReason.init)
            MainActor.assumeIsolated {
                self?.clock.reset()
                if reason == .oldDeviceUnavailable, self?.playing == true { self?.pause() } // headphones pulled out
            }
        }
        notes.addObserver(forName: AVAudioSession.mediaServicesWereResetNotification, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated {
                guard let self else { return }
                self.load(play: false, at: self.position)
            }
        }
    }

    private func tell() {
        let center = MPNowPlayingInfoCenter.default()
        guard let current else { center.nowPlayingInfo = nil; return }
        var info: [String: Any] = [
            MPMediaItemPropertyTitle: current.title,
            MPMediaItemPropertyArtist: current.artist,
            MPMediaItemPropertyPlaybackDuration: duration,
            MPNowPlayingInfoPropertyElapsedPlaybackTime: position,
            MPNowPlayingInfoPropertyPlaybackRate: playing && !waiting ? 1.0 : 0.0,
        ]
        if let album = store.album(current.albumId) { info[MPMediaItemPropertyAlbumTitle] = album.title }
        if let cover = current.cover {
            if let image = CoverCache.known(cover, 720) ?? (current.online ? nil : UIImage(contentsOfFile: Disk.cover(cover).path)) {
                info[MPMediaItemPropertyArtwork] = Player.artwork(image)
            } else if current.online {
                Task { if await CoverCache.load(cover, 720) != nil, self.current?.cover == cover { tell() } }
            }
        }
        center.nowPlayingInfo = info
        center.playbackState = playing ? .playing : .paused
    }

    /// Apart from the class, because the system asks for the picture on a thread of its own.
    private nonisolated static func artwork(_ image: UIImage) -> MPMediaItemArtwork {
        MPMediaItemArtwork(boundsSize: image.size) { _ in image }
    }
}

extension Player: AVAudioPlayerDelegate {
    nonisolated func audioPlayerDidFinishPlaying(_ player: AVAudioPlayer, successfully flag: Bool) {
        let which = ObjectIdentifier(player)
        Task { @MainActor in self.finished(which) }
    }
}

/// The position of the sound jumps in small steps. This runs evenly between them.
private struct Clock {
    private var anchor: (position: Double, at: Double)?

    mutating func reset() { anchor = nil }

    mutating func read(_ position: Double) -> Double {
        let now = CACurrentMediaTime()
        if let anchor {
            let expected = anchor.position + now - anchor.at
            let off = position - expected
            if abs(off) < 0.12 {
                self.anchor = (expected + off * 0.02, now) // drifts towards the truth unnoticed
                return expected
            }
        }
        anchor = (position, now)
        return position
    }
}
