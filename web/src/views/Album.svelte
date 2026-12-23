<script>
  import { coverUrl } from "../lib/api.js";
  import { duration, plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { router } from "../lib/router.svelte.js";
  import Cover from "../components/Cover.svelte";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import PageHeader from "../components/PageHeader.svelte";
  import PlayActions from "../components/PlayActions.svelte";
  import TrackTable from "../components/TrackTable.svelte";
  import { collectionMenu } from "../components/menus.js";

  const album = $derived(library.album(Number(router.params.id)));
  const tracks = $derived(album ? library.albumTracks(album.id) : []);
  const ids = $derived(tracks.map((track) => track.id));
  const artist = $derived(tracks.length ? library.artist(tracks[0].artistIds[0]) : null);
</script>

<div class="view">
  {#if album && tracks.length}
    <PageHeader title={album.title}>
      {#snippet art()}<Cover src={coverUrl(album.cover)} radius="var(--r-m)" icon="disc" lazy={false} />{/snippet}
      {#snippet facts()}
        {#if artist}<a class="link" href="#/artist/{artist.id}">{album.artist}</a>{:else}{album.artist}{/if}{album.year ? `, ${album.year}` : ""}
        · {plural(tracks.length, "song")}, {duration(tracks.reduce((sum, track) => sum + track.duration, 0))}
      {/snippet}
      {#snippet actions()}
        <PlayActions {ids} context="album:{album.id}" menu={() => collectionMenu(ids, `album:${album.id}`)} />
        {#if album.ytId}
          <a class="btn plain" href="#/yt/album/{encodeURIComponent(album.ytId)}"><Icon name="globe-simple" size={16} /> Full album online</a>
        {/if}
      {/snippet}
    </PageHeader>
    <TrackTable {tracks} context="album:{album.id}" showAlbum={false} showPlays albumNumbers />
  {:else}
    <EmptyState icon="disc" title="This album is not in your library" />
  {/if}
</div>
