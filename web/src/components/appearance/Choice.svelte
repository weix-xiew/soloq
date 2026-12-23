<script>
  /** A row with a few options to choose from. `options`: [[value, label]]. */
  let { title, note = null, options, value, onselect } = $props();
  const id = $props.id();
</script>

<div class="setting wrap">
  <div>
    <h3 {id}>{title}</h3>
    {#if note}<p class="quiet">{note}</p>{/if}
  </div>
  <div class="segments" role="radiogroup" aria-labelledby={id}>
    {#each options as [option, label] (option)}
      <button role="radio" aria-checked={value === option} class={{ on: value === option }} onclick={() => onselect(option)}>{label}</button>
    {/each}
  </div>
</div>
