import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { fakeServer } from "./setup.js";

const { download, downloads, putJob, setDownloads } = await import("../src/lib/downloads.svelte.js");
const { settings, putSettings, saveSettings } = await import("../src/lib/settings.svelte.js");
const { askConfirm, askText, closeDialog, dismissToast, openDialog, toast, ui } = await import("../src/lib/ui.svelte.js");

const song = (videoId, fields) => ({ videoId, title: `Title ${videoId}`, artists: [], available: true, ...fields });
const dup = (videoId, reason, trackId = 1) => ({ videoId, reason, trackId });
const refuse = { status: 409, data: { error: "rights_required", message: "Confirm first." } };
const toasts = () => ui.toasts.map((t) => t.text);
const settle = () => new Promise(setImmediate);

beforeEach(() => {
  for (const { id } of ui.toasts) dismissToast(id);
  putSettings({ rights_ack: true, crossfade: 4 });
});

/** Runs download() against a fixed answer and returns the toast. */
async function say(tracks, result) {
  fakeServer(() => ({ queued: 0, duplicates: [], playlistId: null, ...result }));
  await download(tracks);
  const shown = ui.toasts.at(-1);
  dismissToast(shown.id);
  return shown;
}

test("the first download asks for the rights confirmation once and goes on", async () => {
  putSettings({ rights_ack: false });
  let allowed = false;
  const calls = fakeServer((method, path, body) => {
    if (path === "/api/settings") {
      allowed = body.rights_ack;
      return { rights_ack: true };
    }
    return allowed ? { queued: 1, duplicates: [], playlistId: null } : refuse;
  });
  const both = [download([song("a")]), download([song("b")])];
  await settle();
  assert.equal(ui.dialog.name, "rights");
  closeDialog(true);
  const results = await Promise.all(both);
  assert.deepEqual(results.map((r) => r.queued), [1, 1]);
  assert.equal(calls.filter((c) => c.path === "/api/settings").length, 1);
  assert.equal(calls.filter((c) => c.path === "/api/downloads").length, 4);
  assert.equal(settings.values.rights_ack, true);
  assert.equal(ui.dialog, null);
});

test("declining sends nothing more and says nothing", async () => {
  for (const answer of [false, null]) {
    const calls = fakeServer(() => refuse);
    const result = download([song("a")]);
    await settle();
    closeDialog(answer);
    assert.equal(await result, null);
    assert.equal(calls.length, 1);
    assert.deepEqual(toasts(), []);
  }
});

test("messages", async () => {
  const many = Array.from({ length: 24 }, (_, i) => song(`s${i}`));
  const text = async (...args) => (await say(...args)).text;
  assert.equal(await text([song("a")], { queued: 1 }), "Downloading Title a");
  assert.equal(await text(many, { queued: 24 }), "Downloading 24 songs");
  assert.equal(await text([song("a")], { duplicates: [dup("a", "same")] }), "Already in your library");
  assert.equal(await text([song("a")], { duplicates: [dup("a", "same", null)] }), "Already in your downloads");
  assert.equal(await text(many.slice(0, 3), { duplicates: many.slice(0, 3).map((s) => dup(s.videoId, "same")) }), "All 3 songs are already in your library");
  assert.equal(await text(many, { queued: 23, duplicates: [dup("s1", "same")] }), "Downloading 23 songs. 1 is already in your library.");
  assert.equal(await text(many.slice(0, 2), { queued: 1, duplicates: [dup("s0", "same")] }), "Downloading Title s1. 1 is already in your library.");
  assert.equal(await text(many, { queued: 20, duplicates: [dup("s1", "same"), dup("s2", "same"), dup("s3", "similar"), dup("s4", "similar")] }),
    "Downloading 20 songs. 2 are already in your library. 2 look like songs you already have.");
});

test("a look-alike can be downloaded anyway, into the playlist that was just made", async () => {
  const tracks = [song("a"), song("b")];
  const calls = fakeServer((method, path, body) =>
    body.force ? { queued: 1, duplicates: [], playlistId: 9 } : { queued: 1, duplicates: [dup("b", "similar")], playlistId: 9 },
  );
  await download(tracks, { playlist: { name: "Mix", sourceId: "PL1" } });
  const [shown] = ui.toasts;
  assert.equal(shown.text, "Downloading Title a. 1 looks like a song you already have.");
  assert.equal(shown.action.label, "Download anyway");
  await shown.action.run();
  assert.deepEqual(calls[1].body, { tracks: [tracks[1]], playlist: { id: 9 }, force: true });
});

test("unavailable songs are left out, errors are shown", async () => {
  let calls = fakeServer(() => ({ queued: 1, duplicates: [] }));
  await download([song("a", { available: false }), song("b")]);
  assert.deepEqual(calls[0].body.tracks.map((t) => t.videoId), ["b"]);
  assert.equal(await download([song("a", { available: false })]), null);
  assert.equal(calls.length, 1);

  fakeServer(() => ({ status: 503, data: { error: "offline", message: "You're offline." } }));
  assert.equal(await download([song("a")]), null);
  assert.equal(ui.toasts.at(-1).text, "You're offline.");
});

test("the download list", () => {
  const job = (id, status, progress = 0, videoId = `v${id}`) => ({ id, status, progress, videoId });
  setDownloads({ paused: true, jobs: [job(1, "done", 1), job(2, "downloading", 0.5), job(3, "queued")] });
  assert.equal(downloads.active, 2);
  assert.equal(downloads.progress, 0.25);
  assert.equal(downloads.paused, true);
  putJob(job(2, "converting", 1));
  putJob(job(4, "queued", 0, "v1"));
  assert.deepEqual(downloads.jobs.map((j) => j.status), ["done", "converting", "queued", "queued"]);
  assert.equal(downloads.byVideo("v1").id, 4, "the newest job of a video");
  putJob(job(1, "done", 1));
  assert.equal(downloads.byVideo("v1").id, 4);
  assert.equal(downloads.byVideo("none"), undefined);
});

test("settings apply at once and roll back", async () => {
  fakeServer((method, path, body) => ({ crossfade: body.crossfade }));
  const saving = saveSettings({ crossfade: 7 });
  assert.equal(settings.values.crossfade, 7);
  assert.equal(await saving, true);
  fakeServer(() => ({ status: 400, data: { error: "invalid", message: "No." } }));
  const failing = saveSettings({ crossfade: 99 });
  assert.equal(settings.values.crossfade, 99);
  assert.equal(await failing, false);
  assert.equal(settings.values.crossfade, 7);
});

test("one dialog at a time", async () => {
  const first = askConfirm({ title: "Sure?" });
  const second = askText({ title: "Name" });
  assert.equal(await first, false);
  closeDialog("  Mix ");
  assert.equal(await second, "Mix");
  const third = openDialog("shortcuts");
  closeDialog();
  assert.equal(await third, null);
});

test("toasts: at most three, repeated ones stay single", () => {
  for (const text of ["a", "b", "b", "c", "d"]) toast(text);
  assert.deepEqual(toasts(), ["b", "c", "d"]);
});
