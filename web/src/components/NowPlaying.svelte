<script>
  import { onMount, tick } from "svelte";
  import { fade, fly, scale } from "svelte/transition";
  import { api } from "../lib/api.js";
  import { library } from "../lib/library.svelte.js";
  import { player } from "../lib/player.svelte.js";
  import { settings } from "../lib/settings.svelte.js";
  import { albumHref, artUrl, song } from "../lib/songs.svelte.js";
  import { change, look, ms } from "../lib/theme.svelte.js";
  import { spring, SPRING } from "../lib/spring.js";
  import { turning } from "../lib/spin.svelte.js";
  import { closeNowPlaying, openMenu, openNowPlaying, ui } from "../lib/ui.svelte.js";
  import ArtistLinks from "./ArtistLinks.svelte";
  import Cover from "./Cover.svelte";
  import DownloadButton from "./DownloadButton.svelte";
  import HeartButton from "./HeartButton.svelte";
  import Icon from "./Icon.svelte";
  import Lyrics from "./Lyrics.svelte";
  import Rays from "./Rays.svelte";
  import Timeline from "./Timeline.svelte";
  import Transport from "./Transport.svelte";
  import Volume from "./Volume.svelte";
  import { songMenu } from "./menus.js";

  let idle = $state(false);
  let timer;

  const track = $derived(player.current);
  const style = $derived(look.theme.nowPlaying);
  const backdrop = $derived(look.theme.nowBackdrop);
  let lyrics = $state();
  /** Of the last song that was looked up: the page only changes once it is known what the next one needs. */
  let found = $state("yes");
  const alone = $derived(look.theme.lyrics && found !== "yes");
  const singing = $derived(look.theme.lyrics && !alone);
  /** Without words there is nothing to make room for, so the cover takes the middle. */
  const layout = $derived(alone && style !== "poster" ? "centred" : style);
  const rays = $derived(look.theme.nowRays && layout === "centred" && !singing && look.theme.motion === "full");
  const full = $derived(ui.nowPlaying === "screen");
  const href = $derived(track && albumHref(track));
  const album = $derived(track && (library.album(track.albumId) ?? (track.album && { title: track.album.name })));
  const next = $derived(player.upcoming.length ? song(player.upcoming[0].id) : null);

  const record = $derived(style === "record" || (look.theme.nowSpin && style !== "poster"));

  let screen = $state();
  const places = () => [".art", ".text"].map((part) => screen.querySelector(part)).filter(Boolean);

  /** When the lyrics come or go, the cover and the title travel to their new places instead of jumping there. */
  $effect.pre(() => {
    void singing;
    void layout;
    void rays;
    if (!screen || look.theme.motion !== "full") return;
    const before = places().map((element) => element.getBoundingClientRect());
    tick().then(() => {
      if (!screen) return;
      places().forEach((element, i) => {
        const now = element.getBoundingClientRect();
        const was = before[i];
        if (!now.width || !was?.width) return;
        const size = element.matches(".art") ? was.width / now.width : 1;
        const from = `translate(${was.left - now.left}px, ${was.top - now.top}px) scale(${size})`;
        element.animate([{ transform: from, transformOrigin: "0 0" }, { transform: "none", transformOrigin: "0 0" }], { duration: ms(750), easing: SPRING });
      });
    });
  });

  function wake() {
    idle = false;
    clearTimeout(timer);
    timer = setTimeout(() => (idle = true), 3500);
  }

  $effect(() => {
    if (!track) closeNowPlaying();
  });

  $effect(() => {
    if (!full || !settings.info?.desktop) return;
    const fullscreen = (on) => api.post("/api/window/fullscreen", { on }).catch(() => {});
    fullscreen(true);
    return () => fullscreen(false);
  });

  onMount(() => {
    wake();
    return () => clearTimeout(timer);
  });

  /** A link leads to a page behind this one. */
  const follow = (event) => event.target.closest("a") && closeNowPlaying();
</script>

{#if track}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div bind:this={screen} class={["screen", layout, backdrop, { singing, rays, idle: full && idle && player.playing, "dark-scene": ["cover", "colour"].includes(backdrop) && !look.colors.dark }]} in:fly={{ y: look.theme.motion === "full" ? 70 : 0, duration: ms(620), easing: spring }} out:fly={{ y: look.theme.motion === "full" ? 50 : 0, duration: ms(240) }} onclick={follow} onpointermove={wake} onpointerdown={wake} onkeydown={wake}>
    {#if backdrop === "cover"}
      {#key artUrl(track, 160)}
        <div class="wash" transition:fade={{ duration: ms(900) }} style:background-image={artUrl(track, 160) ? `url("${artUrl(track, 160)}")` : null}></div>
      {/key}
    {/if}

    {#if backdrop === "aurora"}<div class="lights" aria-hidden="true"><i></i><i></i><i></i></div>{/if}

    <div class="top">
      <button class="icon-btn" aria-label="Close" title="Close (Esc)" onclick={closeNowPlaying}><Icon name="caret-down" size={21} /></button>
      <span></span>
      {#if alone}
        <button class="icon-btn" aria-label={found === "failed" ? "Look for the lyrics again" : "No lyrics"} title={found === "failed" ? "The lyrics couldn't be loaded. Click to try again" : "Nobody has written down the lyrics of this song"} aria-disabled={found !== "failed"} onclick={() => found === "failed" && lyrics.load()}>
          <Icon name="microphone-slash" size={21} />
        </button>
      {:else}
        <button class={["icon-btn", { on: singing }]} aria-pressed={singing} aria-label="Lyrics" title={singing ? "Hide the lyrics (T)" : "Show the lyrics (T)"} onclick={() => change({ lyrics: !singing })}>
          <Icon name="microphone-stage" size={21} />
        </button>
      {/if}
      <button class="icon-btn" aria-label={full ? "Exit full screen" : "Full screen"} title={full ? "Exit full screen" : "Full screen (F)"} onclick={() => openNowPlaying(full ? "window" : "screen")}>
        <Icon name={full ? "corners-in" : "corners-out"} size={21} />
      </button>
      <button class="icon-btn" aria-label="More" title="More" onclick={(event) => openMenu(event.currentTarget, songMenu(track))}><Icon name="dots-three" size={24} /></button>
    </div>

    <main>
      <div class="art">
        {#if rays}<div class={["around", { resting: !player.playing }]} transition:fade={{ duration: ms(600) }}><Rays round={record || look.theme.covers === "circle"} /></div>{/if}
        {#key track.id}
          <div class={["piece", { resting: !player.playing }]} in:scale={{ start: 0.9, duration: ms(700), easing: spring }} out:fade={{ duration: ms(320) }}>
            <div class={{ disc: record }} {@attach record && turning}>
              <Cover src={artUrl(track)} radius={record ? "50%" : "var(--art-l)"} lazy={false} />
            </div>
          </div>
        {/key}
      </div>
      {#key track.id}
        <div class="text" in:fly={{ y: look.theme.motion === "full" ? 18 : 0, duration: ms(620), delay: ms(70), easing: spring }}>
          <h1>{track.title}</h1>
          <p class="artist"><ArtistLinks {track} /></p>
          {#if album}<p class="album">{#if href}<a class="link" {href}>{album.title}</a>{:else}{album.title}{/if}{album.year ? `, ${album.year}` : ""}</p>{/if}
        </div>
      {/key}
      {#if look.theme.lyrics}<div class="words" hidden={alone} in:fly={{ x: look.theme.motion === "full" ? 60 : 0, duration: ms(750), easing: spring }} out:fade={{ duration: ms(90) }}><Lyrics bind:this={lyrics} {track} onfound={(answer) => (found = answer)} /></div>{/if}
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
  /* a light page needs no shade under the controls */
  :global([data-scheme="light"]) .screen:not(.dark-scene)::after {
    display: none;
  }
  main,
  .controls,
  .top {
    z-index: 1;
  }
  .top {
    position: absolute;
    inset: 14px 20px auto;
    z-index: 2;
    display: flex;
    gap: 4px;
    transition: opacity 500ms;
  }
  .top span {
    flex: 1;
  }
  .top .icon-btn {
    width: 42px;
    height: 42px;
    color: var(--text);
  }
  .top .on {
    color: var(--accent);
  }
  .lights {
    position: absolute;
    inset: -20%;
  }
  .lights i {
    position: absolute;
    width: 62%;
    aspect-ratio: 1;
    border-radius: 50%;
    background: radial-gradient(circle, var(--glow), transparent 68%);
    will-change: transform; /* only moved by the graphics card, never drawn again */
    animation: drift 26s ease-in-out infinite alternate;
  }
  .lights i:nth-child(2) {
    right: 0;
    background: radial-gradient(circle, oklch(from var(--glow-2) l c h / 0.85), transparent 66%);
    animation-duration: 34s;
    animation-direction: alternate-reverse;
  }
  .lights i:nth-child(3) {
    left: 24%;
    bottom: -20%;
    background: radial-gradient(circle, color-mix(in oklab, var(--accent) 34%, var(--chrome)), transparent 66%);
    animation-duration: 41s;
  }
  @keyframes drift {
    to {
      transform: translate(22%, 16%) scale(1.25);
    }
  }
  :global([data-motion="reduced"]) .lights i {
    animation: none;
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
    position: relative;
    width: min(58vh, 42vw);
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
  /* room for the rays, so they end before the title */
  .rays main {
    row-gap: clamp(54px, 9.5vh, 110px);
  }
  .rays .art {
    width: min(41vh, 50vw);
  }
  .centred h1 {
    -webkit-line-clamp: 2;
    line-clamp: 2;
    font-size: clamp(30px, 4vw, 64px);
  }
  .centred .artist {
    margin-top: 8px;
  }
  /* poster: the cover fills one side from edge to edge */
  .poster main {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    padding-left: 0;
  }
  .poster .art {
    position: absolute;
    inset: 0 50% 0 0;
    place-self: stretch;
    grid-template: 100% / 100%;
    width: auto;
    /* fades out below the song and the controls, so they are readable on any picture */
    mask-image: linear-gradient(to right, #000 62%, transparent), linear-gradient(to bottom, #000 52%, transparent 84%);
    mask-composite: intersect;
  }
  .poster .top > :first-child {
    background: rgb(from var(--chrome) r g b / 0.6);
  }
  .poster .text {
    z-index: 1;
  }
  .poster .art :global(.cover) {
    width: 100% !important;
    height: 100% !important;
    aspect-ratio: auto;
    border-radius: 0 !important;
  }
  .poster .text {
    grid-column: 2;
  }

  /* with lyrics: the song on the left, its words on the right */
  .singing main {
    grid-template: minmax(0, 1fr) auto / minmax(0, 0.8fr) minmax(0, 1.2fr);
    column-gap: clamp(36px, 5vw, 96px);
    row-gap: clamp(16px, 3vh, 30px);
    justify-items: start;
    padding-top: 64px;
    padding-bottom: 14px;
    text-align: left;
  }
  .singing .art {
    grid-area: 1 / 1;
    align-self: end;
    width: min(46vh, 100%);
  }
  .singing .text {
    grid-area: 2 / 1;
    max-width: 100%;
    padding-bottom: clamp(8px, 3vh, 34px);
  }
  .singing .words {
    grid-area: 1 / 2 / 3 / 3;
    justify-self: stretch;
    height: 100%;
    min-height: 0;
  }
  .singing h1 {
    -webkit-line-clamp: 2;
    line-clamp: 2;
    font-size: clamp(24px, 2.7vw, 48px);
    line-height: 1.04;
  }
  .singing .artist {
    margin-top: 8px;
    font-size: clamp(15px, 1.25vw, 21px);
  }
  .singing .album {
    font-size: clamp(13px, 0.95vw, 16px);
  }
  .singing.centred main {
    justify-items: center;
  }
  .singing.centred .text {
    text-align: center;
  }
  .singing.poster .art {
    inset: 0 58% 0 0;
    place-self: stretch;
    width: auto;
    mask-image: linear-gradient(to right, #000 62%, transparent), linear-gradient(to bottom, #000 38%, transparent 70%);
  }
  .singing.poster .text {
    padding-left: clamp(28px, 3vw, 60px);
  }
  /* the cover leans back while the music rests */
  .piece,
  .around {
    transition: scale calc(700ms / var(--pace)) var(--spring);
  }
  .piece {
    filter: drop-shadow(0 30px 60px rgb(0 0 0 / calc(0.45 * var(--drop))));
  }
  .resting {
    scale: 0.93;
  }
  .poster .piece {
    display: grid;
    scale: none;
    filter: none;
  }
  .disc {
    position: relative;
    display: grid;
    place-items: center;
    aspect-ratio: 1;
    border-radius: 50%;
    background: repeating-radial-gradient(circle, #111 0 2px, #1c1c1c 3px 4px);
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
  .text {
    padding-bottom: clamp(8px, 4vh, 52px);
  }
  h1 {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 4;
    line-clamp: 4;
    overflow: hidden;
    padding-bottom: 0.18em; /* letters that reach below the line */
    margin-bottom: -0.1em;
    font-family: var(--title-font);
    text-transform: var(--title-case);
    font-size: clamp(38px, 5.6vw, 108px);
    font-weight: var(--title-weight);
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
  .idle .top {
    opacity: 0;
  }
</style>
