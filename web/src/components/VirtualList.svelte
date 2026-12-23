<script>
  import { getContext } from "svelte";

  /** Renders only the rows near the viewport, so lists of any length stay light. `key(item, index)` must be unique. */
  let { items, rowHeight, key, row, scroller = null, overscan = 8 } = $props();

  const inherited = getContext("scroller");
  let root;
  let start = $state(0);
  let end = $state(24);

  const visible = $derived(items.slice(start, end));

  function measure() {
    const view = scroller ?? inherited?.();
    if (!view || !root) return;
    const above = view.getBoundingClientRect().top - root.getBoundingClientRect().top;
    start = Math.max(0, Math.min(items.length, Math.floor(above / rowHeight) - overscan));
    end = Math.max(start, Math.min(items.length, Math.ceil((above + view.clientHeight) / rowHeight) + overscan));
  }

  $effect(() => {
    const view = scroller ?? inherited?.();
    if (!view) return;
    view.addEventListener("scroll", measure, { passive: true });
    const observer = new ResizeObserver(measure);
    observer.observe(view);
    observer.observe(root.parentElement);
    return () => {
      view.removeEventListener("scroll", measure);
      observer.disconnect();
    };
  });

  $effect.pre(() => {
    void items;
    void rowHeight;
    measure();
  });
  $effect(measure);
</script>

<div class="list" bind:this={root} style:height="{items.length * rowHeight}px">
  {#each visible as item, offset (key(item, start + offset))}
    <div class="slot" style:height="{rowHeight}px" style:transform="translateY({(start + offset) * rowHeight}px)">
      {@render row(item, start + offset)}
    </div>
  {/each}
</div>

<style>
  .list {
    position: relative;
  }
  .slot {
    position: absolute;
    inset: 0 0 auto;
  }
</style>
