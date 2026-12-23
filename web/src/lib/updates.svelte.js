import { api } from "./api.js";
import { toast, toastError } from "./ui.svelte.js";

let app = $state.raw({ state: "unsupported" });
let tools = $state.raw({ ffmpeg: true, busy: false, progress: 0, error: null });
let asking = $state(false);

export const updates = {
  /** {state: unsupported|idle|checking|available|downloading|ready|error, current, latest, progress, error, installFailed, blocked} */
  get app() {
    return app;
  },
  /** {ffmpeg: is it there?, busy, progress, error} */
  get tools() {
    return tools;
  },
  get asking() {
    return asking;
  },
};

export function putUpdate(next) {
  app = next;
}

export function putTools(next) {
  if (next.ffmpeg && tools.busy) toast("FFmpeg is ready. Downloads continue.");
  tools = next;
}

async function act(action) {
  asking = true;
  try {
    app = await api.post("/api/update", { action });
    return true;
  } catch (error) {
    toastError(error);
    return false;
  } finally {
    asking = false;
  }
}

export async function checkForUpdate() {
  if ((await act("check")) && app.state === "idle") toast("You have the newest SoloQ");
}
export const downloadUpdate = () => act("download");
export const installUpdate = () => act("install");

export async function getFfmpeg() {
  try {
    tools = await api.post("/api/tools/ffmpeg");
  } catch (error) {
    toastError(error);
  }
}
