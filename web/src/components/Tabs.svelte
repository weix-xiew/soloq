<script>
  /** `tabs`: [{id, label}] */
  let { tabs, value, onselect, label } = $props();
</script>

<div role="tablist" aria-label={label}>
  {#each tabs as tab (tab.id)}
    <button role="tab" aria-selected={value === tab.id} class={{ on: value === tab.id }} onclick={() => onselect(tab.id)}>{tab.label}</button>
  {/each}
</div>

<style>
  div {
    display: flex;
    gap: 20px;
    border-bottom: 1px solid var(--line);
  }
  button {
    position: relative;
    height: 36px;
    color: var(--text-2);
    font-weight: 560;
    transition: color var(--fast);
  }
  button::after {
    content: "";
    position: absolute;
    inset: auto 0 -1px;
    height: 2px;
    background: var(--accent);
    transform: scaleX(0);
    transition: transform var(--mid) var(--ease);
  }
  button:hover,
  .on {
    color: var(--text);
  }
  .on::after {
    transform: none;
  }
</style>
