import assert from "node:assert/strict";
import { test } from "node:test";
import { correction, qr, qrPath } from "../src/lib/qr.js";

const draw = (cells) => cells.map((row) => row.map((dark) => (dark ? "#" : ".")).join(""));

test("the example of the standard gets the right correction bytes", () => {
  const data = [0x10, 0x20, 0x0c, 0x56, 0x61, 0x80, 0xec, 0x11, 0xec, 0x11, 0xec, 0x11, 0xec, 0x11, 0xec, 0x11];
  assert.deepEqual(correction(data, 10), [0xa5, 0x24, 0xd4, 0xc1, 0xed, 0x36, 0xc7, 0x87, 0x2c, 0x55]);
});

test("the size grows with the text", () => {
  for (const [length, size] of [[1, 21], [14, 21], [15, 25], [84, 37], [85, 41], [106, 41], [107, 45], [213, 57]]) {
    const cells = qr("a".repeat(length));
    assert.equal(cells.length, size, `${length} letters`);
    assert.ok(cells.every((row) => row.length === size && row.every((dark) => typeof dark === "boolean")));
  }
  assert.throws(() => qr("a".repeat(214)), RangeError);
});

test("three corners and the dotted lines are where readers look for them", () => {
  const rows = draw(qr("soloq://pair?h=192.168.1.20,DESKTOP.local&p=48620&k=AAECAwQFBgcICQoLDA0ODw&n=DESKTOP"));
  const last = rows.length - 1;
  for (const row of [0, 6]) assert.ok(rows[row].startsWith("#######.") && rows[row].endsWith(".#######"));
  for (const row of [last, last - 6]) assert.ok(rows[row].startsWith("#######."));
  assert.match(rows[6].slice(8, -8), /^(#\.)+#$/);
});

test("the path covers exactly the dark cells", () => {
  const cells = qr("SoloQ");
  const area = [...qrPath(cells).matchAll(/h(\d+)v1/g)].reduce((sum, [, width]) => sum + Number(width), 0);
  assert.equal(area, cells.flat().filter(Boolean).length);
});
