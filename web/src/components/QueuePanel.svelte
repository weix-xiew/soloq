<script>
  import { drag, draggable, dropzone } from "../lib/drag.svelte.js";
  import { plural } from "../lib/format.js";
  import { addToQueue, clearUpcoming, moveInQueue, player, playFromQueue, removeFromQueue } from "../lib/player.svelte.js";
  import { artUrl, song as songOf } from "../lib/songs.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import { openMenu, toggleQueue } from "../lib/ui.svelte.js";
  import Bars from "./Bars.svelte";
  import Cover from "./Cover.svelte";
  import Icon from "./Icon.svelte";
  import VirtualList from "./VirtualList.svelte";
  import { queueMenu, songMenu } from "./menus.js";

  let scroller = $state();

  function drop(index, item, after) {
    const target = after ? player.upcoming[index + 1] : player.upcoming[index];
    if (item.ids[0] !== target?.uid) moveInQueue(item.ids[0], target?.uid ?? null);
  }
</script>

{#snippet song(track)}
  <Cover src={artUrl(track, 120)} size="{look.rows.cover}px" />
  <span class="names">
    <span class="name clip">{track.title}</span>
    <span class="clip quiet sub">{track.artist}</span>
  </span>
{/snippet}

<aside
  style:--row="{look.rows.queue}px"
  style:--cover="{look.rows.cover}px"
  aria-label="Queue"
  class={{ target: drag.over === "queue" }}
  {@attach dropzone({ id: "queue", accepts: ["tracks"], onDrop: (item) => addToQueue(item.ids) })}
>
  <header>
    <h2 class="heading">Queue</h2>
    <button class="btn plain" disabled={!player.upcoming.length} onclick={clearUpcoming}>Clear</button>
    <button class="icon-btn" aria-label="Close queue" title="Close" onclick={toggleQueue}><Icon name="x" size={16} /></button>
  </header>

  <div class="scroll" bind:this={scroller}>
    {#if player.current}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <div class="row current" oncontextmenu={(event) => openMenu(event, songMenu(player.current))}>
        {@render song(player.current)}
        <Bars playing={player.playing} />
      </div>
    {/if}

    {#if player.upcoming.length}
      <p class="faint label">{plural(player.upcoming.length, "song")} up next</p>
      {#if scroller}
        <VirtualList items={player.upcoming} rowHeight={look.rows.queue} key={(entry) => entry.uid} {scroller}>
          {#snippet row(entry, index)}
            {const track = $derived(songOf(entry.id))}
            {const zone = $derived(`queue:${entry.uid}`)}
            {#if track}
              <!-- svelte-ignore a11y_no_static_element_interactions -->
              <div
                class={["row", { before: drag.over === zone && !drag.after, after: drag.over === zone && drag.after }]}
                ondblclick={() => playFromQueue(entry.uid)}
                oncontextmenu={(event) => openMenu(event, queueMenu(entry))}
                {@attach draggable(() => ({ type: "queue", ids: [entry.uid], label: track.title }))}
                {@attach dropzone({
                  id: zone,
                  accepts: ["queue"],
                  sort: true,
                  onDrop: (item, { after }) => drop(index, item, after),
                })}
              >
                <button class="jump" aria-label="Play {track.title}" onclick={() => playFromQueue(entry.uid)}>
                  <Icon name="play" size={15} fill />
                </button>
                {@render song(track)}
                <button class="icon-btn remove" aria-label="Remove {track.title} from the queue" onclick={() => removeFromQueue(entry.uid)}>
                  <Icon name="x" size={14} />
                </button>
              </div>
            {/if}
          {/snippet}
        </VirtualList>
      {/if}
    {:else}
      <p class="faint empty">
        {player.current ? "Nothing after this song." : "The queue is empty."} Drag songs here or choose “Add to queue”.
      </p>
    {/if}
  </div>
</aside>

<style>
  aside {
    display: flex;
    flex-direction: column;
    width: 320px;
    min-height: 0;
    border-left: 1px solid var(--line);
    animation: slide 240ms var(--ease);
  }
  .target {
    box-shadow: inset 0 0 0 1.5px var(--accent);
  }
  @keyframes slide {
    from {
      opacity: 0;
      transform: translateX(16px);
    }
  }
  header {
    display: flex;
    align-items: center;
    height: 52px;
    padding: 0 8px 0 18px;
  }
  h2 {
    flex: 1;
  }
  .scroll {
    flex: 1;
    overflow-y: auto;
    padding: 0 6px 16px 10px;
    scrollbar-gutter: stable;
  }
  .label {
    padding: 14px 8px 6px;
    font-size: 12.5px;
  }
  .empty {
    padding: 14px 8px;
    line-height: 1.55;
  }
  .row {
    position: relative;
    display: flex;
    align-items: center;
    gap: 11px;
    height: var(--row);
    padding: 0 6px 0 8px;
    border-radius: var(--r-m);
    transition: background var(--fast);
  }
  .row:hover {
    background: var(--hover);
  }
  .current {
    background: var(--accent-wash);
    padding-right: 12px;
  }
  .current .name {
    color: var(--accent);
  }
  .names {
    display: grid;
    flex: 1;
    min-width: 0;
  }
  .name {
    font-weight: 540;
  }
  .sub {
    font-size: 12.5px;
  }
  .jump {
    position: absolute;
    left: 8px;
    z-index: 1;
    display: grid;
    place-items: center;
    width: var(--cover);
    height: var(--cover);
    border-radius: var(--art-s);
    color: var(--on-shade);
    background: rgb(from var(--shade) r g b / 0.6);
    opacity: 0;
  }
  .remove {
    width: 28px;
    height: 28px;
    opacity: 0;
  }
  .row:hover .jump,
  .row:hover .remove,
  .jump:focus-visible,
  .remove:focus-visible {
    opacity: 1;
  }
  .before::before,
  .after::before {
    content: "";
    position: absolute;
    left: 8px;
    right: 8px;
    height: 2px;
    background: var(--accent);
  }
  .before::before {
    top: -1px;
  }
  .after::before {
    bottom: -1px;
  }
</style>
