<script>
  import Icon from "./Icon.svelte";

  /** One horizontal row of cards that scrolls with the arrows, a trackpad or Shift + wheel. */
  let { title, note = null, children } = $props();

  let strip;
  let atStart = $state(true);
  let atEnd = $state(true);

  function update() {
    atStart = strip.scrollLeft < 4;
    atEnd = strip.scrollLeft + strip.clientWidth > strip.scrollWidth - 4;
  }

  function page(direction) {
    strip.scrollBy({ left: direction * strip.clientWidth * 0.85, behavior: "smooth" });
  }

  $effect(() => {
    const observer = new ResizeObserver(update);
    observer.observe(strip);
    const changes = new MutationObserver(update);
    changes.observe(strip, { childList: true });
    return () => {
      observer.disconnect();
      changes.disconnect();
    };
  });
</script>

<section>
  <header>
    <h2 class="heading">{title}</h2>
    {#if note}<p class="faint clip">{note}</p>{/if}
    <span class="space"></span>
    {#if !atStart || !atEnd}
      <button class="icon-btn" aria-label="Scroll {title} back" disabled={atStart} onclick={() => page(-1)}><Icon name="caret-left" size={15} /></button>
      <button class="icon-btn" aria-label="Scroll {title} forward" disabled={atEnd} onclick={() => page(1)}><Icon name="caret-right" size={15} /></button>
    {/if}
  </header>
  <div class="strip" bind:this={strip} onscroll={update}>{@render children()}</div>
</section>

<style>
  section {
    margin-top: 34px;
  }
  header {
    display: flex;
    align-items: baseline;
    gap: 12px;
    min-height: 32px;
    margin-bottom: 6px;
  }
  header .icon-btn {
    align-self: center;
    width: 28px;
    height: 28px;
  }
  .space {
    flex: 1;
  }
  .strip {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: var(--card, calc(var(--cards) + 12px));
    gap: 6px;
    margin: 0 calc(var(--gutter) * -1) 0 calc(var(--gutter) * -1);
    padding: 2px calc(var(--gutter) - 10px) 4px;
    overflow-x: auto;
    scroll-padding: 0 var(--gutter);
    scrollbar-width: none;
  }
</style>
