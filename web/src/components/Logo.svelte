<script>
  let { size = 22 } = $props();
</script>

<svg viewBox="0 0 32 32" width={size} height={size} aria-hidden="true">
  <circle cx="15" cy="15" r="9.75" fill="none" stroke="var(--accent)" stroke-width="4.5" />
  <path d="M19.2 19.2 27 27" stroke="var(--chrome)" stroke-width="9" />
  <path d="M19.6 19.6 26.6 26.6" stroke="var(--text)" stroke-width="4.5" stroke-linecap="round" />
</svg>

<style>
  svg {
    display: block;
    flex: none;
  }
</style>
