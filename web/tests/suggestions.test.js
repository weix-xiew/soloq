import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { fakeServer, track } from "./setup.js";

const { putLibrary, setLibrary } = await import("../src/lib/library.svelte.js");
const { putPlaylist, setPlaylists } = await import("../src/lib/playlists.svelte.js");
const { keepSuggesting, loadSuggestions, openSuggestions, suggestionsFor } = await import("../src/lib/suggestions.svelte.js");
const { dismissToast, ui } = await import("../src/lib/ui.svelte.js");

const online = (n) => ({ videoId: `v${n}`, title: `Song ${n}`, artists: [{ name: "Someone", id: null }] });
const answer = (...numbers) => ({ tracks: numbers.map(online), basedOn: ["Someone"] });
const videos = (playlist) => suggestionsFor(playlist).tracks?.map((song) => song.videoId);
const range = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => from + i);

let created = 100; // every test has its own playlist
let mine;

beforeEach(() => {
  created += 1;
  mine = { id: 1, name: "Mine", created, trackIds: [1], addedAt: [1] };
  setLibrary({ tracks: [track(1)], albums: [], artists: [] });
  setPlaylists([mine]);
  for (const { id } of ui.toasts) dismissToast(id);
});

function add(...numbers) {
  putLibrary({ tracks: numbers.map((n) => track(n)), albums: [], artists: [] });
  mine = { ...mine, trackIds: [...mine.trackIds, ...numbers] };
  putPlaylist(mine);
}

test("loaded once, and again only when asked", async () => {
  const calls = fakeServer((_, path) => (path.endsWith("?more=1") ? answer(20, 21) : answer(10, 11)));
  assert.equal(suggestionsFor(mine).tracks, null);
  const first = keepSuggesting(mine);
  assert.equal(suggestionsFor(mine).loading, true);
  keepSuggesting(mine);
  await first;
  await keepSuggesting(mine);
  assert.deepEqual(videos(mine), ["v10", "v11"]);
  assert.deepEqual(suggestionsFor(mine).basedOn, ["Someone"]);
  assert.equal(calls.length, 1);
  await loadSuggestions(mine, { more: true });
  assert.deepEqual(videos(mine), ["v20", "v21"]);
  assert.equal(calls.length, 2);
});

test("added songs disappear, and new ones come when few are left", async () => {
  const calls = fakeServer(() => (calls.length > 1 ? answer(30) : answer(...range(10, 18))));
  await keepSuggesting(mine);
  add(10, 11);
  await keepSuggesting(mine);
  assert.equal(videos(mine).length, 7);
  assert.equal(calls.length, 1);
  add(12, 13, 14, 15);
  await keepSuggesting(mine);
  assert.deepEqual(videos(mine), ["v30"]);
  await keepSuggesting(mine);
  assert.equal(calls.length, 2, "a short list is all there is");
});

test("a failed first load says why and can be repeated", async () => {
  let broken = true;
  const calls = fakeServer(() => (broken ? { status: 503, data: { error: "offline", message: "No internet." } } : answer(10)));
  await keepSuggesting(mine);
  assert.equal(suggestionsFor(mine).error.code, "offline");
  assert.equal(suggestionsFor(mine).tracks, null);
  assert.equal(ui.toasts.length, 0);
  await keepSuggesting(mine);
  assert.equal(calls.length, 1, "it doesn't repeat itself");
  broken = false;
  await keepSuggesting(mine, { retry: true });
  assert.equal(suggestionsFor(mine).error, null);
  assert.deepEqual(videos(mine), ["v10"]);
});

test("a failed refresh keeps the list", async () => {
  fakeServer((_, path) => (path.endsWith("?more=1") ? { status: 502, data: { error: "youtube", message: "Not now." } } : answer(10)));
  await keepSuggesting(mine);
  openSuggestions(mine);
  await loadSuggestions(mine, { more: true });
  assert.deepEqual(videos(mine), ["v10"]);
  assert.equal(suggestionsFor(mine).error, null);
  assert.equal(suggestionsFor(mine).open, true);
  assert.deepEqual(ui.toasts.map((toast) => toast.text), ["Not now."]);
});

test("a new playlist with the id of a deleted one starts empty", async () => {
  fakeServer(() => answer(10));
  await keepSuggesting(mine);
  assert.equal(suggestionsFor({ ...mine, created: created + 1000 }).tracks, null);
});
