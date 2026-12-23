<script>
  import Icon from "../Icon.svelte";

  /** Entries to put in order and to hide. `names`: {id: label}. */
  let { title, note = null, names, order, hidden, onorder, onhide } = $props();

  function move(id, by) {
    const next = order.filter((other) => other !== id);
    next.splice(order.indexOf(id) + by, 0, id);
    onorder(next);
  }
  const flip = (id) => onhide(hidden.includes(id) ? hidden.filter((other) => other !== id) : [...hidden, id]);
</script>

<div class="setting wrap">
  <div>
    <h3>{title}</h3>
    {#if note}<p class="quiet">{note}</p>{/if}
  </div>
  <ul>
    {#each order as id, i (id)}
      <li class={{ off: hidden.includes(id) }}>
        <span class="clip">{names[id]}</span>
        <button class="icon-btn" aria-label="Move {names[id]} up" disabled={i === 0} onclick={() => move(id, -1)}><Icon name="caret-up" size={14} /></button>
        <button class="icon-btn" aria-label="Move {names[id]} down" disabled={i === order.length - 1} onclick={() => move(id, 1)}><Icon name="caret-down" size={14} /></button>
        <button class="switch" role="switch" aria-checked={!hidden.includes(id)} aria-label="Show {names[id]}" onclick={() => flip(id)}><i></i></button>
      </li>
    {/each}
  </ul>
</div>

<style>
  ul {
    width: 300px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    align-items: center;
    gap: 2px;
    height: 38px;
    padding-left: 12px;
    border-radius: var(--r-m);
  }
  li:hover {
    background: var(--hover);
  }
  li span {
    flex: 1;
    font-weight: 540;
  }
  .off span {
    color: var(--text-3);
  }
  .switch {
    margin: 0 8px;
  }
</style>
