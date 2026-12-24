<script>
  import { untrack } from "svelte";
  import { listen, player } from "../lib/player.svelte.js";
  import { bands, ray } from "../lib/spectrum.js";

  /** Rays around the cover, as long as the sound is loud: deep notes at the bottom, high ones at the top. */
  let { round = true } = $props();

  const HALF = 46; // rays on each side; both sides are the same
  const RISE = 38; // ms
  const FALL = 210;
  const SIZE = 1.6; // of the canvas, in covers
  const GAP = 0.045; // the rest in covers too
  const DOT = 0.004;
  const LONG = 0.15;

  let canvas = $state();
  let wake = () => {};
  const levels = new Array(HALF).fill(0);

  $effect(() => {
    const shape = Array.from({ length: HALF }, (_, i) => ray((i + 0.5) / HALF, round));
    const paint = canvas.getContext("2d");
    const sound = listen();
    const bytes = new Uint8Array(1024);
    let frame;
    let last = performance.now();
    let colour;
    let age = 0;

    function draw(now = performance.now()) {
      const passed = Math.max(0, now - last);
      last = now;
      const playing = player.playing;
      const wanted = playing && sound.read(bytes) ? bands(bytes, sound.rate, HALF) : null;
      let moving = false;
      for (let i = 0; i < HALF; i += 1) {
        const to = wanted?.[i] ?? 0;
        levels[i] += (to - levels[i]) * (1 - Math.exp(-passed / (to > levels[i] ? RISE : FALL)));
        if (levels[i] > 0.002) moving = true;
      }
      // The colour follows the cover slowly, there is no need to ask for it every time.
      if (!colour || (age += passed) > 120) {
        colour = getComputedStyle(canvas).color;
        age = 0;
      }
      const cover = canvas.width / SIZE;
      paint.setTransform(cover, 0, 0, cover, canvas.width / 2, canvas.height / 2);
      paint.clearRect(-1, -1, 2, 2);
      paint.strokeStyle = colour;
      paint.lineCap = "round";
      paint.lineWidth = 0.013;
      shape.forEach(({ x, y, dx, dy }, i) => {
        const long = DOT + levels[i] * LONG;
        paint.globalAlpha = 0.34 + 0.66 * Math.min(1, levels[i] * 1.6);
        paint.beginPath();
        for (const side of [1, -1]) {
          paint.moveTo(side * (x + dx * GAP), y + dy * GAP);
          paint.lineTo(side * (x + dx * (GAP + long)), y + dy * (GAP + long));
        }
        paint.stroke();
      });
      frame = playing || moving ? requestAnimationFrame(draw) : 0;
    }

    wake = () => {
      cancelAnimationFrame(frame);
      draw();
    };
    const size = new ResizeObserver(() => {
      canvas.width = canvas.height = Math.round(canvas.clientWidth * devicePixelRatio);
      wake();
    });
    size.observe(canvas);
    return () => {
      size.disconnect();
      cancelAnimationFrame(frame);
      sound.stop();
    };
  });

  // In silence the rays stand still and nothing is drawn.
  $effect(() => {
    if (player.playing) untrack(wake);
  });
</script>

<canvas bind:this={canvas} aria-hidden="true"></canvas>

<style>
  canvas {
    position: absolute;
    inset: -30%;
    width: 160%;
    height: 160%;
    color: var(--accent);
    pointer-events: none;
  }
</style>
