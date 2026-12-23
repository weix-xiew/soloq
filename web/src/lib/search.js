// Letters that NFD does not take apart.
const SPECIAL = { ł: "l", ø: "o", đ: "d", ð: "d", þ: "th", ß: "ss", æ: "ae", œ: "oe", ı: "i", ħ: "h" };

/** Lower case, no diacritics, apostrophes dropped, other punctuation as single spaces. */
export function normalize(text) {
  const lower = (text ?? "").toLowerCase();
  const plain = lower
    .normalize("NFD")
    .replace(/[\p{M}'’`]/gu, "")
    .replace(/[łøđðþßæœıħ]/g, (c) => SPECIAL[c])
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
  return plain || lower.trim(); // names such as "!!!"
}

/** `main` is the name itself, `rest` other words that lead to it. `weight` breaks ties. */
export function indexEntry(item, main, rest = "", weight = 0) {
  const name = normalize(main);
  const extra = rest && normalize(rest);
  return { item, name, extra, text: ` ${name} ${extra}`, weight };
}

function score(entry, query, words) {
  let total = 0;
  if (entry.name === query) total += 100;
  else if (entry.name.startsWith(query)) total += 60;
  else if (entry.name.includes(` ${query}`)) total += 40;
  if (entry.extra === query) total += 45;
  else if (entry.extra.startsWith(query)) total += 25;
  for (const word of words) {
    if (entry.text.includes(` ${word}`)) total += 8;
    if (entry.name.includes(word)) total += 4;
  }
  return total;
}

/** Every word of the query has to appear somewhere in the entry. Best matches first. */
export function searchIndex(entries, text, limit) {
  const query = normalize(text);
  if (!query) return [];
  const words = query.split(" ");
  const hits = [];
  for (const entry of entries) {
    if (words.every((word) => entry.text.includes(word))) hits.push({ entry, score: score(entry, query, words) });
  }
  hits.sort((a, b) => b.score - a.score || b.entry.weight - a.entry.weight);
  return hits.slice(0, limit).map((hit) => hit.entry.item);
}
