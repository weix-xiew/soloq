import assert from "node:assert/strict";
import { test } from "node:test";
import * as q from "../src/lib/player/queue.js";
import { packNumbers, packQueue, unpackNumbers, unpackQueue } from "../src/lib/player/saved.js";

const ids = (queue) => queue.entries.map((e) => e.id);
const upcoming = (queue) => ids(queue).slice(queue.index + 1);
const now = (queue) => queue.entries[queue.index]?.id;
const uidOf = (queue, id) => queue.entries.find((e) => e.id === id).uid;
const sorted = (list) => [...list].sort((a, b) => a - b);
const range = (n) => Array.from({ length: n }, (_, i) => i + 1);

/** Songs queued by hand must directly follow the current one. */
function checkOrder(queue) {
  const flags = queue.entries.slice(queue.index + 1).map((e) => e.manual);
  assert.equal(flags.lastIndexOf(true), flags.filter(Boolean).length - 1);
}

test("a list plays from the chosen song", () => {
  const queue = q.build([1, 2, 3, 4], 2, false);
  assert.equal(now(queue), 3);
  assert.deepEqual(upcoming(queue), [4]);
  assert.equal(q.advance(queue).index, 3);
  assert.equal(q.advance(q.advance(queue)), null);
});

test("shuffled lists start with the chosen song and contain every song once", () => {
  const queue = q.build(range(50), 20, true);
  assert.equal(now(queue), 21);
  assert.equal(queue.index, 0);
  assert.deepEqual(sorted(ids(queue)), range(50));
  assert.notDeepEqual(ids(queue).slice(1), range(50).filter((id) => id !== 21));
});

test("shuffle mixes what follows, unshuffle restores the order around the current song", () => {
  const start = q.build(range(40), 9, false);
  const mixed = q.shuffle(start);
  assert.deepEqual(ids(mixed).slice(0, 10), range(10));
  assert.deepEqual(sorted(upcoming(mixed)), range(40).slice(10));
  assert.notDeepEqual(upcoming(mixed), range(40).slice(10));

  const later = q.advance(q.advance(mixed));
  const back = q.unshuffle(later);
  assert.deepEqual(ids(back), range(40));
  assert.equal(now(back), now(later));
  assert.equal(back.original, null);
});

test("Play next goes right after the current song, Add to queue after everything queued by hand", () => {
  let queue = q.build([1, 2, 3], 0, false);
  queue = q.addToQueue(queue, [10]);
  queue = q.playNext(queue, [20, 21]);
  queue = q.playNext(queue, [22]);
  queue = q.addToQueue(queue, [11]);
  assert.deepEqual(upcoming(queue), [20, 21, 22, 10, 11, 2, 3]);
  checkOrder(queue);
});

test("songs queued by hand survive shuffle, unshuffle and a new list", () => {
  let queue = q.addToQueue(q.build(range(20), 4, false), [100, 101]);
  queue = q.shuffle(queue);
  assert.deepEqual(upcoming(queue).slice(0, 2), [100, 101]);
  queue = q.advance(queue);
  assert.equal(now(queue), 100);
  const back = q.unshuffle(queue);
  assert.deepEqual(ids(back), [1, 2, 3, 4, 5, 100, 101, ...range(20).slice(5)]);
  assert.equal(now(back), 100);
  assert.deepEqual(upcoming(q.build([7, 8, 9], 1, false, queue)), [101, 9]);
  assert.deepEqual(upcoming(q.build([7, 8, 9], 1, true, queue))[0], 101);
});

test("adding to an empty queue makes the first song current", () => {
  const queue = q.addToQueue(q.EMPTY, [5, 6]);
  assert.equal(now(queue), 5);
  assert.deepEqual(upcoming(queue), [6]);
});

test("repeat all wraps, drops songs queued by hand and reshuffles", () => {
  let queue = q.addToQueue(q.build([1, 2], 0, false), [9]);
  queue = q.advance(q.advance(queue));
  assert.equal(now(queue), 2);
  assert.equal(q.advance(queue), null);
  const again = q.advance(queue, { wrap: true });
  assert.deepEqual(ids(again), [1, 2]);
  assert.equal(now(again), 1);

  for (let i = 0; i < 50; i += 1) {
    const mixed = { ...q.build([1, 2, 3], 0, true), index: 2 };
    const wrapped = q.advance(mixed, { wrap: true });
    assert.notEqual(now(wrapped), now(mixed));
    assert.deepEqual(sorted(ids(wrapped)), [1, 2, 3]);
    assert.ok(wrapped.original);
  }
  const single = q.build([1], 0, false);
  assert.equal(now(q.advance(single, { wrap: true })), 1);
});

test("missing songs are skipped in both directions", () => {
  const playable = (id) => id % 2 === 1;
  const queue = q.build([1, 2, 3, 4, 5, 6], 2, false);
  assert.equal(now(q.advance(queue, { playable })), 5);
  assert.equal(now(q.goBack(queue, { playable })), 1);
  assert.equal(q.advance({ ...queue, index: 4 }, { playable }), null);
  assert.equal(now(q.advance({ ...queue, index: 4 }, { playable, wrap: true })), 1);
  assert.equal(q.advance(queue, { playable: () => false, wrap: true }), null);
});

test("going back wraps only with repeat", () => {
  const queue = q.build([1, 2, 3], 0, false);
  assert.equal(q.goBack(queue), null);
  assert.equal(now(q.goBack(queue, { wrap: true })), 3);
});

test("removing songs keeps the current one, or continues with the one after it", () => {
  const queue = q.build([1, 2, 3, 4], 1, false);
  assert.equal(now(q.remove(queue, (e) => e.id === 1)), 2);
  assert.equal(now(q.remove(queue, (e) => e.id === 4)), 2);
  assert.equal(now(q.advance(q.remove(queue, (e) => e.id === 2))), 3);
  assert.equal(now(q.advance(q.remove(queue, (e) => e.id < 4))), 4);
  assert.equal(q.advance(q.remove(queue, (e) => e.id > 1)), null);
  assert.equal(q.remove(queue, () => false), queue);
  const mixed = q.remove(q.shuffle(queue), (e) => e.id === 3);
  assert.deepEqual(ids(q.unshuffle(mixed)), [1, 2, 4]);
});

test("moving inside the queue", () => {
  const queue = q.build([1, 2, 3, 4, 5], 0, false);
  const at = (id) => uidOf(queue, id);
  assert.deepEqual(upcoming(q.move(queue, at(5), at(2))), [5, 2, 3, 4]);
  assert.deepEqual(upcoming(q.move(queue, at(2), null)), [3, 4, 5, 2]);
  assert.deepEqual(upcoming(q.move(queue, at(2), at(5))), [3, 4, 2, 5]);
  assert.equal(q.move(queue, at(1), null), queue, "the current song stays");
  assert.equal(q.move(queue, at(3), at(1)), queue, "nothing moves in front of it");
  assert.equal(q.move(queue, at(3), at(3)), queue);
});

test("moving between the hand-made part and the rest keeps the groups apart", () => {
  let queue = q.shuffle(q.addToQueue(q.build(range(8), 0, false), [50, 51]));
  const last = queue.entries.at(-1);
  const up = q.move(queue, last.uid, uidOf(queue, 51));
  assert.deepEqual(upcoming(up).slice(0, 3), [50, last.id, 51]);
  checkOrder(up);
  assert.equal(up.original.length, 7);

  const down = q.move(queue, uidOf(queue, 50), null);
  assert.equal(upcoming(down).at(-1), 50);
  checkOrder(down);
  assert.equal(down.original.length, 9);
  assert.deepEqual(sorted(ids(q.unshuffle(down))), [...range(8), 50, 51]);
  assert.deepEqual(upcoming(q.addToQueue(down, [60])).slice(0, 2), [51, 60]);
});

test("clearing what follows", () => {
  const queue = q.shuffle(q.build(range(10), 3, false));
  const cleared = q.clearUpcoming(queue);
  assert.deepEqual(ids(cleared), [1, 2, 3, 4]);
  assert.deepEqual(ids(q.unshuffle(cleared)), [1, 2, 3, 4]);
});

test("saved queues come back the same and fit into one small request", () => {
  assert.deepEqual(unpackNumbers(packNumbers([5, 1, 300, 299, 70000, 0])), [5, 1, 300, 299, 70000, 0]);
  assert.deepEqual(unpackNumbers(packNumbers([])), []);

  let queue = q.playNext(q.addToQueue(q.build(range(10000), 5000, true), [3, 4]), [7]);
  queue = q.advance(q.advance(queue));
  const saved = JSON.parse(JSON.stringify(packQueue(queue)));
  assert.ok(JSON.stringify(saved).length < 60000, `${JSON.stringify(saved).length} bytes`);
  const { queue: back, lost } = unpackQueue(saved, () => true);
  assert.equal(lost, false);
  assert.equal(back.index, queue.index);
  assert.deepEqual(back.entries.map(({ id, manual, next }) => [id, manual, next]), queue.entries.map(({ id, manual, next }) => [id, manual, next]));
  assert.deepEqual(back.original.map((e) => e.id), queue.original.map((e) => e.id));

  const without = unpackQueue(saved, (id) => id !== now(queue));
  assert.equal(without.lost, true);
  assert.equal(now(without.queue), queue.entries.slice(queue.index).find((e) => e.id !== now(queue)).id);
});

test("damaged or empty saved data gives an empty queue", () => {
  for (const saved of [{}, { ids: "?", kinds: 1 }, { ids: "p", kinds: [], order: null, index: -1 }]) {
    assert.deepEqual(unpackQueue(saved, () => true).queue.entries, []);
  }
  assert.deepEqual(unpackQueue(packQueue(q.shuffle(q.EMPTY)), () => true).queue.original, [], "shuffle stays on");
});

test("10,000 songs start instantly", () => {
  const list = range(10000);
  q.build(list, 0, true);
  const from = performance.now();
  q.build(list, 5000, true);
  const took = performance.now() - from;
  assert.ok(took < 30, `${took.toFixed(1)} ms`);
});
