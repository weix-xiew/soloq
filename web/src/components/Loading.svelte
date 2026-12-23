<script>
  /** Row-shaped placeholders while something loads from YouTube Music. */
  let { rows = 8, header = false } = $props();
</script>

<div aria-busy="true" aria-label="Loading">
  {#if header}
    <div class="top"><i class="art"></i><span><i style="width: 46%; height: 40px"></i><i style="width: 24%"></i></span></div>
  {/if}
  {#each { length: rows } as _, i (i)}
    <div class="row"><i class="thumb"></i><span><i style="width: {34 + ((i * 17) % 28)}%"></i><i style="width: {16 + ((i * 11) % 14)}%"></i></span></div>
  {/each}
</div>

<style>
  div {
    animation: appear 300ms 160ms both;
  }
  .row,
  .top {
    display: flex;
    align-items: center;
    gap: 12px;
    height: 52px;
    animation: none;
  }
  .top {
    height: auto;
    align-items: flex-end;
    gap: 26px;
    margin: 6px 0 28px;
  }
  span {
    display: grid;
    flex: 1;
    gap: 8px;
  }
  i {
    display: block;
    height: 10px;
    border-radius: var(--r-s);
    background: rgb(from var(--ink) r g b / 0.07);
    animation: breathe 1.4s ease-in-out infinite alternate;
  }
  .thumb {
    width: 38px;
    height: 38px;
  }
  .art {
    width: clamp(132px, 19cqi, 208px);
    height: auto;
    aspect-ratio: 1;
  }
  @keyframes breathe {
    to {
      opacity: 0.45;
    }
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
  :global(:root[data-motion="reduced"]) * {
    animation: none;
  }
</style>
