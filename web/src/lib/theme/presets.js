import { fromOklch } from "./color.js";

/** The looks that come with SoloQ. Each one only names what differs from the standard. */
export const PRESETS = [
  { id: "soloq", name: "SoloQ", theme: {} },
  {
    id: "midnight",
    name: "Midnight",
    theme: {
      background: "#0a0f1c", accent: "#7db4ff", text: "#e8eefb", tinted: 80, glow: 130, round: 10,
      font: "Segoe UI", nowPlaying: "centred",
    },
  },
  {
    id: "oled",
    name: "Blackout",
    theme: {
      background: "#000000", accent: "cover", text: "#f2f2f2", tinted: 0, depth: 0, glow: 0, round: 2, covers: "square", nowSpin: false,
      contrast: 60, nowBackdrop: "plain",
    },
  },
  {
    id: "daylight",
    name: "Daylight",
    theme: { scheme: "light", round: 12, playerFloating: true, glow: 110, nowBackdrop: "colour" },
  },
  {
    id: "neon",
    name: "Neon",
    theme: {
      background: "#0d0618", accent: "#ff3dcb", text: "#f4eaff", tinted: 220, glow: 200, round: 18, wallpaper: "cover",
      wallBlur: 70, wallDim: 62, font: "Bahnschrift", titleCase: "upper", titleSize: 108, playerFloating: true, cards: 190,
      nowPlaying: "record", contrast: 65,
    },
  },
  {
    id: "terminal",
    name: "Terminal",
    theme: {
      background: "#060a07", accent: "#4be37a", text: "#c9f5d2", tinted: 40, depth: 40, glow: 0, round: 0, covers: "square", nowSpin: false,
      font: "Cascadia Mono", titleSize: 78, density: "compact", cards: 130, player: "top", motion: "off",
      columns: ["album", "added", "plays", "time"], nowBackdrop: "plain",
    },
  },
  {
    id: "paper",
    name: "Paper",
    theme: {
      background: "#e6dcc8", accent: "#9c3b22", text: "#2b2118", tinted: 30, glow: 35, round: 3, font: "Georgia",
      density: "roomy", sidebar: "right", cards: 176, nowPlaying: "centred", nowBackdrop: "plain",
    },
  },
  {
    id: "compact",
    name: "Compact",
    theme: {
      density: "compact", sidebarIcons: true, cards: 118, round: 4, titleSize: 74, font: "Segoe UI", glow: 40,
      columns: ["cover", "album", "added", "plays", "time"], motion: "reduced",
    },
  },
  {
    id: "vinyl",
    name: "Vinyl",
    theme: {
      background: "#1d1210", accent: "#e8b04b", text: "#f7ead7", tinted: 120, glow: 90, round: 14, covers: "circle",
      font: "Trebuchet MS", titleFont: "Constantia", titleSize: 112, density: "roomy", cards: 184, nowPlaying: "record",
      nowBackdrop: "colour",
    },
  },
  {
    id: "aurora",
    name: "Aurora",
    theme: {
      background: "#07131a", accent: "#5ee6c5", accent2: "#8f6bff", text: "#e6f7f4", tinted: 60, glow: 170, round: 14,
      controls: "round", playerFloating: true, borders: 60, cards: 172, nowPlaying: "centred", nowBackdrop: "aurora", contrast: 60,
    },
  },
  {
    id: "sunset",
    name: "Sunset",
    theme: {
      background: "#1a0e18", accent: "#ff8a5c", accent2: "#ff3f81", text: "#ffeee6", tinted: 140, glow: 190, round: 16,
      controls: "round", titleWeight: 760, titleSize: 108, cardStyle: "raised", cards: 180, nowPlaying: "poster",
      nowBackdrop: "aurora", contrast: 62, barSize: 6,
    },
  },
  {
    id: "forest",
    name: "Forest",
    theme: {
      background: "#0e1610", accent: "#b6d97a", accent2: "#2f8f6b", text: "#edf3e4", tinted: 70, glow: 110, round: 9,
      titleFont: "Constantia", titleWeight: 600, pattern: "grain", patternStrength: 45, density: "roomy", nowPlaying: "classic",
      nowBackdrop: "colour", contrast: 58,
    },
  },
  {
    id: "sakura",
    name: "Sakura",
    theme: {
      background: "#f7e3e8", accent: "#b8336a", accent2: "#8f7bd8", text: "#3a1826", tinted: 90, glow: 130, round: 18,
      controls: "round", pattern: "dots", patternStrength: 35, playerFloating: true, cardStyle: "raised", cards: 176,
      nowPlaying: "centred", nowBackdrop: "aurora", lyricsAlign: "centre", contrast: 62,
    },
  },
  {
    id: "mono",
    name: "Mono",
    theme: {
      background: "#f4f4f2", accent: "#111111", text: "#111111", tinted: 0, depth: 30, glow: 0, round: 0, covers: "square", nowSpin: false,
      controls: "square", borders: 220, cardStyle: "framed", rowLines: true, titleWeight: 780, titleSize: 118, barSize: 2,
      nowPlaying: "poster", nowBackdrop: "plain", contrast: 66,
    },
  },
  {
    id: "synthwave",
    name: "Synthwave",
    theme: {
      background: "#120726", accent: "#2de2e6", accent2: "#ff2e97", text: "#f3e9ff", tinted: 160, glow: 200, round: 4,
      controls: "square", pattern: "grid", patternStrength: 70, font: "Bahnschrift", titleCase: "upper", titleWeight: 700,
      cardStyle: "framed", borders: 170, barCover: "record", nowPlaying: "record", nowBackdrop: "aurora", contrast: 66, barSize: 5,
    },
  },
  {
    id: "espresso",
    name: "Espresso",
    theme: {
      background: "#191210", accent: "#d9a679", accent2: "#7a3b2a", text: "#f3e7dc", tinted: 50, glow: 80, round: 8,
      font: "Trebuchet MS", titleFont: "Georgia", titleWeight: 500, pattern: "lines", patternStrength: 25, sidebar: "right",
      rowLines: true, barCover: "record", nowPlaying: "classic", nowBackdrop: "cover", contrast: 58,
    },
  },
  {
    id: "arctic",
    name: "Arctic",
    theme: {
      background: "#e6eef5", accent: "#1f5fa8", accent2: "#4fb7c9", text: "#122234", tinted: 60, glow: 120, round: 12,
      font: "Segoe UI", controls: "soft", cardStyle: "raised", density: "roomy", borders: 130, nowPlaying: "centred",
      nowBackdrop: "aurora", contrast: 62,
    },
  },
  {
    id: "karaoke",
    name: "Karaoke",
    theme: {
      background: "#0b0b12", accent: "#ffd23f", accent2: "#5b5bff", text: "#ffffff", tinted: 40, glow: 150, round: 12,
      controls: "round", wallpaper: "cover", wallBlur: 90, wallDim: 80, titleWeight: 780, barSize: 7, nowPlaying: "centred",
      nowBackdrop: "cover", lyricsGrow: 108, lyricsBlur: 80, lyricsSize: 145, lyricsAlign: "centre", lyricsFade: 22, contrast: 64,
    },
  },
];

const pick = (random, ...values) => values[Math.floor(random() * values.length)];
const between = (random, low, high) => Math.round(low + random() * (high - low));

/** A new look made up on the spot: colours that belong together, the rest by chance within what stays usable. */
export function surprise(random = Math.random) {
  const dark = random() < 0.72;
  const hue = random() * 360;
  const other = hue + pick(random, 35, -35, 120, 150, 180, -120);
  const own = random() < 0.8;
  return {
    scheme: dark ? "dark" : "light",
    background: own ? fromOklch(dark ? [0.13 + random() * 0.05, 0.012 + random() * 0.03, hue] : [0.93 + random() * 0.035, 0.008 + random() * 0.02, hue]) : "auto",
    accent: random() < 0.85 ? fromOklch([dark ? 0.8 : 0.45, 0.09 + random() * 0.09, other]) : "cover",
    accent2: random() < 0.7 ? fromOklch([0.6, 0.15, other + pick(random, 60, -60)]) : "auto",
    tinted: between(random, 0, 160),
    glow: between(random, 20, 200),
    contrast: 66,
    pattern: pick(random, "none", "none", "none", "dots", "grid", "lines", "grain"),
    patternStrength: between(random, 20, 60),
    round: between(random, 0, 20),
    covers: pick(random, "rounded", "rounded", "rounded", "square", "circle"),
    controls: pick(random, "soft", "round", "square"),
    borders: between(random, 50, 200),
    cardStyle: pick(random, "plain", "framed", "raised"),
    barSize: between(random, 2, 7),
    font: pick(random, "Instrument Sans", "Instrument Sans", "Segoe UI", "Bahnschrift", "Trebuchet MS"),
    titleFont: pick(random, "", "", "Georgia", "Constantia", "Bahnschrift"),
    titleWeight: between(random, 480, 800),
    titleSize: between(random, 88, 116),
    titleCase: pick(random, "none", "none", "none", "upper"),
    density: pick(random, "normal", "normal", "compact", "roomy"),
    cards: between(random, 140, 200),
    sidebar: pick(random, "left", "left", "right"),
    playerFloating: random() < 0.4,
    barCover: pick(random, "still", "still", "record"),
    rowLines: random() < 0.25,
    nowPlaying: pick(random, "classic", "centred", "record", "poster"),
    nowSpin: random() < 0.5,
    spinSeconds: between(random, 8, 24),
    nowRays: random() < 0.75,
    nowBackdrop: pick(random, "cover", "colour", "aurora"),
    lyricsWords: pick(random, "sweep", "sweep", "word"),
    lyricsBlur: between(random, 0, 90),
    lyricsAlign: pick(random, "left", "left", "centre"),
  };
}
