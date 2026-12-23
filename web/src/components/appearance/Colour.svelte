<script>
  /** Automatic, or a colour of one's own. `word` is what the theme calls automatic. */
  let { title, note = null, word, automatic, value, current, onselect } = $props();
  const own = $derived(value !== word);
</script>

<div class="setting wrap">
  <div>
    <h3>{title}</h3>
    {#if note}<p class="quiet">{note}</p>{/if}
  </div>
  <div class="colour">
    <div class="segments" role="radiogroup" aria-label={title}>
      <button role="radio" aria-checked={!own} class={{ on: !own }} onclick={() => onselect(word)}>{automatic}</button>
      <button role="radio" aria-checked={own} class={{ on: own }} onclick={() => own || onselect(current)}>My colour</button>
    </div>
    <input type="color" aria-label="{title}: colour" value={own ? value : current} oninput={(event) => onselect(event.currentTarget.value)} />
  </div>
</div>

<style>
  .colour {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  input {
    width: 40px;
    height: 34px;
    padding: 0;
    border: 0;
    background: none;
    cursor: pointer;
  }
  input::-webkit-color-swatch-wrapper {
    padding: 0;
  }
  input::-webkit-color-swatch {
    border: 0;
    border-radius: var(--r-m);
    box-shadow: inset 0 0 0 1px rgb(from var(--ink) r g b / 0.3);
  }
</style>
