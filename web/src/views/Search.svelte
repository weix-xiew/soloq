<script>
  import { onMount, untrack } from "svelte";
  import { api, coverUrl } from "../lib/api.js";
  import { plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { player, playTracks, toggle } from "../lib/player.svelte.js";
  import { navigate, replace, router } from "../lib/router.svelte.js";
  import { findShareCode, sharePath } from "../lib/share.js";
  import { openMenu, ui } from "../lib/ui.svelte.js";
  import Cover from "../components/Cover.svelte";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import Loading from "../components/Loading.svelte";
  import OnlineCards from "../components/OnlineCards.svelte";
  import OnlineError from "../components/OnlineError.svelte";
  import OnlineTracks from "../components/OnlineTracks.svelte";
  import Shelf from "../components/Shelf.svelte";
  import Tabs from "../components/Tabs.svelte";
  import { trackMenu } from "../components/menus.js";

  const TABS = [
    { id: "all", label: "All" },
    { id: "songs", label: "Songs" },
    { id: "artists", label: "Artists" },
    { id: "albums", label: "Albums" },
    { id: "playlists", label: "Playlists" },
  ];
  const LINK = /^(https?:\/\/)?([\w-]+\.)*(youtube\.com|youtu\.be|youtube-nocookie\.com)\//i;

  let input;
  let text = $state(router.query.q ?? "");
  let results = $state.raw(null);
  let linked = $state.raw(null);
  let error = $state.raw(null);
  let loading = $state(false);
  let suggestions = $state.raw([]);
  let picked = $state(-1);
  let focused = $state(false);
  let wave = 0;
  let suggestTimer;
  let commitTimer;

  const query = $derived((router.query.q ?? "").trim());
  const type = $derived(TABS.some((tab) => tab.id === router.query.type) ? router.query.type : "all");
  const isLink = $derived(LINK.test(query));
  const local = $derived(query && !isLink ? library.search(query) : null);
  const localArtists = $derived((local && (type === "all" || type === "artists") ? local.artists : []).slice(0, type === "all" ? 2 : 12));
  const localTracks = $derived(
    (local && (type === "all" || type === "songs") ? local.tracks : []).slice(0, type === "songs" ? 20 : 6 - localArtists.length),
  );
  const nothing = $derived(results && !Object.values(results).some((list) => list?.length));

  onMount(() => {
    input.focus();
    input.setSelectionRange(text.length, text.length);
    return () => {
      wave += 1;
      clearTimeout(suggestTimer);
      clearTimeout(commitTimer);
    };
  });

  // The address is the source of truth, so Back returns to the previous search.
  $effect(() => {
    const [q, kind] = [query, type];
    untrack(() => {
      if (document.activeElement !== input) text = q;
      run(q, kind);
    });
  });

  async function run(q, kind) {
    const mine = ++wave;
    error = null;
    linked = null;
    if (!q) {
      results = null;
      loading = false;
      return;
    }
    loading = true;
    try {
      if (LINK.test(q)) {
        const found = await api.get(`/api/yt/resolve?url=${encodeURIComponent(q)}`);
        if (mine !== wave) return;
        if (found.kind !== "track") return replace(`/yt/${found.kind}/${encodeURIComponent(found.id)}`);
        results = null;
        linked = found;
      } else {
        const found = await api.get(`/api/yt/search?q=${encodeURIComponent(q)}&type=${kind}`);
        if (mine !== wave) return;
        results = found;
      }
    } catch (failure) {
      if (mine !== wave) return;
      results = null;
      error = failure;
    }
    if (mine === wave) loading = false;
  }

  function go(q, kind = type) {
    clearTimeout(commitTimer);
    const params = new URLSearchParams();
    if (q.trim()) params.set("q", q.trim());
    if (kind !== "all") params.set("type", kind);
    const suffix = params.toString();
    replace(`/search${suffix ? `?${suffix}` : ""}`);
  }

  function commit(q) {
    text = q;
    suggestions = [];
    picked = -1;
    go(q);
  }

  function typed() {
    picked = -1;
    clearTimeout(suggestTimer);
    clearTimeout(commitTimer);
    const q = text.trim();
    const code = findShareCode(q);
    if (code) return navigate(sharePath(code));
    if (LINK.test(q)) return commit(q);
    commitTimer = setTimeout(() => go(q), 450);
    if (!q || !ui.online) return (suggestions = []);
    suggestTimer = setTimeout(async () => {
      const found = await api.get(`/api/yt/suggest?q=${encodeURIComponent(q)}`).catch(() => []);
      if (text.trim() === q && document.activeElement === input) suggestions = found.slice(0, 7);
    }, 140);
  }

  function key(event) {
    const open = focused && suggestions.length;
    if (event.key === "Enter") commit(open && picked >= 0 ? suggestions[picked] : text);
    else if (event.key === "Escape" && open) suggestions = [];
    else if (open && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      const step = event.key === "ArrowDown" ? 1 : -1;
      picked = ((picked + 1 + step + suggestions.length + 1) % (suggestions.length + 1)) - 1;
    } else return;
    event.preventDefault();
    event.stopPropagation();
  }

  function playLocal(track) {
    if (player.current?.id === track.id) toggle();
    else playTracks(localTracks.map((item) => item.id), { start: localTracks.indexOf(track), context: `search:${query}` });
  }
</script>

<div class="view">
  <div class="bar">
    <Icon name={isLink ? "link" : "magnifying-glass"} size={19} />
    <input
      class="field"
      bind:this={input}
      bind:value={text}
      oninput={typed}
      onkeydown={key}
      onfocus={() => (focused = true)}
      onblur={() => setTimeout(() => (focused = false), 120)}
      placeholder="Songs, artists, albums, playlists or a YouTube link"
      aria-label="Search"
      autocomplete="off"
      spellcheck="false"
    />
    {#if text}
      <button class="icon-btn" aria-label="Clear search" onclick={() => { commit(""); input.focus(); }}><Icon name="x" size={15} /></button>
    {/if}
    {#if focused && suggestions.length}
      <ul role="listbox" aria-label="Suggestions">
        {#each suggestions as suggestion, i (`${i}:${suggestion}`)}
          <li role="option" aria-selected={picked === i} class={{ picked: picked === i }}>
            <button tabindex="-1" onpointerdown={(event) => { event.preventDefault(); commit(suggestion); }}>
              <Icon name="magnifying-glass" size={14} /><span class="clip">{suggestion}</span>
            </button>
          </li>
        {/each}
      </ul>
    {/if}
  </div>

  {#if query && !isLink}
    <Tabs tabs={TABS} value={type} label="Kind of result" onselect={(id) => go(text, id)} />
  {/if}

  {#if localTracks.length || localArtists.length}
    <section>
      <h2 class="heading">In your library</h2>
      <div class="mine">
        {#each localArtists as artist (artist.id)}
          <a class="tile" href="#/artist/{artist.id}" draggable="false">
            <Cover src={library.artistCover(artist)} size="38px" radius="50%" icon="user" />
            <span class="names">
              <span class="name clip">{artist.name}</span>
              <span class="quiet clip sub">Artist, {plural(library.artistTracks(artist.id).length, "song")}</span>
            </span>
            <Icon name="caret-right" size={14} />
          </a>
        {/each}
        {#each localTracks as track (track.id)}
          <button
            class={["tile", { current: player.current?.id === track.id }]}
            onclick={() => playLocal(track)}
            oncontextmenu={(event) => openMenu(event, trackMenu([track.id]))}
          >
            <Cover src={coverUrl(track.cover, true)} size="38px" />
            <span class="names"><span class="name clip">{track.title}</span><span class="quiet clip sub">{track.artist}</span></span>
            <Icon name={player.playing && player.current?.id === track.id ? "pause" : "play"} size={15} fill />
          </button>
        {/each}
      </div>
    </section>
  {/if}

  {#if !query}
    <EmptyState icon="magnifying-glass" title="Find something to play">
      Type a song, artist or album. You can also paste a YouTube link anywhere in the app with Ctrl + V.
    </EmptyState>
  {:else if error}
    <OnlineError {error} retry={() => run(query, type)} />
  {:else if linked}
    <section>
      <h2 class="heading">From your link</h2>
      <OnlineTracks tracks={[linked.track]} context="search" solo />
      {#if linked.playlistId}
        <p class="also quiet">
          This link is part of a playlist.
          <button class="btn" onclick={() => navigate(`/yt/playlist/${encodeURIComponent(linked.playlistId)}`)}>Open the playlist</button>
        </p>
      {/if}
    </section>
  {:else if loading && !results}
    <section><Loading rows={9} /></section>
  {:else if nothing}
    <EmptyState icon="magnifying-glass" title="No results for “{query}”">Check the spelling, or try fewer words.</EmptyState>
  {:else if results}
    <div class={["results", { stale: loading }]}>
      {#if results.songs?.length}
        <section>
          {#if type === "all"}
            <header><h2 class="heading">Songs</h2><button class="btn plain" onclick={() => go(text, "songs")}>Show all</button></header>
          {/if}
          <OnlineTracks tracks={type === "all" ? results.songs.slice(0, 6) : results.songs} context="search" solo />
        </section>
      {/if}
      {#each [["artists", "artist", "Artists"], ["albums", "album", "Albums"], ["playlists", "playlist", "Playlists"]] as [name, kind, title] (name)}
        {#if results[name]?.length}
          {#if type === "all"}
            <Shelf {title}><OnlineCards items={results[name]} {kind} /></Shelf>
          {:else}
            <div class="grid"><OnlineCards items={results[name]} {kind} /></div>
          {/if}
        {/if}
      {/each}
    </div>
  {/if}
</div>

<style>
  .bar {
    position: relative;
    z-index: 5;
    max-width: 640px;
    margin: 4px 0 14px;
  }
  .bar > :global(svg) {
    position: absolute;
    left: 14px;
    top: 13px;
    z-index: 1;
    color: var(--text-2);
    pointer-events: none;
  }
  .bar .field {
    height: 45px;
    padding: 0 46px 0 44px;
    border-radius: var(--r-x);
    font-size: 15px;
  }
  .bar > .icon-btn {
    position: absolute;
    right: 7px;
    top: 7px;
  }
  ul {
    position: absolute;
    inset: calc(100% + 6px) 0 auto;
    margin: 0;
    padding: 5px;
    list-style: none;
    border-radius: var(--r-x);
    background: var(--raised);
    box-shadow:
      0 0 0 1px var(--line-2),
      0 14px 40px rgb(0 0 0 / calc(0.5 * var(--drop)));
  }
  li button {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    height: 34px;
    padding: 0 10px;
    border-radius: var(--r-i);
    text-align: left;
  }
  li :global(svg) {
    color: var(--text-3);
  }
  li button:hover,
  .picked button {
    background: var(--press);
  }
  section {
    margin-top: 24px;
  }
  section > .heading {
    min-height: 32px;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 32px;
    margin-bottom: 4px;
  }
  .results {
    transition: opacity var(--mid);
  }
  .stale {
    opacity: 0.5;
  }
  .mine {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
    gap: 2px 12px;
    margin: 0 -10px;
  }
  .tile {
    display: flex;
    align-items: center;
    gap: 12px;
    height: 52px;
    padding: 0 14px 0 10px;
    border-radius: var(--r-m);
    text-align: left;
    transition: background var(--fast);
  }
  .tile:hover {
    background: var(--hover);
  }
  .tile > :global(svg) {
    opacity: 0;
    color: var(--accent);
  }
  .tile:hover > :global(svg),
  .tile:focus-visible > :global(svg),
  .tile.current > :global(svg) {
    opacity: 1;
  }
  .names {
    display: grid;
    flex: 1;
    min-width: 0;
  }
  .name {
    font-weight: 540;
    font-size: 14px;
  }
  .current .name {
    color: var(--accent);
  }
  .sub {
    font-size: 12.5px;
  }
  .also {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 14px;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(var(--cards), 1fr));
    gap: 6px;
    margin: 16px -10px 0;
  }
</style>
