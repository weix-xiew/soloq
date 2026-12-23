<script>
  import { fly } from "svelte/transition";
  import { ms } from "../lib/theme.svelte.js";
  import { dismissToast, ui } from "../lib/ui.svelte.js";
  import Icon from "./Icon.svelte";
</script>

<div class="stack" role="status" aria-live="polite">
  {#each ui.toasts as item (item.id)}
    <div class={["toast", { error: item.kind === "error" }]} in:fly={{ y: 14, duration: ms(200) }} out:fly={{ y: 8, duration: ms(140) }}>
      {#if item.kind === "error"}<Icon name="warning-circle" size={17} />{/if}
      <span>{item.text}</span>
      {#if item.action}
        <button
          class="action"
          onclick={() => {
            item.action.run();
            dismissToast(item.id);
          }}>{item.action.label}</button
        >
      {/if}
      <button class="close" aria-label="Dismiss" onclick={() => dismissToast(item.id)}><Icon name="x" size={13} /></button>
    </div>
  {/each}
</div>

<style>
  .stack {
    position: fixed;
    left: 50%;
    bottom: calc(var(--bar) + 18px);
    z-index: 70;
    display: grid;
    justify-items: center;
    gap: 8px;
    transform: translateX(-50%);
    pointer-events: none;
  }
  :global(:root[data-player="top"]) .stack {
    bottom: 24px;
  }
  .toast {
    display: flex;
    align-items: center;
    gap: 10px;
    max-width: 520px;
    min-height: 38px;
    padding: 8px 8px 8px 14px;
    border-radius: var(--r-x);
    background: var(--text);
    color: var(--on-text);
    font-weight: 540;
    box-shadow: 0 10px 34px rgb(0 0 0 / calc(0.45 * var(--drop)));
    pointer-events: auto;
  }
  .error :global(svg:first-child) {
    color: var(--danger-on-text);
  }
  .action {
    height: 24px;
    padding: 0 8px;
    border-radius: var(--r-s);
    font-weight: 660;
    text-decoration: underline;
    text-underline-offset: 2px;
    white-space: nowrap;
  }
  .action:hover {
    background: rgb(from var(--on-text) r g b / 0.08);
  }
  .close {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border-radius: var(--r-s);
    opacity: 0.55;
  }
  .close:hover {
    opacity: 1;
    background: rgb(from var(--on-text) r g b / 0.08);
  }
</style>
