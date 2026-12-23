import assert from "node:assert/strict";
import { test } from "node:test";
import { fakeServer, track } from "./setup.js";

const { library, like, deleteTracks, onTracksRemoved, putLibrary, removeTracks, setLibrary } = await import("../src/lib/library.svelte.js");
const { playlists, putPlaylist, removeFromPlaylist, renamePlaylist, reorderPlaylist, setPlaylists } = await import("../src/lib/playlists.svelte.js");
const { ui } = await import("../src/lib/ui.svelte.js");

const artists = [{ id: 1, name: "Žofia", image: null, ytId: null }, { id: 2, name: "Adam", image: "pic", ytId: null }, { id: 3, name: "Nobody", image: null, ytId: null }];
const albums = [{ id: 1, title: "Second", artist: "Žofia", year: 2020 }, { id: 2, title: "First", artist: "Adam", year: 2024 }];
const reset = (tracks) => setLibrary({ tracks, albums, artists });
const ids = (list) => list.map((item) => item.id);
const last = (list) => list[list.length - 1];

test("lookups and lists", () => {
  reset([
    track(1, { albumId: 1, trackNo: 2, liked: 50, plays: 3, lastPlayed: 10, cover: "c1" }),
    track(2, { albumId: 1, trackNo: 1, liked: 60, plays: 9, lastPlayed: 5 }),
    track(3, { albumId: 2, artistIds: [2, 1] }),
  ]);
  assert.ok(library.loaded);
  assert.equal(library.track("2").id, 2);
  assert.equal(library.track(99), null);
  assert.equal(library.byVideo("v3").id, 3);
  assert.equal(library.byVideo("nope"), null);
  assert.deepEqual(ids(library.liked), [2, 1]);
  assert.deepEqual(ids(library.recentlyPlayed), [1, 2]);
  assert.deepEqual(ids(library.mostPlayed), [2, 1]);
  assert.deepEqual(ids(library.recentlyAdded), [3, 2, 1]);
  assert.deepEqual(ids(library.albumTracks(1)), [2, 1]);
  assert.deepEqual(ids(library.artistTracks(1)), [1, 2, 3]);
  assert.deepEqual(ids(library.artistAlbums(1)), [1], "one song alone is a single");
  assert.deepEqual(ids(library.artists), [2, 1], "sorted, without the one that has no songs");
  assert.deepEqual(ids(library.albums), [1]);
  assert.deepEqual(ids(library.singles), [2]);
  assert.deepEqual(ids(library.topArtists), [1]);
  assert.deepEqual(library.stats, { count: 3, seconds: 600 });
  assert.equal(library.artistCover(artists[0]), "/covers/c1");
  assert.equal(library.artistCover(artists[1], true), "/covers/pic?s");
});

test("events insert, replace and repeat without harm", () => {
  reset([track(1), track(2)]);
  const before = library.tracks;
  putLibrary({ tracks: [track(1)], albums: [], artists: [] });
  assert.equal(library.tracks, before, "nothing changed, nothing replaced");
  putLibrary({ tracks: [track(1, { title: "New", albumId: 2 }), track(3)], albums: [], artists: [] });
  assert.deepEqual(ids(library.tracks), [1, 2, 3]);
  assert.equal(library.tracks[1], before[1]);
  assert.deepEqual(ids(library.albumTracks(2)), [1]);
  assert.deepEqual(ids(library.search("new").tracks), [1]);
  assert.deepEqual(ids(library.search("someone first").tracks), [1], "found by album");
  removeTracks([1, 77]);
  assert.deepEqual(ids(library.tracks), [2, 3]);
  assert.equal(library.track(3).id, 3);
  assert.equal(library.byVideo("v1"), null);
  assert.deepEqual(library.albums, []);
});

test("a like shows at once and is taken back when the server refuses", async () => {
  reset([track(1), track(2, { liked: 5 })]);
  const calls = fakeServer(() => ({}));
  const sent = like([1, 2], true);
  assert.ok(library.track(1).liked);
  await sent;
  assert.deepEqual(calls.map((c) => c.body), [{ ids: [1], liked: true }], "only what changes");

  fakeServer(() => ({ status: 500, data: { error: "internal", message: "The disk is full." } }));
  await like([2], false);
  assert.equal(library.track(2).liked, 5);
  assert.equal(last(ui.toasts).text, "The disk is full.");
  assert.equal(last(ui.toasts).kind, "error");
});

test("the echo of an older change does not undo a newer one", async () => {
  reset([track(1)]);
  const answers = [];
  fakeServer(() => new Promise((resolve) => answers.push(() => resolve({}))));
  const first = like([1], true);
  const second = like([1], false);
  putLibrary({ tracks: [track(1, { liked: 123 })], albums: [], artists: [] });
  assert.equal(library.track(1).liked, null, "held back");
  putLibrary({ tracks: [track(1, { liked: null, plays: 7 })], albums: [], artists: [] });
  await new Promise(setImmediate);
  answers.forEach((answer) => answer());
  await Promise.all([first, second]);
  assert.equal(library.track(1).liked, null);
  assert.equal(library.track(1).plays, 7, "the last event is applied in the end");
});

test("files are released before the server deletes them", async () => {
  reset([track(1), track(2)]);
  const order = [];
  const stop = onTracksRemoved((gone) => order.push([...gone]));
  fakeServer((method, path) => void order.push(path));
  assert.equal(await deleteTracks([1]), true);
  assert.deepEqual(order.slice(0, 2), [[1], "/api/tracks/delete"]);
  assert.deepEqual(ids(library.tracks), [2]);
  stop();
});

test("playlists change at once and roll back", async () => {
  reset([track(1), track(2), track(3)]);
  const playlist = { id: 7, name: "Mix", trackIds: [1, 2, 3], addedAt: [10, 20, 30] };
  setPlaylists([playlist]);
  assert.deepEqual(ids(playlists.tracks(7)), [1, 2, 3]);
  assert.equal(playlists.tracks(7), playlists.tracks("7"), "remembered");

  let calls = fakeServer(() => ({}));
  const moving = reorderPlaylist(7, [3, 1]);
  assert.deepEqual(playlists.get(7).trackIds, [3, 1, 2]);
  assert.deepEqual(playlists.get(7).addedAt, [30, 10, 20]);
  await moving;
  assert.deepEqual(calls[0].body, { ids: [3, 1, 2] });

  fakeServer(() => ({ status: 404, data: { error: "not_found", message: "This playlist no longer exists." } }));
  const renaming = renamePlaylist(7, "Other");
  assert.equal(playlists.get(7).name, "Other");
  assert.equal(await renaming, false);
  assert.equal(playlists.get(7).name, "Mix");
  const removing = removeFromPlaylist(7, [1]);
  assert.deepEqual(playlists.get(7).trackIds, [3, 2]);
  await removing;
  assert.deepEqual(playlists.get(7).trackIds, [3, 1, 2]);

  putPlaylist({ ...playlist, name: "From the server" });
  assert.equal(playlists.get(7).name, "From the server");
});

test("10,000 songs: fast updates and search", () => {
  const words = "love night summer Čierna rain dance světlo gold heart river moon fire road blue dream".split(" ");
  const many = Array.from({ length: 10000 }, (_, i) =>
    track(i + 1, {
      title: `${words[i % 15]} ${words[(i * 7) % 15]} ${i}`,
      artist: `Artist ${i % 700}`,
      artistIds: [(i % 700) + 1],
      albumId: (i % 1200) + 1,
      trackNo: i % 12,
      plays: i % 5,
      liked: i % 9 ? null : i,
    }),
  );
  setLibrary({
    tracks: many,
    albums: Array.from({ length: 1200 }, (_, i) => ({ id: i + 1, title: `Album ${words[i % 15]} ${i}`, artist: `Artist ${i % 700}` })),
    artists: Array.from({ length: 700 }, (_, i) => ({ id: i + 1, name: `Artist ${i}` })),
  });
  const clock = (work) => {
    const from = performance.now();
    work();
    return performance.now() - from;
  };
  const first = clock(() => library.search("love"));
  for (const text of ["l", "lo", "lov", "love", "love a", "artist 12"]) library.search(text);
  const typing = ["n", "ni", "nig", "night", "cierna r", "artist", "a", "e", "svetlo 12"].map((text) => clock(() => library.search(text)));
  const update = clock(() => {
    putLibrary({ tracks: [{ ...many[5000], plays: 99 }], albums: [], artists: [] });
    void [library.liked, library.mostPlayed, library.albums, library.track(5001)];
  });
  const after = clock(() => library.search("love"));
  console.log(
    `first search ${first.toFixed(1)} ms, keystroke max ${Math.max(...typing).toFixed(1)} ms, ` +
      `one song updated ${update.toFixed(1)} ms, next search ${after.toFixed(1)} ms`,
  );
  assert.ok(Math.max(...typing) < 25);
  assert.ok(update < 25);
});
