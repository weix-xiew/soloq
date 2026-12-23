<script>
  import { getContext, untrack } from "svelte";
  import { player, playOnline, toggle } from "../lib/player.svelte.js";
  import { keepSuggesting, loadSuggestions, openSuggestions, suggestionsFor } from "../lib/suggestions.svelte.js";
  import { ui } from "../lib/ui.svelte.js";
  import Icon from "./Icon.svelte";
  import Loading from "./Loading.svelte";
  import OnlineTracks from "./OnlineTracks.svelte";

  /** Songs that go with a playlist, below its own. Nothing is asked before the reader gets near. */
  let { playlist } = $props();

  const FIRST = 8;
  const names = new Intl.ListFormat("en-GB", { type: "conjunction" });
  const scroller = getContext("scroller");

  let near = $state(false);

  const found = $derived(suggestionsFor(playlist));
  const tracks = $derived(found.tracks ?? []);
  const shown = $derived(found.open ? tracks : tracks.slice(0, FIRST));
  const context = $derived(`suggest:${playlist.id}`);
  // After a refresh the button plays the new songs, not the old ones that may still be playing.
  const here = $derived(player.context === context && tracks.some((track) => track.videoId === player.current?.videoId));
  const basedOn = $derived(found.basedOn.length > 3 ? [...found.basedOn.slice(0, 3), "others"] : found.basedOn);

  function watch(node) {
    const observer = new IntersectionObserver((entries) => (near ||= entries.some((entry) => entry.isIntersecting)), {
      root: scroller?.(),
      rootMargin: "400px",
    });
    observer.observe(node);
    return () => observer.disconnect();
  }

  // Plain values: an object that is new after every answer would make a failed load repeat itself forever.
  const id = $derived(playlist.id);
  const left = $derived(found.tracks?.length);

  $effect(() => {
    void id;
    const retry = ui.online; // a failed list is asked for again when the connection is back
    if (near) untrack(() => keepSuggesting(playlist, { retry }));
  });
  $effect(() => {
    void left;
    if (near) untrack(() => keepSuggesting(playlist));
  });
</script>

<section aria-labelledby="suggestions" {@attach watch}>
  <header>
    <div>
      <h2 class="heading" id="suggestions">Recommended for this playlist</h2>
      {#if basedOn.length && tracks.length}<p class="quiet clip">Based on {names.format(basedOn)}</p>{/if}
    </div>
    {#if tracks.length}
      <button class="btn" onclick={() => (here ? toggle() : playOnline(tracks, { context }))}>
        <Icon name={here && player.playing ? "pause" : "play"} size={14} fill />
        {here && player.playing ? "Pause" : "Play all"}
      </button>
    {/if}
    {#if found.tracks}
      <button class="btn plain" disabled={found.loading} onclick={() => loadSuggestions(playlist, { more: true })}>
        <span class={["turn", { loading: found.loading }]}><Icon name="arrow-clockwise" size={16} /></span> Refresh
      </button>
    {/if}
  </header>

  {#if tracks.length}
    <div class={["list", { stale: found.loading }]}>
      <OnlineTracks tracks={shown} {context} playlistId={playlist.id} />
    </div>
    {#if tracks.length > shown.length}
      <button class="btn plain more" onclick={() => openSuggestions(playlist)}>Show {tracks.length - shown.length} more</button>
    {/if}
  {:else if found.error}
    <p class="quiet state">
      <Icon name={found.error.code === "offline" ? "wifi-slash" : "warning-circle"} size={17} />
      <span>{found.error.message}</span>
      <button class="btn" onclick={() => loadSuggestions(playlist)}>Try again</button>
    </p>
  {:else if found.tracks && !found.loading}
    <p class="quiet state">Nothing fits yet. Add a few more songs, then refresh.</p>
  {:else}
    <Loading rows={FIRST} />
  {/if}
</section>

<style>
  section {
    margin-top: 44px;
  }
  header {
    display: flex;
    align-items: center;
    gap: 6px;
    min-height: 44px;
    margin-bottom: 8px;
  }
  header > div {
    flex: 1;
    min-width: 0;
    margin-right: 14px;
  }
  .list {
    transition: opacity var(--mid);
  }
  .stale {
    opacity: 0.5;
  }
  .more {
    margin: 8px 0 0 -13px;
  }
  .state {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 52px;
  }
  .turn {
    display: grid;
  }
  .turn.loading {
    animation: turn 900ms linear infinite;
  }
  @keyframes turn {
    to {
      transform: rotate(1turn);
    }
  }
</style>
