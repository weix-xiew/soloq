/** Settles like a heavy thing on a soft spring: quick at first, then slower and slower, without swinging back. */
const settle = (time) => 1 - (1 + 8.4 * time) * Math.exp(-8.4 * time);

/** The same movement for CSS and element.animate(). */
export const SPRING = `linear(${Array.from({ length: 25 }, (_, i) => (settle(i / 24) / settle(1)).toFixed(4)).join(", ")})`;
/** ... and for Svelte transitions. */
export const spring = (time) => settle(time) / settle(1);
