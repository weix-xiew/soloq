<script>
  import Icon from "./Icon.svelte";

  /**
   * Cover, title and one line of detail. `onplay` adds the play button, `corner` other content above it.
   * `round` is for artists.
   */
  let {
    title,
    href = null,
    onclick = null,
    onplay = null,
    playing = false,
    oncontextmenu = null,
    round = false,
    art,
    detail = null,
    corner = null,
  } = $props();
</script>

<!-- svelte-ignore a11y_no_static_element_interactions -->
<article class={{ round }} {oncontextmenu}>
  <div class="art">
    {#if href}
      <a {href} draggable="false" aria-label={title} tabindex="-1">{@render art()}</a>
    {:else}
      <button class="hit" onclick={onclick ?? onplay} aria-label={title} tabindex="-1">{@render art()}</button>
    {/if}
    {#if corner}<span class="corner above">{@render corner()}</span>{/if}
    {#if onplay}
      <button class={["corner play", { always: playing }]} aria-label={playing ? `Pause ${title}` : `Play ${title}`} onclick={onplay}>
        <Icon name={playing ? "pause" : "play"} size={16} fill />
      </button>
    {/if}
  </div>
  <div class="name clip" {title}>
    {#if href}<a class="link" {href} draggable="false">{title}</a>
    {:else}<button class="link-button clip" onclick={onclick ?? onplay}>{title}</button>{/if}
  </div>
  {#if detail}<div class="detail clip quiet">{@render detail()}</div>{/if}
</article>

<style>
  article {
    min-width: 0;
    padding: 10px;
    border-radius: var(--r-x);
    transition: background var(--mid);
  }
  article:hover {
    background: var(--hover);
  }
  :global([data-cards="framed"]) article {
    box-shadow: inset 0 0 0 1px var(--line-2);
  }
  :global([data-cards="raised"]) article {
    background: rgb(from var(--ink) r g b / 0.045);
    box-shadow: 0 6px 20px rgb(0 0 0 / calc(0.18 * var(--drop)));
  }
  :global([data-cards="raised"]) article:hover {
    background: rgb(from var(--ink) r g b / 0.085);
  }
  .art {
    position: relative;
    margin-bottom: 9px;
  }
  .art a,
  .hit {
    display: block;
    width: 100%;
    border-radius: var(--art-s);
  }
  .round .art :global(.cover) {
    border-radius: 50% !important;
  }
  .round {
    text-align: center;
  }
  .corner {
    position: absolute;
    right: 8px;
    bottom: 8px;
    display: grid;
    place-items: center;
    border-radius: var(--r-m);
    opacity: 0;
    transform: translateY(5px);
    transition:
      opacity var(--mid),
      transform var(--mid) var(--ease),
      filter var(--fast);
  }
  .above {
    top: 8px;
    bottom: auto;
    transform: translateY(-5px);
  }
  .play {
    width: 36px;
    height: 36px;
    border-radius: var(--play-r);
    background: var(--accent);
    color: var(--on-accent);
    box-shadow: 0 6px 18px rgb(0 0 0 / calc(0.4 * var(--drop)));
  }
  .play:hover {
    filter: brightness(1.09);
  }
  article:hover .corner,
  .corner:focus-within,
  .corner:focus-visible,
  .always {
    opacity: 1;
    transform: none;
  }
  .name {
    font-weight: 570;
  }
  .link-button {
    max-width: 100%;
    display: block;
    text-align: left;
  }
  .detail {
    margin-top: 1px;
    font-size: 12.5px;
  }
</style>
