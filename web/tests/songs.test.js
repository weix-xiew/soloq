import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { audios, breakFiles, install, settle, tick } from "./fake-audio.js";
import { fakeServer, track } from "./setup.js";

install();
let calls = fakeServer(() => ({}));

const { putLibrary, setLibrary, deleteTracks } = await import("../src/lib/library.svelte.js");
const p = await import("../src/lib/player.svelte.js");
const { putSettings } = await import("../src/lib/settings.svelte.js");
const songs = await import("../src/lib/songs.svelte.js");
const { packQueue, unpackQueue } = await import("../src/lib/player/saved.js");
const { build } = await import("../src/lib/player/queue.js");
const { ui } = await import("../src/lib/ui.svelte.js");
const { player } = p;

const online = (name, fields = {}) => ({
  videoId: name.padEnd(11, "_"),
  title: `Online ${name}`,
  artists: [{ name: "A", id: "UC1" }, { name: "B", id: null }],
  album: { name: "Record", id: "MPRE1" },
  duration: 200,
  thumb: "https://yt3.googleusercontent.com/x=w60-h60",
  available: true,
  ...fields,
});
const audible = () => audios.filter((audio) => !audio.paused).map((audio) => audio.src);
const fadedOut = () => new Promise((resolve) => setTimeout(resolve, 180)); // fades run on the real clock
const sent = (path) => calls.filter((call) => call.path.startsWith(path));

putSettings({ crossfade: 0 });
setLibrary({ tracks: [track(1), track(2)], albums: [], artists: [] });
p.startPlayer(null);

beforeEach(async () => {
  setLibrary({ tracks: [track(1), track(2)], albums: [], artists: [] });
  p.clearUpcoming();
  await settle();
  calls = fakeServer((method, path) => (path.startsWith("/api/yt/color") ? { color: "#123456" } : {}));
});

test("a song plays without being downloaded", async () => {
  p.playOnline([online("one")]);
  await tick(10);
  const { current } = player;
  assert.equal(current.title, "Online one");
  assert.equal(current.artist, "A, B");
  assert.equal(current.online, true);
  assert.deepEqual(audible(), ["/media/online/one________"]);
  assert.equal(songs.albumHref(current), "#/yt/album/MPRE1");
  assert.equal(songs.artUrl(current, 120), "https://yt3.googleusercontent.com/x=w120-h120-p-l90-rj");
  await settle();
  assert.equal(player.current.color, "#123456", "the colour of the cover arrives later");
  await tick(60);
  assert.deepEqual(sent("/api/tracks"), [], "nothing to count in the library");
});

test("the next online song is looked up early, once", async () => {
  p.playOnline([online("one"), online("two"), online("three")]);
  await tick(2);
  assert.equal(sent("/api/yt/stream").length, 0);
  await tick(2);
  await tick(2);
  await tick(2);
  assert.deepEqual(sent("/api/yt/stream").map((call) => call.path), ["/api/yt/stream/two________"]);
});

test("lists start at the chosen song, leave out unavailable ones and use downloaded files", async () => {
  const list = [online("gone", { available: false }), online("one"), { ...online("x"), videoId: "v2" }];
  p.playOnline(list, { start: list[1], context: "yt:1" });
  assert.equal(player.queue.length, 2);
  assert.equal(player.current.title, "Online one");
  assert.equal(player.context, "yt:1");
  p.next();
  await fadedOut();
  await tick(1);
  assert.equal(player.current.id, 2);
  assert.deepEqual(audible(), ["/media/2"]);
});

test("a download turns the online song into the one from the library", async () => {
  p.playOnline([online("one"), online("two")]);
  await fadedOut();
  await tick(1);
  putLibrary({ tracks: [track(7, { videoId: "one________", title: "Mine" })], albums: [], artists: [] });
  assert.equal(player.current.id, 7);
  assert.deepEqual(audible(), ["/media/online/one________"], "the sound goes on");
  await deleteTracks([7]);
  assert.equal(player.current.title, "Online two", "deleting it moves on");
});

test("a failing song says why and moves on", async () => {
  calls = fakeServer((method, path) =>
    path.includes("/stream/bad") ? { status: 502, data: { error: "youtube", message: "This is private." } } : {},
  );
  breakFiles("online/bad________");
  p.playOnline([online("bad"), online("two")]);
  await settle();
  await tick(1);
  await settle();
  assert.equal(player.current.title, "Online two");
  assert.ok(ui.toasts.some((toast) => toast.text === "Can't play Online bad. This is private."));
});

test("a queue with online songs survives a restart", () => {
  const ids = [1, songs.adopt(online("one")), 2, songs.adopt(online("two"))];
  const queue = build(ids, 1, false);
  const saved = JSON.parse(JSON.stringify({ ...packQueue(queue), online: songs.packOnline(queue) }));
  assert.equal(saved.online.length, 2);
  songs.unpackOnline(saved.online);
  const { queue: back, lost } = unpackQueue(saved, (id) => songs.song(id) !== null);
  assert.equal(lost, false);
  assert.deepEqual(back.entries.map((entry) => entry.id), ids);
  songs.unpackOnline("nonsense");
  songs.unpackOnline([[5, online("low")], [2 ** 41, null]]);
  assert.equal(songs.song(2 ** 41), null);
  assert.equal(songs.song(5), null);
});

test("long online lists save only the songs around the current one", () => {
  const ids = Array.from({ length: 400 }, (_, i) => songs.adopt(online(`n${i}`)));
  const packed = songs.packOnline(build(ids, 390, false));
  assert.equal(packed.length, 100);
  assert.ok(packed.some(([id]) => id === ids[390]) && packed.some(([id]) => id === ids[399]) && packed.some(([id]) => id === ids[389]));
});
