/** QR codes (ISO 18004) for short texts: bytes, error correction M, versions 1 to 10. */

// Per version: error correction bytes in a block, then pairs of [blocks, data bytes in each].
const BLOCKS = [
  [10, [1, 16]],
  [16, [1, 28]],
  [26, [1, 44]],
  [18, [2, 32]],
  [24, [2, 43]],
  [16, [4, 27]],
  [18, [4, 31]],
  [22, [2, 38], [2, 39]],
  [22, [3, 36], [2, 37]],
  [26, [4, 43], [1, 44]],
];

const EXP = new Uint8Array(512);
const LOG = new Uint8Array(256);
for (let i = 0, x = 1; i < 255; i += 1) {
  EXP[i] = EXP[i + 255] = x;
  LOG[x] = i;
  x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
}
const times = (a, b) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

/** The remainder that lets a reader repair damaged bytes (Reed-Solomon). */
export function correction(data, count) {
  let generator = [1];
  for (let i = 0; i < count; i += 1) {
    const next = new Array(generator.length + 1).fill(0);
    generator.forEach((value, at) => {
      next[at] ^= value;
      next[at + 1] ^= times(value, EXP[i]);
    });
    generator = next;
  }
  const rest = [...data, ...new Array(count).fill(0)];
  for (let i = 0; i < data.length; i += 1) {
    const factor = rest[i];
    if (factor) generator.forEach((value, at) => (rest[i + at] ^= times(value, factor)));
  }
  return rest.slice(data.length);
}

const sizeOf = (blocks) => blocks.reduce((sum, [count, bytes]) => sum + count * bytes, 0);

function codewords(bytes, version) {
  const [extra, ...groups] = BLOCKS[version - 1];
  const room = sizeOf(groups);
  let bits = "0100" + bytes.length.toString(2).padStart(version < 10 ? 8 : 16, "0");
  for (const byte of bytes) bits += byte.toString(2).padStart(8, "0");
  bits += "0".repeat(Math.min(4, room * 8 - bits.length));
  bits += "0".repeat(-bits.length & 7);
  const data = bits.match(/.{8}/g).map((part) => parseInt(part, 2));
  for (let pad = 0xec; data.length < room; pad ^= 0xec ^ 0x11) data.push(pad);

  const blocks = [];
  let at = 0;
  for (const [count, length] of groups) for (let i = 0; i < count; i += 1) blocks.push(data.slice(at, (at += length)));
  const repairs = blocks.map((block) => correction(block, extra));
  const mixed = [];
  for (let i = 0; i < Math.max(...blocks.map((block) => block.length)); i += 1) for (const block of blocks) if (i < block.length) mixed.push(block[i]);
  for (let i = 0; i < extra; i += 1) for (const repair of repairs) mixed.push(repair[i]);
  return mixed;
}

/** `value` followed by its checksum for the polynomial. */
function protect(value, polynomial, degree) {
  let rest = value << degree;
  for (let bit = 31; bit >= degree; bit -= 1) if ((rest >>> bit) & 1) rest ^= polynomial << (bit - degree);
  return (value << degree) | rest;
}

const MASKS = [
  (y, x) => (y + x) % 2 === 0,
  (y) => y % 2 === 0,
  (y, x) => x % 3 === 0,
  (y, x) => (y + x) % 3 === 0,
  (y, x) => (Math.floor(y / 2) + Math.floor(x / 3)) % 2 === 0,
  (y, x) => ((y * x) % 2) + ((y * x) % 3) === 0,
  (y, x) => (((y * x) % 2) + ((y * x) % 3)) % 2 === 0,
  (y, x) => (((y + x) % 2) + ((y * x) % 3)) % 2 === 0,
];

/** The fixed patterns: `cells` with true for dark, and `fixed` with where no data may go. */
function frame(version) {
  const size = 17 + 4 * version;
  const cells = Array.from({ length: size }, () => new Array(size).fill(false));
  const fixed = Array.from({ length: size }, () => new Array(size).fill(false));
  const set = (y, x, dark) => {
    if (y < 0 || x < 0 || y >= size || x >= size) return;
    cells[y][x] = dark;
    fixed[y][x] = true;
  };
  for (let i = 0; i < size; i += 1) {
    set(6, i, i % 2 === 0);
    set(i, 6, i % 2 === 0);
  }
  for (const [top, left] of [[0, 0], [0, size - 7], [size - 7, 0]]) {
    for (let y = -1; y < 8; y += 1) {
      for (let x = -1; x < 8; x += 1) {
        const ring = Math.max(Math.abs(y - 3), Math.abs(x - 3));
        set(top + y, left + x, ring !== 2 && ring !== 4);
      }
    }
  }
  const last = size - 7;
  const middle = version < 7 ? [] : [2 * version + 8];
  const places = version === 1 ? [] : [6, ...middle, last];
  for (const y of places) {
    for (const x of places) {
      if ((y === 6 && x === 6) || (y === 6 && x === last) || (y === last && x === 6)) continue;
      for (let dy = -2; dy < 3; dy += 1) for (let dx = -2; dx < 3; dx += 1) set(y + dy, x + dx, Math.max(Math.abs(dy), Math.abs(dx)) !== 1);
    }
  }
  if (version >= 7) {
    const info = protect(version, 0x1f25, 12);
    for (let i = 0; i < 18; i += 1) {
      const dark = ((info >> i) & 1) === 1;
      set(Math.floor(i / 3), size - 11 + (i % 3), dark);
      set(size - 11 + (i % 3), Math.floor(i / 3), dark);
    }
  }
  setFormat(set, size, 0);
  return { size, cells, fixed };
}

function setFormat(set, size, mask) {
  const format = protect(mask, 0x537, 10) ^ 0x5412; // level M is 00
  for (let i = 0; i < 15; i += 1) {
    const dark = ((format >> i) & 1) === 1;
    if (i < 6) set(i, 8, dark);
    else if (i < 8) set(i + 1, 8, dark);
    else if (i === 8) set(8, 7, dark);
    else set(8, 14 - i, dark);
    if (i < 8) set(8, size - 1 - i, dark);
    else set(size - 15 + i, 8, dark);
  }
  set(size - 8, 8, true);
}

/** How hard a code is to read; the mask with the lowest number is used. */
function penalty(cells) {
  const size = cells.length;
  let sum = 0;
  for (const rows of [cells, cells.map((_, x) => cells.map((row) => row[x]))]) {
    for (const row of rows) {
      const text = row.map(Number).join("");
      for (const run of text.match(/0{5,}|1{5,}/g) ?? []) sum += run.length - 2;
      for (let x = 0; x < size - 10; x += 1) if (["10111010000", "00001011101"].includes(text.slice(x, x + 11))) sum += 40;
    }
  }
  for (let y = 1; y < size; y += 1) {
    for (let x = 1; x < size; x += 1) {
      const dark = cells[y][x];
      if (dark === cells[y - 1][x] && dark === cells[y][x - 1] && dark === cells[y - 1][x - 1]) sum += 3;
    }
  }
  const share = cells.flat().filter(Boolean).length / size ** 2;
  return sum + Math.floor(Math.abs(share * 100 - 50) / 5) * 10;
}

/** Rows of booleans, true for dark, without the quiet zone (4 cells) around it. */
export function qr(text) {
  const bytes = new TextEncoder().encode(text);
  const version = BLOCKS.findIndex(([, ...groups], i) => bytes.length + (i < 9 ? 2 : 3) <= sizeOf(groups)) + 1;
  if (!version) throw new RangeError("This text is too long for a QR code.");
  const { size, cells, fixed } = frame(version);
  const bits = codewords(bytes, version).flatMap((byte) => [7, 6, 5, 4, 3, 2, 1, 0].map((bit) => (byte >> bit) & 1));

  let at = 0;
  let up = true;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right -= 1;
    for (let step = 0; step < size; step += 1) {
      const y = up ? size - 1 - step : step;
      for (const x of [right, right - 1]) if (!fixed[y][x]) cells[y][x] = bits[at++] === 1;
    }
    up = !up;
  }

  const candidates = MASKS.map((mask, number) => {
    const masked = cells.map((row, y) => row.map((dark, x) => (fixed[y][x] ? dark : dark !== mask(y, x))));
    setFormat((y, x, dark) => (masked[y][x] = dark), size, number);
    return masked;
  });
  const scores = candidates.map(penalty);
  return candidates[scores.indexOf(Math.min(...scores))];
}

/** The dark cells as the `d` of an SVG path, one unit per cell. */
export const qrPath = (cells) =>
  cells.flatMap((row, y) => [...row.map(Number).join("").matchAll(/1+/g)].map((run) => `M${run.index} ${y}h${run[0].length}v1h-${run[0].length}z`)).join("");
