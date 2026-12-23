/** The little colour arithmetic the appearance needs. Colours are "#rrggbb" outside and [l, c, h] in OKLCH inside. */

const HEX = /^#[0-9a-f]{6}$/i;
const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));

export const isHex = (value) => typeof value === "string" && HEX.test(value);

const channels = (hex) => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255);
const toHex = (rgb) => `#${rgb.map((v) => Math.round(clamp(v) * 255).toString(16).padStart(2, "0")).join("")}`;
const linear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
const gamma = (v) => (v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055);

export function toOklch(hex) {
  const [r, g, b] = channels(hex).map(linear);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const a = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const y = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, Math.hypot(a, y), (Math.atan2(y, a) * 180) / Math.PI];
}

export function fromOklch([light, chroma, hue]) {
  const a = chroma * Math.cos((hue * Math.PI) / 180);
  const b = chroma * Math.sin((hue * Math.PI) / 180);
  const l = (light + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (light - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (light - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return toHex(
    [
      4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
      -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
      -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ].map((v) => gamma(clamp(v))),
  );
}

/** `part` 0 is `a`, 1 is `b`. */
export function mix(a, b, part) {
  const to = channels(b);
  return toHex(channels(a).map((v, i) => v + (to[i] - v) * part));
}

function luminance(hex) {
  const [r, g, b] = channels(hex).map(linear);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG contrast, 1 to 21. */
export function contrast(a, b) {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}

/** Is light text the better choice on this colour? */
export const isDark = (hex) => contrast(hex, "#ffffff") >= contrast(hex, "#000000");

/** `hex`, made lighter or darker just enough to be readable on `background`. */
export function readable(hex, background, least) {
  if (contrast(hex, background) >= least) return hex;
  const [start, chroma, hue] = toOklch(hex);
  const step = isDark(background) ? 0.01 : -0.01;
  let found = hex;
  for (let light = start; light >= 0 && light <= 1; light += step) {
    found = fromOklch([light, chroma, hue]);
    if (contrast(found, background) >= least) return found;
  }
  return isDark(background) ? "#ffffff" : "#000000";
}
