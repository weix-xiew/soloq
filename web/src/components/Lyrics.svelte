<script>
  import { untrack } from "svelte";
  import { api } from "../lib/api.js";
  import { lineAt, saveShift, shiftOf } from "../lib/lyrics.js";
  import { player, seek } from "../lib/player.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import Icon from "./Icon.svelte";

  /** The words of a song. With known times the current line is lit and stays in view; a click jumps to a line. */
  let { track } = $props();

  const WAIT = 3500; // ms after scrolling by hand before the text follows the song again
  const EARLY = 0.25; // seconds; a line lights up while it is being read, not after

  let data = $state.raw(null);
  let error = $state.raw(null);
  let shift = $state(0);
  let free = $state(false); // the user is reading somewhere else
  let box = $state();
  let timer;
  let first = true;

  const videoId = $derived(track.videoId);
  const active = $derived(data?.synced ? lineAt(data.lines, player.position + shift + EARLY) : -1);

  $effect(() => {
    void videoId;
    untrack(load);
    return () => clearTimeout(timer);
  });

  async function load() {
    const wanted = videoId;
    data = error = null;
    free = false;
    first = true;
    shift = shiftOf(wanted);
    if (box) box.scrollTop = 0;
    const query = new URLSearchParams({ title: track.title, artist: track.artists?.[0]?.name ?? track.artist, duration: track.duration || "" });
    try {
      const found = await api.get(`/api/lyrics/${wanted}?${query}`);
      if (wanted === videoId) data = found;
    } catch (failure) {
      if (wanted === videoId) error = failure;
    }
  }

  $effect(() => {
    const line = active;
    if (!box || free || !data?.synced) return;
    const element = box.querySelector(`[data-line="${Math.max(0, line)}"]`);
    if (!element) return;
    const top = element.offsetTop - box.clientHeight * 0.38 + element.offsetHeight / 2;
    box.scrollTo({ top, behavior: first || look.theme.motion !== "full" ? "instant" : "smooth" });
    first = false;
  });

  function browse() {
    if (!data?.synced) return;
    free = true;
    clearTimeout(timer);
    timer = setTimeout(() => (free = false), WAIT);
  }

  function jump(line) {
    clearTimeout(timer);
    free = false;
    seek(Math.max(0, line[0] - shift));
  }

  const move = (step) => (shift = saveShift(videoId, shift + step));
</script>

<section
  class={["lyrics", look.theme.lyricsAlign, { synced: data?.synced, free }]}
  style:--size={look.theme.lyricsSize / 100}
  style:--others={look.theme.lyricsFade / 100}
  aria-label="Lyrics"
>
  {#if error}
    <div class="empty">
      <p>{error.message}</p>
      <button class="btn" onclick={load}>Try again</button>
    </div>
  {:else if !data}
    <div class="wait" aria-label="Looking for the lyrics">{#each [62, 84, 48, 73, 56] as width (width)}<i style:width="{width}%"></i>{/each}</div>
  {:else if !data.lines.length}
    <div class="empty"><p>No lyrics found for this song.</p></div>
  {:else}
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div class="scroll" bind:this={box} onwheel={browse} onpointerdown={(event) => event.target === box && browse()}>
      {#each data.lines as line, i (i)}
        {#if data.synced}
          <button class={["line", { on: i === active, past: i < active }]} data-line={i} tabindex="-1" aria-current={i === active ? "true" : null} onclick={() => jump(line)}>
            {#if line[1]}{line[1]}{:else}<span class="pause" aria-label="Instrumental"><i></i><i></i><i></i></span>{/if}
          </button>
        {:else}
          <p class="line plain">{line[1] || "\u00a0"}</p>
        {/if}
      {/each}
    </div>
    <footer>
      <span class="clip">{data.synced ? "" : "Without times · "}{data.source}</span>
      {#if data.synced}
        <span class="shift">
          <button class="icon-btn" aria-label="Lyrics later" title="Lyrics are ahead of the song" onclick={() => move(-0.5)}><Icon name="minus" size={13} /></button>
          <button class="num" title="Back to the original times" disabled={!shift} onclick={() => move(-shift)}>{shift > 0 ? "+" : ""}{shift.toFixed(1)} s</button>
          <button class="icon-btn" aria-label="Lyrics sooner" title="Lyrics are behind the song" onclick={() => move(0.5)}><Icon name="plus" size={13} /></button>
        </span>
      {/if}
    </footer>
  {/if}
</section>

<style>
  .lyrics {
    display: grid;
    grid-template-rows: minmax(0, 1fr) auto;
    min-width: 0;
    min-height: 0;
    height: 100%;
  }
  .scroll {
    position: relative;
    overflow-y: auto;
    padding: 3vh 12px 30vh 0;
    scrollbar-width: none;
    mask-image: linear-gradient(to bottom, transparent, #000 9%, #000 80%, transparent);
    user-select: text;
  }
  .synced .scroll {
    padding-top: 22vh;
    padding-bottom: 45vh;
  }
  .line {
    display: block;
    width: 100%;
    padding: 0.24em 0;
    text-align: left;
    font-family: var(--title-font);
    font-size: calc(clamp(20px, 2.35vw, 40px) * var(--size));
    font-weight: 640;
    font-stretch: 88%;
    line-height: 1.22;
    letter-spacing: -0.012em;
    text-wrap: balance;
    overflow-wrap: anywhere;
    color: var(--text);
  }
  button.line {
    opacity: var(--others);
    transform-origin: left center;
    transition:
      opacity 320ms,
      transform 420ms var(--ease);
  }
  button.line.past {
    opacity: calc(var(--others) * 0.75);
  }
  .free button.line,
  button.line:hover {
    opacity: max(0.75, var(--others));
  }
  button.line.on {
    opacity: 1;
    transform: scale(1.035);
  }
  .plain {
    margin: 0;
    font-size: calc(clamp(16px, 1.5vw, 25px) * var(--size));
    font-weight: 520;
    line-height: 1.4;
  }
  .centre .line {
    text-align: center;
    transform-origin: center;
  }
  .centre .scroll {
    padding-left: 12px;
  }
  .pause {
    display: inline-flex;
    gap: 0.28em;
    padding: 0.35em 0;
  }
  .pause i {
    width: 0.3em;
    height: 0.3em;
    border-radius: 50%;
    background: currentColor;
  }
  .on .pause i {
    animation: breathe 1.4s ease-in-out infinite;
  }
  .on .pause i:nth-child(2) {
    animation-delay: 0.2s;
  }
  .on .pause i:nth-child(3) {
    animation-delay: 0.4s;
  }
  @keyframes breathe {
    50% {
      opacity: 0.25;
      transform: scale(0.7);
    }
  }
  footer {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    height: 30px;
    font-size: 12px;
    color: rgb(from var(--text) r g b / 0.6);
  }
  .centre footer {
    justify-content: center;
  }
  .shift {
    display: flex;
    align-items: center;
    opacity: 0;
    transition: opacity var(--mid);
  }
  .lyrics:hover .shift,
  .shift:focus-within {
    opacity: 1;
  }
  .shift .icon-btn {
    width: 26px;
    height: 26px;
    color: inherit;
  }
  .shift .num {
    min-width: 48px;
    text-align: center;
  }
  .shift .num:disabled {
    opacity: 1;
  }
  .empty {
    align-self: center;
    display: grid;
    justify-items: start;
    gap: 14px;
    font-size: 17px;
    color: rgb(from var(--text) r g b / 0.72);
  }
  .centre .empty {
    justify-items: center;
  }
  .wait {
    align-self: center;
    display: grid;
    gap: 22px;
  }
  .centre .wait {
    justify-items: center;
  }
  .wait i {
    height: 26px;
    border-radius: var(--r-m);
    background: rgb(from var(--text) r g b / 0.12);
    animation: breathe-soft 1.6s ease-in-out infinite;
  }
  @keyframes breathe-soft {
    50% {
      opacity: 0.45;
    }
  }
</style>
