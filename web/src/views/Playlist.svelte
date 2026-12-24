<script>
  import { duration, plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { playlists, reorderPlaylist } from "../lib/playlists.svelte.js";
  import { router } from "../lib/router.svelte.js";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import PageHeader from "../components/PageHeader.svelte";
  import PlayActions from "../components/PlayActions.svelte";
  import PlaylistCover from "../components/PlaylistCover.svelte";
  import PlaylistSuggestions from "../components/PlaylistSuggestions.svelte";
  import TrackTable from "../components/TrackTable.svelte";
  import { askRename, pickPlaylistCover, playlistMenu, sharePlaylist } from "../components/menus.js";

  const playlist = $derived(playlists.get(Number(router.params.id)));
  const tracks = $derived(playlist ? playlists.tracks(playlist.id) : []);
  const seconds = $derived(tracks.reduce((sum, track) => sum + track.duration, 0));
  const added = $derived(new Map(playlist?.trackIds.map((id, i) => [id, playlist.addedAt[i]])));
</script>

<div class="view">
  {#if playlist}
    <PageHeader title={playlist.name} ontitle={() => askRename(playlist)}>
      {#snippet art()}
        <button class="art" aria-label="Change cover" onclick={() => pickPlaylistCover(playlist.id)}>
          <PlaylistCover {playlist} radius="var(--r-m)" />
          <span><Icon name="pencil-simple" size={22} />Change cover</span>
        </button>
      {/snippet}
      {#snippet facts()}{plural(tracks.length, "song")}{tracks.length ? `, ${duration(seconds)}` : ""}{/snippet}
      {#snippet actions()}
        <PlayActions ids={tracks.map((t) => t.id)} context="playlist:{playlist.id}" menu={() => playlistMenu(playlist)}>
          <button class="btn" disabled={!tracks.length} onclick={() => sharePlaylist(playlist.name, tracks)}><Icon name="share-network" size={16} /> Share</button>
        </PlayActions>
      {/snippet}
    </PageHeader>
    {#if tracks.length}
      <TrackTable
        {tracks}
        {added}
        context="playlist:{playlist.id}"
        playlistId={playlist.id}
        onreorder={(ids) => reorderPlaylist(playlist.id, ids)}
      />
      <PlaylistSuggestions {playlist} />
    {:else}
      <EmptyState icon="playlist" title="This playlist is empty">
        Drag songs onto it in the sidebar, or right-click a song and choose “Add to playlist”.
        {#snippet action()}<a class="btn primary" href={library.tracks.length ? "#/library" : "#/search"}>Find songs</a>{/snippet}
      </EmptyState>
    {/if}
  {:else}
    <EmptyState icon="playlist" title="This playlist no longer exists" />
  {/if}
</div>

<style>
  .art {
    position: relative;
    display: block;
    width: 100%;
    border-radius: var(--art-m);
    overflow: hidden;
  }
  .art > span:last-child {
    position: absolute;
    inset: 0;
    display: grid;
    place-content: center;
    justify-items: center;
    gap: 6px;
    background: rgb(from var(--shade) r g b / 0.62);
    color: var(--on-shade);
    font-weight: 560;
    opacity: 0;
    transition: opacity var(--mid);
  }
  .art:hover > span:last-child,
  .art:focus-visible > span:last-child {
    opacity: 1;
  }
</style>
