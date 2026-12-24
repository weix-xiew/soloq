<script>
  import { onMount } from "svelte";
  import { coverUrl, thumbUrl } from "../lib/api.js";
  import { plural } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { player, playOnline, playTracks, toggle } from "../lib/player.svelte.js";
  import { loadRecommendations, recommendations } from "../lib/recommendations.svelte.js";
  import { artUrl } from "../lib/songs.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import { openMenu, openNowPlaying } from "../lib/ui.svelte.js";
  import ArtistLinks from "../components/ArtistLinks.svelte";
  import Card from "../components/Card.svelte";
  import Cover from "../components/Cover.svelte";
  import DownloadButton from "../components/DownloadButton.svelte";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import LinkField from "../components/LinkField.svelte";
  import Shelf from "../components/Shelf.svelte";
  import { collectionMenu, onlineTrackMenu, trackMenu } from "../components/menus.js";

  onMount(loadRecommendations);

  const hero = $derived(player.current);
  const parts = $derived(look.theme.home.filter((part) => !look.theme.homeHidden.includes(part)));
  const recent = $derived(library.recentlyPlayed.slice(0, 8));
  const top = $derived(library.mostPlayed.slice(0, 10));

  function play(track, list, context) {
    if (player.current?.id === track.id) toggle();
    else playTracks(list.map((item) => item.id), { start: list.indexOf(track), context });
  }
  function suggest(track) {
    if (player.current?.videoId === track.videoId) toggle();
    else playOnline(recommendations.tracks, { start: track, context: "recommended" });
  }
  const isPlaying = (track) => player.playing && player.current?.videoId === track.videoId;
</script>

{#snippet heroPart()}
  {#if hero}
    <header class="hero">
      <button class="art" aria-label="Open the song" onclick={() => openNowPlaying()}>
        {#key artUrl(hero)}<Cover src={artUrl(hero)} radius="var(--r-m)" lazy={false} />{/key}
      </button>
      <div class="text">
        <p class="quiet">{player.playing ? "Now playing" : "Pick up where you left off"}</p>
        <h1 class="title">{hero.title}</h1>
        <p class="by"><ArtistLinks track={hero} /></p>
        <button class="btn primary" onclick={toggle}>
          <Icon name={player.playing ? "pause" : "play"} size={15} fill />
          {player.playing ? "Pause" : "Play"}
        </button>
      </div>
    </header>
  {/if}
{/snippet}

{#snippet recentPart()}
  {#if recent.length}
    <section>
      <h2 class="heading">Recently played</h2>
      <div class="tiles">
        {#each recent as track (track.id)}
          <button
            class={["tile", { current: player.current?.id === track.id }]}
            onclick={() => play(track, recent, "recent")}
            oncontextmenu={(event) => openMenu(event, trackMenu([track.id]))}
          >
            <Cover src={coverUrl(track.cover, true)} size="54px" radius="0" />
            <span class="names">
              <span class="name clip">{track.title}</span>
              <span class="quiet clip sub">{track.artist}</span>
            </span>
            <span class="go"><Icon name={isPlaying(track) ? "pause" : "play"} size={15} fill /></span>
          </button>
        {/each}
      </div>
    </section>
  {/if}
{/snippet}

{#snippet topPart()}
  {#if top.length}
    <section>
      <h2 class="heading">Most played</h2>
      <ol>
        {#each top as track, i (track.id)}
          <li>
            <!-- svelte-ignore a11y_no_static_element_interactions -->
            <div
              class={["rank", { current: player.current?.id === track.id }]}
              ondblclick={() => play(track, top, "top")}
              oncontextmenu={(event) => openMenu(event, trackMenu([track.id]))}
            >
              <button aria-label="Play {track.title}" onclick={() => play(track, top, "top")}>
                <span class="place num">{i + 1}</span>
                <span class="act"><Icon name={isPlaying(track) ? "pause" : "play"} size={16} fill /></span>
              </button>
              <Cover src={coverUrl(track.cover, true)} size="40px" />
              <span class="names">
                <span class="name clip">{track.title}</span>
                <span class="quiet clip sub"><ArtistLinks {track} /></span>
              </span>
              <span class="faint num">{plural(track.plays, "play")}</span>
            </div>
          </li>
        {/each}
      </ol>
    </section>
  {/if}
{/snippet}

{#snippet artistsPart()}
  {#if library.topArtists.length}
    <div style="--card: calc(var(--cards) - 8px)">
      <Shelf title="Favourite artists">
        {#each library.topArtists as artist (artist.id)}
          {const ids = $derived(library.artistTracks(artist.id).map((track) => track.id))}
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
        {/each}
      </Shelf>
    </div>
  {/if}
{/snippet}

{#snippet addedPart()}
  {#if library.recentlyAdded.length}
    <Shelf title="Recently added">
      {#each library.recentlyAdded as track (track.id)}
        <Card
          title={track.title}
          onplay={() => play(track, library.recentlyAdded, "added")}
          playing={isPlaying(track)}
          oncontextmenu={(event) => openMenu(event, trackMenu([track.id]))}
        >
          {#snippet art()}<Cover src={coverUrl(track.cover)} />{/snippet}
          {#snippet detail()}<ArtistLinks {track} />{/snippet}
        </Card>
      {/each}
    </Shelf>
  {/if}
{/snippet}

{#snippet recommendedPart()}
  {#if recommendations.tracks.length}
    <Shelf
      title="Recommended for you"
      note={recommendations.basedOn.length ? `Because you listen to ${recommendations.basedOn.slice(0, 3).join(", ")}` : null}
    >
      {#each recommendations.tracks as track, i (`${i}:${track.videoId}`)}
        <Card
          title={track.title}
          onplay={() => suggest(track)}
          playing={isPlaying(track)}
          oncontextmenu={(event) => openMenu(event, onlineTrackMenu(track))}
        >
          {#snippet art()}<Cover src={thumbUrl(track.thumb, 320)} />{/snippet}
          {#snippet detail()}<ArtistLinks artists={track.artists} />{/snippet}
          {#snippet corner()}<DownloadButton {track} overlay />{/snippet}
        </Card>
      {/each}
    </Shelf>
  {/if}
{/snippet}

<div class="view">
  {#if !hero || !parts.includes("hero")}<h1 class="title">Home</h1>{/if}
  {#if library.tracks.length === 0}
    <EmptyState icon="vinyl-record" title="Your library is empty">
      Search YouTube Music, or paste a link and the song lands here, ready to play offline.
      {#snippet action()}<div class="start"><LinkField /><a class="btn" href="#/search"><Icon name="magnifying-glass" size={16} /> Search</a></div>{/snippet}
    </EmptyState>
  {/if}
  {#each parts as part (part)}
    {#if part === "hero"}{@render heroPart()}
    {:else if part === "recent"}{@render recentPart()}
    {:else if part === "top"}{@render topPart()}
    {:else if part === "artists"}{@render artistsPart()}
    {:else if part === "added"}{@render addedPart()}
    {:else if part === "recommended"}{@render recommendedPart()}{/if}
  {/each}
</div>

<style>
  .hero {
    display: flex;
    align-items: flex-end;
    gap: 26px;
    margin: 24px 0 4px;
  }
  .hero:first-child {
    margin-top: 6px;
  }
  .art {
    width: clamp(132px, 19cqi, 208px);
    flex: none;
    border-radius: var(--r-m);
    box-shadow: 0 16px 44px rgb(0 0 0 / calc(0.42 * var(--drop)));
  }
  .text {
    min-width: 0;
  }
  .hero h1 {
    display: -webkit-box;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    overflow: hidden;
    margin-top: 4px;
    padding-bottom: 0.1em;
    overflow-wrap: anywhere;
  }
  .by {
    margin: 4px 0 18px;
    font-size: 15px;
    color: var(--text-2);
  }
  section {
    margin-top: 34px;
  }
  section .heading {
    min-height: 32px;
    margin-bottom: 6px;
  }
  .tiles {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(232px, 1fr));
    gap: 8px;
  }
  .tile {
    display: flex;
    align-items: center;
    gap: 12px;
    padding-right: 10px;
    overflow: hidden;
    border-radius: var(--r-m);
    background: rgb(from var(--ink) r g b / 0.05);
    text-align: left;
    transition: background var(--fast);
  }
  .tile:hover {
    background: rgb(from var(--ink) r g b / 0.1);
  }
  .names {
    display: grid;
    flex: 1;
    min-width: 0;
  }
  .name {
    font-weight: 570;
  }
  .sub {
    font-size: 12.5px;
  }
  .current .name {
    color: var(--accent);
  }
  .go {
    display: grid;
    place-items: center;
    width: 30px;
    height: 30px;
    border-radius: calc(var(--r) * 7 / 6);
    background: var(--accent);
    color: var(--on-accent);
    opacity: 0;
    transform: scale(0.85);
    transition:
      opacity var(--fast),
      transform var(--mid) var(--ease);
  }
  .tile:hover .go,
  .tile:focus-visible .go {
    opacity: 1;
    transform: none;
  }
  ol {
    columns: 2 340px;
    column-gap: 28px;
    margin: 0 -10px;
    padding: 0;
    list-style: none;
  }
  li {
    break-inside: avoid;
  }
  .rank {
    display: flex;
    align-items: center;
    gap: 12px;
    height: 54px;
    padding: 0 10px 0 4px;
    border-radius: var(--r-m);
    transition: background var(--fast);
  }
  .rank:hover {
    background: var(--hover);
  }
  .rank button {
    display: grid;
    place-items: center;
    width: 36px;
    height: 40px;
  }
  .rank button > span {
    grid-area: 1 / 1;
  }
  .place {
    font-size: 21px;
    font-weight: 640;
    font-stretch: 80%;
    color: var(--text-3);
  }
  .act {
    opacity: 0;
  }
  .rank:hover .act,
  .rank button:focus-visible .act {
    opacity: 1;
  }
  .rank:hover .place,
  .rank button:focus-visible .place {
    opacity: 0;
  }
  .start {
    display: grid;
    justify-items: center;
    gap: 12px;
    width: min(520px, 70vw);
  }
  .start :global(form) {
    width: 100%;
  }
</style>
