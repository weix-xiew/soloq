import assert from "node:assert/strict";
import { test } from "node:test";
import { fakeServer } from "./setup.js";
import { contrast } from "../src/lib/theme/color.js";
import { colors, DEFAULT, difference, fromCode, NAV, normalize, sameTheme, toCode, withPreset } from "../src/lib/theme/options.js";
import { PRESETS, surprise } from "../src/lib/theme/presets.js";

const store = new Map();
globalThis.localStorage = { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) };

test("anything becomes a valid theme", () => {
  for (const junk of [null, [], "x", { round: "9", css: 5, nav: "home", accent: "red", zoom: NaN }]) assert.deepEqual(normalize(junk), DEFAULT);
  const theme = normalize({ round: 99, zoom: 10, nav: ["liked", "liked", "nope"], font: `A"};x`, start: "playlist:3", accent: "#ABCDEF" });
  assert.deepEqual([theme.round, theme.zoom, theme.font, theme.start, theme.accent], [20, 80, "Ax", "playlist:3", "#abcdef"]);
  assert.deepEqual(theme.nav, ["liked", ...NAV.filter((id) => id !== "liked")]);
  assert.deepEqual(difference(normalize({ round: 3 })), { round: 3 });
});

test("presets are valid, different, readable, and leave personal choices alone", () => {
  const mine = normalize({ zoom: 120, navHidden: ["liked"], css: "a{}", round: 1 });
  const seen = [];
  for (const preset of PRESETS) {
    const theme = withPreset(mine, preset);
    for (const [name, value] of Object.entries(preset.theme)) assert.deepEqual(theme[name], value, `${preset.id}.${name}`);
    assert.deepEqual([theme.zoom, theme.navHidden, theme.css], [120, ["liked"], "a{}"]);
    assert.ok(!seen.some((other) => sameTheme(other, theme)), preset.id);
    seen.push(theme);
    for (const tint of ["#f0a05c", "#101010", "#ffffff", "#0033ff"]) {
      const c = colors(theme, tint);
      const pairs = { text: [c.text, c.stage, 7], text2: [c.text2, c.stage, 4.5], text3: [c.text3, c.stage, 3], accent: [c.accent, c.stage, 3], button: [c.onAccent, c.accent, 4.5] };
      for (const [name, [a, b, least]] of Object.entries(pairs)) {
        assert.ok(contrast(a, b) >= least, `${preset.id} ${tint} ${name}: ${contrast(a, b).toFixed(2)}`);
      }
    }
  }
});

test("codes carry a look, but never someone's CSS", () => {
  const theme = normalize({ round: 3, font: "Žltá", css: "body{display:none}" });
  const found = fromCode(` ${toCode("Môj", theme).replace(/(.{20})/g, "$1\n")} `);
  assert.equal(found.name, "Môj");
  assert.deepEqual(found.theme, { ...theme, css: "" });
  for (const bad of ["", "hello", "SOLOQ1.", "SOLOQ1.!!!", "SOLOQ1.bnVsbA"]) assert.equal(fromCode(bad), null);
});

test("changes show at once, are saved once, and can be taken back", async () => {
  const calls = fakeServer((method, path, body) => body);
  const { change, look, resetLook, usePreset, savePreset } = await import("../src/lib/theme.svelte.js");
  const { ui } = await import("../src/lib/ui.svelte.js");
  change({ round: 1 });
  change({ round: 2 });
  change({ glow: 5 });
  assert.deepEqual([look.theme.round, look.theme.glow, calls.length], [2, 5, 0]);
  await new Promise((resolve) => setTimeout(resolve, 450));
  assert.deepEqual(calls.map((call) => call.body), [{ theme: { round: 2, glow: 5 } }]);
  usePreset(PRESETS[2]);
  assert.equal(look.active, "oled");
  ui.toasts.at(-1).action.run();
  assert.deepEqual([look.theme.round, look.active], [2, null]);
  resetLook();
  assert.equal(look.active, "soloq");
  await savePreset("Mine");
  assert.equal(calls.at(-1).body.themes[0].name, "Mine");
});

test("made up looks are valid and readable", () => {
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 400; i += 1) {
    const made = surprise(random);
    const theme = normalize(made);
    for (const [name, value] of Object.entries(made)) assert.deepEqual(theme[name], value, name);
    for (const tint of ["#f0a05c", "#101010", "#ffffff", "#0033ff"]) {
      const c = colors(theme, tint);
      const pairs = { text: [c.text, c.stage, 7], text2: [c.text2, c.stage, 4.5], text3: [c.text3, c.stage, 3], accent: [c.accent, c.stage, 3], button: [c.onAccent, c.accent, 4.5] };
      for (const [name, [a, b, least]] of Object.entries(pairs)) {
        assert.ok(contrast(a, b) >= least, `${JSON.stringify(made)} ${tint} ${name}: ${contrast(a, b).toFixed(2)}`);
      }
    }
  }
});
