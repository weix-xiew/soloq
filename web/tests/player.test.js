import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { analysers, audios, breakFiles, gains, install, settle, tick } from "./fake-audio.js";
import { fakeServer, track } from "./setup.js";

const session = install();
let calls = fakeServer(() => ({}));

const { deleteTracks, putLibrary, setLibrary } = await import("../src/lib/library.svelte.js");
const p = await import("../src/lib/player.svelte.js");
const { putSettings } = await import("../src/lib/settings.svelte.js");
const { packQueue } = await import("../src/lib/player/saved.js");
const { build } = await import("../src/lib/player/queue.js");
const { dismissToast, ui } = await import("../src/lib/ui.svelte.js");
const { player } = p;

const range = (n) => Array.from({ length: n }, (_, i) => i + 1);
const fill = () => setLibrary({ tracks: [...range(8).map((id) => track(id)), track(9, { missing: true })], albums: [], artists: [] });
const upcoming = () => player.upcoming.map((e) => e.id);
const audible = () => audios.filter((audio) => !audio.paused).map((audio) => audio.src);
const later = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const listens = () => calls.filter((call) => call.path.endsWith("/play")).map((call) => call.path);

fill();
putSettings({ crossfade: 0 });
p.startPlayer({ ...packQueue(build([1, 2, 3], 1, false)), position: 42, repeat: "all", volume: 0.5, muted: false, context: "liked" });

beforeEach(async () => {
  fill();
  putSettings({ crossfade: 0 });
  while (player.repeat !== "off") p.cycleRepeat();
  if (player.shuffle) p.toggleShuffle();
  p.clearUpcoming();
  for (const { id } of ui.toasts) dismissToast(id);
  await settle();
  calls = fakeServer(() => ({}));
});

test("the last song is back, paused where it was", () => {
  assert.equal(player.current.id, 2);
  assert.equal(player.playing, false);
  assert.equal(player.position, 42);
  assert.equal(player.volume, 0.5);
  assert.equal(player.context, "liked");
  assert.deepEqual(audible(), []);
});

test("songs follow each other, and the last one leads back to a paused start", async () => {
  p.playTracks([1, 2], { context: "x" });
  await tick(199);
  assert.equal(player.current.id, 1);
  await tick(2);
  assert.equal(player.current.id, 2);
  assert.deepEqual(audible(), ["/media/2"]);
  await tick(201);
  assert.equal(player.current.id, 1);
  assert.equal(player.playing, false);
  assert.equal(player.position, 0);
  assert.deepEqual(listens(), ["/api/tracks/1/play", "/api/tracks/2/play"], "each counted once");
});

test("a listen counts after 30 played seconds, however far one seeks", async () => {
  p.playTracks([1]);
  await tick(10);
  p.seek(150);
  await tick(15);
  assert.deepEqual(listens(), []);
  await tick(6);
  assert.deepEqual(listens(), ["/api/tracks/1/play"]);
  await tick(20);
  assert.equal(listens().length, 1);
});

test("the crossfade moves on early and follows changes to the queue", async () => {
  putSettings({ crossfade: 6 });
  await settle();
  p.playTracks([1, 2, 3]);
  await later(180); // fades run on the real clock; the deck of the last song has to be free
  await tick(185);
  assert.ok(audios.some((audio) => audio.src === "/media/2"), "loaded ahead");
  p.playNext([5]);
  assert.ok(!audios.some((audio) => audio.src === "/media/2"), "no longer next");
  await tick(10);
  assert.equal(player.current.id, 5);
  assert.equal(audible().length, 2);
  p.toggle();
  await later(200);
  assert.deepEqual(audible(), []);
  assert.equal(player.current.id, 5);
});

test("repeat one starts the song again and counts again", async () => {
  p.cycleRepeat();
  p.cycleRepeat();
  p.playTracks([3, 4]);
  await tick(235);
  assert.equal(player.current.id, 3);
  assert.equal(listens().length, 2);
  p.next();
  assert.equal(player.current.id, 4, "Next still moves on");
});

test("previous restarts after three seconds and goes back before", async () => {
  p.playTracks([1, 2], { start: 1 });
  await tick(5);
  p.previous();
  assert.equal(player.current.id, 2);
  assert.equal(player.position, 0);
  p.previous();
  assert.equal(player.current.id, 1);
});

test("missing songs are skipped, and named when there is nothing else", async () => {
  p.playTracks([1, 9, 2]);
  p.next();
  assert.equal(player.current.id, 2);
  p.playTracks([9]);
  assert.equal(player.current.id, 2, "keeps playing");
  assert.match(ui.toasts.at(-1).text, /missing/);
});

test("three failures in a row stop the player", async () => {
  breakFiles(6, 7, 8);
  p.playTracks([6, 1]);
  await settle();
  assert.equal(player.current.id, 1);
  assert.equal(player.playing, true);
  assert.equal(ui.toasts.length, 1);
  await tick(2);
  p.playTracks([6, 7, 8, 1, 2]);
  await settle();
  assert.equal(player.current.id, 8);
  assert.equal(player.playing, false);
});

test("deleting the current song closes its file first and plays the next one", async () => {
  p.playTracks([1, 2, 3]);
  await tick(1);
  let open = null;
  fakeServer((method, path) => {
    if (path === "/api/tracks/delete") open = audios.some((audio) => audio.src === "/media/1");
  });
  await deleteTracks([1]);
  assert.equal(open, false);
  assert.equal(player.current.id, 2);
  assert.equal(player.playing, true);
  await deleteTracks([2, 3]);
  assert.equal(player.current, null);
  assert.equal(player.playing, false);
  assert.deepEqual(player.queue, []);
});

test("removing the current song from the queue", async () => {
  p.playTracks([1, 2, 3]);
  p.removeFromQueue(player.queue[0].uid);
  assert.equal(player.current.id, 2);
  assert.deepEqual(upcoming(), [3]);
  p.playFromQueue(player.upcoming[0].uid);
  assert.equal(player.current.id, 3);
  p.addToQueue([4]);
  p.clearUpcoming();
  assert.deepEqual(upcoming(), []);
});

test("adding to an empty queue does not start playing", async () => {
  p.playTracks([1]);
  p.removeFromQueue(player.queue[0].uid);
  assert.equal(player.current, null);
  p.addToQueue([4, 5]);
  assert.equal(player.current.id, 4);
  assert.equal(player.playing, false);
});

test("shuffle can be asked for, or stays as it is", () => {
  p.playTracks(range(8), { shuffle: true });
  assert.equal(player.shuffle, true);
  p.playTracks(range(8), { start: 3 });
  assert.equal(player.current.id, 4);
  assert.equal(player.upcoming.length, 7);
  p.playTracks(range(8), { shuffle: false });
  assert.equal(player.shuffle, false);
  assert.equal(player.current.id, 1);
});

test("volume, mute and what is saved", async () => {
  p.playTracks([1, 2], { context: "playlist:7" });
  p.setVolume(1.4);
  p.toggleMute();
  assert.deepEqual([player.volume, player.muted], [1, true]);
  p.setVolume(0.3);
  assert.equal(player.muted, false);
  await later(700);
  const saved = calls.findLast((call) => call.path === "/api/player").body;
  assert.equal(saved.context, "playlist:7");
  assert.equal(saved.volume, 0.3);
  assert.equal(saved.index, 0);
});

test("media keys and status", async () => {
  p.playTracks([1, 2]);
  await settle();
  assert.equal(session.playbackState, "playing");
  assert.equal(session.metadata.title, "Song 1");
  session.nexttrack();
  session.pause();
  assert.equal(player.current.id, 2);
  assert.equal(player.playing, false);
  assert.equal(session.playbackState, "paused");
  session.seekto({ seekTime: 50 });
  session.seekbackward({});
  assert.equal(player.position, 40);
  await later(250);
  assert.deepEqual(calls.filter((call) => call.path === "/api/player/status").map((call) => call.body), [
    { playing: false, title: "Song 2", artist: "Someone", liked: false },
  ]);
  putLibrary({ tracks: [track(2, { title: "New title" })] });
  assert.equal(player.current.title, "New title");
});

test("the sound is only watched while someone looks", async () => {
  p.playTracks([1, 2]);
  await settle();
  const bytes = new Uint8Array(4);
  const [one, two] = [p.listen(), p.listen()];
  const before = analysers.length;
  assert.ok(one.read(bytes) && two.read(bytes));
  assert.deepEqual([bytes[0], one.rate, analysers.length], [200, 48000, before + 1]);
  const watched = () => gains.filter((gain) => gain.heardBy.has(analysers.at(-1))).length;
  assert.equal(watched(), 2, "both decks, for crossfades");
  one.stop();
  one.stop();
  assert.equal(watched(), 2);
  two.stop();
  assert.equal(watched(), 0);
});
