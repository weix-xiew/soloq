import assert from "node:assert/strict";
import { test } from "node:test";
import { bands, ray } from "../src/lib/spectrum.js";

const tone = (hertz) => {
  const bytes = new Uint8Array(1024);
  bytes[Math.floor(hertz / (24000 / 1024))] = 255;
  return bands(bytes, 48000, 46);
};

test("deep notes come first, high ones last", () => {
  const loudest = [60, 440, 3000, 10000].map((hertz) => tone(hertz).indexOf(Math.max(...tone(hertz))));
  assert.deepEqual(loudest, [...loudest].sort((a, b) => a - b));
  assert.equal(new Set(loudest).size, 4);
});

test("loudness stays between silence and full", () => {
  assert.ok(bands(new Uint8Array(1024), 48000, 46).every((level) => level === 0));
  const full = bands(new Uint8Array(1024).fill(255), 44100, 46);
  assert.equal(full.length, 46);
  assert.ok(full.every((level) => level > 0.7 && level <= 1));
});

test("rays begin on the edge of the cover and point away from it", () => {
  for (let at = 0.01; at < 1; at += 0.02) {
    const circle = ray(at, true);
    assert.ok(Math.abs(Math.hypot(circle.x, circle.y) - 0.5) < 1e-9);
    const square = ray(at, false);
    assert.ok(Math.abs(Math.max(Math.abs(square.x), Math.abs(square.y)) - 0.5) < 1e-9);
    for (const { x, y, dx, dy } of [circle, square]) assert.ok(x >= 0 && x * dx + y * dy > 0);
  }
});
