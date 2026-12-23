<script>
  import Icon from "./Icon.svelte";

  let { icon, title, children = null, action = null } = $props();
</script>

<div>
  <Icon name={icon} size={30} />
  <h2 class="heading">{title}</h2>
  {#if children}<p class="quiet">{@render children()}</p>{/if}
  {#if action}<div class="action">{@render action()}</div>{/if}
</div>

<style>
  div {
    display: grid;
    justify-items: center;
    align-content: center;
    gap: 8px;
    min-height: 38vh;
    padding: 24px;
    text-align: center;
    color: var(--text);
  }
  div > :global(svg) {
    margin-bottom: 6px;
    color: var(--accent);
  }
  p {
    max-width: 42ch;
    line-height: 1.55;
  }
  .action {
    min-height: 0;
    padding: 10px 0 0;
  }
</style>
