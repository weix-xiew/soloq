<script>
  import { like } from "../lib/library.svelte.js";
  import Icon from "./Icon.svelte";

  let { track, size = 17 } = $props();
  let popped = $state(false);

  function toggle(event) {
    event.stopPropagation();
    popped = !track.liked;
    like([track.id], !track.liked);
  }
</script>

<button
  class={["icon-btn heart", { on: track.liked, popped }]}
  aria-pressed={Boolean(track.liked)}
  aria-label={track.liked ? "Remove from Liked Songs" : "Add to Liked Songs"}
  title={track.liked ? "Remove from Liked Songs" : "Add to Liked Songs"}
  onclick={toggle}
  ondblclick={(event) => event.stopPropagation()}
  onanimationend={() => (popped = false)}
>
  <Icon name="heart" {size} fill={Boolean(track.liked)} />
</button>

<style>
  .popped :global(svg) {
    animation: pop 380ms var(--ease);
  }
  @keyframes pop {
    0% {
      transform: scale(0.6);
    }
    45% {
      transform: scale(1.28);
    }
  }
</style>
