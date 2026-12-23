import { untrack } from "svelte";

const THRESHOLD = 5; // px before a press becomes a drag
const EDGE = 56; // px from the edge of a list where it starts to scroll
const MAX_SPEED = 1100; // px per second

let active = $state.raw(null);
let over = $state(null);
let after = $state(false);

export const drag = {
  /** {type, ids, label, count, x, y} | null */
  get active() {
    return active;
  },
  /** Id of the drop zone under the pointer, or null. */
  get over() {
    return over;
  },
  /** For zones with `sort`: the pointer is in the lower half. */
  get after() {
    return after;
  },
};

const sources = new WeakMap(); // node -> getPayload
const zones = new WeakMap(); // node -> options

const INTERACTIVE = "button, input, textarea, select, a, [contenteditable], [role=slider]";

/**
 * Attachment. `getPayload()` returns {type, ids, label}, or null to refuse.
 * The press is followed on the window, so the node may be unmounted or attached again during a drag.
 */
export function draggable(getPayload) {
  return (node) => {
    sources.set(node, getPayload);
    const down = (event) => press(node, event);
    // The browser's own link and image dragging would take the pointer away.
    const block = (event) => event.preventDefault();
    node.addEventListener("pointerdown", down);
    node.addEventListener("dragstart", block);
    return () => {
      node.removeEventListener("pointerdown", down);
      node.removeEventListener("dragstart", block);
      if (sources.get(node) === getPayload) sources.delete(node);
    };
  };
}

/**
 * Attachment. `accepts` lists payload types, `onDrop(payload, {after})` runs on release.
 * With `sort`, `drag.after` tells whether to insert before or after this item.
 */
export function dropzone(options) {
  return (node) => {
    zones.set(node, options);
    return () => {
      if (zones.get(node) === options) zones.delete(node);
    };
  };
}

let end = null; // stops listening for the current press

function press(node, event) {
  if (event.button !== 0 || event.pointerType === "touch" || end) return;
  const control = event.target.closest(INTERACTIVE);
  if (control && control !== node && node.contains(control)) return;

  const pointer = event.pointerId;
  const startX = event.clientX;
  const startY = event.clientY;
  let getPayload = sources.get(node);
  let target = null;
  let frame = 0;
  let lastFrame = 0;
  let scroller = null;

  function begin() {
    getPayload = sources.get(node) ?? getPayload;
    const payload = getPayload();
    if (!payload?.ids?.length) return false;
    // Capture on the root element: it is never unmounted, and nothing below gets hover effects or a click.
    document.documentElement.setPointerCapture(pointer);
    getSelection()?.removeAllRanges();
    document.body.classList.add("dragging");
    active = { ...payload, count: payload.ids.length, x: startX, y: startY };
    frame = requestAnimationFrame(scroll);
    return true;
  }

  function locate() {
    const { x, y, type } = active;
    const hit = document.elementFromPoint(x, y);
    let found = null;
    for (let element = hit; element && !found; element = element.parentElement) {
      if (zones.get(element)?.accepts.includes(type)) found = element;
    }
    target = found;
    const options = found && zones.get(found);
    over = options?.id ?? null;
    if (options?.sort) {
      const box = found.getBoundingClientRect();
      after = y > box.top + box.height / 2;
    } else {
      after = false;
    }
    return hit;
  }

  function scroll(now) {
    frame = requestAnimationFrame(scroll);
    const seconds = Math.min(0.05, (now - lastFrame) / 1000);
    lastFrame = now;
    const { x, y } = active;
    scroller = scrollable(document.elementFromPoint(x, y)) ?? scroller;
    if (!scroller?.isConnected) return;
    const box = scroller.getBoundingClientRect();
    if (x < box.left || x > box.right) return;
    const up = box.top + EDGE - y;
    const down = y - (box.bottom - EDGE);
    const depth = Math.min(1, Math.max(up, down) / EDGE);
    if (depth <= 0) return;
    const before = scroller.scrollTop;
    scroller.scrollTop += Math.sign(down - up) * Math.max(1, depth * depth * MAX_SPEED * seconds);
    if (scroller.scrollTop !== before) locate();
  }

  function move(event) {
    if (event.pointerId !== pointer) return;
    if (!active) {
      if (Math.hypot(event.clientX - startX, event.clientY - startY) < THRESHOLD) return;
      if (!begin()) return finish();
    }
    active = { ...active, x: event.clientX, y: event.clientY };
    locate();
  }

  function up(event) {
    if (event.pointerId !== pointer) return;
    if (!active) return finish();
    active = { ...active, x: event.clientX, y: event.clientY };
    locate();
    const { type, ids, label } = active;
    const options = target && zones.get(target);
    const place = { after };
    finish();
    options?.onDrop({ type, ids, label }, place);
  }

  function key(event) {
    if (event.key !== "Escape" || !active) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    finish();
  }

  function finish() {
    controller.abort();
    end = null;
    cancelAnimationFrame(frame);
    if (!active) return;
    // The click that follows a drag is not meant for whatever is below the pointer.
    const swallow = (click) => {
      click.preventDefault();
      click.stopImmediatePropagation();
    };
    addEventListener("click", swallow, { capture: true, once: true });
    setTimeout(() => removeEventListener("click", swallow, { capture: true }), 0);
    if (document.documentElement.hasPointerCapture(pointer)) document.documentElement.releasePointerCapture(pointer);
    document.body.classList.remove("dragging");
    active = null;
    over = null;
    after = false;
  }

  const controller = new AbortController();
  const options = { capture: true, signal: controller.signal };
  addEventListener("pointermove", (e) => untrack(() => move(e)), options);
  addEventListener("pointerup", up, options);
  addEventListener("pointercancel", finish, options);
  addEventListener("blur", (e) => e.target === window && finish(), options);
  addEventListener("keydown", key, options);
  addEventListener("selectstart", (e) => e.preventDefault(), options);
  end = finish;
}

function scrollable(element) {
  for (let node = element; node && node !== document.body; node = node.parentElement) {
    if (node.scrollHeight > node.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(node).overflowY)) return node;
  }
  return null;
}
