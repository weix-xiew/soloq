/**
 * The play queue as plain data. Every function returns a new queue and leaves the old one alone.
 *
 * queue: {entries, index, original}
 *   entries   [{uid, id, manual, next}]: history, the current song at `index`, then what follows.
 *             Songs the user queued by hand (`manual`) always come first among those that follow;
 *             `next` marks the ones added with "Play next".
 *   original  the unshuffled order of the other songs while shuffle is on, otherwise null
 */
export const EMPTY = { entries: [], index: -1, original: null };

/** An empty queue that still knows whether shuffle is on. */
export const empty = ({ original }) => ({ ...EMPTY, original: original && [] });

let lastUid = 0;

export function entry(id, manual = false, next = false) {
  lastUid += 1;
  return { uid: lastUid, id, manual, next };
}

/** Fisher-Yates, in place. */
export function mix(list, random = Math.random) {
  for (let i = list.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [list[i], list[j]] = [list[j], list[i]];
  }
  return list;
}

const byHand = (queue) => queue.entries.slice(queue.index + 1, handEnd(queue));

/** Where the songs queued by hand end. */
function handEnd({ entries, index }) {
  let end = index + 1;
  while (entries[end]?.manual) end += 1;
  return end;
}

/** A new list to play. Songs that were queued by hand before stay next in line. */
export function build(ids, start, shuffled, previous = EMPTY) {
  const all = ids.map((id) => entry(id));
  const hand = byHand(previous);
  if (!shuffled) return { entries: [...all.slice(0, start + 1), ...hand, ...all.slice(start + 1)], index: start, original: null };
  const rest = mix(all.filter((_, i) => i !== start));
  return { entries: [all[start], ...hand, ...rest], index: 0, original: all };
}

function insert(queue, at, added) {
  if (!added.length) return queue;
  const index = Math.max(queue.index, 0); // into an empty queue: the first one becomes the current song
  return { ...queue, entries: queue.entries.toSpliced(at, 0, ...added), index };
}

export function playNext(queue, ids) {
  let at = queue.index + 1;
  while (queue.entries[at]?.next) at += 1;
  return insert(queue, at, ids.map((id) => entry(id, true, true)));
}

export function addToQueue(queue, ids) {
  return insert(queue, handEnd(queue), ids.map((id) => entry(id, true)));
}

export function shuffle(queue) {
  if (queue.original) return queue;
  const at = handEnd(queue);
  return {
    ...queue,
    entries: [...queue.entries.slice(0, at), ...mix(queue.entries.slice(at))],
    original: queue.entries.filter((e) => !e.manual),
  };
}

/** Back to the original order around the current song. Songs queued by hand that have been played are dropped. */
export function unshuffle(queue) {
  const { entries, index, original } = queue;
  if (!original) return queue;
  if (index < 0) return { ...queue, original: null };
  const current = entries[index];
  const anchor = entries.slice(0, index + 1).findLast((e) => !e.manual);
  const at = original.findIndex((e) => e.uid === anchor?.uid) + 1;
  const before = original.slice(0, at);
  if (current.manual) before.push(current);
  return { entries: [...before, ...byHand(queue), ...original.slice(at)], index: before.length - 1, original: null };
}

/** The next song in line. With `wrap` it starts over (in a new random order when shuffled); null at the end. */
export function advance(queue, { wrap = false, playable = () => true } = {}) {
  const { entries, index, original } = queue;
  for (let i = index + 1; i < entries.length; i += 1) if (playable(entries[i].id)) return { ...queue, index: i };
  if (!wrap) return null;
  let list = entries.filter((e) => !e.manual);
  if (!list.length) list = entries;
  if (original) {
    list = mix([...list]);
    // Not the song that has just ended, if there is another one.
    const other = list.findIndex((e) => e.id !== entries[index]?.id && playable(e.id));
    if (other > 0) [list[0], list[other]] = [list[other], list[0]];
  }
  const first = list.findIndex((e) => playable(e.id));
  return first < 0 ? null : { entries: list, index: first, original };
}

export function goBack(queue, { wrap = false, playable = () => true } = {}) {
  const { entries, index } = queue;
  let found = entries.findLastIndex((e, i) => i < index && playable(e.id));
  if (found < 0 && wrap) found = entries.findLastIndex((e) => playable(e.id));
  return found < 0 ? null : { ...queue, index: found };
}

/** The first playable song, for starting over. */
export function rewind(queue, playable = () => true) {
  const index = queue.entries.findIndex((e) => playable(e.id));
  return index < 0 ? null : { ...queue, index };
}

export function jump(queue, uid) {
  const index = queue.entries.findIndex((e) => e.uid === uid);
  return index < 0 ? null : { ...queue, index };
}

/**
 * Removes entries. When the current song goes too, `index` is left just before whatever followed it,
 * so that `advance` continues there.
 */
export function remove(queue, matches) {
  const { entries, index, original } = queue;
  const kept = entries.filter((e) => !matches(e));
  if (kept.length === entries.length) return queue;
  const before = entries.slice(0, index).filter((e) => !matches(e)).length;
  const lost = index >= 0 && matches(entries[index]);
  return {
    entries: kept,
    index: lost ? before - 1 : Math.min(before, kept.length - 1),
    original: original && original.filter((e) => !matches(e)),
  };
}

/** Moves a song that is still to come in front of `beforeUid`, or to the end for null. */
export function move(queue, uid, beforeUid) {
  const { entries, index, original } = queue;
  const from = entries.findIndex((e) => e.uid === uid);
  if (from <= index || uid === beforeUid) return queue;
  const rest = entries.toSpliced(from, 1);
  const to = beforeUid == null ? rest.length : rest.findIndex((e) => e.uid === beforeUid);
  if (to <= index) return queue;

  // Where it lands decides whether it counts as queued by hand; between the two groups it stays what it was.
  const old = entries[from];
  const above = to - 1 > index ? rest[to - 1] : null;
  let manual = old.manual;
  if (rest[to]?.manual) manual = true;
  else if (above && !above.manual) manual = false;
  const moved = { ...old, manual, next: manual && Boolean(rest[to]?.next) };

  let order = original;
  if (order && old.manual !== manual) {
    order = order.filter((e) => e.uid !== uid);
    if (!manual) order.splice(order.findIndex((e) => e.uid === above.uid) + 1, 0, moved);
  }
  return { entries: rest.toSpliced(to, 0, moved), index, original: order };
}

export function clearUpcoming(queue) {
  const entries = queue.entries.slice(0, queue.index + 1);
  if (!queue.original) return { ...queue, entries };
  const left = new Set(entries.map((e) => e.uid));
  return { ...queue, entries, original: queue.original.filter((e) => left.has(e.uid)) };
}
