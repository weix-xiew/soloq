<script>
  import { FONTS, fontStack } from "../../lib/theme/options.js";

  /** Fonts that are there on every Windows, or the name of any other installed one. `same` names the empty choice. */
  let { title, note = null, value, same = null, onselect } = $props();
  let writing = $state(false);
  const known = $derived(FONTS.some((font) => font.name === value) || (same !== null && value === ""));
  const other = $derived(writing || !known);
</script>

<div class="setting wrap">
  <div>
    <h3>{title}</h3>
    {#if note}<p class="quiet">{note}</p>{/if}
  </div>
  <div class="font">
    <select
      class="field"
      aria-label={title}
      value={other ? "\0other" : value}
      onchange={(event) => {
        writing = event.currentTarget.value === "\0other";
        if (!writing) onselect(event.currentTarget.value);
      }}
    >
      {#if same}<option value="">{same}</option>{/if}
      {#each FONTS as font (font.name)}<option value={font.name} style:font-family={fontStack(font.name)}>{font.name}</option>{/each}
      <option value={"\0other"}>Another font…</option>
    </select>
    {#if other}
      <input
        class="field"
        value={known ? "" : value}
        placeholder="Name of an installed font"
        aria-label="{title}: name of the font"
        spellcheck="false"
        onchange={(event) => event.currentTarget.value.trim() && onselect(event.currentTarget.value)}
      />
    {/if}
  </div>
</div>

<style>
  .font {
    display: grid;
    gap: 8px;
    width: 240px;
  }
  option {
    background: var(--raised);
    color: var(--text);
  }
</style>
