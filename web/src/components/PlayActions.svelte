<script>
  import { player, playTracks, toggle } from "../lib/player.svelte.js";
  import { openMenu } from "../lib/ui.svelte.js";
  import Icon from "./Icon.svelte";

  /** Play, shuffle and "more" for a list of songs. */
  let { ids, context, menu = null, children = null } = $props();

  const here = $derived(player.context === context && player.current);
</script>

<button class="btn primary" disabled={!ids.length} onclick={() => (here ? toggle() : playTracks(ids, { context }))}>
  <Icon name={here && player.playing ? "pause" : "play"} size={15} fill />
  {here && player.playing ? "Pause" : "Play"}
</button>
<button class="btn" disabled={!ids.length} onclick={() => playTracks(ids, { context, shuffle: true })}>
  <Icon name="shuffle" size={16} /> Shuffle
</button>
{@render children?.()}
{#if menu}
  <button class="icon-btn" aria-label="More" onclick={(event) => openMenu(event.currentTarget, menu())}><Icon name="dots-three" size={20} /></button>
{/if}
