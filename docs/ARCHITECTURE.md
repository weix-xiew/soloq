# SoloQ architecture

SoloQ is a Windows desktop app: a Python backend (Starlette on 127.0.0.1, any free port, last time's first), SQLite, and a
compiled Svelte 5 UI shown in the system WebView2 through pywebview. No Electron, no telemetry, no accounts.

```
soloq/
  core/      paths, text normalisation, event hub            (no I/O policy, no web)
  data/      SQLite: db, settings, library, playlists, history
  services/  YouTube Music, yt-dlp downloads, FFmpeg, covers, tags, recommendations, updater
  api/       HTTP routes, session security, SSE
  desktop/   window, tray, taskbar buttons, single instance
  container.py  builds and wires everything
web/src/
  lib/         state and logic (no markup)
  components/  reusable UI
  views/       one file per screen
```

Rules
- Layers only depend downwards: api/desktop -> services -> data -> core.
- No fake data, no placeholder buttons. Everything visible works.
- Only standard yt-dlp behaviour: no cookies, no PO-token tricks, no DRM, no bypassing of bot checks. When YouTube
  refuses, tell the user in plain English.
- UI language is English, sentence case. Errors say what happened and what to do.

## Services (Python)

`OnlineError(code, message)` in `services/errors.py`, code is `offline | youtube | not_found | invalid`.
`message` is ready to show to the user.

```python
# services/ytmusic.py - ytmusicapi, client created lazily, thread-safe, 10 min in-memory TTL cache on reads
class YouTubeMusic:
    search(q, type="all") -> dict      # {"songs":[OnlineTrack],"artists":[..],"albums":[..],"playlists":[..]}
                                       # "all" = the four filtered searches in parallel (mixed search loses artists)
    suggest(q) -> list[str]
    artist(id) -> dict;  album(id) -> dict;  playlist(id) -> dict     # shapes below
    track(video_id) -> dict            # OnlineTrack with the best metadata available, see "Metadata"
    radio(video_id, limit=25) -> list[OnlineTrack]
    artist_image(artist_id) -> str | None      # square image URL

# services/links.py
parse(text) -> Link | None             # youtube.com, m., music., youtu.be, youtube-nocookie.com; shorts, live, embed, bare watch?v=
resolve(yt, text) -> dict              # shape of /api/yt/resolve

# services/covers.py
class Covers(folder):
    save(data: bytes) -> tuple[str, str | None]   # id = sha1[:16]; writes <id>.jpg (720 px) and <id>_s.jpg (160 px),
                                                  # centre-cropped to a square; returns (id, "#rrggbb" vivid dominant colour or None if grey)
    download(urls: list[str]) -> tuple[str, str | None] | None   # first URL that works
    path(id, small=False) -> Path | None
    prune(used: set[str]) -> int

    color(url) -> str | None            # vivid colour of an online cover; nothing is written to disk

# services/streams.py - playing online songs without saving them
class Streams:
    prepare(video_id)                   # look the audio up now; raises OnlineError with the reason when it can't be played
    read(video_id, start, end=None) -> Piece(data, start, total, media_type)     # at most 1 MB; a refused address is renewed once

# services/ffmpeg.py
find() -> Path | None                  # SOLOQ_FFMPEG, <bundle>/bin, PATH, winget package folder; cached
to_mp3(source, target, quality, duration, on_progress, should_stop) -> None    # quality: 320|256|192|128 (CBR) or v0
                                       # keeps the source sample rate, no console window, killable

# services/tags.py
write(path, *, title, artists, album, track_no, year, video_id, cover: bytes | None)      # ID3v2.3

# services/downloader.py
class Downloader:
    start(); stop()
    enqueue(tracks, playlist_id=None, force=False) -> {"queued": int, "duplicates": [{"videoId","trackId","reason"}]}
    snapshot() -> {"paused": bool, "jobs": [Job]}         # newest first is NOT applied: order = queue order
    pause(id); resume(id); cancel(id); retry(id); force(id)
    pause_all(); resume_all(); clear_finished()
    wake()                              # call after `parallel_downloads` changed

# services/recommend.py
class Recommendations:
    get() -> {"tracks":[OnlineTrack], "basedOn":[str], "updated": int | None}   # cached at once; refreshes in the
                                       # background when older than 12 h or when seeds changed, then publishes `recommendations`
# services/maintenance.py
class Maintenance:
    check_files()                       # background: mark/unmark missing tracks, publish `library`
    move_library(target: str)           # background: move files, then switch `music_dir`; publishes `library.move`
    delete_tracks(ids)                  # DB rows + files (retry while a file is still open), publishes `library.removed`
# services/updater.py - newer yt-dlp without reinstalling the app
activate(engine_dir)                    # called before yt_dlp is ever imported
class Updater: status() -> {"current": str, "latest": str | None, "restartNeeded": bool};  update() -> same
```

`services/app_update.py` finds, checks (SHA-256) and unpacks new versions of SoloQ from GitHub releases to `<data>/update`;
`desktop/install.py` puts them in place. `services/tools.py` fetches FFmpeg from the PyPI wheel of `imageio-ffmpeg`.
`Recommendations.for_playlist(id, more=False)` asks the radios of a few songs of the playlist and keeps the answer for a day.

### Metadata
`track(video_id)`: `get_watch_playlist` gives title/artists/album/cover for music. For a music video use its audio
`counterpart` for album and square cover when offered. For any other upload, split "Artist - Title" with
`core.text`, then look for the same song in YouTube Music (`song_key` must match) to fill in album and cover;
otherwise keep the video's own thumbnail and channel name. Never invent an album.
Album tracks sometimes link to the music video: when `videoType` is OMV and `creditsBrowseId` is
`"MPTC" + 11 characters`, those characters are the audio version's id. Prefer them.
Image URLs on googleusercontent/ggpht accept a size suffix: `...=w544-h544-p-l90-rj`.

### Download job
States: `queued -> resolving -> downloading -> converting -> done`, plus `paused`, `failed`, `duplicate`.
Cancelling deletes the job and its temp files. Pausing keeps the `.part` file and resuming continues it.
The queue survives a restart (active jobs go back to `queued`, paused ones stay paused).
Temporary network errors are retried twice with a short wait before `failed`.
Files: `<music_dir>/<Artist>/<Title>.mp3`, ` (2)` when the name is taken.
Duplicates: same video id = "same"; same song key and duration within 4 s = "similar"; checked when queued, against
jobs already in the queue, and again after metadata is resolved. `force=True` skips only the "similar" check.
Duplicates of an imported playlist are put in the playlist right away, at their original position.

## HTTP API
JSON in and out. Errors: `{"error": code, "message": text}` with 4xx/5xx. Codes: `offline` (503), `youtube` (502),
`not_found` (404), `invalid` (400), `rights_required` (409), `internal` (500).
Session: the window opens `/?k=<token>`, which sets an HttpOnly SameSite=Strict cookie and redirects to `/`.
Every `/api`, `/media` and `/covers` request needs the cookie and a `Host` of 127.0.0.1:<port>; otherwise 403 `invalid`.
An upload that is too large gets 413. `/media` answers open-ended ranges in 2 MB pieces.

Track   `{id, videoId, title, artist, artistIds, albumId, trackNo, duration, size, quality, cover, color, added, liked, plays, lastPlayed, missing}`
Album   `{id, title, artist, year, cover, color, ytId}` · Artist `{id, name, image, ytId}`
Playlist `{id, name, cover, color, sourceId, created, trackIds, addedAt}`
OnlineTrack `{videoId, title, artists:[{name,id}], album:{name,id}|null, duration, thumb, available, explicit, year, trackNo}`
OnlineAlbum `{id, title, artists:[{name,id}], year, type, thumb}` · OnlineArtist `{id, name, thumb, subtitle}`
OnlinePlaylist `{id, title, author, count, thumb}`
Job `{id, videoId, title, artist, album, thumb, duration, status, progress, speed, eta, error, trackId, created}` (progress 0..1)

| Method and path | Body / query | Result |
|---|---|---|
| GET /api/bootstrap | | `{version, desktop, ffmpeg, library:{tracks,albums,artists}, playlists, settings, player, downloads}` |
| GET /api/events | | SSE, see below |
| POST /api/tracks/like | `{ids, liked}` | `{}` |
| PATCH /api/tracks/{id} | `{title, artists:[str], album:str\|null}` | `{}` (also rewrites the file's tags) |
| POST /api/tracks/delete | `{ids}` | `{}` |
| POST /api/tracks/{id}/play | | `{}` records one listen |
| POST /api/tracks/{id}/redownload | | `{}` for a missing file |
| POST /api/tracks/{id}/reveal | | `{}` opens Explorer with the file selected |
| POST /api/playlists | `{name, trackIds?}` | Playlist |
| PATCH /api/playlists/{id} | `{name}` | `{}` |
| DELETE /api/playlists/{id} | | `{}` |
| PUT /api/playlists/order | `{ids}` | `{}` sidebar order |
| POST /api/playlists/{id}/tracks | `{ids}` | `{added}` |
| POST /api/playlists/{id}/remove | `{ids}` | `{}` |
| PUT /api/playlists/{id}/order | `{ids}` | `{}` |
| PUT /api/playlists/{id}/cover | raw image bytes, max 15 MB | `{}` |
| DELETE /api/playlists/{id}/cover | | `{}` |
| GET /api/yt/search | `q, type=all\|songs\|artists\|albums\|playlists` | `{songs, artists, albums, playlists}` |
| GET /api/yt/suggest | `q` | `[str]` |
| GET /api/yt/artist/{id} | | `{id, name, thumb, subtitle, songs, albums, singles}` |
| GET /api/yt/album/{id} | | `{id, title, artists, year, type, thumb, tracks}` |
| GET /api/yt/playlist/{id} | | `{id, title, author, thumb, count, tracks}` (YouTube and YouTube Music) |
| GET /api/yt/resolve | `url` | `{kind:"track", track, playlistId}` or `{kind:"playlist"\|"album"\|"artist", id}` |
| POST /api/yt/stream/{videoId} | | `{}` once the song is ready to play, or the reason why it can't be played |
| POST /api/yt/songs | `{ids}` video ids, at most 1000 | `[OnlineTrack]` for a shared playlist |
| GET /api/lyrics/{videoId} | `title, artists` (one per line)`, duration, words?` | `{synced, exact, lines: [[start\|null, text, end\|null, [[start, word]]\|null]], source}`; with `words` also looks up when each word is sung, `exact` is null until then |
| GET /api/yt/color | `url` of an online cover | `{color}` |
| GET /api/playlists/{id}/recommendations | `more=1` for others | `{tracks, basedOn}` |
| GET /api/update, POST | `{action: "check"\|"download"\|"install"}` | `{state, current, latest, progress, error, installFailed, blocked}` |
| POST /api/tools/ffmpeg | | `{ffmpeg, busy, progress, error}` |
| PUT, DELETE /api/appearance/picture | an image | `{picture}`; served at `/wallpaper` |
| POST /api/window/look | `{color, dark, zoom}` | `{}` title bar and native zoom |
| GET /api/recommendations | | `{tracks, basedOn, updated}` |
| POST /api/downloads | `{tracks, playlist?: {id} or {name, sourceId}, force?}` | `{queued, duplicates, playlistId}` |
| POST /api/downloads/{id}/{action} | `pause\|resume\|cancel\|retry\|force` | `{}` |
| POST /api/downloads/{action} | `pause\|resume\|clear` for the whole queue | `{}` |
| PATCH /api/settings | any of the settings | settings |
| POST /api/settings/pick-folder | | `{path: str\|null}` native dialog |
| POST /api/settings/move-library | `{path}` | `{}` progress through `library.move` |
| GET /api/system | | `{tracks, bytes, freeBytes, ffmpeg: str\|null, engine:{current, latest, restartNeeded}}` |
| POST /api/system/engine | `{action: "check"\|"update"}` | engine |
| POST /api/history/clear | | `{}` |
| PUT /api/player | opaque JSON, returned by bootstrap as `player` | `{}` |
| POST /api/player/status | `{playing, title, artist, liked?}` | `{}` for the tray, taskbar buttons and closing |
| POST /api/window/fullscreen | `{on}` | `{}` |
| GET /media/{id} | | MP3 with Range support |
| GET /media/online/{videoId} | | audio straight from YouTube (WebM or MP4), always 206, at most 1 MB per answer |
| GET /covers/{id} | `?s` = small | JPEG, immutable |

Settings: `music_dir, mp3_quality ("320"|"v0"|"256"|"192"|"128"), parallel_downloads 1-4, crossfade 0-12 s, background_play, rights_ack, auto_update,
theme (what differs from the standard look), themes (the user's own presets)`.
`POST /api/downloads` answers `rights_required` until `rights_ack` is true.

### Events
Every change is broadcast, including the ones the UI asked for; applying them twice is harmless.

| Event | Data |
|---|---|
| `library` | `{tracks, albums, artists}` to insert or replace by id (any of them may be empty) |
| `library.removed` | `{ids}` tracks |
| `library.move` | `{done, total, failed, finished}` |
| `playlist` | Playlist to insert or replace |
| `playlist.removed` | `{id}` |
| `playlists.order` | `{ids}` |
| `download` | one Job (at most 5 per second per job) |
| `downloads` | `{paused, jobs}` whole queue: after bulk changes, cancel, clear |
| `settings` | settings |
| `recommendations` | same as the GET |
| `update`, `tools` | same as their status |
| `player` | `{action: "toggle"\|"next"\|"previous"\|"like"}` from the tray and the taskbar buttons |

## iPhone
`GET /api/phone` and `POST /api/phone {action: "on"|"off"|"renew"}` answer `{on, error, link, seen: {name, at}|null}`, which is also the
`phone` event. While it is on, a second server (`api/phone.py`) listens on the network. It knows only the addresses below, and every
request has to carry `X-SoloQ-Sign`: HMAC-SHA256 with the key from the QR code over `METHOD\npath?query\nsha256(body)`, in hex. The key
never travels. Traffic isn't encrypted: someone on the same Wi-Fi could see the music that is being copied, but can't ask for more.

| Method and path | Result |
|---|---|
| GET /phone/hello | `{library, name, version, hosts, port}`; `library` tells one computer's ids from another's |
| GET /phone/library | the same with `tracks` (without missing ones), `albums`, `artists`, `playlists` |
| GET /phone/tracks/{id}, /phone/covers/{id} | the file |
| GET /phone/lyrics/{id} | as `/api/lyrics`, by track id |
| POST /phone/changes | `{batch, likes: {id: bool}, plays: [[id, unixSeconds]]}`; a repeated `batch` doesn't count plays again |

The link in the code is `soloq://pair?h=<addresses, name.local last>&p=<port>&k=<key>&n=<computer>`.

### The app
`ios/`, SwiftUI, iOS 17+. It stands on its own: Python and the whole `soloq` package run inside it (`soloq/embedded.py`, called through
`Python/PythonHost.m`) and answer the same HTTP API as above, in memory and without a session. `Core/Engine.swift` sends the requests and
listens for the events; `Core/Store.swift` holds what the pages show and saves it to `state.json`, so that the app opens and plays
before Python has started. The core's own folder is `Application Support/SoloQ/core`.

What is different from the computer:
- There is no FFmpeg, so songs stay AAC: `services/mp4.py` joins YouTube's pieces to an `.m4a` without touching the sound.
- iOS moves the app's folder with every update. `Core._settle` corrects the paths; Swift only remembers them below `core/`.
- The app plays files itself (`AVAudioPlayer`). A song that isn't in the library is fetched whole first, which takes 1 to 4 s; the next
  one in the queue is fetched while the current one plays. Such songs have ids below zero, and stand for the library's track once it is there.
- iOS suspends silent apps. `Background` in `SoloQApp.swift` pauses the queue in time and resumes it when the app is back.

Only the app has these (`api/handheld.py`):

| Method and path | Body | Result |
|---|---|---|
| GET /api/local/paths | | `{id: path}` of all songs that are there |
| POST /api/local/listen/{videoId} | | `{file}`: the song from YouTube; the last 40 are kept in the cache |
| POST /api/local/plan | the answer to `/phone/library`, `again?` | `{songs, covers}` that still have to be fetched |
| POST /api/local/cover | `{id, file}` | `{}` |
| POST /api/local/song | `{track, album, artists, file}` | `{id}`; the file is moved into the library |
| POST /api/local/playlists | as plan | `{}` |
| GET, POST /api/local/lyrics | `{videoId, lyrics}` | video ids with lyrics; `{}` |

Copying brings what is new. A song or playlist that was deleted or edited on the phone isn't brought back or overwritten, unless `again`.
Ids differ between the two, so likes and plays are matched by video id. Until 1.6 the app was only a copy: `OldLibrary` in
`Core/Intake.swift` hands its files over to the core at the first start.

`PlayQueue.swift`, `Timing.swift`, `ShareCode.swift` and `Rays` follow `queue.js`, `lyrics.js`, `share.js` and `spectrum.js`; change both.
There is no Mac here, so `.github/workflows/ios.yml` builds the app and `SoloQUITests` walks through it against `ios/ci/pc.py`, a real
server with made up songs.

## Frontend logic (`web/src/lib`)
Svelte 5 runes in `.svelte.js` files. Big collections use `$state.raw` and are replaced, never mutated.
Exports are objects with getters (reactive when read in markup) and plain functions.

```js
// api.js
api.get(path), api.post(path, body), api.patch, api.put, api.del      // reject with ApiError {code, message, status}
coverUrl(id, small = false)            // null when id is null
thumbUrl(url, size)                    // rewrites googleusercontent/ggpht sizes, leaves others alone
// router.svelte.js - hash routes
router.name, router.params, router.query, router.canBack, router.canForward, router.entry   // entry: unique per history entry
navigate("/playlist/3"), replace(path), back(), forward()
// routes: / home · /search?q=&type= · /library?tab=songs|albums|artists · /liked · /downloads · /playlist/:id · /album/:id
//         /artist/:id · /yt/artist/:id · /yt/album/:id · /yt/playlist/:id · /settings
// names:  home search library liked downloads playlist album artist ytArtist ytAlbum ytPlaylist settings
// library.svelte.js
library.tracks, .albums, .artists      // arrays; albums with two or more songs, artists with at least one
library.singles                        // the releases of which only one song is here
library.track(id), .album(id), .artist(id), .byVideo(videoId)
library.liked (newest first), .recentlyPlayed, .mostPlayed, .recentlyAdded (each max 30), .topArtists (max 12: plays + 3 x likes)
library.albumTracks(id) (by trackNo), .artistTracks(id), .artistAlbums(id), .artistCover(artist)   // artistCover -> url or null
library.search(text) -> {tracks, albums, artists}    // accent-insensitive, every word must match, best first, max 50/12/12
like(ids, liked), editTrack(id, fields), deleteTracks(ids), redownload(id), reveal(id)
// playlists.svelte.js
playlists.list, playlists.get(id), playlists.tracks(id) -> Track[]
createPlaylist(name, trackIds = []) -> Playlist, renamePlaylist, deletePlaylist, addToPlaylist(id, ids), removeFromPlaylist(id, ids),
reorderPlaylist(id, ids), arrangePlaylists(ids), setPlaylistCover(id, file | null)
// downloads.svelte.js
downloads.jobs, .paused, .active (unfinished count), .progress (0..1 over unfinished), .byVideo(videoId) -> Job | undefined
download(tracks, {playlist, force} = {}) -> result    // asks for the rights confirmation once, then shows a toast
pauseJob(id) resumeJob cancelJob retryJob forceJob pauseAll resumeAll clearFinished
// settings.svelte.js
settings.values, saveSettings(changes)
// songs.svelte.js - what a queue id stands for: a library track, or an online song ({...OnlineTrack, id, artist, online: true})
adopt(onlineTrack) -> id, song(id), playable(id), downloaded(videoId), prepare(song)
artUrl(song, size), albumHref(song)    // work for both kinds
// player.svelte.js
player.current (song | null), .playing, .waiting (the sound is still on its way), .position, .duration, .buffered, .volume, .muted, .shuffle, .repeat ("off"|"all"|"one")
player.queue ([{uid, id, manual}]), .index, .upcoming (entries after the current one), .context (string id of what is playing)
playTracks(ids, {start = 0, shuffle, context}), playOnline(onlineTracks, {start: track, shuffle, context}), toggle(), next(), previous(), seek(seconds), setVolume(0..1), toggleMute()
toggleShuffle(), cycleRepeat(), playNext(ids), addToQueue(ids), removeFromQueue(uid), moveInQueue(uid, beforeUid | null)
playFromQueue(uid), clearUpcoming()
// ui.svelte.js
ui.menu, ui.toasts, ui.dialog, ui.queueOpen, ui.nowPlaying, ui.online
openMenu(event | element, items)       // item: {label, icon, action, danger, disabled, checked, items (submenu)} | "separator"
closeMenu(), toast(text, {kind: "info"|"error", action: {label, run}}), dismissToast(id)
askConfirm({title, body, confirm, danger}) -> Promise<boolean>, askText({title, value, placeholder, confirm}) -> Promise<string | null>
openDialog(name, props) -> Promise, closeDialog(result), toggleQueue(), openNowPlaying(), closeNowPlaying()
// drag.svelte.js - pointer-based, so it works the same everywhere
drag.active ({type: "tracks"|"queue"|"playlist", ids, label, count, x, y} | null), drag.over (zone id | null)
draggable(() => ({type, ids, label})) -> attachment     // {@attach draggable(...)}; starts after 5 px, never swallows a click
dropzone({id, accepts: [types], sort, onDrop(payload, {after: boolean})}) -> attachment
// format.js
time(seconds), duration(totalSeconds) "1 hr 12 min", ago(unixSeconds), bytes(n), speed(bytesPerSecond), plural(n, "song")
// shortcuts.js  installShortcuts()      // Space, Ctrl+←/→, Ctrl+↑/↓, M, S, R, Q, F, L (like), Ctrl+K search, Alt+←/→, mouse back/forward,
//                                       // Ctrl+V with a YouTube link outside an input opens /search?q=<link>
// boot.js       boot()                  // loads bootstrap, fills the stores, opens the event stream (reconnects and reloads)
```

## Behaviour that isn't obvious
Downloads
- `paused` in the snapshot is derived: there are paused jobs, and nothing is queued or running.
- Three failures in a row caused by the network or by YouTube limiting requests pause the rest of the queue.
- `resolving` lasts until the first bytes arrive. YouTube makes clients wait about 5 s before a stream; SoloQ keeps that wait.
- Clear removes `done` and `duplicate`. Failed jobs stay until they are retried or cancelled.

Player
- Songs queued by hand stay first and in order under shuffle, and survive starting a new list.
- At the end of the queue the player goes back to the first song, paused.
- Online songs get queue ids from 2^40 up. They are saved with the queue (at most 100, those around the current one).
  Once such a song is downloaded, its id stands for the library's track: heart, album and file are used from then on.
- The next online song is looked up after 3 s of the current one. A paused one is only loaded when it is resumed, so
  starting the app asks YouTube for nothing.
- Streams are looked up without a JavaScript runtime first: that takes about 1 s and works for nearly all songs. Only when
  it fails is Node or Deno used, if there is one. Listens to online songs are not counted.
- `requestAnimationFrame` stops while the window is hidden. Anything that must happen on time (crossfade, next song) uses
  audio events and timers.

Library
- YouTube Music gives every single an album of its own. Importing a playlist of singles would fill Albums with one-song
  albums, so they are listed apart, as singles.
- Deleting tracks sends only `library.removed`; the UI drops the ids from its playlists itself.
- Editing a song whose file is in use saves the change in SoloQ and answers `invalid`, because the MP3 wasn't updated.

Appearance
- `lib/theme/options.js` holds every option, its check and the standard value. `lib/theme.svelte.js` turns a theme into CSS
  variables and data attributes on `<html>`; components use only those. A new option needs an entry there and a row in
  `components/appearance/Appearance.svelte`.
- Built-in presets leave the PERSONAL options alone. Codes for friends never contain custom CSS.
- Ctrl+Alt+0 resets the look, also when custom CSS has hidden everything.

Installer
- `tools/SoloQ.iss` installs to `%LOCALAPPDATA%\Programs\SoloQ`, where SoloQ can update itself. Updates replace files behind
  its back, so uninstalling removes the whole app folder's contents by name, and `install.tell_windows` corrects the version.

Updates
- The new SoloQ.exe installs itself, started from where it was unpacked, and puts the old files back when anything fails.
- Which repository to ask is written into the package by `tools/build.ps1`. Copies run from source don't update themselves.
- `SOLOQ_UPDATE_API` points the search at a server on 127.0.0.1, for tests only.

Window
- Closing hides the window only while music plays and `background_play` is on. Otherwise the app quits.
- WebView2 can refuse to start while the last run's browser is still closing, so starting it is retried for 5 s.
- Windows lists the media session under `msedgewebview2.exe`, not SoloQ.

Download engine
- Settings can install a newer yt-dlp into `<data>/engine`. It wins over the bundled one from the next start on. The package
  therefore contains nearly the whole standard library, because a newer yt-dlp may import more of it.
