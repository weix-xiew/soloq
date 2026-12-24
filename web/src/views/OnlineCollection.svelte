<script>
  import { untrack } from "svelte";
  import { api, thumbUrl } from "../lib/api.js";
  import { download } from "../lib/downloads.svelte.js";
  import { duration, plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { player, playOnline, toggle } from "../lib/player.svelte.js";
  import { playlists } from "../lib/playlists.svelte.js";
  import { navigate, router } from "../lib/router.svelte.js";
  import { openShareCode } from "../lib/share.js";
  import ArtistLinks from "../components/ArtistLinks.svelte";
  import Cover from "../components/Cover.svelte";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import Loading from "../components/Loading.svelte";
  import OnlineError from "../components/OnlineError.svelte";
  import OnlineTracks from "../components/OnlineTracks.svelte";
  import PageHeader from "../components/PageHeader.svelte";

  /** An album or playlist on YouTube: look through it, play it, choose songs, download them together. */
  const album = $derived(router.name === "ytAlbum");
  const shared = $derived(router.name === "shared"); // a code from a friend instead of a page on YouTube
  const id = $derived(router.params.id);

  let data = $state.raw(null);
  let error = $state.raw(null);
  let selected = $state.raw(new Set());
  let keepPlaylist = $state(true);
  let busy = $state(false);

  $effect(() => {
    void id;
    void album;
    untrack(load);
  });

  async function load() {
    const wanted = id;
    data = null;
    error = null;
    try {
      const found = await (shared ? openShareCode(wanted) : api.get(`/api/yt/${album ? "album" : "playlist"}/${encodeURIComponent(wanted)}`));
      if (wanted !== id) return;
      data = found;
      selected = new Set(missing(found.tracks).map((track) => track.videoId));
    } catch (failure) {
      if (wanted === id) error = failure;
    }
  }

  const has = (track) => {
    const local = library.byVideo(track.videoId);
    return local && !local.missing;
  };
  const missing = (tracks) => tracks.filter((track) => track.available !== false && !has(track));

  const context = $derived(`yt:${id}`);
  const here = $derived(player.context === context && player.current);
  const open = $derived(data ? missing(data.tracks) : []);
  const chosen = $derived(open.filter((track) => selected.has(track.videoId)));
  const owned = $derived(data ? data.tracks.filter(has).length : 0);
  const blocked = $derived(data ? data.tracks.filter((track) => track.available === false && !has(track)).length : 0);
  const saved = $derived(playlists.list.find((playlist) => playlist.sourceId === id));
  const onlySave = $derived(!album && keepPlaylist && !saved && owned > 0 && !open.length); // every song is here, just not this playlist
  const seconds = $derived(data ? data.tracks.reduce((sum, track) => sum + (track.duration ?? 0), 0) : 0);

  async function run() {
    busy = true;
    try {
      // For a playlist, songs you already have go along so the copy is complete and in order.
      const wanted = new Set(chosen.map((track) => track.videoId));
      const copy = !album && keepPlaylist;
      const tracks = copy ? data.tracks.filter((track) => wanted.has(track.videoId) || has(track)) : chosen;
      const result = await download(tracks, copy ? { playlist: shared ? { name: data.title } : { name: data.title, sourceId: id } } : {});
      if (shared && result?.playlistId) navigate(`/playlist/${result.playlistId}`);
    } finally {
      busy = false;
    }
  }
</script>

<div class="view">
  {#if error}
    <OnlineError {error} retry={load} />
  {:else if !data}
    <Loading header />
  {:else}
    <PageHeader title={data.title}>
      {#snippet art()}<Cover src={thumbUrl(data.thumb, 480)} radius="var(--r-m)" icon={album ? "disc" : "playlist"} lazy={false} />{/snippet}
      {#snippet facts()}
        {#if album}<ArtistLinks artists={data.artists} />{data.year ? `, ${data.year}` : ""}{:else}{data.author ?? "YouTube playlist"}{/if}
        · {plural(data.tracks.length, "song")}{seconds ? `, ${duration(seconds)}` : ""}
      {/snippet}
      {#snippet actions()}
        <button class="btn primary" disabled={!data.tracks.length || (!here && !open.length && !owned)} onclick={() => (here ? toggle() : playOnline(data.tracks, { context }))}>
          <Icon name={here && player.playing ? "pause" : "play"} size={15} fill />
          {here && player.playing ? "Pause" : "Play"}
        </button>
        <button class="btn" disabled={busy || (!chosen.length && !onlySave)} onclick={run}>
          <Icon name={onlySave ? "playlist" : "download-simple"} size={16} />
          {onlySave ? "Save playlist" : !open.length ? "All downloaded" : chosen.length === open.length && !owned ? `Download all ${chosen.length}` : `Download ${plural(chosen.length, "song")}`}
        </button>
        {#if open.length}
          <button class="btn plain" onclick={() => (selected = chosen.length ? new Set() : new Set(open.map((track) => track.videoId)))}>
            {chosen.length ? "Select none" : "Select all"}
          </button>
        {/if}
        {#if saved}
          <a class="btn plain" href="#/playlist/{saved.id}"><Icon name="playlist" size={16} /> Open your copy</a>
        {:else if !album}
          <label><input type="checkbox" bind:checked={keepPlaylist} /> Save as a playlist</label>
        {/if}
      {/snippet}
    </PageHeader>
    {#if owned || blocked}
      <p class="quiet note">
        {[owned && `${owned} already in your library`, blocked && `${blocked} not available on YouTube`].filter(Boolean).join(", ")}
      </p>
    {/if}
    {#if data.tracks.length}
      <OnlineTracks tracks={data.tracks} {context} bind:selected showAlbum={!album} />
    {:else}
      <EmptyState icon="playlist" title="There are no songs here" />
    {/if}
  {/if}
</div>

<style>
  label {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    margin-left: 6px;
    color: var(--text-2);
    cursor: pointer;
  }
  input {
    width: 15px;
    height: 15px;
    accent-color: var(--accent);
  }
  .note {
    margin: -12px 0 12px;
  }
</style>
