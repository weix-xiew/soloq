import { contrast, fromOklch, isDark, isHex, mix, readable, toOklch } from "./color.js";

/** The colour that stands in for a cover: before anything plays, and in the previews. */
export const DEFAULT_TINT = "#f0a05c";
export const BUNDLED_FONT = "Instrument Sans";

export const NAV = ["home", "search", "library", "liked", "downloads"];
export const HOME = ["hero", "recent", "top", "artists", "added", "recommended"];
export const COLUMNS = ["cover", "album", "added", "plays", "time"];
export const BUTTONS = ["shuffle", "repeat", "like", "lyrics", "queue", "volume", "fullscreen"];

/** The standard look. A saved theme only holds what differs from it. */
export const DEFAULT = {
  scheme: "dark", // dark | light, when the background is automatic
  background: "auto", // auto | colour
  accent: "cover", // cover | colour
  text: "auto", // auto | colour
  contrast: 50, // of the quieter text
  tinted: 100, // % of the accent's colour in the surfaces
  depth: 100, // % of the step between sidebar, page and menus
  glow: 100,
  accent2: "auto", // auto | colour: a second light behind the pages
  pattern: "none", // none | dots | grid | lines | grain
  patternStrength: 40, // %
  wallpaper: "none", // none | cover | picture
  wallBlur: 40, // px
  wallDim: 70, // %

  round: 6, // px
  covers: "rounded", // rounded | square | circle
  controls: "soft", // soft | round | square: buttons
  borders: 100, // % of the thin lines
  cardStyle: "plain", // plain | framed | raised
  barSize: 4, // px, sliders and progress
  font: BUNDLED_FONT, // a font family
  titleFont: "", // the same as `font`
  titleSize: 100, // %
  titleCase: "none", // none | upper
  titleWeight: 650,
  zoom: 100, // %

  density: "normal", // compact | normal | roomy
  cards: 156, // px
  sidebar: "left", // left | right
  sidebarWidth: 236, // px
  sidebarIcons: false,
  sidebarPlaylists: true,
  nav: NAV,
  navHidden: [],
  start: "home",
  home: HOME,
  homeHidden: [],
  columns: ["cover", "album", "added", "time"],
  rowLines: false,
  singles: false,

  player: "bottom", // bottom | top
  playerFloating: false,
  barCover: "still", // still | record
  buttons: BUTTONS,
  nowPlaying: "classic", // classic | centred | record | poster
  nowSpin: true, // the cover turns like a record, in the classic and centred style
  spinSeconds: 16, // one turn
  nowRays: true, // around the cover in the middle, moving with the sound
  nowBackdrop: "cover", // cover | colour | aurora | plain
  lyrics: true, // on the page of the song
  lyricsSize: 100, // %
  lyricsAlign: "left", // left | centre
  lyricsFade: 38, // % visibility of the lines that are not sung now
  lyricsWords: "sweep", // sweep | word | line: what lights up
  lyricsScroll: "flow", // flow | smooth | jump
  lyricsSpeed: 100, // %
  lyricsBlur: 45, // % of 1px for every line further away
  lyricsGrow: 104, // % size of the current line

  motion: "full", // full | reduced | off
  pace: 100, // % speed of the animations
  css: "",
};

/** How someone uses the app rather than how it looks: a built-in preset leaves these alone. */
export const PERSONAL = ["zoom", "sidebarPlaylists", "nav", "navHidden", "start", "home", "homeHidden", "singles", "lyrics", "css"];

/** Row heights and the covers in them, in pixels. VirtualList needs real numbers. */
export const ROWS = {
  compact: { track: 40, queue: 38, cover: 28 },
  normal: { track: 52, queue: 50, cover: 38 },
  roomy: { track: 64, queue: 60, cover: 48 },
};

const MAX_CSS = 50000;
const START = /^playlist:\d{1,15}$/;

// -- checking ------------------------------------------------------------------

const oneOf = (...values) => (value) => (values.includes(value) ? value : undefined);
const number = (low, high) => (value) => (Number.isFinite(value) ? Math.round(Math.min(high, Math.max(low, value))) : undefined);
const colourOr = (word) => (value) => (value === word ? word : isHex(value) ? value.toLowerCase() : undefined);
const boolean = (value) => (typeof value === "boolean" ? value : undefined);
const some = (known) => (value) => (Array.isArray(value) ? known.filter((id) => value.includes(id)) : undefined);
/** Every known entry once: the given order first, forgotten ones at the end. */
const order = (known) => (value) =>
  Array.isArray(value) ? [...new Set([...value.filter((id) => known.includes(id)), ...known])] : undefined;

/** A font family that can be put between quotes. */
export const cleanFont = (value) => (typeof value === "string" ? value.replace(/["'\\;{}<>\n\r]/g, "").trim().slice(0, 80) : undefined);

const CHECKS = {
  scheme: oneOf("dark", "light"),
  background: colourOr("auto"),
  accent: colourOr("cover"),
  text: colourOr("auto"),
  contrast: number(0, 100),
  tinted: number(0, 300),
  depth: number(0, 200),
  glow: number(0, 200),
  accent2: colourOr("auto"),
  pattern: oneOf("none", "dots", "grid", "lines", "grain"),
  patternStrength: number(5, 100),
  wallpaper: oneOf("none", "cover", "picture"),
  wallBlur: number(0, 100),
  wallDim: number(20, 95),
  round: number(0, 20),
  covers: oneOf("rounded", "square", "circle"),
  controls: oneOf("soft", "round", "square"),
  borders: number(0, 300),
  cardStyle: oneOf("plain", "framed", "raised"),
  barSize: number(2, 10),
  font: (value) => cleanFont(value) || undefined,
  titleFont: cleanFont,
  titleSize: number(70, 140),
  titleCase: oneOf("none", "upper"),
  titleWeight: number(300, 800),
  zoom: number(80, 130),
  density: oneOf("compact", "normal", "roomy"),
  cards: number(110, 260),
  sidebar: oneOf("left", "right"),
  sidebarWidth: number(190, 340),
  sidebarIcons: boolean,
  sidebarPlaylists: boolean,
  nav: order(NAV),
  navHidden: some(NAV),
  start: (value) => (NAV.includes(value) || START.test(value) ? value : undefined),
  home: order(HOME),
  homeHidden: some(HOME),
  columns: some(COLUMNS),
  rowLines: boolean,
  singles: boolean,
  player: oneOf("bottom", "top"),
  playerFloating: boolean,
  barCover: oneOf("still", "record"),
  buttons: some(BUTTONS),
  nowPlaying: oneOf("classic", "centred", "record", "poster"),
  nowSpin: boolean,
  spinSeconds: number(4, 60),
  nowRays: boolean,
  nowBackdrop: oneOf("cover", "colour", "aurora", "plain"),
  lyrics: boolean,
  lyricsSize: number(60, 170),
  lyricsAlign: oneOf("left", "centre"),
  lyricsFade: number(10, 100),
  lyricsWords: oneOf("sweep", "word", "line"),
  lyricsScroll: oneOf("flow", "smooth", "jump"),
  lyricsSpeed: number(40, 200),
  lyricsBlur: number(0, 150),
  lyricsGrow: number(100, 115),
  motion: oneOf("full", "reduced", "off"),
  pace: number(40, 200),
  css: (value) => (typeof value === "string" ? value.slice(0, MAX_CSS) : undefined),
};

/** A complete, valid theme from anything: unknown fields are dropped, wrong values fall back to the standard. */
export function normalize(input) {
  const given = input && typeof input === "object" && !Array.isArray(input) ? input : {};
  return Object.fromEntries(Object.entries(DEFAULT).map(([name, standard]) => [name, CHECKS[name](given[name]) ?? standard]));
}

const equal = (a, b) => a === b || JSON.stringify(a) === JSON.stringify(b);

/** Only what differs from the standard look: small to save and to share. */
export function difference(theme) {
  return Object.fromEntries(Object.entries(theme).filter(([name, value]) => name in DEFAULT && !equal(value, DEFAULT[name])));
}

export const sameTheme = (a, b) => Object.keys(DEFAULT).every((name) => equal(a[name], b[name]));

/** A built-in preset on top of the current theme; personal choices stay unless the preset names them. */
export function withPreset(current, preset) {
  const kept = Object.fromEntries(PERSONAL.filter((name) => !(name in preset.theme)).map((name) => [name, current[name]]));
  return normalize({ ...preset.theme, ...kept });
}

// -- sharing -------------------------------------------------------------------

const PREFIX = "SOLOQ1.";

/** A theme as one line of text. Custom CSS stays private: whoever pastes a code should not run someone's code. */
export function toCode(name, theme) {
  const { css, ...shared } = difference(theme);
  const bytes = new TextEncoder().encode(JSON.stringify({ name, theme: shared }));
  return PREFIX + bytes.toBase64({ alphabet: "base64url", omitPadding: true });
}

/** {name, theme} from a code, or null when it isn't one. */
export function fromCode(code) {
  try {
    const text = code.replace(/\s+/g, "");
    if (!text.startsWith(PREFIX)) return null;
    const data = JSON.parse(new TextDecoder().decode(Uint8Array.fromBase64(text.slice(PREFIX.length), { alphabet: "base64url" })));
    if (!data || typeof data.theme !== "object") return null;
    return { name: String(data.name || "Shared look").slice(0, 60), theme: normalize({ ...data.theme, css: "" }) };
  } catch {
    return null;
  }
}

// -- colours -------------------------------------------------------------------

const SCHEMES = {
  dark: { chrome: "#0c0a08", text: "#f6f3ee", text2: "#b5aea5", text3: "#8b847b", ink: "#fff4e4" },
  light: { chrome: "#ebe6dd", text: "#1d1914", text2: "#5a5349", text3: "#766e62", ink: "#2a1c08" },
};

/**
 * The colours of a theme as plain values. `tint` is the colour of the current cover.
 * The style sheet computes the automatic surfaces itself, because they change smoothly with the cover;
 * here they are needed for the title bar and for previews.
 */
export function colors(theme, tint = DEFAULT_TINT) {
  const own = theme.background !== "auto";
  const dark = own ? isDark(theme.background) : theme.scheme === "dark";
  const base = SCHEMES[dark ? "dark" : "light"];
  const source = theme.accent === "cover" ? tint : theme.accent;
  const [light, chroma, hue] = toOklch(source);
  const depth = theme.depth / 100;
  const chrome = own ? theme.background : base.chrome;

  const surface = (step) => {
    if (own) {
      const [l, c, h] = toOklch(chrome);
      // Black needs a bigger step than a dark grey before the eye sees one.
      const from = dark ? Math.max(l, 0.1 * Math.min(1, depth)) : l;
      return fromOklch([Math.min(1, from + step), c, h]);
    }
    const colour = Math.min(chroma, 0.12) * (dark ? 0.13 : 0.1) * (theme.tinted / 100);
    return fromOklch([Math.min(1, (dark ? 0.146 : 0.925) + step), colour, hue]);
  };
  const stage = surface((dark ? 0.032 : 0.045) * depth);
  const raised = surface(dark ? Math.max(0.05, 0.089 * depth) : Math.max(0.03, 0.065 * depth));

  const text = readable(theme.text === "auto" ? base.text : theme.text, chrome, 7);
  const quiet = (standard) => {
    const start = theme.text === "auto" ? standard : mix(chrome, text, standard === base.text2 ? 0.72 : 0.54);
    const move = (theme.contrast - 50) / 50;
    return move >= 0 ? mix(start, text, move * 0.65) : mix(start, chrome, -move * 0.35);
  };
  const accent =
    theme.accent === "cover"
      ? fromOklch(dark ? [Math.min(0.87, Math.max(0.76, light)), Math.min(chroma, 0.145), hue] : [Math.min(0.55, Math.max(0.45, light)), Math.min(chroma, 0.16), hue])
      : readable(theme.accent, stage, 3);
  const paper = fromOklch([0.19, Math.min(toOklch(accent)[1], 0.12) * 0.35, toOklch(accent)[2]]);
  return {
    dark,
    chrome,
    stage,
    raised,
    text,
    text2: quiet(base.text2),
    text3: quiet(base.text3),
    ink: theme.text === "auto" ? base.ink : text,
    accent,
    onAccent: contrast(accent, "#ffffff") > contrast(accent, paper) ? "#ffffff" : paper,
    glow: fromOklch(dark ? [0.43, Math.min(chroma, 0.17) * 0.78, hue] : [0.86, Math.min(chroma, 0.17) * 0.6, hue]),
  };
}

/** The second light as a colour that suits the background, or null for the single standard one. */
export function secondGlow(theme, dark) {
  if (theme.accent2 === "auto") return null;
  const [, chroma, hue] = toOklch(theme.accent2);
  return fromOklch(dark ? [0.43, Math.min(chroma, 0.17) * 0.85, hue] : [0.86, Math.min(chroma, 0.17) * 0.6, hue]);
}

// -- fonts ---------------------------------------------------------------------

export const FONTS = [
  { name: BUNDLED_FONT, note: "Standard" },
  { name: "Segoe UI", note: "Windows" },
  { name: "Bahnschrift", note: "Technical" },
  { name: "Trebuchet MS", note: "Friendly" },
  { name: "Georgia", note: "Serif", kind: "serif" },
  { name: "Constantia", note: "Serif", kind: "serif" },
  { name: "Cascadia Mono", note: "Monospace", kind: "monospace" },
  { name: "Consolas", note: "Monospace", kind: "monospace" },
  { name: "Comic Sans MS", note: "Playful", kind: "cursive" },
];

/** The font-family value for a family name, with something sensible behind it when it is not installed. */
export function fontStack(name) {
  const known = FONTS.find((font) => font.name === name);
  const family = name === BUNDLED_FONT ? "Instrument Sans Variable" : name;
  const rest = known?.kind ?? '"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif';
  return `"${family}", ${known?.kind === "monospace" ? "Consolas, " : ""}${rest}`;
}
