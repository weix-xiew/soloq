<script>
  import { untrack } from "svelte";
  import { api } from "../lib/api.js";
  import { beatOf, lineAt, saveShift, shiftOf, sung, wordsOf } from "../lib/lyrics.js";
  import { clock, player, seek } from "../lib/player.svelte.js";
  import { SPRING } from "../lib/spring.js";
  import { look } from "../lib/theme.svelte.js";
  import Icon from "./Icon.svelte";

  /**
   * The words of a song. With known times they fill as they are sung, and the lines move along;
   * a click jumps to a line.
   */
  let { track } = $props();

  const WAIT = 3500; // ms after scrolling by hand before the text follows the song again
  const EARLY = 0.18; // seconds; a line lights up just before it is sung
  const MOVE = 900; // ms a line needs to its new place
  const LATER = 45; // ms every further line waits before it moves

  let data = $state.raw(null);
  let error = $state.raw(null);
  let shift = $state(0);
  let free = $state(false); // the user is reading somewhere else
  let box = $state();
  let timer;
  let first = true;

  const theme = $derived(look.theme);
  const videoId = $derived(track.videoId);
  const active = $derived(data?.synced ? lineAt(data.lines, player.position + shift + EARLY) : -1);
  const words = $derived(data?.synced ? inWords(data.lines) : []);

  function inWords(lines) {
    const beat = beatOf(lines);
    return lines.map((_, i) => wordsOf(lines, i, beat));
  }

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
    const artists = track.artists?.length ? track.artists.map((artist) => artist.name) : [track.artist];
    const query = new URLSearchParams({ title: track.title, artists: artists.join("\n"), duration: track.duration || "" });
    try {
      const found = await api.get(`/api/lyrics/${wanted}?${query}`);
      if (wanted !== videoId) return;
      data = found;
      if (!found.synced || found.exact !== null) return;
      // The lines are here at once; when each word is sung takes a little longer to find out.
      const exact = await api.get(`/api/lyrics/${wanted}?${query}&words=1`).catch(() => null);
      if (exact?.exact && wanted === videoId) data = exact;
    } catch (failure) {
      if (wanted === videoId) error = failure;
    }
  }

  // Fills the words of the current line, in every frame and by the clock of the sound itself.
  $effect(() => {
    const parts = words[active];
    const moved = shift;
    if (!parts || !box || theme.lyricsWords === "line") return;
    const elements = box.querySelectorAll(`[data-line="${active}"] .word`);
    const whole = theme.lyricsWords === "word";
    let frame;
    const fill = () => {
      const now = clock() + moved;
      parts.forEach((word, i) => {
        const done = whole ? Number(now + 0.05 >= word.start) : sung(word, now);
        elements[i]?.style.setProperty("--done", done.toFixed(3));
      });
      if (player.playing) frame = requestAnimationFrame(fill);
    };
    // Paused, the position only changes by seeking.
    if (!player.playing) void player.position;
    fill();
    return () => cancelAnimationFrame(frame);
  });

  // Brings the current line to its place.
  $effect(() => {
    const line = Math.max(0, active);
    if (!box || free || !data?.synced) return;
    const element = box.querySelector(`[data-line="${line}"]`);
    if (!element) return;
    const before = box.scrollTop;
    box.scrollTop = element.offsetTop - box.clientHeight * 0.36 + element.offsetHeight / 2;
    const distance = box.scrollTop - before;
    if (!first && distance) untrack(() => glide(distance, line));
    first = false;
  });

  /**
   * The text is at its new place already. The lines are shown where they were and come after it one by one.
   * Movements add up, so a new one can begin before the last one ends without a jerk.
   */
  function glide(distance, line) {
    if (theme.motion !== "full" || theme.lyricsScroll === "jump") return;
    const height = box.clientHeight;
    const from = Math.max(-height, Math.min(height, distance));
    const flowing = theme.lyricsScroll === "flow" && Math.abs(distance) < height * 0.6;
    const speed = theme.lyricsSpeed / 100;
    const top = box.scrollTop - Math.abs(from);
    const bottom = box.scrollTop + height + Math.abs(from);
    for (const element of box.children) {
      if (element.offsetTop + element.offsetHeight < top || element.offsetTop > bottom) continue;
      const behind = flowing ? Math.max(0, Math.min(9, Number(element.dataset.line) - line + 1)) : 0;
      element.animate([{ translate: `0 ${from}px` }, { translate: "0 0" }], {
        duration: MOVE / speed,
        delay: (behind * LATER) / speed,
        easing: SPRING,
        fill: "backwards",
        composite: "add",
      });
    }
  }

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
  class={["lyrics", theme.lyricsAlign, `by-${theme.lyricsWords}`, { synced: data?.synced, free }]}
  style:--size={theme.lyricsSize / 100}
  style:--others={theme.lyricsFade / 100}
  style:--blur="{theme.lyricsBlur / 100}px"
  style:--grow={theme.lyricsGrow / 100}
  style:--speed={theme.lyricsSpeed / 100}
  aria-label="Lyrics"
>
  {#if error}
    <div class="empty">
      <p>{error.message}</p>
      <button class="btn" onclick={load}>Try again</button>
    </div>
  {:else if !data}
    <div class="wait" aria-label="Looking for the lyrics">{#each [62, 84, 48, 73, 56] as width, i (width)}<i style:width="{width}%" style:animation-delay="{i * 0.12}s"></i>{/each}</div>
  {:else if !data.lines.length}
    <div class="empty"><p>No lyrics found for this song.</p></div>
  {:else}
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div class="scroll" bind:this={box} onwheel={browse} onpointerdown={(event) => event.target === box && browse()}>
      {#each data.lines as line, i (i)}
        {#if data.synced}
          <button
            class={["line", { on: i === active, past: i < active, pause: !line[1] }]}
            style:--far={Math.min(6, Math.abs(i - active))}
            data-line={i}
            tabindex="-1"
            aria-label={line[1] || "Instrumental"}
            aria-current={i === active ? "true" : null}
            onclick={() => jump(line)}
          >
            {#each words[i] as word, n (n)}<span class="word">{word.text}</span>{" "}{/each}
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
    /* room for blurred and grown lines, which would be cut off at the edge */
    margin: 0 -18px;
    padding: 3vh 18px 30vh;
    scrollbar-width: none;
    mask-image: linear-gradient(to bottom, transparent, #000 12%, #000 72%, transparent);
    user-select: text;
  }
  /* Room to bring the first and the last line to the middle. As padding it would make a low window overflow. */
  .synced .scroll {
    padding-block: 0;
  }
  .synced .scroll::before,
  .synced .scroll::after {
    content: "";
    display: block;
    height: 22vh;
  }
  .synced .scroll::after {
    height: 60vh;
  }
  .line {
    display: block;
    width: 100%;
    padding: 0.3em 0;
    text-align: left;
    font-family: var(--title-font);
    font-size: calc(clamp(20px, 2.35vw, 40px) * var(--size));
    font-weight: 660;
    font-stretch: 88%;
    line-height: 1.2;
    letter-spacing: -0.012em;
    text-wrap: balance;
    overflow-wrap: anywhere;
    color: var(--text);
  }

  /* --lit: how bright the sung part is. Outside the current line it equals the rest, so nothing jumps. */
  button.line {
    --lit: var(--others);
    --rest: var(--others);
    transform-origin: left center;
    filter: blur(calc(var(--far) * var(--blur)));
    transition:
      --lit calc(420ms / var(--speed)) ease-out,
      --rest calc(420ms / var(--speed)) ease-out,
      filter calc(600ms / var(--speed)) ease-out,
      scale calc(700ms / var(--speed)) var(--spring);
  }
  button.line.past {
    --lit: calc(var(--others) * 0.8);
    --rest: var(--lit);
  }
  button.line.on {
    --lit: 1;
    --rest: calc(var(--others) * 0.8 + 0.2); /* what is sung next stands out from the other lines */
    scale: var(--grow);
    transition-duration: calc(180ms / var(--speed)), calc(300ms / var(--speed)), calc(260ms / var(--speed)), calc(700ms / var(--speed));
  }
  .free button.line,
  .scroll:hover button.line {
    filter: none;
  }
  .free button.line:not(.on),
  button.line:not(.on):hover {
    --lit: max(0.72, var(--others));
  }

  .word {
    --done: 0;
    --edge: calc(var(--done) * 130% - 15%); /* the soft edge begins and ends outside the word */
    display: inline-block;
    /* letters that hang out of their box would lose their colour */
    margin: -0.12em -0.06em;
    padding: 0.12em 0.06em;
    color: rgb(from var(--text) r g b / var(--lit));
  }
  .on .word {
    color: transparent;
    background: linear-gradient(
        90deg,
        rgb(from var(--text) r g b / var(--lit)) calc(var(--edge) - 15%),
        rgb(from var(--text) r g b / var(--rest)) calc(var(--edge) + 15%)
      )
      text;
    translate: 0 calc(var(--done) * -0.055em);
  }
  .by-word .on .word {
    color: rgb(from var(--text) r g b / calc(var(--rest) + (var(--lit) - var(--rest)) * var(--done)));
    background: none;
    transition:
      color 160ms,
      translate 420ms var(--spring);
  }
  .by-line .on .word {
    color: rgb(from var(--text) r g b / var(--lit));
    background: none;
    translate: none;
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

  /* three dots while nobody sings */
  .pause .word {
    width: 0.34em;
    height: 0.34em;
    margin: 0.4em 0.32em 0.4em 0;
    padding: 0;
    border-radius: 50%;
    background: rgb(from var(--text) r g b / var(--lit));
  }
  .pause.on .word {
    background: rgb(from var(--text) r g b / calc(var(--rest) + (1 - var(--rest)) * var(--done)));
    translate: none;
    animation: breathe 2.4s ease-in-out infinite;
  }
  @keyframes breathe {
    50% {
      scale: 1.28;
    }
  }
  :global([data-motion="reduced"]) .pause.on .word {
    animation: none;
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
    animation: shimmer 1.6s ease-in-out infinite;
  }
  @keyframes shimmer {
    50% {
      opacity: 0.45;
    }
  }
</style>
