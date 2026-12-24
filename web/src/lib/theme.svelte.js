import { api } from "./api.js";
import { saveSettings, settings } from "./settings.svelte.js";
import {
  BUNDLED_FONT, colors, difference, fontStack, fromCode, normalize, PERSONAL, ROWS, sameTheme, secondGlow, toCode, withPreset,
} from "./theme/options.js";
import { SPRING } from "./spring.js";
import { PRESETS, surprise } from "./theme/presets.js";
import { dismissToast, toast, toastError } from "./ui.svelte.js";

const CACHE = "soloq-theme"; // a copy for the moment before the server has answered
const SAVE_DELAY = 350;
const MAX_PICTURE = 15 * 1024 * 1024;

function remembered() {
  try {
    return JSON.parse(localStorage.getItem(CACHE)) ?? {};
  } catch {
    return {};
  }
}

let cache = $state.raw(remembered()); // {theme, picture}
let draft = $state.raw(null); // changed, not sent yet
let last = normalize(null);

const theme = $derived.by(() => {
  const next = draft ?? normalize(settings.values.theme ?? cache.theme);
  // The same object for the same look, so that saving another setting restyles nothing.
  if (!sameTheme(next, last)) last = next;
  return last;
});
const palette = $derived(colors(theme));
const mine = $derived(
  (settings.values.themes ?? [])
    .filter((item) => item && typeof item.id === "string" && typeof item.name === "string")
    .map((item) => ({ id: item.id, name: item.name, theme: normalize(item.theme) })),
);
const active = $derived(
  mine.find((item) => sameTheme(item.theme, theme))?.id ??
    PRESETS.find((preset) => sameTheme(withPreset(theme, preset), theme))?.id ??
    null,
);

export const look = {
  /** The whole current theme, see DEFAULT in theme/options.js. */
  get theme() {
    return theme;
  },
  /** Its fixed colours as "#rrggbb". */
  get colors() {
    return palette;
  },
  /** {track, queue, cover}: row heights and the covers in them, in pixels. */
  get rows() {
    return ROWS[theme.density];
  },
  /** The user's own presets: [{id, name, theme}]. */
  get mine() {
    return mine;
  },
  /** Id of the preset that looks exactly like this, or null. */
  get active() {
    return active;
  },
  /** Address of the user's own background picture, or null. */
  get picture() {
    return cache.picture ? `/wallpaper?${cache.picture}` : null;
  },
};

/** Milliseconds for an animation made in JavaScript; none when motion is turned off. */
export const ms = (duration) => (theme.motion === "off" ? 0 : (duration * 100) / theme.pace);

function store(changes) {
  cache = { ...cache, ...changes };
  localStorage.setItem(CACHE, JSON.stringify(cache));
}

// -- showing it ----------------------------------------------------------------

/** Styles the page. Values of the standard look are left to app.css. */
function apply() {
  const root = document.documentElement;
  const set = (name, value) => (value === null ? root.style.removeProperty(name) : root.style.setProperty(name, value));
  const own = theme.background !== "auto";
  const accent = theme.accent === "cover" ? null : palette.accent;
  const texts = own || theme.text !== "auto" || theme.contrast !== 50;

  Object.assign(root.dataset, {
    scheme: palette.dark ? "dark" : "light",
    covers: theme.covers,
    density: theme.density,
    motion: theme.motion,
    player: theme.player,
    controls: theme.controls,
    cards: theme.cardStyle,
    pattern: theme.pattern,
    rows: theme.rowLines ? "lines" : "plain",
  });
  set("--chrome", own ? palette.chrome : null);
  set("--stage", own ? `color-mix(in oklab, ${palette.stage}, var(--tint) ${theme.tinted * 0.04}%)` : null);
  set("--raised", own ? `color-mix(in oklab, ${palette.raised}, var(--tint) ${theme.tinted * 0.04}%)` : null);
  set("--accent", accent);
  set("--on-accent", accent && palette.onAccent);
  set("--text", texts ? palette.text : null);
  set("--text-2", texts ? palette.text2 : null);
  set("--text-3", texts ? palette.text3 : null);
  set("--ink", theme.text === "auto" ? null : palette.ink);
  set("--tinted", theme.tinted / 100);
  set("--depth", theme.depth / 100);
  set("--glow-alpha", Math.min(1, theme.glow / 100));
  set("--glow-extra", Math.max(0, theme.glow / 100 - 1));
  set("--spring", SPRING);
  set("--glow-2", secondGlow(theme, palette.dark));
  set("--pace", theme.pace / 100);
  set("--borders", theme.borders / 100);
  set("--pattern-alpha", theme.patternStrength / 100);
  set("--bar-size", `${theme.barSize}px`);
  set("--title-weight", theme.titleWeight);
  set("--wall-blur", `${theme.wallBlur}px`);
  set("--veil", `${theme.wallDim}%`);
  set("--r", `${theme.round}px`);
  set("--font", theme.font === BUNDLED_FONT ? null : fontStack(theme.font));
  set("--title-font", theme.titleFont ? fontStack(theme.titleFont) : null);
  set("--title-scale", theme.titleSize / 100);
  set("--title-case", theme.titleCase === "upper" ? "uppercase" : "none");
  set("--cards", `${theme.cards}px`);
  set("--side", theme.sidebarIcons ? null : `${theme.sidebarWidth}px`);

  let sheet = document.getElementById("own-css");
  if (!sheet) {
    sheet = document.createElement("style");
    sheet.id = "own-css";
    document.head.append(sheet);
  }
  if (sheet.textContent !== theme.css) sheet.textContent = theme.css;
}

/** Called once, before anything is drawn. */
export function startTheme() {
  apply();
  $effect.root(() => {
    $effect(() => {
      apply();
      store({ theme: difference(theme) });
    });
    const frame = $derived(settings.info?.desktop ? JSON.stringify({ color: palette.chrome, dark: palette.dark, zoom: theme.zoom }) : null);
    $effect(() => {
      const wanted = frame;
      if (!wanted) return;
      const timer = setTimeout(() => api.post("/api/window/look", JSON.parse(wanted)).catch(() => {}), 60);
      return () => clearTimeout(timer);
    });
    $effect(() => {
      if (settings.info) api.get("/api/appearance").then(({ picture }) => store({ picture }), () => {});
    });
  });
  addEventListener("pagehide", () => {
    if (draft) api.patch("/api/settings", { theme: difference(draft) }, { keepalive: true }).catch(() => {});
  });
}

/** Where the app opens, as an address of the router. */
export function startPath() {
  const [name, id] = theme.start.split(":");
  return name === "home" ? "/" : id ? `/${name}/${id}` : `/${name}`;
}

// -- changing it ---------------------------------------------------------------

let timer = 0;

function save() {
  clearTimeout(timer);
  if (!draft) return;
  const sent = difference(draft);
  saveSettings({ theme: sent }); // from here on the settings hold it
  draft = null;
}

/** Changes some options at once. They are saved a moment later, so a slider can be dragged freely. */
export function change(fields) {
  draft = normalize({ ...theme, ...fields });
  clearTimeout(timer);
  timer = setTimeout(save, SAVE_DELAY);
}

let told = null; // the message about the last replacement

/** Replaces the whole look and offers the way back. */
function replace(next, message) {
  const before = theme;
  if (sameTheme(before, next)) return;
  draft = next;
  save();
  const undo = () => {
    draft = before;
    save();
  };
  if (told) dismissToast(told); // trying out presets should not pile up messages
  told = toast(message, { action: { label: "Undo", run: undo } });
}

export function usePreset(preset) {
  const own = mine.includes(preset);
  replace(own ? preset.theme : withPreset(theme, preset), `Look changed to ${preset.name}`);
}

/** A look nobody has seen before. Undo brings the old one back, and pressing again tries another. */
export function surpriseMe() {
  replace(withPreset(theme, { theme: surprise() }), "A new look. Save it if you like it.");
}

/** Everything back to how SoloQ came. Also the way out when custom CSS has hidden the interface. */
export function resetLook() {
  replace(normalize(null), "Back to the standard look");
}

/** Is there anything of the user's own that a reset would lose? */
export const isStandard = () => sameTheme(theme, normalize(null));

// -- the user's own presets ----------------------------------------------------

const keep = (list) => saveSettings({ themes: list.map((item) => ({ ...item, theme: difference(item.theme) })) });

export function savePreset(name, from = theme) {
  const id = `my-${Date.now().toString(36)}`;
  return keep([...mine, { id, name, theme: from }]);
}

export const updatePreset = (id) => keep(mine.map((item) => (item.id === id ? { ...item, theme } : item)));
export const renamePreset = (id, name) => keep(mine.map((item) => (item.id === id ? { ...item, name } : item)));

export function deletePreset(id) {
  const before = mine;
  keep(mine.filter((item) => item.id !== id));
  const name = before.find((item) => item.id === id)?.name;
  toast(`${name} deleted`, { action: { label: "Undo", run: () => keep(before) } });
}

export async function copyCode(name, from = theme) {
  try {
    await navigator.clipboard.writeText(toCode(name, from));
    toast("Code copied. Send it to a friend, who can paste it in Settings › Appearance.");
  } catch {
    toast("Windows didn't allow copying. Try again.", { kind: "error" });
  }
}

/** Adds the look behind a code to the user's presets and uses it. False when the text isn't a code. */
export async function addCode(code) {
  const found = fromCode(code);
  if (!found) return false;
  // How the friend uses the app is not part of how it looks.
  const personal = Object.fromEntries(PERSONAL.map((name) => [name, theme[name]]));
  const shared = normalize({ ...found.theme, ...personal });
  await savePreset(found.name, shared);
  replace(shared, `Look changed to ${found.name}`);
  return true;
}

// -- background picture --------------------------------------------------------

export async function setPicture(file) {
  if (file.size > MAX_PICTURE) return toast("The image is larger than 15 MB. Choose a smaller one.", { kind: "error" });
  try {
    store(await api.put("/api/appearance/picture", file));
    change({ wallpaper: "picture" });
  } catch (error) {
    toastError(error);
  }
}

export async function removePicture() {
  try {
    await api.del("/api/appearance/picture");
    store({ picture: null });
    if (theme.wallpaper === "picture") change({ wallpaper: "none" });
  } catch (error) {
    toastError(error);
  }
}
