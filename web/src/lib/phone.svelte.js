import { api } from "./api.js";
import { toastError } from "./ui.svelte.js";

let status = $state.raw(null);
let busy = $state(false);

export const phone = {
  /** {on, error, link: what the QR code says, seen: {name, at} of the last phone}, null until it is known */
  get status() {
    return status;
  },
  get busy() {
    return busy;
  },
};

export function putPhone(next) {
  status = next;
}

export async function loadPhone() {
  try {
    status = await api.get("/api/phone");
  } catch (error) {
    toastError(error);
  }
}

/** "on", "off", or "renew" for a new code that disconnects every phone. */
export async function changePhone(action) {
  busy = true;
  try {
    status = await api.post("/api/phone", { action });
  } catch (error) {
    toastError(error);
  } finally {
    busy = false;
  }
}
