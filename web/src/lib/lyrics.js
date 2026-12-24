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

const BEAT = 0.42; // seconds a sung syllable takes, when the song doesn't tell
const BEATS = [0.2, 1.6]; // the quickest and the slowest singing that is believable
const HELD = 2.6; // the longest a single word is filled

/** Roughly how long a word takes to sing: its groups of vowels. */
const syllables = (word) => (word.match(/[aeiouyáäéíóôúýěůàâèêëîïûüöőűąęаеёиоуыэюяіїє]+/gi)?.length || Math.max(1, word.length / 4)) + 0.35;

/** Seconds a syllable takes in this song: a slow carol needs several times more than rap. */
export function beatOf(lines) {
  const beats = lines
    .slice(0, -1)
    .map(([start, text], i) => text && (lines[i + 1][0] - start) / text.split(/\s+/).reduce((sum, word) => sum + syllables(word), 0))
    .filter(Boolean)
    .sort((a, b) => a - b);
  if (beats.length < 4) return BEAT;
  // The line in the middle also has a breath in it, so most lines end just before the next one begins.
  return Math.min(BEATS[1], Math.max(BEATS[0], beats[beats.length >> 1] * 0.95));
}

/**
 * The words of line `index` with the seconds when each one begins and ends: [{text, start, end}].
 * Known times are used as they are. Otherwise the line is divided by the length of its words.
 */
export function wordsOf(lines, index, beat = BEAT) {
  const [start, text, end, known] = lines[index];
  const next = lines[index + 1]?.[0] ?? Infinity;
  if (!text) {
    // Nobody sings: three dots that fill until the next line.
    const until = Number.isFinite(next) ? next : start + 6;
    return [0, 1, 2].map((dot) => ({ text: "", start: start + ((until - start) * dot) / 3, end: start + ((until - start) * (dot + 1)) / 3 }));
  }
  const last = Math.max(start + 0.2, Math.min(end ?? Infinity, next));
  if (known) {
    return known.map(([at, word], i) => {
      const until = known[i + 1]?.[0] ?? Math.min(last, at + beat * syllables(word) * 1.6);
      return { text: word, start: at, end: Math.max(at + 0.08, Math.min(until, at + HELD)) };
    });
  }
  const words = text.split(/\s+/);
  const weights = words.map(syllables);
  const total = weights.reduce((sum, weight) => sum + weight, 0);
  const length = Math.min(last - start, total * beat);
  let done = 0;
  return words.map((word, i) => {
    const from = start + (length * done) / total;
    done += weights[i];
    return { text: word, start: from, end: start + (length * done) / total };
  });
}

/** 0 before a word, 1 after it. */
export const sung = (word, seconds) => Math.min(1, Math.max(0, (seconds - word.start) / (word.end - word.start)));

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
