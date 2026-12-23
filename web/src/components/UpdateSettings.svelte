<script>
  import { saveSettings, settings } from "../lib/settings.svelte.js";
  import { checkForUpdate, downloadUpdate, installUpdate, updates } from "../lib/updates.svelte.js";

  const app = $derived(updates.app);
  const busy = $derived(updates.asking || app.state === "checking" || app.state === "downloading");
  const automatic = $derived(settings.values.auto_update);
</script>

<div class="setting">
  <div>
    <h3>SoloQ {settings.info?.version ?? ""}</h3>
    <p class="quiet num" role="status">
      {#if app.state === "unsupported"}No account, no ads, no tracking.
      {:else if app.state === "checking"}Looking for a new version…
      {:else if app.state === "downloading"}Downloading {app.latest}… {Math.round(app.progress * 100)} %
      {:else if app.state === "ready"}Version {app.latest} is ready. SoloQ restarts to install it.
      {:else if app.state === "available"}Version {app.latest} is available.
      {:else}No account, no ads, no tracking.{/if}
    </p>
    {#if app.error}<p class="bad">{app.error}</p>{/if}
    {#if app.blocked}<p class="bad">{app.blocked}</p>{/if}
  </div>
  {#if app.state === "ready"}
    <button class="btn primary" disabled={busy || app.blocked} onclick={installUpdate}>Restart and update</button>
  {:else if app.state === "available"}
    <button class="btn primary" disabled={busy || app.blocked} onclick={downloadUpdate}>Download</button>
  {:else if app.state !== "unsupported"}
    <button class="btn" disabled={busy} onclick={checkForUpdate}>{busy ? "Working…" : "Check for updates"}</button>
  {/if}
</div>
{#if app.state !== "unsupported"}
  <div class="setting">
    <div>
      <h3>Update automatically</h3>
      <p class="quiet">New versions come from GitHub in the background and are installed at the next start.</p>
    </div>
    <button class="switch" role="switch" aria-checked={automatic} aria-label="Update automatically" onclick={() => saveSettings({ auto_update: !automatic })}><i></i></button>
  </div>
{/if}
