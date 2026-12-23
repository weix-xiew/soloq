<script>
  import Slider from "../Slider.svelte";

  let { title, note = null, value, min = 0, max = 100, step = 1, unit = "%", live = true, disabled = false, onselect } = $props();
  let draft = $state(null);
  const text = (number) => `${number}${unit === "%" ? " %" : ` ${unit}`}`;
</script>

<div class="setting">
  <div>
    <h3>{title}</h3>
    {#if note}<p class="quiet">{note}</p>{/if}
  </div>
  <div class="range">
    <Slider
      {value} {min} {max} {step} {disabled}
      label={title}
      format={text}
      oninput={(next) => (live ? onselect(next) : (draft = next))}
      onchange={(next) => {
        draft = null;
        onselect(next);
      }}
    />
    <span class="num quiet">{text(draft ?? value)}</span>
  </div>
</div>

<style>
  .range {
    display: flex;
    align-items: center;
    gap: 14px;
    flex: none;
    width: 260px;
  }
  span {
    width: 48px;
    text-align: right;
  }
</style>
