/** Index of the line that is sung at this moment, -1 before the first one. `lines` are [seconds, text], in order. */
export function lineAt(lines, seconds) {
  let low = 0;
  let high = lines.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (lines[middle][0] <= seconds) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

const KEY = "soloq-lyrics-shift";
const KEPT = 300;
const LIMIT = 15;

function shifts() {
  try {
    return new Map(JSON.parse(localStorage.getItem(KEY)));
  } catch {
    return new Map();
  }
}

/** Seconds by which the user moved the lyrics of a song, because its recording starts earlier or later. */
export const shiftOf = (videoId) => shifts().get(videoId) ?? 0;

export function saveShift(videoId, seconds) {
  const all = shifts();
  const value = Math.round(Math.min(LIMIT, Math.max(-LIMIT, seconds)) * 10) / 10;
  all.delete(videoId);
  if (value) all.set(videoId, value);
  localStorage.setItem(KEY, JSON.stringify([...all].slice(-KEPT)));
  return value;
}
