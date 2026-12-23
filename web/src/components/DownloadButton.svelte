<script>
  import { download, downloads } from "../lib/downloads.svelte.js";
  import { library } from "../lib/library.svelte.js";
  import { addToPlaylist, playlists } from "../lib/playlists.svelte.js";
  import { navigate } from "../lib/router.svelte.js";
  import Icon from "./Icon.svelte";

  /**
   * Keeps an online song: download it, watch it download, see that it is there.
   * With `playlistId` the song ends up in that playlist, too.
   */
  let { track, overlay = false, playlistId = null } = $props();

  const found = $derived(library.byVideo(track.videoId));
  const local = $derived(found && !found.missing ? found : null);
  const addable = $derived(local && playlistId && !playlists.get(playlistId)?.trackIds.includes(local.id));
  const job = $derived(downloads.byVideo(track.videoId));
  const pending = $derived(job && !["done", "failed", "duplicate"].includes(job.status));

  function run(event) {
    event.stopPropagation();
    if (addable) addToPlaylist(playlistId, [local.id]);
    else if (pending) navigate("/downloads");
    else if (!local) download([track], playlistId ? { playlist: { id: playlistId } } : {});
  }

  const label = $derived(
    addable
      ? `Add ${track.title} to this playlist`
      : local
        ? "In your library"
        : pending
          ? `Downloading ${track.title}, open Downloads`
          : playlistId
            ? `Download ${track.title} into this playlist`
            : `Download ${track.title}`,
  );
</script>

<button
  class={["icon-btn", { overlay, have: local && !addable }]}
  disabled={(local && !addable) || (track.available === false && !local)}
  aria-label={label}
  title={track.available === false && !local ? "Not available on YouTube" : label}
  onclick={run}
  ondblclick={(event) => event.stopPropagation()}
>
  {#if addable}
    <Icon name="plus" size={18} />
  {:else if local}
    <Icon name="check" size={16} />
  {:else if pending}
    <svg class={["ring", { waiting: job.progress === 0 }]} viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <circle cx="10" cy="10" r="8" />
      <circle class="value" cx="10" cy="10" r="8" pathLength="100" stroke-dasharray="{Math.max(6, job.progress * 100)} 100" />
    </svg>
  {:else}
    <Icon name="download-simple" size={18} />
  {/if}
</button>

<style>
  .have:disabled {
    color: var(--accent);
    opacity: 0.85;
  }
  .overlay {
    width: 34px;
    height: 34px;
    color: var(--on-shade);
    background: rgb(from var(--shade) r g b / 0.78);
    backdrop-filter: blur(8px);
  }
  .overlay:hover:not(:disabled) {
    background: var(--accent);
    color: var(--on-accent);
  }
  .ring {
    transform: rotate(-90deg);
  }
  .ring circle {
    fill: none;
    stroke: var(--line-2);
    stroke-width: 2.2;
  }
  .ring .value {
    stroke: var(--accent);
    stroke-linecap: round;
    transition: stroke-dasharray 250ms linear;
  }
  .overlay:hover .ring .value {
    stroke: var(--on-accent);
  }
  .waiting {
    animation: turn 1.1s linear infinite;
  }
  @keyframes turn {
    from {
      transform: rotate(-90deg);
    }
    to {
      transform: rotate(270deg);
    }
  }
</style>
