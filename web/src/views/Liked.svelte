<script>
  import { duration, plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import PageHeader from "../components/PageHeader.svelte";
  import PlayActions from "../components/PlayActions.svelte";
  import TrackTable from "../components/TrackTable.svelte";
  import { sharePlaylist } from "../components/menus.js";

  const tracks = $derived(library.liked);
  const seconds = $derived(tracks.reduce((sum, track) => sum + track.duration, 0));
  const added = $derived(new Map(tracks.map((track) => [track.id, track.liked])));
</script>

<div class="view">
  <PageHeader title="Liked Songs">
    {#snippet art()}<div class="art"><Icon name="heart" size="42%" fill /></div>{/snippet}
    {#snippet facts()}{plural(tracks.length, "song")}{tracks.length ? `, ${duration(seconds)}` : ""}{/snippet}
    {#snippet actions()}<PlayActions ids={tracks.map((t) => t.id)} context="liked"><button class="btn" disabled={!tracks.length} onclick={() => sharePlaylist("Liked Songs", tracks)}><Icon name="share-network" size={16} /> Share</button></PlayActions>{/snippet}
  </PageHeader>
  {#if tracks.length}
    <TrackTable {tracks} {added} context="liked" />
  {:else}
    <EmptyState icon="heart" title="Nothing liked yet">Tap the heart next to a song and it shows up here.</EmptyState>
  {/if}
</div>

<style>
  .art {
    display: grid;
    place-items: center;
    aspect-ratio: 1;
    border-radius: var(--r-m);
    background: var(--accent);
    color: var(--on-accent);
  }
</style>
