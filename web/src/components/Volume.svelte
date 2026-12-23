<script>
  import { player, setVolume, toggleMute } from "../lib/player.svelte.js";
  import Icon from "./Icon.svelte";
  import Slider from "./Slider.svelte";

  const level = $derived(player.muted ? 0 : player.volume);
  const icon = $derived(level === 0 ? "speaker-x" : level < 0.5 ? "speaker-low" : "speaker-high");

  function wheel(event) {
    event.preventDefault();
    setVolume(Math.min(1, Math.max(0, level - Math.sign(event.deltaY) * 0.05)));
  }
</script>

<div class="volume" onwheel={wheel}>
  <button class="icon-btn" aria-label={player.muted ? "Unmute" : "Mute"} title={player.muted ? "Unmute" : "Mute"} onclick={toggleMute}>
    <Icon name={icon} />
  </button>
  <Slider value={level} max={1} label="Volume" valueText="{Math.round(level * 100)}%" oninput={setVolume} />
</div>

<style>
  .volume {
    display: flex;
    align-items: center;
    gap: 6px;
    width: 134px;
  }
</style>
