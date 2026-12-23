<script>
  /** Any number of options, each on or off. `names`: {id: label}. */
  let { title, note = null, names, value, onselect } = $props();
  const id = $props.id();
  const flip = (name) => onselect(value.includes(name) ? value.filter((other) => other !== name) : [...value, name]);
</script>

<div class="setting wrap">
  <div>
    <h3 {id}>{title}</h3>
    {#if note}<p class="quiet">{note}</p>{/if}
  </div>
  <div class="segments" role="group" aria-labelledby={id}>
    {#each Object.entries(names) as [name, label] (name)}
      <button aria-pressed={value.includes(name)} class={{ on: value.includes(name) }} onclick={() => flip(name)}>{label}</button>
    {/each}
  </div>
</div>

<style>
  .segments {
    gap: 3px;
  }
</style>
