// Lets Node import the rune modules (.svelte.js) of src/lib directly.
import { readFileSync } from "node:fs";
import { registerHooks } from "node:module";
import { fileURLToPath } from "node:url";
import { compileModule } from "svelte/compiler";

registerHooks({
  load(url, context, next) {
    if (!url.endsWith(".svelte.js")) return next(url, context);
    const filename = fileURLToPath(url);
    const { js } = compileModule(readFileSync(filename, "utf8"), { filename, generate: "client" });
    return { format: "module", source: js.code, shortCircuit: true };
  },
});

// Toasts and the like must not keep a finished test run waiting.
const { setTimeout: start } = globalThis;
globalThis.setTimeout = (run, ms, ...args) => (ms > 1000 ? start(run, ms, ...args).unref() : start(run, ms, ...args));

export const track = (id, fields = {}) => ({
  id,
  videoId: `v${id}`,
  title: `Song ${id}`,
  artist: "Someone",
  artistIds: [1],
  albumId: null,
  trackNo: null,
  duration: 200,
  cover: null,
  color: null,
  added: 1000 + id,
  liked: null,
  plays: 0,
  lastPlayed: null,
  missing: false,
  ...fields,
});

/** Replaces fetch. `answer(method, path, body)` returns {status, data}, or data alone. Returns the recorded calls. */
export function fakeServer(answer) {
  const calls = [];
  globalThis.fetch = async (path, { method, body }) => {
    const call = { method, path, body: typeof body === "string" ? JSON.parse(body) : body };
    calls.push(call);
    const result = (await answer(method, path, call.body)) ?? {};
    const { status, data } = "status" in result ? result : { status: 200, data: result };
    return { ok: status < 400, status, json: async () => data };
  };
  return calls;
}
