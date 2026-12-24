import { api } from "./api.js";
import { library, onTracksRemoved } from "./library.svelte.js";
import { createEngine } from "./player/engine.js";
import { bindMediaKeys, showPosition, showState, showTrack } from "./player/media-session.js";
import * as queues from "./player/queue.js";
import { packQueue, unpackQueue } from "./player/saved.js";
import { settings } from "./settings.svelte.js";
import { adopt, artUrl, downloaded, learnColor, packOnline, playable, prepare, song, unpackOnline } from "./songs.svelte.js";
import { toast, ui } from "./ui.svelte.js";

const MAX_FAILURES = 3;
const SAVE_EVERY = 5000; // ms while playing
const KEEPALIVE_LIMIT = 60000; // bytes; browsers allow 64 KB for requests that outlive the page

let queue = $state.raw(queues.EMPTY);
let context = $state(null);
let playing = $state(false);
let waiting = $state(false);
let position = $state(0);
let duration = $state(0);
let buffered = $state(0);
let volume = $state(0.8);
let muted = $state(false);
let repeat = $state("off");

const current = $derived(song(queue.entries[queue.index]?.id));
const upcoming = $derived(queue.entries.slice(queue.index + 1));

export const player = {
  /** A library track, or a song from YouTube with `online: true`. */
  get current() {
    return current;
  },
  get playing() {
    return playing;
  },
  /** Should be playing, but the sound is still on its way. */
  get waiting() {
    return playing && waiting;
  },
  get position() {
    return position;
  },
  get duration() {
    return duration;
  },
  /** Seconds that are loaded, on the same scale as position. */
  get buffered() {
    return buffered;
  },
  get volume() {
    return volume;
  },
  get muted() {
    return muted;
  },
  get shuffle() {
    return queue.original !== null;
  },
  get repeat() {
    return repeat;
  },
  get queue() {
    return queue.entries;
  },
  get index() {
    return queue.index;
  },
  get upcoming() {
    return upcoming;
  },
  get context() {
    return context;
  },
};

const engine = createEngine({
  next() {
    if (repeat === "one") return { ...item(queue), loop: true };
    const following = ahead();
    return following && item(following);
  },
  advanced(next) {
    const planned = ahead();
    if (!next.loop) queue = planned?.entries[planned.index].uid === next.uid ? planned : (queues.jump(queue, next.uid) ?? queue);
    begin();
  },
  finished() {
    const first = queues.rewind(queue, playable);
    if (first) start(first, { play: false });
    else playing = false;
  },
  failed,
  halted() {
    playing = false;
    announce();
  },
  time: progress,
});

function item({ entries, index }) {
  const track = song(entries[index].id);
  const url = track?.online ? `/media/online/${track.videoId}` : `/media/${track?.id}`;
  return { uid: entries[index].uid, id: track?.id, url, duration: track?.duration ?? 0, lazy: track?.online === true };
}

/** The queue after the current song has ended. Remembered, because a reshuffle must not change between two looks. */
let plan = null;

function ahead() {
  if (plan?.queue !== queue || plan.repeat !== repeat || (plan.result && !playable(plan.result.entries[plan.result.index].id))) {
    plan = { queue, repeat, result: queues.advance(queue, { wrap: repeat !== "off", playable }) };
  }
  return plan.result;
}

// -- the current song ----------------------------------------------------------

let heard = 0; // seconds of real playback since the song started
let counted = false;
let last = 0; // position at the previous look
let failures = 0;
let primed = false; // the next song was looked up ahead of time

function begin(at = 0) {
  position = last = at;
  duration = current?.duration ?? 0;
  buffered = 0;
  heard = 0;
  counted = false;
  primed = false;
  waiting = engine.waiting;
  if (current?.online) learnColor(current.id);
  save();
  announce();
}

function start(next, { at = 0, play = true } = {}) {
  queue = next;
  playing = play;
  engine.load(item(next), { position: at, play });
  begin(at);
  follow();
}

function progress() {
  const now = engine.position;
  const step = now - last;
  last = now;
  // `follow` keeps the position current; this catches up when the window is hidden and gets no frames.
  if (!playing || Math.abs(now - position) > 0.2) position = now;
  duration = engine.duration;
  buffered = engine.buffered;
  waiting = engine.waiting;
  if (!playing || step <= 0) return;
  heard += step;
  if (!primed && heard > 3) prime();
  if (heard > 1) failures = 0;
  if (!counted && current && !current.online && heard >= Math.min(30, (duration || 60) / 2)) {
    counted = true;
    api.post(`/api/tracks/${current.id}/play`).catch(() => {});
  }
  if (Date.now() - savedAt > SAVE_EVERY) saveNow();
}

/** Finding a song on YouTube takes a moment; done early, skipping to it is as quick as for any other. */
function prime() {
  primed = true;
  const following = ahead();
  const next = following && song(following.entries[following.index].id);
  if (next?.online) prepare(next).catch(() => {});
}

/** The second that is heard right now, finer than `player.position`. Not reactive. */
export const clock = () => engine.position;

/** Watches the loudness of the notes, see the engine. */
export const listen = () => engine.listen();

let following = false;

/** Moves the position smoothly while the song plays, in steps that are too small to see. */
function follow() {
  if (following) return;
  following = true;
  requestAnimationFrame(function frame() {
    following = playing;
    if (!following) return;
    const now = engine.position;
    if (Math.abs(now - position) >= Math.min(0.1, duration / 4000)) position = now;
    requestAnimationFrame(frame);
  });
}

/** The audio element doesn't say why it failed, but the server knows. */
async function explain(track) {
  const reason = await prepare(track).then(() => "YouTube stopped sending it. Try again.", (error) => error.message);
  toast(`Can't play ${track.title}. ${reason}`, { kind: "error" });
}

function failed({ id }) {
  failures += 1;
  const track = song(id);
  if (track?.online) explain(track);
  else toast(`Can't play ${track?.title ?? "this song"}. The file may be missing or damaged.`, { kind: "error" });
  const next = failures < MAX_FAILURES ? ahead() : null;
  if (next && song(next.entries[next.index].id)?.id !== id) return start(next);
  failures = 0;
  engine.pause();
  playing = false;
  announce();
}

onTracksRemoved((ids) => {
  // An online song that was downloaded meanwhile stands for the library's track, even while it is still streamed.
  const gone = (entry) => ids.has(entry.id) || ids.has(song(entry.id)?.id);
  const lost = engine.release(ids) || (queue.index >= 0 && gone(queue.entries[queue.index]));
  const left = queues.remove(queue, gone);
  if (left === queue) return;
  if (lost) carryOn(left);
  else change(left);
});

/** The current song has left the queue: on to the one after it. */
function carryOn(left) {
  const next = queues.advance(left, { wrap: repeat !== "off", playable });
  const first = next ?? queues.rewind(left, playable);
  if (first) return start(first, { play: playing && next !== null });
  queue = queues.empty(left);
  engine.unload();
  playing = false;
  begin();
}

// -- controls ------------------------------------------------------------------

function sayMissing(ids) {
  if (!ui.online && ids.some((id) => song(id)?.online)) {
    toast("You're offline. Songs that aren't downloaded need the internet.", { kind: "error" });
    return;
  }
  toast(ids.length === 1 ? "The file is missing. Download the song again." : "The files of these songs are missing.", { kind: "error" });
}

/** `start` is an index into `ids`. Without it a shuffled list starts anywhere, others at the top. */
export function playTracks(ids, { start: from, shuffle = player.shuffle, context: name = null } = {}) {
  if (!ids.length) return;
  let at = from ?? (shuffle ? Math.floor(Math.random() * ids.length) : 0);
  if (!playable(ids[at])) {
    const here = at;
    at = ids.findIndex((id, i) => i > here && playable(id));
    if (at < 0) at = ids.findIndex(playable);
    if (at < 0) {
      sayMissing(ids);
      return;
    }
  }
  context = name;
  failures = 0;
  start(queues.build(ids, at, shuffle, queue));
}

/** Plays songs found on YouTube. Downloaded ones play from their file. `start` is one of the tracks. */
export function playOnline(tracks, { start: first = null, shuffle, context: name = null } = {}) {
  const there = tracks.filter((track) => track === first || track.available !== false || downloaded(track.videoId));
  const from = first ? there.indexOf(first) : undefined;
  playTracks(there.map(adopt), { start: from, shuffle, context: name });
}

export function toggle() {
  if (playing) pause();
  else play();
}

function play() {
  if (!current || playing) return;
  playing = true;
  failures = 0;
  engine.resume();
  follow();
  announce();
}

function pause() {
  if (!playing) return;
  playing = false;
  engine.pause();
  position = engine.position;
  saveNow();
  announce();
}

export function next() {
  if (!current) return;
  const following = ahead();
  if (following) return start(following);
  const first = queues.rewind(queue, playable);
  if (first) start(first, { play: false });
}

export function previous() {
  if (!current) return;
  const before = engine.position > 3 ? null : queues.goBack(queue, { wrap: repeat !== "off", playable });
  if (before) start(before);
  else seek(0);
}

export function seek(seconds) {
  if (!current) return;
  engine.seek(seconds);
  position = last = engine.position;
  save();
  announce();
}

export function setVolume(value) {
  volume = Math.round(Math.min(1, Math.max(0, value)) * 1000) / 1000;
  muted = false;
  applyVolume();
}

export function toggleMute() {
  // Unmuting at zero would change nothing.
  if (volume === 0) volume = 0.5;
  else muted = !muted;
  applyVolume();
}

/** Loudness is not heard linearly; the square makes the slider feel even. */
function applyVolume() {
  engine.setVolume(muted ? 0 : volume * volume);
  save();
}

// -- queue -----------------------------------------------------------------------

function change(next) {
  if (next === queue) return;
  queue = next;
  engine.refresh();
  save();
}

export function toggleShuffle() {
  change(queue.original ? queues.unshuffle(queue) : queues.shuffle(queue));
}

export function cycleRepeat() {
  repeat = { off: "all", all: "one", one: "off" }[repeat];
  engine.refresh();
  save();
}

function enqueue(add, ids, message, quiet = false) {
  const songs = ids.filter(playable);
  if (!songs.length) {
    if (ids.length) sayMissing(ids);
    return;
  }
  if (queue.index < 0) start(add(queue, songs), { play: false });
  else change(add(queue, songs));
  if (!ui.queueOpen && !quiet) toast(message);
}

export function playNext(ids, { quiet } = {}) {
  enqueue(queues.playNext, ids, "Playing next", quiet);
}

export function addToQueue(ids) {
  enqueue(queues.addToQueue, ids, "Added to the queue");
}

export function removeFromQueue(uid) {
  const isCurrent = queue.entries[queue.index]?.uid === uid;
  const left = queues.remove(queue, (entry) => entry.uid === uid);
  if (isCurrent) carryOn(left);
  else change(left);
}

export function moveInQueue(uid, beforeUid = null) {
  change(queues.move(queue, uid, beforeUid));
}

export function playFromQueue(uid) {
  const target = queues.jump(queue, uid);
  if (target) start(target);
}

export function clearUpcoming() {
  change(queues.clearUpcoming(queue));
}

// -- saving ------------------------------------------------------------------------

let saveTimer = 0;
let savedAt = 0;
let sending = false;
let packed = null; // {queue, data, online}, so that saving the position does not pack the queue again

function snapshot() {
  if (packed?.queue !== queue) packed = { queue, data: packQueue(queue), online: packOnline(queue) };
  return { ...packed.data, online: packed.online, position: Math.round(engine.position * 10) / 10, counted, context, repeat, volume, muted };
}

function save() {
  if (!ready) return;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(saveNow, 600);
}

async function saveNow() {
  if (!ready) return;
  clearTimeout(saveTimer);
  if (sending) return save(); // one at a time, so an older state never arrives last
  sending = true;
  savedAt = Date.now();
  await api.put("/api/player", snapshot()).catch(() => {});
  sending = false;
}

/** The page is going away: the request has to outlive it. */
function saveAtExit() {
  if (!ready) return;
  clearTimeout(saveTimer);
  const body = snapshot();
  const keepalive = JSON.stringify(body).length < KEEPALIVE_LIMIT;
  api.put("/api/player", body, { keepalive }).catch(() => {});
}

// -- start -------------------------------------------------------------------------

let ready = false;

function announce() {
  showState(playing, current !== null);
  showPosition(engine.position, duration);
}

/** Called once by boot() with what the last session saved. The song is loaded, but stays paused. */
export function startPlayer(saved) {
  if (ready) return;
  if (saved) {
    volume = Number.isFinite(saved.volume) ? Math.min(1, Math.max(0, saved.volume)) : volume;
    muted = saved.muted === true;
    repeat = ["off", "all", "one"].includes(saved.repeat) ? saved.repeat : "off";
    context = saved.context ?? null;
    unpackOnline(saved.online);
    const { queue: restored, lost } = unpackQueue(saved, (id) => song(id) !== null);
    if (restored.index >= 0) {
      start(restored, { at: lost ? 0 : saved.position || 0, play: false });
      counted = !lost && saved.counted === true;
    }
  }
  engine.setVolume(muted ? 0 : volume * volume);
  ready = true;

  bindMediaKeys({ play, pause, previous, next, seek, position: () => engine.position });
  addEventListener("pagehide", saveAtExit);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") return saveAtExit();
    position = engine.position;
    follow();
  });

  $effect.root(() => {
    $effect(() => engine.setCrossfade(settings.values.crossfade ?? 0));
    // Single values, so that a like or a new play count does not send everything again.
    const title = $derived(current?.title ?? "");
    const artist = $derived(current?.artist ?? "");
    const album = $derived(current?.album?.name ?? library.album(current?.albumId)?.title ?? "");
    const art = $derived(artUrl(current));
    const liked = $derived(current && !current.online ? Boolean(current.liked) : null);
    $effect(() => showTrack(title && { title, artist, album, art }));
    $effect(() => {
      const status = { playing, title, artist, liked };
      // Skipping through songs quickly reports only where it stopped.
      const timer = setTimeout(() => api.post("/api/player/status", status).catch(() => {}), 200);
      return () => clearTimeout(timer);
    });
  });
}
