import assert from "node:assert/strict";
import { test } from "node:test";
import "./setup.js";
import { lineAt, saveShift, shiftOf } from "../src/lib/lyrics.js";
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
