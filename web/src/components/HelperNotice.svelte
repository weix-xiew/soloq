<script>
  import { getFfmpeg, updates } from "../lib/updates.svelte.js";
  import Icon from "./Icon.svelte";

  /** Offers the one program that MP3 downloads need, when it isn't there. */
  const tools = $derived(updates.tools);
</script>

{#if !tools.ffmpeg}
  <div class="notice" role="status">
    <Icon name="warning-circle" size={20} />
    <div>
      <h3>Downloads need FFmpeg</h3>
      <p class="quiet">
        {#if tools.busy}Getting FFmpeg… {Math.round(tools.progress * 100)} %
        {:else}SoloQ converts songs to MP3 with this free program. It downloads 39 MB from pypi.org, once.{/if}
      </p>
      {#if tools.error}<p class="bad">{tools.error}</p>{/if}
    </div>
    <button class="btn primary" disabled={tools.busy} onclick={getFfmpeg}>{tools.error ? "Try again" : "Get FFmpeg"}</button>
  </div>
{/if}

<style>
  .notice {
    display: flex;
    align-items: center;
    gap: 14px;
    margin: 14px 0;
    padding: 14px 16px;
    border-radius: var(--r-l);
    background: var(--accent-wash);
  }
  .notice > :global(svg) {
    color: var(--accent);
  }
  .notice > div {
    flex: 1;
    min-width: 0;
  }
  h3 {
    font-weight: 600;
  }
  .bad {
    color: var(--danger);
  }
</style>
