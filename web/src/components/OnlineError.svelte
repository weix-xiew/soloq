<script>
  import EmptyState from "./EmptyState.svelte";

  let { error, retry } = $props();
  const offline = $derived(error.code === "offline");
</script>

<EmptyState icon={offline ? "wifi-slash" : "warning-circle"} title={offline ? "You're offline" : "That didn't load"}>
  {offline ? "Your downloaded music still plays. Reconnect to search YouTube Music." : error.message}
  {#snippet action()}<button class="btn" onclick={retry}>Try again</button>{/snippet}
</EmptyState>
