<script>
  /** Cover, big title, one line of facts and the actions of a page. */
  let { title, art, facts = null, actions = null, round = false, ontitle = null } = $props();
</script>

<header class={{ round }}>
  <div class="art">{@render art()}</div>
  <div class="text">
    {#if ontitle}
      <h1 class="title"><button onclick={ontitle} title="Rename">{title}</button></h1>
    {:else}
      <h1 class="title">{title}</h1>
    {/if}
    {#if facts}<p class="quiet">{@render facts()}</p>{/if}
    {#if actions}<div class="actions">{@render actions()}</div>{/if}
  </div>
</header>

<style>
  header {
    display: flex;
    align-items: flex-end;
    gap: 26px;
    margin: 6px 0 28px;
  }
  .art {
    width: clamp(132px, 19cqi, 208px);
    flex: none;
    border-radius: var(--art-m);
    box-shadow: 0 16px 44px rgb(0 0 0 / calc(0.42 * var(--drop)));
  }
  .round .art {
    border-radius: 50%;
  }
  .text {
    min-width: 0;
  }
  h1 {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 3;
    line-clamp: 3;
    overflow: hidden;
    padding-bottom: 0.1em;
    overflow-wrap: anywhere;
  }
  h1 button {
    font: inherit;
    letter-spacing: inherit;
    text-align: left;
  }
  p {
    margin-top: 6px;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 18px;
  }
</style>
