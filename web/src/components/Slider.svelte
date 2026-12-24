<script>
  /**
   * One slider for the timeline, volume and settings.
   * `onchange` fires on release, `oninput` while dragging. `format` adds a bubble with the value under the pointer.
   */
  let {
    value = 0,
    min = 0,
    max = 1,
    step = 0.01,
    label,
    buffered = 0,
    format = null,
    valueText = null,
    disabled = false,
    oninput = null,
    onchange = null,
  } = $props();

  let track;
  let dragging = $state(false);
  let draft = $state(0);
  let hover = $state(null);

  const shown = $derived(dragging ? draft : value);
  const ratio = $derived(max > min ? Math.min(1, Math.max(0, (shown - min) / (max - min))) : 0);

  function at(event) {
    const box = track.getBoundingClientRect();
    const raw = Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * (max - min);
    return Math.min(max, min + Math.round(raw / step) * step);
  }

  function down(event) {
    if (disabled || event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.focus({ preventScroll: true });
    event.currentTarget.setPointerCapture(event.pointerId);
    dragging = true;
    draft = at(event);
    oninput?.(draft);
  }

  function move(event) {
    if (format) hover = at(event);
    if (!dragging) return;
    draft = at(event);
    oninput?.(draft);
  }

  function up() {
    if (!dragging) return;
    dragging = false;
    onchange?.(draft);
  }

  function key(event) {
    const big = Math.max(step, Math.round((max - min) / 10 / step) * step);
    const small = Math.max(step, Math.round((max - min) / 50 / step) * step);
    const next = {
      ArrowRight: value + small,
      ArrowUp: value + small,
      ArrowLeft: value - small,
      ArrowDown: value - small,
      PageUp: value + big,
      PageDown: value - big,
      Home: min,
      End: max,
    }[event.key];
    if (next === undefined || disabled || event.ctrlKey || event.altKey) return;
    event.preventDefault();
    event.stopPropagation();
    const clamped = Math.min(max, Math.max(min, next));
    oninput?.(clamped);
    onchange?.(clamped);
  }
</script>

<div
  class={["slider", { dragging, disabled }]}
  role="slider"
  tabindex={disabled ? -1 : 0}
  aria-label={label}
  aria-valuemin={min}
  aria-valuemax={max}
  aria-valuenow={shown}
  aria-valuetext={valueText ?? (format ? format(shown) : undefined)}
  aria-disabled={disabled}
  onpointerdown={down}
  onpointermove={move}
  onpointerup={up}
  onpointercancel={up}
  onpointerleave={() => (hover = null)}
  onkeydown={key}
>
  <div class="track" bind:this={track}>
    {#if buffered > 0}<i class="buffered" style:transform="scaleX({Math.min(1, buffered / max)})"></i>{/if}
    <i class="fill" style:transform="scaleX({ratio})"></i>
    <b style:left="{ratio * 100}%"></b>
    {#if format && hover !== null && !disabled}
      <span class="bubble num" style:left="{((hover - min) / (max - min)) * 100}%">{format(hover)}</span>
    {/if}
  </div>
</div>

<style>
  .slider {
    position: relative;
    flex: 1;
    min-width: 0;
    height: 18px;
    display: flex;
    align-items: center;
    cursor: pointer;
    border-radius: var(--r-s);
    touch-action: none;
  }
  .disabled {
    cursor: default;
    opacity: 0.45;
  }
  .track {
    position: relative;
    width: 100%;
    height: var(--bar-size);
    border-radius: min(var(--bar-size), var(--r));
    background: rgb(from var(--ink) r g b / 0.15);
  }
  i {
    position: absolute;
    inset: 0;
    border-radius: inherit;
    transform-origin: left;
  }
  .buffered {
    background: rgb(from var(--ink) r g b / 0.1);
  }
  .fill {
    background: var(--text);
    transition: background var(--fast);
  }
  .slider:not(.disabled):hover .fill,
  .dragging .fill {
    background: var(--accent);
  }
  b {
    position: absolute;
    top: 50%;
    --knob: calc(var(--bar-size) + 8px);
    width: var(--knob);
    height: var(--knob);
    margin: calc(var(--knob) / -2) 0 0 calc(var(--knob) / -2);
    border-radius: 50%;
    background: var(--text);
    box-shadow: 0 1px 4px rgb(0 0 0 / calc(0.5 * var(--drop)));
    transform: scale(0);
    transition: transform var(--fast) var(--ease);
  }
  .slider:not(.disabled):hover b,
  .slider:focus-visible b,
  .dragging b {
    transform: scale(1);
  }
  .bubble {
    position: absolute;
    bottom: 13px;
    transform: translateX(-50%);
    padding: 2px 6px;
    border-radius: var(--r-s);
    background: var(--raised);
    box-shadow: 0 2px 10px rgb(0 0 0 / calc(0.45 * var(--drop)));
    font-size: 11.5px;
    pointer-events: none;
    white-space: nowrap;
  }
</style>
