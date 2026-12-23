<script>
  import { cycleRepeat, next, player, previous, toggle, toggleShuffle } from "../lib/player.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import Icon from "./Icon.svelte";

  /** Shuffle, previous, play, next, repeat. Shared by the player bar and the full-screen view. */
  let { large = false } = $props();

  const shown = (button) => look.theme.buttons.includes(button);
  const REPEAT = { off: "Repeat", all: "Repeat one", one: "Turn repeat off" };
</script>

<div class={["transport", { large }]}>
  {#if shown("shuffle")}<button
    class={["icon-btn mode", { on: player.shuffle }]}
    aria-pressed={player.shuffle}
    aria-label="Shuffle"
    title={player.shuffle ? "Turn shuffle off" : "Shuffle"}
    onclick={toggleShuffle}><Icon name="shuffle" size={large ? 21 : 17} /></button
  >{/if}
  <button class="icon-btn skip" aria-label="Previous" title="Previous" disabled={!player.current} onclick={previous}>
    <Icon name="skip-back" size={large ? 25 : 19} fill />
  </button>
  <button class={["play", { waiting: player.waiting }]} aria-label={player.playing ? "Pause" : "Play"} aria-busy={player.waiting} disabled={!player.current} onclick={toggle}>
    <span class={{ shown: !player.playing }}><Icon name="play" size={large ? 25 : 17} fill /></span>
    <span class={{ shown: player.playing }}><Icon name="pause" size={large ? 25 : 17} fill /></span>
  </button>
  <button class="icon-btn skip" aria-label="Next" title="Next" disabled={!player.current} onclick={next}>
    <Icon name="skip-forward" size={large ? 25 : 19} fill />
  </button>
  {#if shown("repeat")}<button
    class={["icon-btn mode", { on: player.repeat !== "off" }]}
    aria-label={REPEAT[player.repeat]}
    title={REPEAT[player.repeat]}
    onclick={cycleRepeat}><Icon name={player.repeat === "one" ? "repeat-once" : "repeat"} size={large ? 21 : 17} /></button
  >{/if}
</div>

<style>
  .transport {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
  }
  .large {
    gap: 18px;
  }
  .icon-btn:hover {
    background: none;
  }
  .skip {
    color: var(--text);
  }
  .large .icon-btn {
    width: 44px;
    height: 44px;
  }
  .mode {
    position: relative;
  }
  .mode.on::after {
    content: "";
    position: absolute;
    bottom: 2px;
    width: 4px;
    height: 4px;
    border-radius: 50%;
    background: currentColor;
  }
  .play {
    position: relative;
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    margin: 0 4px;
    border-radius: var(--r-x);
    background: var(--accent);
    color: var(--on-accent);
    transition:
      filter var(--fast),
      transform var(--fast) var(--ease);
  }
  .large .play {
    width: 60px;
    height: 60px;
    border-radius: calc(var(--r) * 2);
  }
  .play:hover:not(:disabled) {
    filter: brightness(1.09);
  }
  .play:active:not(:disabled) {
    transform: scale(0.93);
  }
  .play span {
    grid-area: 1 / 1;
    opacity: 0;
    transform: scale(0.6);
    transition:
      opacity var(--fast),
      transform var(--mid) var(--ease);
  }
  .play .shown {
    opacity: 1;
    transform: none;
  }
  .play.waiting span {
    opacity: 0 !important;
    transition-delay: 350ms;
  }
  /* Appears only when the sound takes noticeably long, as with songs from YouTube. */
  .play.waiting::after {
    content: "";
    position: absolute;
    inset: 5px;
    border: 2px solid transparent;
    border-top-color: currentColor;
    border-right-color: currentColor;
    border-radius: 50%;
    opacity: 0;
    animation:
      turn 900ms linear infinite,
      appear 200ms 350ms forwards;
  }
  @keyframes turn {
    to {
      transform: rotate(1turn);
    }
  }
  @keyframes appear {
    to {
      opacity: 1;
    }
  }
</style>
