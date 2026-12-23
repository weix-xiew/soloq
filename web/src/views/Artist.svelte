<script>
  import { coverUrl } from "../lib/api.js";
  import { plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { playTracks } from "../lib/player.svelte.js";
  import { router } from "../lib/router.svelte.js";
  import { openMenu } from "../lib/ui.svelte.js";
  import Card from "../components/Card.svelte";
  import Cover from "../components/Cover.svelte";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import PageHeader from "../components/PageHeader.svelte";
  import PlayActions from "../components/PlayActions.svelte";
  import Shelf from "../components/Shelf.svelte";
  import TrackTable from "../components/TrackTable.svelte";
  import { collectionMenu } from "../components/menus.js";

  const artist = $derived(library.artist(Number(router.params.id)));
  const tracks = $derived(artist ? [...library.artistTracks(artist.id)].sort((a, b) => b.plays - a.plays || b.added - a.added) : []);
  const albums = $derived(artist ? library.artistAlbums(artist.id) : []);
  const ids = $derived(tracks.map((track) => track.id));
</script>

<div class="view">
  {#if artist && tracks.length}
    <PageHeader title={artist.name} round>
      {#snippet art()}<Cover src={library.artistCover(artist)} radius="50%" icon="user" lazy={false} />{/snippet}
      {#snippet facts()}{plural(tracks.length, "song")} in your library{/snippet}
      {#snippet actions()}
        <PlayActions {ids} context="artist:{artist.id}" menu={() => collectionMenu(ids, `artist:${artist.id}`)} />
        {#if artist.ytId}
          <a class="btn plain" href="#/yt/artist/{encodeURIComponent(artist.ytId)}"><Icon name="globe-simple" size={16} /> More online</a>
        {/if}
      {/snippet}
    </PageHeader>
    <TrackTable {tracks} context="artist:{artist.id}" showPlays />
    {#if albums.length}
      <Shelf title="Albums">
        {#each albums as album (album.id)}
          {const albumIds = $derived(library.albumTracks(album.id).map((t) => t.id))}
          <Card
            title={album.title}
            href="#/album/{album.id}"
            onplay={() => playTracks(albumIds, { context: `album:${album.id}` })}
            oncontextmenu={(event) => openMenu(event, collectionMenu(albumIds, `album:${album.id}`))}
          >
            {#snippet art()}<Cover src={coverUrl(album.cover)} icon="disc" />{/snippet}
            {#snippet detail()}{album.year ?? plural(albumIds.length, "song")}{/snippet}
          </Card>
        {/each}
      </Shelf>
    {/if}
  {:else}
    <EmptyState icon="user" title="This artist is not in your library" />
  {/if}
</div>
