import { empty, EMPTY, entry } from "./queue.js";

// The queue is saved together with the position every few seconds and once more while the window closes,
// where the browser allows 64 KB. Song ids are therefore packed: 10,000 songs take 13 to 54 KB.

function toText(numbers) {
  const bytes = [];
  for (let n of numbers) {
    while (n > 127) {
      bytes.push((n & 127) | 128);
      n = Math.floor(n / 128);
    }
    bytes.push(n);
  }
  return new Uint8Array(bytes).toBase64();
}

function fromText(text) {
  const numbers = [];
  let n = 0;
  let scale = 1;
  for (const byte of Uint8Array.fromBase64(text)) {
    n += (byte & 127) * scale;
    scale *= 128;
    if (byte < 128) {
      numbers.push(n);
      n = 0;
      scale = 1;
    }
  }
  return numbers;
}

/** Plain numbers or differences between neighbours (zigzag), whichever is shorter. */
export function packNumbers(list) {
  const plain = toText(list);
  const steps = toText(list.map((n, i) => (i ? n - list[i - 1] : n)).map((d) => (d < 0 ? -2 * d - 1 : 2 * d)));
  return steps.length < plain.length ? `s${steps}` : `p${plain}`;
}

export function unpackNumbers(text) {
  const list = fromText(text.slice(1));
  if (text[0] === "p") return list;
  let last = 0;
  return list.map((z) => (last += z % 2 ? -(z + 1) / 2 : z / 2));
}

const kindOf = (e) => (e.manual ? (e.next ? 2 : 1) : 0);

export function packQueue({ entries, index, original }) {
  const kinds = []; // [first position, kind] wherever the kind changes
  entries.forEach((e, i) => {
    if (kindOf(e) !== (kinds.at(-1)?.[1] ?? 0)) kinds.push([i, kindOf(e)]);
  });
  let order = null;
  if (original) {
    const places = new Map(entries.map((e, i) => [e.uid, i]));
    order = packNumbers(original.map((e) => places.get(e.uid)).filter((i) => i !== undefined));
  }
  return { ids: packNumbers(entries.map((e) => e.id)), kinds, order, index };
}

/** Restores a queue without the songs that are gone. `lost` tells that the current one was among them. */
export function unpackQueue(saved, exists) {
  try {
    const ids = unpackNumbers(saved.ids);
    const kinds = [...saved.kinds];
    let kind = 0;
    const all = ids.map((id, i) => {
      if (kinds[0]?.[0] === i) kind = kinds.shift()[1];
      return exists(id) ? entry(id, kind > 0, kind === 2) : null;
    });
    const entries = all.filter(Boolean);
    if (!entries.length) return { queue: empty({ original: saved.order }), lost: true };
    const current = all[saved.index];
    const before = all.slice(0, Math.max(0, saved.index)).filter(Boolean).length;
    return {
      queue: {
        entries,
        index: Math.min(before, entries.length - 1),
        original: saved.order ? unpackNumbers(saved.order).map((i) => all[i]).filter(Boolean) : null,
      },
      lost: !current,
    };
  } catch {
    return { queue: EMPTY, lost: true };
  }
}
