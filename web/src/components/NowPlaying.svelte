<script>
  import { onMount } from "svelte";
  import { fade } from "svelte/transition";
  import { api } from "../lib/api.js";
  import { library } from "../lib/library.svelte.js";
  import { player } from "../lib/player.svelte.js";
  import { settings } from "../lib/settings.svelte.js";
  import { artUrl, song } from "../lib/songs.svelte.js";
  import { look, ms } from "../lib/theme.svelte.js";
  import { closeNowPlaying } from "../lib/ui.svelte.js";
  import Cover from "./Cover.svelte";
  import DownloadButton from "./DownloadButton.svelte";
  import HeartButton from "./HeartButton.svelte";
  import Icon from "./Icon.svelte";
  import Timeline from "./Timeline.svelte";
  import Transport from "./Transport.svelte";
  import Volume from "./Volume.svelte";

  let idle = $state(false);
  let timer;

  const track = $derived(player.current);
  const style = $derived(look.theme.nowPlaying);
  const backdrop = $derived(look.theme.nowBackdrop);
  const album = $derived(track && (library.album(track.albumId) ?? (track.album && { title: track.album.name })));
  const next = $derived(player.upcoming.length ? song(player.upcoming[0].id) : null);

  function wake() {
    idle = false;
    clearTimeout(timer);
    timer = setTimeout(() => (idle = true), 3500);
  }

  $effect(() => {
    if (!track) closeNowPlaying();
  });

  onMount(() => {
    const fullscreen = (on) => settings.info?.desktop && api.post("/api/window/fullscreen", { on }).catch(() => {});
    fullscreen(true);
    wake();
    return () => {
      clearTimeout(timer);
      fullscreen(false);
    };
  });
</script>

{#if track}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div class={["screen", style, backdrop, { idle: idle && player.playing, "dark-scene": backdrop !== "plain" && !look.colors.dark }]} transition:fade={{ duration: ms(220) }} onpointermove={wake} onpointerdown={wake} onkeydown={wake}>
    {#if backdrop === "cover"}
      {#key artUrl(track, 160)}
        <div class="wash" transition:fade={{ duration: ms(900) }} style:background-image={artUrl(track, 160) ? `url("${artUrl(track, 160)}")` : null}></div>
      {/key}
    {/if}

    <button class="icon-btn close" aria-label="Exit full screen" title="Exit full screen (Esc)" onclick={closeNowPlaying}>
      <Icon name="corners-in" size={21} />
    </button>

    <main>
      <div class="art">
        {#key track.id}
          <div class={{ disc: style === "record", still: !player.playing }} in:fade={{ duration: ms(420) }} out:fade={{ duration: ms(320) }}>
            <Cover src={artUrl(track)} radius={style === "record" ? "50%" : "var(--art-l)"} lazy={false} />
          </div>
        {/key}
      </div>
      {#key track.id}
        <div class="text" in:fade={{ duration: ms(420), delay: ms(60) }}>
          <h1>{track.title}</h1>
          <p class="artist">{track.artist}</p>
          {#if album}<p class="album">{album.title}{album.year ? `, ${album.year}` : ""}</p>{/if}
        </div>
      {/key}
    </main>

    <div class="controls">
      <Timeline />
      <div class="row">
        <div class="left">
          {#if track.online}<DownloadButton {track} />{:else}<HeartButton {track} size={21} />{/if}
          {#if next}<p class="clip quiet">Next: <span>{next.title}</span></p>{/if}
        </div>
        <Transport large />
        <div class="right"><Volume /></div>
      </div>
    </div>
  </div>
{/if}

<style>
  .screen {
    position: fixed;
    inset: 0;
    z-index: 50;
    display: grid;
    grid-template-rows: minmax(0, 1fr) auto;
    overflow: hidden;
    background: var(--chrome);
    color: var(--text);
  }
  .screen.colour {
    background: radial-gradient(120% 120% at 20% 0%, var(--glow), var(--chrome) 85%);
  }
  .screen.plain::after {
    display: none;
  }
  .wash {
    position: absolute;
    inset: -12%;
    background-size: cover;
    background-position: center;
    filter: blur(90px) saturate(1.35) brightness(0.42);
    transform: translateZ(0);
  }
  .screen::after {
    content: "";
    position: absolute;
    inset: 0;
    background: linear-gradient(to bottom, rgb(from var(--shade) r g b / 0.1) 40%, rgb(from var(--shade) r g b / 0.72));
    pointer-events: none;
  }
  main,
  .controls,
  .close {
    z-index: 1;
  }
  .close {
    position: absolute;
    top: 22px;
    right: 24px;
    width: 42px;
    height: 42px;
    color: var(--text);
  }
  main {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: end;
    gap: clamp(32px, 4.5vw, 84px);
    padding: clamp(56px, 9vh, 110px) clamp(40px, 6vw, 120px) clamp(20px, 4vh, 48px);
  }
  .art {
    display: grid;
    align-self: center;
    width: min(58vh, 42vw);
    filter: drop-shadow(0 30px 60px rgb(0 0 0 / calc(0.45 * var(--drop))));
  }
  .art > div {
    grid-area: 1 / 1;
  }
  .centred main {
    grid-template: minmax(0, 1fr) auto / minmax(0, 1fr);
    justify-items: center;
    gap: clamp(20px, 3.5vh, 40px);
    text-align: center;
  }
  .centred .art {
    align-self: end;
    width: min(50vh, 60vw);
  }
  .centred .text {
    padding-bottom: 0;
  }
  .centred h1 {
    -webkit-line-clamp: 2;
    line-clamp: 2;
    font-size: clamp(30px, 4vw, 64px);
  }
  .centred .artist {
    margin-top: 8px;
  }
  .disc {
    position: relative;
    display: grid;
    place-items: center;
    aspect-ratio: 1;
    border-radius: 50%;
    background: repeating-radial-gradient(circle, #111 0 2px, #1c1c1c 3px 4px);
    animation: spin 14s linear infinite;
  }
  .disc.still {
    animation-play-state: paused;
  }
  .disc > :global(.cover) {
    width: 62% !important;
  }
  .disc::after {
    content: "";
    position: absolute;
    width: 3.4%;
    aspect-ratio: 1;
    border-radius: 50%;
    background: #0b0b0b;
    box-shadow: 0 0 0 3px rgb(255 255 255 / 0.35);
  }
  @keyframes spin {
    to {
      transform: rotate(1turn);
    }
  }
  :global([data-motion="reduced"]) .disc {
    animation: none;
  }
  .text {
    padding-bottom: clamp(8px, 4vh, 52px);
  }
  h1 {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 4;
    line-clamp: 4;
    overflow: hidden;
    padding-bottom: 0.08em;
    font-family: var(--title-font);
    text-transform: var(--title-case);
    font-size: clamp(38px, 5.6vw, 108px);
    font-weight: 680;
    font-stretch: 76%;
    line-height: 0.98;
    letter-spacing: -0.022em;
    text-wrap: balance;
    overflow-wrap: anywhere;
  }
  .artist {
    margin-top: 20px;
    font-size: clamp(18px, 1.7vw, 30px);
    font-weight: 560;
  }
  .album {
    margin-top: 4px;
    font-size: clamp(14px, 1.1vw, 19px);
    color: rgb(from var(--text) r g b / 0.68);
  }
  .controls {
    display: grid;
    gap: 10px;
    padding: 0 clamp(40px, 6vw, 120px) clamp(28px, 5vh, 52px);
    transition:
      opacity 500ms,
      transform 500ms var(--ease);
  }
  .controls :global(.timeline) {
    font-size: 13px;
    color: rgb(from var(--text) r g b / 0.75);
  }
  .controls :global(.timeline > span:first-child) {
    text-align: left;
  }
  .left :global(.heart) {
    margin-left: -7px;
  }
  .row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
    align-items: center;
    gap: 20px;
  }
  .left {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }
  .left p span {
    color: var(--text);
  }
  .right {
    display: flex;
    justify-content: flex-end;
  }
  .idle {
    cursor: none;
  }
  .idle .controls {
    opacity: 0;
    transform: translateY(12px);
  }
  .idle .close {
    opacity: 0;
  }
</style>
