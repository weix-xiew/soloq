<script>
  import { drag } from "../lib/drag.svelte.js";
</script>

{#if drag.active}
  <div class="ghost" style:transform="translate({drag.active.x + 14}px, {drag.active.y + 12}px)">
    <span class="clip">{drag.active.label}</span>
  </div>
{/if}

<style>
  .ghost {
    position: fixed;
    top: 0;
    left: 0;
    z-index: 80;
    display: flex;
    max-width: 260px;
    padding: 6px 11px;
    border-radius: var(--r-m);
    background: var(--accent);
    color: var(--on-accent);
    font-weight: 600;
    box-shadow: 0 8px 26px rgb(0 0 0 / calc(0.45 * var(--drop)));
    pointer-events: none;
  }
</style>
