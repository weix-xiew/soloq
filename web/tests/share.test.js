import assert from "node:assert/strict";
import { test } from "node:test";
import "./setup.js";
import { beatOf, lineAt, saveShift, shiftOf, sung, wordsOf } from "../src/lib/lyrics.js";
import { parseRoute } from "../src/lib/routes.js";
import { findShareCode, readShareCode, sharePath, toShareCode, youtubeLink } from "../src/lib/share.js";

const store = new Map();
globalThis.localStorage = { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) };

test("a playlist survives being sent through a chat", () => {
  const ids = ["lYBUbBu4W08", "_-_-_-_-_-_", "-aaaaaaaaa_"];
  const code = toShareCode("Žúr _2026_ 🎉", ids);
  assert.ok(!code.includes("_"));
  assert.equal(findShareCode(`pozri: ${code}\nčau`), code);
  assert.deepEqual(readShareCode(code), { name: "Žúr _2026_ 🎉", ids });
  const route = parseRoute(`#${sharePath(code)}`);
  assert.deepEqual([route.name, route.params.id], ["shared", code]);
});

test("a damaged code is noticed", () => {
  const code = toShareCode("Mix", ["lYBUbBu4W08", "s1Gv47ocBF8"]);
  for (const bad of [code.slice(0, -1), code.slice(0, -11), `${code}x`, "SOLOQLIST1/x/0/", "hello"]) assert.equal(readShareCode(bad), null, bad);
  assert.equal(findShareCode("https://youtu.be/lYBUbBu4W08"), null);
  assert.equal(readShareCode(toShareCode("", ["lYBUbBu4W08"])).name, "Shared playlist");
});

test("large playlists", () => {
  const many = Array.from({ length: 1200 }, (_, i) => String(i).padStart(11, "x"));
  assert.equal(readShareCode(toShareCode("All", many)).ids.length, 1000);
  assert.ok(toShareCode("Name", many.slice(0, 170)).length < 2000);
  assert.equal(youtubeLink(many).split(",").length, 50);
});

test("the line that is sung now", () => {
  const lines = [[1, "a"], [2.5, "b"], [2.5, "c"], [9, "d"]];
  assert.deepEqual([0, 1, 2.4, 2.5, 8.9, 100].map((at) => lineAt(lines, at)), [-1, 0, 0, 2, 2, 3]);
  assert.equal(lineAt([], 5), -1);
});

test("moved lyrics are remembered for each song", () => {
  assert.equal(shiftOf("a"), 0);
  assert.equal(saveShift("a", 0.5), 0.5);
  assert.equal(saveShift("b", 99), 15);
  assert.deepEqual([shiftOf("a"), shiftOf("b")], [0.5, 15]);
  saveShift("a", 0);
  assert.equal(shiftOf("a"), 0);
});

test("words of a line follow each other and stay inside it", () => {
  const lines = [[10, "hey beautiful world", 14, null], [15, "", null, null], [21, "a b", null, [[21, "a"], [22, "b"]]]];
  const words = wordsOf(lines, 0);
  assert.deepEqual(words.map((word) => word.text), ["hey", "beautiful", "world"]);
  assert.equal(words[0].start, 10);
  assert.ok(words.at(-1).end <= 14);
  words.slice(1).forEach((word, i) => assert.equal(word.start, words[i].end));
  assert.ok(words[1].end - words[1].start > words[0].end - words[0].start, "a longer word takes longer");
  assert.deepEqual(wordsOf(lines, 1).map((dot) => [dot.start, dot.end]), [[15, 17], [17, 19], [19, 21]]);
  const known = wordsOf(lines, 2);
  assert.deepEqual([known[0].start, known[0].end, known[1].start], [21, 22, 22]);
  assert.ok(known[1].end > 22 && known[1].end < 24);
});

test("a word fills from its beginning to its end", () => {
  assert.deepEqual([0, 1, 2, 3, 9].map((at) => sung({ start: 1, end: 3 }, at)), [0, 0, 0.5, 1, 1]);
});

test("short lines don't stretch over a long pause", () => {
  const [word] = wordsOf([[0, "hey"], [30, "you"]], 0);
  assert.ok(word.end < 1);
});

test("words go as slowly as the song", () => {
  const song = (gap) => [0, 1, 2, 3, 4, 5].map((i) => [i * gap, "la la la la", null, null]);
  const ends = [2, 8].map((gap) => wordsOf(song(gap), 1, beatOf(song(gap))).at(-1).end - gap);
  assert.ok(ends[0] > 1.7 && ends[0] <= 2);
  assert.ok(ends[1] > 7 && ends[1] <= 8);
  assert.ok(wordsOf([...song(2), [60, "end"]], 5, beatOf(song(2))).at(-1).end < 12.1, "a pause after a line isn't sung");
  assert.equal(beatOf([[0, "a"]]), 0.42);
});
