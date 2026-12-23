<script>
  import { coverUrl } from "../lib/api.js";
  import { duration, plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { playTracks } from "../lib/player.svelte.js";
  import { replace, router } from "../lib/router.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import { openMenu } from "../lib/ui.svelte.js";
  import Card from "../components/Card.svelte";
  import Cover from "../components/Cover.svelte";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import PlayActions from "../components/PlayActions.svelte";
  import Tabs from "../components/Tabs.svelte";
  import TrackTable from "../components/TrackTable.svelte";
  import { collectionMenu } from "../components/menus.js";

  const TABS = [
    { id: "songs", label: "Songs" },
    { id: "albums", label: "Albums" },
    { id: "artists", label: "Artists" },
  ];
  const PAGE = 120;

  let filter = $state("");
  let shown = $state(PAGE);
  let openSingles = $state(false);

  const tab = $derived(TABS.some((item) => item.id === router.query.tab) ? router.query.tab : "songs");
  const words = $derived(fold(filter).split(/\s+/).filter(Boolean));
  const newest = $derived([...library.tracks].sort((a, b) => b.added - a.added || b.id - a.id));
  const tracks = $derived(
    words.length ? newest.filter((t) => match(`${t.title} ${t.artist} ${library.album(t.albumId)?.title ?? ""}`)) : newest,
  );
  const showSingles = $derived(openSingles || words.length > 0);
  const releases = (list) => list.filter((a) => match(`${a.title} ${a.artist}`));
  const byName = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });
  const mixed = $derived(look.theme.singles);
  const albums = $derived(
    releases(mixed ? [...library.albums, ...library.singles].sort((a, b) => byName.compare(a.title, b.title)) : library.albums),
  );
  const singles = $derived(mixed ? [] : releases(library.singles));
  const artists = $derived(library.artists.filter((a) => match(a.name)).sort((a, b) => byName.compare(a.name, b.name)));

  function fold(value) {
    return value.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  }
  function match(value) {
    if (!words.length) return true;
    const folded = fold(value);
    return words.every((word) => folded.includes(word));
  }
  function more(node) {
    const observer = new IntersectionObserver(([entry]) => entry.isIntersecting && (shown += PAGE), { rootMargin: "600px" });
    observer.observe(node);
    return { destroy: () => observer.disconnect() };
  }
  $effect(() => {
    void tab;
    void filter;
    shown = PAGE;
  });
</script>

{#snippet release(album)}
  {const ids = $derived(library.albumTracks(album.id).map((t) => t.id))}
  <Card
    title={album.title}
    href="#/album/{album.id}"
    onplay={() => playTracks(ids, { context: `album:${album.id}` })}
    oncontextmenu={(event) => openMenu(event, collectionMenu(ids, `album:${album.id}`))}
  >
    {#snippet art()}<Cover src={coverUrl(album.cover)} icon="disc" />{/snippet}
    {#snippet detail()}{album.artist}{/snippet}
  </Card>
{/snippet}

<div class="view">
  <header>
    <div>
      <h1 class="title">Your Library</h1>
      {#if library.stats.count}
        <p class="quiet">{plural(library.stats.count, "song")}, {duration(library.stats.seconds)}</p>
      {/if}
    </div>
    {#if tab === "songs" && tracks.length}<div class="actions"><PlayActions ids={tracks.map((t) => t.id)} context="library" /></div>{/if}
  </header>

  <div class="bar">
    <Tabs tabs={TABS} value={tab} label="Library sections" onselect={(id) => replace(`/library?tab=${id}`)} />
    <label class="filter">
      <Icon name="magnifying-glass" size={15} />
      <input class="field" bind:value={filter} placeholder="Filter {tab}" aria-label="Filter {tab}" spellcheck="false" />
    </label>
  </div>

  {#if !library.tracks.length}
    <EmptyState icon="vinyl-record" title="No songs yet">
      Everything you download is kept here and plays without internet.
      {#snippet action()}<a class="btn primary" href="#/search">Find music</a>{/snippet}
    </EmptyState>
  {:else if tab === "songs"}
    {#if tracks.length}<TrackTable {tracks} context="library" defaultSort={{ by: "added", desc: true }} />
    {:else}<EmptyState icon="magnifying-glass" title="No songs match “{filter}”" />{/if}
  {:else if tab === "albums"}
    {#if albums.length}
      <div class="grid">{#each albums.slice(0, shown) as album (album.id)}{@render release(album)}{/each}</div>
    {:else if words.length && !singles.length}
      <EmptyState icon="disc" title="No albums match “{filter}”" />
    {:else if !words.length}
      <EmptyState icon="disc" title="No albums yet">An album shows up here once you have two or more of its songs.</EmptyState>
    {/if}
    {#if singles.length && albums.length <= shown}
      <div class="singles">
        <h2 class="heading">Singles</h2>
        <button class="btn plain" aria-expanded={showSingles} onclick={() => (openSingles = !openSingles)}>
          {showSingles ? "Hide" : `Show ${singles.length}`}
        </button>
      </div>
      {#if showSingles}
        <div class="grid">{#each singles.slice(0, shown) as album (album.id)}{@render release(album)}{/each}</div>
      {/if}
    {/if}
    {#if albums.length > shown || (showSingles && singles.length > shown)}<div {@attach more}></div>{/if}
  {:else}
    <div class="grid">
      {#each artists.slice(0, shown) as artist (artist.id)}
        {const ids = $derived(library.artistTracks(artist.id).map((t) => t.id))}
        <Card
          title={artist.name}
          href="#/artist/{artist.id}"
          round
          onplay={() => playTracks(ids, { context: `artist:${artist.id}` })}
          oncontextmenu={(event) => openMenu(event, collectionMenu(ids, `artist:${artist.id}`))}
        >
          {#snippet art()}<Cover src={library.artistCover(artist)} icon="user" />{/snippet}
          {#snippet detail()}{plural(ids.length, "song")}{/snippet}
        </Card>
      {:else}<EmptyState icon="user" title="No artists match “{filter}”" />{/each}
    </div>
    {#if artists.length > shown}<div {@attach more}></div>{/if}
  {/if}
</div>

<style>
  header {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 20px;
    margin: 6px 0 14px;
  }
  header p {
    margin-top: 4px;
  }
  .actions {
    display: flex;
    gap: 8px;
  }
  .bar {
    position: relative;
    margin-bottom: 14px;
  }
  .filter {
    position: absolute;
    right: 0;
    bottom: 6px;
    width: 220px;
  }
  .filter > :global(svg) {
    position: absolute;
    left: 10px;
    top: 8px;
    color: var(--text-3);
  }
  .filter .field {
    height: 30px;
    padding-left: 32px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(var(--cards), 1fr));
    gap: 6px;
    margin: 0 -10px;
  }
  .grid > :global(div:only-child) {
    grid-column: 1 / -1;
  }
  .singles {
    display: flex;
    align-items: center;
    gap: 6px;
    margin-top: 26px;
  }
</style>
