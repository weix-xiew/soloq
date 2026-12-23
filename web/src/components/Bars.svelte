<script>
  /** Three moving bars that mark the playing track. */
  let { playing = true } = $props();
</script>

<span class={["bars", { playing }]} aria-hidden="true"><i></i><i></i><i></i></span>

<style>
  .bars {
    display: inline-flex;
    align-items: flex-end;
    gap: 2px;
    width: 13px;
    height: 13px;
  }
  i {
    flex: 1;
    height: 100%;
    border-radius: min(1px, var(--r));
    background: var(--accent);
    transform: scaleY(0.25);
    transform-origin: bottom;
    transition: transform var(--mid);
  }
  .playing i {
    animation: beat 900ms ease-in-out infinite alternate;
  }
  .playing i:nth-child(2) {
    animation-duration: 640ms;
    animation-delay: -400ms;
  }
  .playing i:nth-child(3) {
    animation-duration: 760ms;
    animation-delay: -200ms;
  }
  :global(:root[data-motion="reduced"]) .playing i {
    animation: none;
    transform: scaleY(0.7);
  }
  @keyframes beat {
    0% {
      transform: scaleY(0.2);
    }
    50% {
      transform: scaleY(0.75);
    }
    100% {
      transform: scaleY(1);
    }
  }
</style>
