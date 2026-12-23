<script>
  import { setContext, tick, untrack } from "svelte";
  import { boot } from "./lib/boot.js";
  import { library } from "./lib/library.svelte.js";
  import { player } from "./lib/player.svelte.js";
  import { back, forward, router } from "./lib/router.svelte.js";
  import { installShortcuts } from "./lib/shortcuts.js";
  import { downloads } from "./lib/downloads.svelte.js";
  import { artUrl } from "./lib/songs.svelte.js";
  import { DEFAULT_TINT } from "./lib/theme/options.js";
  import { look } from "./lib/theme.svelte.js";
  import { ui } from "./lib/ui.svelte.js";
  import { installUpdate, updates } from "./lib/updates.svelte.js";
  import ContextMenu from "./components/ContextMenu.svelte";
  import Dialogs from "./components/Dialogs.svelte";
  import DragGhost from "./components/DragGhost.svelte";
  import EmptyState from "./components/EmptyState.svelte";
  import Icon from "./components/Icon.svelte";
  import NowPlaying from "./components/NowPlaying.svelte";
  import PlayerBar from "./components/PlayerBar.svelte";
  import QueuePanel from "./components/QueuePanel.svelte";
  import Sidebar from "./components/Sidebar.svelte";
  import Toasts from "./components/Toasts.svelte";
  import Album from "./views/Album.svelte";
  import Artist from "./views/Artist.svelte";
  import Downloads from "./views/Downloads.svelte";
  import Home from "./views/Home.svelte";
  import Library from "./views/Library.svelte";
  import Liked from "./views/Liked.svelte";
  import OnlineArtist from "./views/OnlineArtist.svelte";
  import OnlineCollection from "./views/OnlineCollection.svelte";
  import Playlist from "./views/Playlist.svelte";
  import Search from "./views/Search.svelte";
  import Settings from "./views/Settings.svelte";

  const VIEWS = {
    home: Home,
    search: Search,
    library: Library,
    liked: Liked,
    downloads: Downloads,
    playlist: Playlist,
    album: Album,
    artist: Artist,
    ytArtist: OnlineArtist,
    ytAlbum: OnlineCollection,
    ytPlaylist: OnlineCollection,
    settings: Settings,
  };
  const GREY_COVER = "#d8d1c6";

  let scroller = $state();
  let scrolled = $state(false);
  let failure = $state(null);
  const positions = new Map();

  setContext("scroller", () => scroller);

  const View = $derived(VIEWS[router.name] ?? Home);
  const page = $derived(router.name + (router.params.id ?? ""));

  const theme = $derived(look.theme);
  const wall = $derived(
    theme.wallpaper === "picture" ? look.picture : theme.wallpaper === "cover" && player.current ? artUrl(player.current, 544) : null,
  );

  function start() {
    failure = null;
    boot().catch((error) => (failure = error));
  }

  $effect(() => {
    untrack(start);
    return installShortcuts();
  });

  $effect(() => {
    const track = player.current;
    document.documentElement.style.setProperty("--tint", track ? (track.color ?? GREY_COVER) : DEFAULT_TINT);
    document.title = track && player.playing ? `${track.title} · ${track.artist}` : "SoloQ";
  });

  // New pages start at the top; Back and Forward return to where you were.
  $effect(() => {
    const entry = router.entry;
    void page;
    if (!scroller) return;
    const wanted = positions.get(entry) ?? 0;
    let stop = false;
    tick().then(async () => {
      for (let i = 0; i < 40 && !stop; i += 1) {
        scroller.scrollTop = wanted;
        if (Math.abs(scroller.scrollTop - wanted) < 2) break;
        await new Promise((resolve) => setTimeout(resolve, 25)); // the list may still be loading
      }
    });
    return () => {
      stop = true;
    };
  });

  function onscroll() {
    scrolled = scroller.scrollTop > 8;
    positions.set(router.entry, scroller.scrollTop);
  }
</script>

<svelte:window oncontextmenu={(event) => event.target.closest?.("input") || event.preventDefault()} />

{#if wall}<div class="wall" style:background-image={`url("${wall}")`} aria-hidden="true"></div>{/if}
<div class={["app", { right: theme.sidebar === "right", top: theme.player === "top", floating: theme.playerFloating, see: wall }]}>
  <Sidebar />
  <div class="stage">
    <div class={["glow", { dim: scrolled }]} aria-hidden="true"></div>
    <div class="content">
      <div class={["tools", { scrolled }]}>
        <button class="icon-btn" aria-label="Back" title="Back" disabled={!router.canBack} onclick={back}><Icon name="caret-left" /></button>
        <button class="icon-btn" aria-label="Forward" title="Forward" disabled={!router.canForward} onclick={forward}><Icon name="caret-right" /></button>
        <span></span>
        {#if downloads.active && !updates.tools.ffmpeg}<a class="btn" href="#/downloads"><Icon name="warning-circle" size={15} /> Downloads need FFmpeg</a>{/if}
        {#if updates.app.state === "ready" && !updates.app.blocked}
          <button class="btn primary" title="SoloQ restarts to install it" disabled={updates.asking} onclick={installUpdate}>Update to {updates.app.latest}</button>
        {/if}
        {#if !ui.online}<p class="offline"><Icon name="wifi-slash" size={15} /> Offline</p>{/if}
      </div>
      <main bind:this={scroller} data-scroller {onscroll} tabindex="-1">
        {#if failure}
          <EmptyState icon="warning-circle" title="SoloQ couldn't load your library">
            {failure.message}
            {#snippet action()}<button class="btn" onclick={start}>Try again</button>{/snippet}
          </EmptyState>
        {:else if library.loaded}
          {#key page}<View />{/key}
        {/if}
      </main>
    </div>
    {#if ui.queueOpen}<QueuePanel />{/if}
  </div>
  <PlayerBar />
</div>

{#if ui.nowPlaying}<NowPlaying />{/if}
<ContextMenu />
<Dialogs />
<Toasts />
<DragGhost />

<style>
  .app {
    display: grid;
    grid-template: "side stage" minmax(0, 1fr) "player player" var(--bar) / var(--side) minmax(0, 1fr);
    position: relative;
    height: 100%;
  }
  .right {
    grid-template: "stage side" minmax(0, 1fr) "player player" var(--bar) / minmax(0, 1fr) var(--side);
  }
  .app.top {
    grid-template: "player player" var(--bar) "side stage" minmax(0, 1fr) / var(--side) minmax(0, 1fr);
  }
  .app.top.right {
    grid-template: "player player" var(--bar) "stage side" minmax(0, 1fr) / minmax(0, 1fr) var(--side);
  }
  .app > :global(aside) {
    grid-area: side;
  }
  .app > :global(footer) {
    grid-area: player;
  }
  .floating > :global(footer) {
    margin: 8px 12px 12px;
    border-radius: var(--r-l);
    background: var(--raised);
    box-shadow: 0 6px 24px rgb(0 0 0 / calc(0.35 * var(--drop)));
  }
  .floating {
    --bar: 100px;
  }
  .wall {
    position: fixed;
    inset: calc(var(--wall-blur) * -2);
    background-position: center;
    background-size: cover;
    filter: blur(var(--wall-blur));
  }
  .see {
    background: rgb(from var(--chrome) r g b / var(--veil));
  }
  .see .stage {
    background: rgb(from var(--stage) r g b / 0.45);
  }
  .stage {
    grid-area: stage;
    position: relative;
    isolation: isolate;
    display: flex;
    min-width: 0;
    overflow: hidden;
    border-radius: var(--r-l) 0 0 var(--r-l);
    background: var(--stage);
    box-shadow: inset 0 0 0 1px var(--line);
  }
  .right .stage {
    border-radius: 0 var(--r-l) var(--r-l) 0;
  }
  .glow {
    opacity: var(--glow-alpha);
    position: absolute;
    inset: 0 0 auto;
    z-index: -1;
    height: 440px;
    background:
      radial-gradient(90% 130% at 22% -30%, var(--glow), transparent 72%),
      linear-gradient(to bottom, oklch(from var(--glow) l c h / 0.42), transparent);
    transition: opacity 400ms;
    pointer-events: none;
  }
  .glow.dim {
    opacity: calc(0.45 * var(--glow-alpha));
  }
  .content {
    position: relative;
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
  }
  .tools {
    position: relative;
    z-index: 4;
    display: flex;
    align-items: center;
    gap: 6px;
    height: 50px;
    padding: 0 var(--gutter) 0 calc(var(--gutter) - 8px);
    border-bottom: 1px solid transparent;
    transition: border-color var(--mid);
  }
  .tools.scrolled {
    border-color: var(--line);
  }
  .tools > span {
    flex: 1;
  }
  .offline {
    display: flex;
    align-items: center;
    gap: 7px;
    color: var(--text-2);
  }
  main {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    container-type: inline-size;
    scrollbar-gutter: stable;
  }
  main:focus-visible {
    outline: none;
  }
</style>
