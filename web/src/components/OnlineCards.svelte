<script>
  import { thumbUrl } from "../lib/api.js";
  import Card from "./Card.svelte";
  import Cover from "./Cover.svelte";

  /** Cards for albums, artists and playlists found on YouTube Music; used inside a Shelf or a grid. */
  let { items, kind } = $props();

  const PATH = { album: "album", artist: "artist", playlist: "playlist" };
  const ICON = { album: "disc", artist: "user", playlist: "playlist" };

  function text(item) {
    if (kind === "album") return [item.type, item.year].filter(Boolean).join(", ") || item.artists?.map((a) => a.name).join(", ");
    if (kind === "playlist") return [item.author, item.count && `${item.count} songs`].filter(Boolean).join(", ");
    return item.subtitle ?? "Artist";
  }
</script>

{#each items as item, i (`${i}:${item.id}`)}
  <Card title={item.title ?? item.name} href="#/yt/{PATH[kind]}/{encodeURIComponent(item.id)}" round={kind === "artist"}>
    {#snippet art()}<Cover src={thumbUrl(item.thumb, 320)} icon={ICON[kind]} />{/snippet}
    {#snippet detail()}{text(item)}{/snippet}
  </Card>
{/each}
