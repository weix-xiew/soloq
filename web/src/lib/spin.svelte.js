import { untrack } from "svelte";
import { player } from "./player.svelte.js";
import { look } from "./theme.svelte.js";

const HEAVY = 420; // ms; how slowly the record picks up speed and loses it

/** Turns an element while music plays. It starts and stops slowly, like a real record. */
export function turning(node) {
  if (look.theme.motion !== "full") return;
  const record = node.animate([{ rotate: "0turn" }, { rotate: "1turn" }], { duration: look.theme.spinSeconds * 1000, iterations: Infinity });
  let speed = untrack(() => (player.playing ? 1 : 0));
  let frame;
  record.playbackRate = speed;

  $effect(() => {
    const wanted = player.playing ? 1 : 0;
    cancelAnimationFrame(frame);
    let last = performance.now();
    (function step(now = last) {
      speed += (wanted - speed) * (1 - Math.exp(-Math.max(0, now - last) / HEAVY));
      last = now;
      if (Math.abs(wanted - speed) < 0.01) speed = wanted;
      record.playbackRate = speed;
      if (speed !== wanted) frame = requestAnimationFrame(step);
    })();
  });

  return () => {
    cancelAnimationFrame(frame);
    record.cancel();
  };
}
