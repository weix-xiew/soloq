<script>
  import { api, thumbUrl } from "../lib/api.js";
  import { library } from "../lib/library.svelte.js";
  import { player, playOnline, toggle } from "../lib/player.svelte.js";
  import { router } from "../lib/router.svelte.js";
  import Cover from "../components/Cover.svelte";
  import Icon from "../components/Icon.svelte";
  import Loading from "../components/Loading.svelte";
  import OnlineCards from "../components/OnlineCards.svelte";
  import OnlineError from "../components/OnlineError.svelte";
  import OnlineTracks from "../components/OnlineTracks.svelte";
  import PageHeader from "../components/PageHeader.svelte";
  import Shelf from "../components/Shelf.svelte";

  let attempt = $state(0);
  const request = $derived((void attempt, api.get(`/api/yt/artist/${encodeURIComponent(router.params.id)}`)));
</script>

<div class="view">
  {#await request}
    <Loading header />
  {:then artist}
    {const local = $derived(library.artists.find((item) => item.ytId === router.params.id))}
    <PageHeader title={artist.name} round>
      {#snippet art()}<Cover src={thumbUrl(artist.thumb, 480)} radius="50%" icon="user" lazy={false} />{/snippet}
      {#snippet facts()}{artist.subtitle ?? "Artist on YouTube Music"}{/snippet}
      {#snippet actions()}
        {const context = $derived(`yt:${router.params.id}`)}
        {const here = $derived(player.context === context && player.current)}
        {#if artist.songs.length}
          <button class="btn primary" onclick={() => (here ? toggle() : playOnline(artist.songs, { context }))}>
            <Icon name={here && player.playing ? "pause" : "play"} size={15} fill />
            {here && player.playing ? "Pause" : "Play"}
          </button>
        {/if}
        {#if local}<a class="btn" href="#/artist/{local.id}"><Icon name="vinyl-record" size={16} /> In your library</a>{/if}
      {/snippet}
    </PageHeader>
    {#if artist.songs.length}
      <h2 class="heading">Popular songs</h2>
      <OnlineTracks tracks={artist.songs} context="yt:{router.params.id}" />
    {/if}
    {#if artist.albums.length}<Shelf title="Albums"><OnlineCards items={artist.albums} kind="album" /></Shelf>{/if}
    {#if artist.singles.length}<Shelf title="Singles and EPs"><OnlineCards items={artist.singles} kind="album" /></Shelf>{/if}
  {:catch error}
    <OnlineError {error} retry={() => (attempt += 1)} />
  {/await}
</div>

<style>
  .heading {
    margin-bottom: 8px;
  }
</style>
