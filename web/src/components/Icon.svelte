<script>
  import { filled, regular } from "./icons.js";

  let { name, size = 18, fill = false } = $props();
  const body = $derived((fill && filled[name]) || regular[name] || filled[name] || "");
</script>

<svg viewBox="0 0 256 256" width={size} height={size} fill="currentColor" aria-hidden="true">{@html body}</svg>

<style>
  svg {
    display: block;
    flex: none;
  }
</style>
