import { saveSettings } from "./settings.svelte.js";
import { openDialog } from "./ui.svelte.js";

let asking = null;

async function ask() {
  return (await openDialog("rights")) === true && (await saveSettings({ rights_ack: true }));
}

/** Runs a download request. The first one ever asks for the rights confirmation; null means it was declined. */
export async function withRights(request) {
  try {
    return await request();
  } catch (error) {
    if (error.code !== "rights_required") throw error;
  }
  asking ??= ask().finally(() => (asking = null));
  return (await asking) ? request() : null;
}
