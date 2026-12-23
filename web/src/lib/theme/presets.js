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
      background: "#000000", accent: "cover", text: "#f2f2f2", tinted: 0, depth: 0, glow: 0, round: 2, covers: "square",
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
      background: "#060a07", accent: "#4be37a", text: "#c9f5d2", tinted: 40, depth: 40, glow: 0, round: 0, covers: "square",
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
];
