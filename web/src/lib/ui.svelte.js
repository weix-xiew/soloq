const MAX_TOASTS = 3;

let menu = $state.raw(null);
let toasts = $state.raw([]);
let dialog = $state.raw(null);
let move = $state.raw(null);
let queueOpen = $state(false);
let nowPlaying = $state(false); // false | "window" | "screen"
let online = $state(globalThis.navigator?.onLine !== false);

export const ui = {
  /** {x, y, items} | null */
  get menu() {
    return menu;
  },
  /** [{id, text, kind, action}] */
  get toasts() {
    return toasts;
  },
  /** {name, props} | null */
  get dialog() {
    return dialog;
  },
  /** Progress of moving the music folder: {done, total, failed, finished} | null */
  get move() {
    return move;
  },
  get queueOpen() {
    return queueOpen;
  },
  get nowPlaying() {
    return nowPlaying;
  },
  get online() {
    return online;
  },
};

// -- context menu ------------------------------------------------------------

/** Opens at the pointer for an event, below the element otherwise. */
export function openMenu(target, items) {
  if (target instanceof Event) {
    target.preventDefault();
    target.stopPropagation();
    // The menu key and Shift+F10 send a contextmenu event without a useful position.
    const keyboard = target.clientX === 0 && target.clientY === 0 && target.target instanceof Element;
    if (!keyboard) {
      menu = { x: target.clientX, y: target.clientY, items };
      return;
    }
    target = target.target;
  }
  const box = target.getBoundingClientRect();
  menu = { x: box.left, y: box.bottom + 4, items };
}

export function closeMenu() {
  menu = null;
}

// -- toasts ------------------------------------------------------------------

let lastToast = 0;
const timers = new Map();

export function toast(text, { kind = "info", action = null } = {}) {
  // Saying the same thing twice only keeps the first message up for longer.
  const same = toasts.find((t) => t.text === text && t.kind === kind);
  const id = same?.id ?? ++lastToast;
  const next = { id, text, kind, action };
  toasts = same ? toasts.map((t) => (t === same ? next : t)) : [...toasts, next];
  while (toasts.length > MAX_TOASTS) dismissToast(toasts[0].id);
  clearTimeout(timers.get(id));
  timers.set(id, setTimeout(dismissToast, action ? 8000 : 4000, id));
  return id;
}

export function dismissToast(id) {
  clearTimeout(timers.get(id));
  timers.delete(id);
  toasts = toasts.filter((t) => t.id !== id);
}

/** Shows the server's own message for a failed request. */
export function toastError(error) {
  toast(error?.message || "Something went wrong. Try again.", { kind: "error" });
}

// -- dialogs -----------------------------------------------------------------

let answer = null;

/** Only one dialog at a time: opening another one dismisses the first. */
export function openDialog(name, props = {}) {
  closeDialog(null);
  menu = null;
  dialog = { name, props };
  return new Promise((resolve) => (answer = resolve));
}

export function closeDialog(result = null) {
  const resolve = answer;
  answer = null;
  dialog = null;
  resolve?.(result);
}

export async function askConfirm({ title, body, confirm, danger }) {
  return (await openDialog("confirm", { title, body, confirm, danger })) === true;
}

export async function askText({ title, value, placeholder, confirm }) {
  const text = await openDialog("text", { title, value, placeholder, confirm });
  return (typeof text === "string" && text.trim()) || null;
}

// -- panels ------------------------------------------------------------------

export function toggleQueue() {
  queueOpen = !queueOpen;
}

/** The page of the current song, inside the window or on the whole screen. */
export function openNowPlaying(size = "window") {
  nowPlaying = size;
}

export function closeNowPlaying() {
  nowPlaying = false;
}

let moveTimer = 0;

export function setMove(progress) {
  clearTimeout(moveTimer);
  move = progress;
  if (progress?.finished) moveTimer = setTimeout(() => (move = null), 4000);
}

export function watchConnection() {
  const update = () => (online = navigator.onLine);
  addEventListener("online", update);
  addEventListener("offline", update);
  update();
}
