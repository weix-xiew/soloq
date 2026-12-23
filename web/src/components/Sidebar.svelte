<script>
  import { drag, draggable, dropzone } from "../lib/drag.svelte.js";
  import { downloads } from "../lib/downloads.svelte.js";
  import { plural } from "../lib/format.js";
  import { like } from "../lib/library.svelte.js";
  import { player } from "../lib/player.svelte.js";
  import { addToPlaylist, arrangePlaylists, playlists } from "../lib/playlists.svelte.js";
  import { router } from "../lib/router.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import { openMenu, toast } from "../lib/ui.svelte.js";
  import Bars from "./Bars.svelte";
  import Icon from "./Icon.svelte";
  import Logo from "./Logo.svelte";
  import PlaylistCover from "./PlaylistCover.svelte";
  import { newPlaylist, playlistMenu } from "./menus.js";

  const NAV = [
    { name: "home", href: "#/", label: "Home", icon: "house" },
    { name: "search", href: "#/search", label: "Search", icon: "magnifying-glass" },
    { name: "library", href: "#/library", label: "Your Library", icon: "vinyl-record", also: ["album", "artist"] },
    { name: "liked", href: "#/liked", label: "Liked Songs", icon: "heart" },
    { name: "downloads", href: "#/downloads", label: "Downloads", icon: "download-simple" },
  ];

  const icons = $derived(look.theme.sidebarIcons);
  const nav = $derived(
    look.theme.nav.filter((id) => !look.theme.navHidden.includes(id)).map((id) => NAV.find((item) => item.name === id)),
  );

  function drop(playlist, item, after) {
    if (item.type === "tracks") return addToPlaylist(playlist.id, item.ids);
    const moved = item.ids[0];
    if (moved === playlist.id) return;
    const order = playlists.list.map((p) => p.id).filter((id) => id !== moved);
    order.splice(order.indexOf(playlist.id) + (after ? 1 : 0), 0, moved);
    arrangePlaylists(order);
  }

  function likeDropped(item) {
    like(item.ids, true);
    toast(`Added ${plural(item.ids.length, "song")} to Liked Songs`);
  }
</script>

{#snippet link(item)}
  {const active = $derived(router.name === item.name || item.also?.includes(router.name))}
  <a class={["item", { active }]} href={item.href} title={icons ? item.label : null} aria-label={item.label} aria-current={active ? "page" : undefined} draggable="false">
    <Icon name={item.icon} size={19} fill={active} />
    <span class="label">{item.label}</span>
    {#if item.name === "downloads" && downloads.active > 0}
      <span class="count num">{downloads.active}</span>
      <i class="progress" style:transform="scaleX({downloads.progress})"></i>
    {/if}
  </a>
{/snippet}

<aside class={{ icons }}>
  <a class="brand" href="#/" aria-label="SoloQ, home" draggable="false"><Logo size={23} /><span>SoloQ</span></a>

  <nav aria-label="Main">
    {#each nav as item (item.name)}
      {#if item.name === "liked"}
        <div
          class={["zone", { target: drag.over === "nav:liked" }]}
          {@attach dropzone({ id: "nav:liked", accepts: ["tracks"], onDrop: likeDropped })}
        >
          {@render link(item)}
        </div>
      {:else}{@render link(item)}{/if}
    {/each}
  </nav>

  {#if look.theme.sidebarPlaylists}<section aria-label="Playlists">
    <header>
      <h2>Playlists</h2>
      <button class="icon-btn" aria-label="New playlist" title="New playlist" onclick={() => newPlaylist()}>
        <Icon name="plus" size={15} />
      </button>
    </header>
    <div class="playlists">
      {#each playlists.list as playlist (playlist.id)}
        {const zone = $derived(`playlist:${playlist.id}`)}
        {const sorting = $derived(drag.over === zone && drag.active?.type === "playlist")}
        <a
          class={["item playlist", { active: router.name === "playlist" && Number(router.params.id) === playlist.id, target: drag.over === zone && !sorting, before: sorting && !drag.after, after: sorting && drag.after }]}
          href="#/playlist/{playlist.id}"
          title={icons ? playlist.name : null}
          draggable="false"
          oncontextmenu={(event) => openMenu(event, playlistMenu(playlist))}
          {@attach draggable(() => ({ type: "playlist", ids: [playlist.id], label: playlist.name }))}
          {@attach dropzone({
            id: zone,
            accepts: ["tracks", "playlist"],
            sort: true,
            onDrop: (item, { after }) => drop(playlist, item, after),
          })}
        >
          <PlaylistCover {playlist} size="28px" small />
          <span class="label clip">{playlist.name}</span>
          {#if player.context === `playlist:${playlist.id}`}<Bars playing={player.playing} />{/if}
        </a>
      {:else}
        <p class="faint hint">Group songs your way. Create a playlist with the plus button.</p>
      {/each}
    </div>
  </section>{:else}<div class="space"></div>{/if}

  {@render link({ name: "settings", href: "#/settings", label: "Settings", icon: "gear-six" })}
</aside>

<style>
  aside {
    display: flex;
    flex-direction: column;
    min-height: 0;
    padding: 8px 10px 10px;
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 9px;
    height: 40px;
    padding: 0 10px;
    margin-bottom: 8px;
    font-size: 18px;
    font-weight: 680;
    font-stretch: 86%;
    letter-spacing: -0.01em;
  }
  .brand span {
    font-family: var(--title-font);
    text-transform: var(--title-case);
  }
  .space {
    flex: 1;
  }
  nav {
    display: grid;
    gap: 1px;
  }
  .item {
    position: relative;
    display: flex;
    align-items: center;
    gap: 11px;
    height: var(--nav-row);
    flex: none;
    padding: 0 10px;
    border-radius: var(--r-m);
    color: var(--text-2);
    font-weight: 540;
    overflow: hidden;
    transition:
      color var(--fast),
      background var(--fast);
  }
  .item:hover {
    color: var(--text);
    background: var(--hover);
  }
  .item.active {
    color: var(--text);
    background: var(--press);
  }
  .item.active > :global(svg) {
    color: var(--accent);
  }
  .label {
    flex: 1;
  }
  .count {
    font-size: 12px;
    color: var(--accent);
  }
  .progress {
    position: absolute;
    inset: auto 0 0;
    height: 2px;
    background: var(--accent);
    transform-origin: left;
    transition: transform 400ms linear;
  }
  section {
    display: flex;
    flex-direction: column;
    flex: 1;
    min-height: 0;
    margin-top: 18px;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 4px 0 10px;
    height: 30px;
    color: var(--text-3);
    font-size: 12.5px;
    font-weight: 560;
  }
  header .icon-btn {
    width: 26px;
    height: 26px;
  }
  .playlists {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    margin: 0 -10px 6px 0;
    padding: 2px 0;
    scrollbar-gutter: stable;
  }
  .playlists::-webkit-scrollbar {
    width: 10px;
  }
  .playlist {
    height: calc(var(--nav-row) + 4px);
    padding-left: 8px;
    overflow: visible;
  }
  .icons .label,
  .icons .count,
  .icons .brand span,
  .icons h2,
  .icons .hint,
  .icons .playlist > :global(.bars) {
    display: none;
  }
  .icons .item,
  .icons .brand,
  .icons header {
    justify-content: center;
    padding-inline: 0;
  }
  .hint {
    padding: 4px 10px;
    font-size: 12.5px;
    line-height: 1.5;
  }
  .target,
  .zone.target {
    border-radius: var(--r-m);
    background: var(--accent-wash);
    box-shadow: inset 0 0 0 1.5px var(--accent);
  }
  .before::before,
  .after::before {
    content: "";
    position: absolute;
    left: 8px;
    right: 8px;
    height: 2px;
    background: var(--accent);
  }
  .before::before {
    top: -1px;
  }
  .after::before {
    bottom: -1px;
  }
</style>
