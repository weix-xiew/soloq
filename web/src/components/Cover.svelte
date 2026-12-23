<script>
  import Icon from "./Icon.svelte";

  /** `size` is a CSS length; omit it to fill the parent's width. */
  let { src = null, size = null, radius = "var(--r-s)", icon = "music-note", alt = "", lazy = true } = $props();

  let loadedSrc = $state(null);
  let failedSrc = $state(null);
  const shown = $derived(src && src !== failedSrc);

  // The shape of covers is an option; these names stand for "small" and "large" cover.
  const SHAPES = { "var(--r-s)": "var(--art-s)", "var(--r-m)": "var(--art-m)" };
</script>

<span class="cover" style:width={size ?? "100%"} style:border-radius={SHAPES[radius] ?? radius}>
  {#if shown}
    <img
      {src}
      {alt}
      class={{ ready: loadedSrc === src }}
      loading={lazy ? "lazy" : "eager"}
      decoding="async"
      referrerpolicy="no-referrer"
      draggable="false"
      onload={() => (loadedSrc = src)}
      onerror={() => (failedSrc = src)}
    />
  {:else}
    <span class="empty"><Icon name={icon} size="38%" /></span>
  {/if}
</span>

<style>
  .cover {
    position: relative;
    display: block;
    flex: none;
    aspect-ratio: 1;
    overflow: hidden;
    background: var(--raised);
  }
  :global(:root[data-scheme="light"]) .cover {
    background: rgb(from var(--ink) r g b / 0.09);
  }
  img {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    object-fit: cover;
    opacity: 0;
    transition: opacity var(--mid);
  }
  img.ready {
    opacity: 1;
  }
  .empty {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    color: var(--text-3);
  }
</style>
