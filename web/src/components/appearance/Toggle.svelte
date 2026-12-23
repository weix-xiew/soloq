<script>
  let { title, note = null, value, onselect } = $props();
</script>

<div class="setting">
  <div>
    <h3>{title}</h3>
    {#if note}<p class="quiet">{note}</p>{/if}
  </div>
  <button class="switch" role="switch" aria-checked={value} aria-label={title} onclick={() => onselect(!value)}><i></i></button>
</div>
