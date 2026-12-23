<script>
  import { coverUrl } from "../lib/api.js";
  import { playlists } from "../lib/playlists.svelte.js";
  import Cover from "./Cover.svelte";

  let { playlist, size = null, radius = "var(--r-s)", small = false } = $props();

  // Four different covers make a mosaic, fewer show the first one.
  const covers = $derived.by(() => {
    if (playlist.cover) return [playlist.cover];
    const found = new Set();
    for (const track of playlists.tracks(playlist.id)) {
      if (track.cover) found.add(track.cover);
      if (found.size === 4) break;
    }
    const list = [...found];
    return list.length === 4 && !small ? list : list.slice(0, 1);
  });
</script>

{#if covers.length === 4}
  <span class="mosaic" style:width={size ?? "100%"} style:border-radius={{ "var(--r-s)": "var(--art-s)", "var(--r-m)": "var(--art-m)" }[radius] ?? radius}>
    {#each covers as cover (cover)}
      <Cover src={coverUrl(cover)} radius="0" />
    {/each}
  </span>
{:else}
  <Cover src={coverUrl(covers[0] ?? null, small)} {size} {radius} icon="playlist" />
{/if}

<style>
  .mosaic {
    display: grid;
    grid-template-columns: 1fr 1fr;
    flex: none;
    aspect-ratio: 1;
    overflow: hidden;
  }
</style>
