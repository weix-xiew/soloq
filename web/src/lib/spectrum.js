const LOW = 45; // Hz
const HIGH = 11000;

/**
 * How loud `count` bands of the sound are, 0 to 1, from deep to high. Every band is the same musical distance wide.
 * `bytes` comes from an AnalyserNode, `rate` is the sample rate.
 */
export function bands(bytes, rate, count) {
  const width = rate / 2 / bytes.length; // Hz per value
  const step = (HIGH / LOW) ** (1 / count);
  return Array.from({ length: count }, (_, i) => {
    const from = Math.min(bytes.length - 1, Math.floor((LOW * step ** i) / width));
    const to = Math.min(bytes.length, Math.max(from + 1, Math.ceil((LOW * step ** (i + 1)) / width)));
    let loudest = 0;
    for (let n = from; n < to; n += 1) loudest = Math.max(loudest, bytes[n]);
    // High notes carry much less energy than deep ones, though they sound as loud.
    return Math.min(1, (loudest / 255) ** 1.7 * (0.8 + (0.7 * i) / count));
  });
}

/** Where ray `at` (0 to 1) of a half begins on the edge of a cover of size 1 around 0,0, and where it points. From the bottom up. */
export function ray(at, round) {
  if (round) {
    const angle = Math.PI * (0.5 - at);
    const [x, y] = [Math.cos(angle), Math.sin(angle)];
    return { x: x / 2, y: y / 2, dx: x, dy: y };
  }
  const way = at * 2;
  if (way < 0.5) return { x: way, y: 0.5, dx: 0, dy: 1 };
  if (way < 1.5) return { x: 0.5, y: 1 - way, dx: 1, dy: 0 };
  return { x: 2 - way, y: -0.5, dx: 0, dy: -1 };
}
