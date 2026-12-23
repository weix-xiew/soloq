<script>
  import { library } from "../lib/library.svelte.js";

  /** Clickable artist names for a song (`track`) or an online item (`artists`). */
  let { track = null, artists = track?.artists } = $props();

  const list = $derived(
    track && !track.online
      ? track.artistIds.map((id) => library.artist(id)).filter(Boolean).map((a) => ({ name: a.name, href: `#/artist/${a.id}` }))
      : (artists ?? []).map((a) => ({ name: a.name, href: a.id ? `#/yt/artist/${encodeURIComponent(a.id)}` : null })),
  );
</script>

{#each list as artist, i (artist.name + i)}{#if i > 0}{", "}{/if}{#if artist.href}<a
      class="link"
      href={artist.href}
      draggable="false"
      ondblclick={(event) => event.stopPropagation()}>{artist.name}</a
    >{:else}{artist.name}{/if}{:else}{track?.artist ?? ""}{/each}
