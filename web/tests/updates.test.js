import assert from "node:assert/strict";
import { test } from "node:test";
import { fakeServer } from "./setup.js";

const u = await import("../src/lib/updates.svelte.js");
const { ui } = await import("../src/lib/ui.svelte.js");

test("asking for updates", async () => {
  const calls = fakeServer(() => ({ state: "idle", current: "1.0.0" }));
  await u.checkForUpdate();
  assert.equal(ui.toasts.at(-1).text, "You have the newest SoloQ");
  u.putUpdate({ state: "ready", latest: "1.1.0" });
  await u.installUpdate();
  assert.deepEqual(calls.map((call) => call.body.action), ["check", "install"]);
  fakeServer(() => ({ status: 503, data: { error: "offline", message: "No internet." } }));
  await u.checkForUpdate();
  assert.equal(ui.toasts.at(-1).text, "No internet.");
  assert.equal(u.updates.asking, false);
});

test("FFmpeg says when it is there", async () => {
  fakeServer(() => ({ ffmpeg: false, busy: true, progress: 0 }));
  await u.getFfmpeg();
  assert.equal(u.updates.tools.busy, true);
  u.putTools({ ffmpeg: true, busy: false });
  assert.match(ui.toasts.at(-1).text, /FFmpeg is ready/);
});
