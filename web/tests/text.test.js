import assert from "node:assert/strict";
import { test } from "node:test";
import { thumbUrl } from "../src/lib/api.js";
import { ago, bytes, duration, plural, speed, time } from "../src/lib/format.js";
import { isYouTubeLink } from "../src/lib/links.js";
import { parseRoute } from "../src/lib/routes.js";
import { indexEntry, normalize, searchIndex } from "../src/lib/search.js";

test("formatters", () => {
  assert.deepEqual([0, 5, 65, 3723.9, NaN, -1].map(time), ["0:00", "0:05", "1:05", "1:02:03", "0:00", "0:00"]);
  assert.deepEqual([12, 59.6 * 60, 4320, 7200].map(duration), ["12 sec", "1 hr", "1 hr 12 min", "2 hr"]);
  assert.deepEqual([0, 900, 2048, 3.5 * 1024 ** 2, 250 * 1024 ** 3].map(bytes), ["0 B", "900 B", "2.0 KB", "3.5 MB", "250 GB"]);
  assert.equal(speed(1.25 * 1024 ** 2), "1.3 MB/s");
  assert.deepEqual([plural(1, "song"), plural(0, "song"), plural(12000, "song"), plural(2, "entry", "entries")], [
    "1 song", "0 songs", "12,000 songs", "2 entries",
  ]);
});

test("ago", () => {
  const now = Date.now() / 1000;
  assert.equal(ago(now - 5), "Just now");
  assert.equal(ago(now - 300), "5 min ago");
  const noon = (days) => new Date(new Date().setHours(12, 0, 0, 0) - days * 86400000).getTime() / 1000;
  assert.equal(ago(noon(3)), "3 days ago");
  assert.equal(ago(noon(8)), "1 week ago");
  assert.equal(ago(noon(20)), "2 weeks ago");
  assert.equal(ago(Date.UTC(2020, 2, 12, 12) / 1000), "12 Mar 2020");
  assert.equal(ago(null), "");
});

test("routes", () => {
  assert.deepEqual(parseRoute(""), { name: "home", params: {}, query: {} });
  assert.deepEqual(parseRoute("#/playlist/3"), { name: "playlist", params: { id: 3 }, query: {} });
  assert.deepEqual(parseRoute("#/yt/album/MPREb_%2F1"), { name: "ytAlbum", params: { id: "MPREb_/1" }, query: {} });
  assert.deepEqual(parseRoute(`#/search?q=${encodeURIComponent("AC/DC & č+?=1")}&type=songs`).query, { q: "AC/DC & č+?=1", type: "songs" });
  assert.equal(parseRoute("#/library?tab=albums").query.tab, "albums");
  for (const bad of ["#/nope", "#/playlist", "#/playlist/abc", "#/album/1/2"]) assert.equal(parseRoute(bad).name, "home", bad);
  assert.equal(parseRoute("#/yt/artist/%E0%A4%A").name, "ytArtist", "a broken escape does not throw");
});

test("YouTube links", () => {
  for (const link of ["https://www.youtube.com/watch?v=abc", "music.youtube.com/playlist?list=1", "https://youtu.be/abc", " https://m.youtube.com/shorts/a "]) {
    assert.ok(isYouTubeLink(link), link);
  }
  for (const text of ["", null, "hello world", "https://example.com/youtube.com", "https://notyoutube.com/watch?v=1", "youtube.com", "youtube"]) {
    assert.ok(!isYouTubeLink(text), String(text));
  }
});

test("thumbnail sizes", () => {
  const sized = "=w200-h200-p-l90-rj";
  assert.equal(thumbUrl("https://lh3.googleusercontent.com/abc=w60-h60-l90-rj", 200), `https://lh3.googleusercontent.com/abc${sized}`);
  assert.equal(thumbUrl("https://yt3.ggpht.com/abc-d_e=s88-c-k", 200), `https://yt3.ggpht.com/abc-d_e${sized}`);
  assert.equal(thumbUrl("https://i.ytimg.com/vi/x/hq.jpg?a=1", 200), "https://i.ytimg.com/vi/x/hq.jpg?a=1");
  assert.equal(thumbUrl(null, 200), null);
});

test("normalising names", () => {
  assert.equal(normalize("Žlutý Kůň – Déjà Vu!"), "zluty kun deja vu");
  assert.equal(normalize("Don't / AC/DC"), "dont ac dc");
  assert.equal(normalize("Łódź Straße Møl"), "lodz strasse mol");
  assert.equal(normalize("!!!"), "!!!");
});

test("search needs every word and puts the best match first", () => {
  const list = [
    ["Hello Again", "Ella"], ["Hello", "Adele"], ["Someone Like You", "Adele"], ["Othello", "Band"], ["Ďaleko", "Hex"],
  ].map(([title, artist]) => indexEntry(title, title, artist));
  assert.deepEqual(searchIndex(list, "hello", 10), ["Hello", "Hello Again", "Othello"]);
  assert.deepEqual(searchIndex(list, "adele hel", 10), ["Hello"]);
  assert.deepEqual(searchIndex(list, "DALEKO", 10), ["Ďaleko"]);
  assert.deepEqual(searchIndex(list, "hello nobody", 10), []);
  assert.deepEqual(searchIndex(list, "  ", 10), []);
  assert.equal(searchIndex(list, "e", 2).length, 2);
});
