import { like } from "./library.svelte.js";
import { isYouTubeLink } from "./links.js";
import { findShareCode, sharePath } from "./share.js";
import {
  cycleRepeat, next, player, previous, setVolume, toggle, toggleMute, toggleShuffle,
} from "./player.svelte.js";
import { back, forward, navigate, router } from "./router.svelte.js";
import { change, look, resetLook } from "./theme.svelte.js";
import { closeDialog, closeMenu, closeNowPlaying, openNowPlaying, toggleQueue, ui } from "./ui.svelte.js";

const TEXT = "input:not([type=checkbox], [type=radio], [type=range], [type=button], [type=file]), textarea, select, [contenteditable]";
const PRESSABLE = "button, a, summary, input, [role=menuitem], [role=option], [role=tab], [role=switch]";

const isTyping = (target) => target instanceof Element && target.closest(TEXT) !== null;

/** Shows the lyrics of the current song, or hides them again. */
export function toggleLyrics() {
  if (ui.nowPlaying) return change({ lyrics: !look.theme.lyrics });
  if (!look.theme.lyrics) change({ lyrics: true });
  openNowPlaying();
}

const KEYS = {
  m: toggleMute,
  s: toggleShuffle,
  r: cycleRepeat,
  q: toggleQueue,
  f: () => (ui.nowPlaying === "screen" ? closeNowPlaying() : player.current && openNowPlaying("screen")),
  t: () => player.current && toggleLyrics(),
  l: () => player.current && !player.current.online && like([player.current.id], !player.current.liked),
};

const CTRL_KEYS = {
  ArrowLeft: previous,
  ArrowRight: next,
  ArrowUp: () => setVolume(player.volume + 0.05),
  ArrowDown: () => setVolume(player.volume - 0.05),
};

const ALT_KEYS = { ArrowLeft: back, ArrowRight: forward };

/** Escape closes one thing at a time, the one on top first. Returns whether there was any. */
function closeTop(typing) {
  if (ui.menu) closeMenu();
  else if (ui.dialog) closeDialog(null);
  else if (typing) return false;
  else if (ui.nowPlaying) closeNowPlaying();
  else if (ui.queueOpen) toggleQueue();
  else return false;
  return true;
}

function focusSearch() {
  closeNowPlaying();
  if (router.name !== "search") navigate("/search");
  // The view is rendered before the next task.
  setTimeout(() => {
    const field = document.querySelector("main input");
    field?.focus();
    field?.select();
  });
}

export function installShortcuts() {
  const controller = new AbortController();
  const { signal } = controller;
  let tabbing = false; // a focused button only owns the space bar when it was reached with the keyboard

  function run(event, action) {
    event.preventDefault();
    action();
  }

  function onkeydown(event) {
    if (event.defaultPrevented || event.isComposing) return;
    const typing = isTyping(event.target);
    if (event.key === "Tab") tabbing = true;
    // Works everywhere: it is the way out when someone's own CSS has hidden the interface.
    if (event.ctrlKey && event.altKey && event.code === "Digit0") return run(event, resetLook);
    if (event.key === "Escape") return closeTop(typing) && event.preventDefault();
    if (ui.dialog || ui.menu) return;

    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
    if (event.ctrlKey && !event.altKey && !event.metaKey && !event.shiftKey) {
      if (key === "k") return run(event, focusSearch);
      if (!typing && Object.hasOwn(CTRL_KEYS, key)) run(event, CTRL_KEYS[key]);
      return;
    }
    if (event.altKey && !event.ctrlKey && !event.metaKey) {
      if (Object.hasOwn(ALT_KEYS, key)) run(event, ALT_KEYS[key]);
      return;
    }
    if (typing || event.ctrlKey || event.altKey || event.metaKey || event.repeat) return;
    if (key === " ") {
      if (tabbing && event.target.closest?.(PRESSABLE)) return;
      return run(event, toggle);
    }
    if (!event.shiftKey && Object.hasOwn(KEYS, key)) run(event, KEYS[key]);
  }

  function onpaste(event) {
    if (isTyping(event.target) || ui.dialog || ui.menu) return;
    const text = event.clipboardData?.getData("text/plain").trim();
    const code = findShareCode(text);
    if (!code && !isYouTubeLink(text)) return;
    event.preventDefault();
    closeNowPlaying();
    if (code) return navigate(sharePath(code));
    navigate(`/search?q=${encodeURIComponent(text)}`);
  }

  function onmouse(event) {
    if (event.button !== 3 && event.button !== 4) return;
    event.preventDefault(); // the web view would navigate as well
    if (event.type === "mouseup" && !ui.dialog) (event.button === 3 ? back : forward)();
  }

  addEventListener("keydown", onkeydown, { signal });
  addEventListener("pointerdown", () => (tabbing = false), { signal, capture: true });
  addEventListener("paste", onpaste, { signal });
  addEventListener("mousedown", onmouse, { signal });
  addEventListener("mouseup", onmouse, { signal });
  return () => controller.abort();
}
