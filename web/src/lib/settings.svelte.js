import { api } from "./api.js";
import { toastError } from "./ui.svelte.js";

let saved = $state.raw({});
let unsaved = $state.raw([]); // changes on their way to the server, oldest first
let info = $state.raw(null);

const values = $derived(Object.assign({}, saved, ...unsaved));

export const settings = {
  get values() {
    return values;
  },
  /** {version, desktop, ffmpeg} | null */
  get info() {
    return info;
  },
};

export function putSettings(next) {
  saved = next;
}

export function putInfo(next) {
  info = next;
}

/** Applies at once. Resolves to false, after a toast, when the server refuses; the old value is back then. */
export async function saveSettings(changes) {
  unsaved = [...unsaved, changes];
  try {
    saved = await api.patch("/api/settings", changes);
    return true;
  } catch (error) {
    toastError(error);
    return false;
  } finally {
    unsaved = unsaved.filter((c) => c !== changes);
  }
}
