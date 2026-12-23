<script>
  import { time } from "../lib/format.js";
  import { player, seek } from "../lib/player.svelte.js";
  import Slider from "./Slider.svelte";

  let draft = $state(null);
</script>

<div class="timeline num">
  <span>{time(draft ?? player.position)}</span>
  <Slider
    value={player.position}
    max={player.duration || 1}
    buffered={player.buffered ?? 0}
    step={0.1}
    label="Position in song"
    format={time}
    disabled={!player.current}
    oninput={(value) => (draft = value)}
    onchange={(value) => {
      draft = null;
      seek(value);
    }}
  />
  <span>{time(player.duration)}</span>
</div>

<style>
  .timeline {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    font-size: 11.5px;
    color: var(--text-2);
  }
  span {
    width: 38px;
  }
  span:first-child {
    text-align: right;
  }
</style>
