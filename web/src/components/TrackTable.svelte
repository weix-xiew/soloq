<script>
  import { coverUrl } from "../lib/api.js";
  import { drag, draggable, dropzone } from "../lib/drag.svelte.js";
  import { ago, plural, time } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { player, playTracks, toggle } from "../lib/player.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import { openMenu, ui } from "../lib/ui.svelte.js";
  import ArtistLinks from "./ArtistLinks.svelte";
  import Bars from "./Bars.svelte";
  import Cover from "./Cover.svelte";
  import HeartButton from "./HeartButton.svelte";
  import Icon from "./Icon.svelte";
  import VirtualList from "./VirtualList.svelte";
  import { confirmDelete, trackMenu } from "./menus.js";

  /**
   * The song list used everywhere in the library. `onreorder(ids)` turns on drag & drop ordering,
   * `added` is a Map(track id -> unix time) when "added" means something other than the library date.
   */
  let {
    tracks,
    context,
    showAlbum: albumFits = true,
    showPlays: playsFit = false,
    albumNumbers = false,
    added = null,
    playlistId = null,
    onreorder = null,
    defaultSort = null,
  } = $props();

  const ROW = $derived(look.rows.track);
  const shown = (column) => look.theme.columns.includes(column);
  const showAlbum = $derived(albumFits && shown("album"));
  const showPlays = $derived(playsFit || shown("plays"));

  /** The grid; narrow windows drop the date first, then the album. */
  function columns(width) {
    const album = showAlbum && width !== "narrow";
    return [
      "34px", album ? "minmax(0, 1.5fr) minmax(0, 1fr)" : "minmax(0, 1fr)", width === "wide" && shown("added") && "104px",
      showPlays && "56px", "32px", shown("time") && "48px", "32px",
    ].filter(Boolean).join(" ");
  }

  const collator = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });
  const addedOf = (track) => added?.get(track.id) ?? track.added;
  const albumOf = (track) => library.album(track.albumId)?.title ?? "";
  const COMPARE = {
    title: (a, b) => collator.compare(a.title, b.title),
    artist: (a, b) => collator.compare(a.artist, b.artist) || collator.compare(albumOf(a), albumOf(b)),
    album: (a, b) => collator.compare(albumOf(a), albumOf(b)) || (a.trackNo ?? 0) - (b.trackNo ?? 0),
    added: (a, b) => addedOf(a) - addedOf(b),
    plays: (a, b) => a.plays - b.plays,
    duration: (a, b) => a.duration - b.duration,
  };

  // svelte-ignore state_referenced_locally
  let sort = $state.raw(defaultSort ?? { by: null, desc: false });
  let selected = $state.raw(new Set());
  let anchor = null;
  let cursor = $state(-1);
  let grid;

  const rows = $derived.by(() => {
    if (!sort.by) return tracks;
    const compare = COMPARE[sort.by];
    return [...tracks].sort(sort.desc ? (a, b) => compare(b, a) : compare);
  });
  const canReorder = $derived(Boolean(onreorder) && !sort.by);

  function sortBy(by) {
    const startsDescending = by === "added" || by === "plays";
    if (sort.by !== by) sort = { by, desc: startsDescending };
    else if (sort.desc === startsDescending) sort = { by, desc: !startsDescending };
    else sort = defaultSort && defaultSort.by === by ? defaultSort : (defaultSort ?? { by: null, desc: false });
  }

  function play(index) {
    if (player.current?.id === rows[index].id && player.context === context) toggle();
    else playTracks(rows.map((track) => track.id), { start: index, context });
  }

  function select(index, event) {
    const id = rows[index].id;
    cursor = index;
    if (event.shiftKey && anchor !== null) {
      const from = rows.findIndex((track) => track.id === anchor);
      if (from >= 0) {
        selected = new Set(rows.slice(Math.min(from, index), Math.max(from, index) + 1).map((track) => track.id));
        return;
      }
    }
    if (event.ctrlKey) {
      const next = new Set(selected);
      if (!next.delete(id)) next.add(id);
      selected = next;
    } else {
      selected = new Set([id]);
    }
    anchor = id;
  }

  /** The songs an action on `track` applies to: the selection when it is part of it. */
  function group(track) {
    return selected.has(track.id) && selected.size > 1
      ? rows.filter((row) => selected.has(row.id)).map((row) => row.id)
      : [track.id];
  }

  function menu(event, track, index) {
    if (!selected.has(track.id)) select(index, { shiftKey: false, ctrlKey: false });
    openMenu(event, trackMenu(group(track), { playlistId }));
  }

  function payload(track) {
    const ids = group(track);
    return { type: "tracks", ids, label: ids.length > 1 ? plural(ids.length, "song") : track.title };
  }

  function drop(target, ids, after) {
    const moving = new Set(ids);
    const order = tracks.map((track) => track.id);
    let at = order.indexOf(target.id) + (after ? 1 : 0);
    while (at < order.length && moving.has(order[at])) at += 1;
    const before = at < order.length ? order[at] : null;
    const rest = order.filter((id) => !moving.has(id));
    const moved = order.filter((id) => moving.has(id));
    rest.splice(before === null ? rest.length : rest.indexOf(before), 0, ...moved);
    if (rest.some((id, i) => id !== order[i])) onreorder(rest);
  }

  function key(event) {
    if (event.target !== grid || rows.length === 0) return;
    const step = { ArrowDown: 1, ArrowUp: -1, PageDown: 10, PageUp: -10 }[event.key];
    if (step && !event.ctrlKey && !event.altKey) {
      event.preventDefault();
      const next = Math.min(rows.length - 1, Math.max(0, cursor + step));
      select(next, { shiftKey: event.shiftKey, ctrlKey: false });
      const scroller = grid.closest("[data-scroller]");
      const top = grid.getBoundingClientRect().top - scroller.getBoundingClientRect().top + 33 + next * ROW;
      if (top < 60) scroller.scrollBy(0, top - 60);
      else if (top + ROW > scroller.clientHeight) scroller.scrollBy(0, top + ROW - scroller.clientHeight + 8);
    } else if (event.key === "Enter" && cursor >= 0) {
      play(cursor);
    } else if (event.key === "a" && event.ctrlKey) {
      event.preventDefault();
      selected = new Set(rows.map((track) => track.id));
    } else if (event.key === "Delete" && selected.size) {
      confirmDelete(rows.filter((row) => selected.has(row.id)).map((row) => row.id));
    }
  }
</script>

{#snippet head(by, label, className = "")}
  <button class={[`head ${className}`, { active: sort.by === by }]} onclick={() => sortBy(by)}>
    <span>{label}</span>
    {#if sort.by === by}<Icon name={sort.desc ? "caret-down" : "caret-up"} size={11} />{/if}
  </button>
{/snippet}

<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div
  class="table"
  style:--cols={columns("wide")}
  style:--cols-m={columns("medium")}
  style:--cols-s={columns("narrow")}
  role="grid"
  aria-rowcount={rows.length}
  aria-multiselectable="true"
  tabindex="0"
  bind:this={grid}
  onkeydown={key}
>
  <div class="cols header" role="row">
    <span class="index">#</span>
    <span class="title-head">
      {@render head("title", "Title")}
      <span class="faint">/</span>
      {@render head("artist", "Artist")}
    </span>
    {#if showAlbum}{@render head("album", "Album", "album")}{/if}
    {#if shown("added")}{@render head("added", "Added", "added")}{/if}
    {#if showPlays}{@render head("plays", "Plays", "plays right")}{/if}
    <span></span>
    {#if shown("time")}{@render head("duration", "Time", "right")}{/if}
    <span></span>
  </div>

  <VirtualList items={rows} rowHeight={ROW} key={(track) => track.id}>
    {#snippet row(track, index)}
      {const current = $derived(player.current?.id === track.id)}
      {const zone = $derived(`row:${context}:${track.id}`)}
      <!-- svelte-ignore a11y_click_events_have_key_events -->
      <!-- svelte-ignore a11y_interactive_supports_focus -->
      <div
        class={["cols row", { current, selected: selected.has(track.id), missing: track.missing, before: drag.over === zone && !drag.after, after: drag.over === zone && drag.after }]}
        role="row"
        aria-rowindex={index + 1}
        aria-selected={selected.has(track.id)}
        onclick={(event) => {
          select(index, event);
          grid.focus({ preventScroll: true });
        }}
        ondblclick={() => play(index)}
        oncontextmenu={(event) => menu(event, track, index)}
        {@attach draggable(() => payload(track))}
        {@attach dropzone({
          id: zone,
          accepts: canReorder ? ["tracks"] : [],
          sort: true,
          onDrop: (item, { after }) => drop(track, item.ids, after),
        })}
      >
        <button
          class="index num"
          aria-label={current && player.playing ? `Pause ${track.title}` : `Play ${track.title}`}
          onclick={(event) => {
            event.stopPropagation();
            play(index);
          }}
          ondblclick={(event) => event.stopPropagation()}
        >
          <span class="rest">
            {#if current}<Bars playing={player.playing} />{:else}{albumNumbers ? (track.trackNo ?? "–") : index + 1}{/if}
          </span>
          <span class="act"><Icon name={current && player.playing ? "pause" : "play"} size={15} fill /></span>
        </button>
        <div class="main">
          {#if shown("cover")}<Cover src={coverUrl(track.cover, true)} size="{look.rows.cover}px" />{/if}
          <div class="names">
            <div class="name clip" title={track.title}>{track.title}</div>
            <div class="clip quiet sub">
              {#if track.missing}<span class="warn">File not found</span> · {/if}<ArtistLinks {track} />
            </div>
          </div>
        </div>
        {#if showAlbum}
          <div class="album clip quiet">
            {#if track.albumId}<a class="link" href="#/album/{track.albumId}" draggable="false">{albumOf(track)}</a>{/if}
          </div>
        {/if}
        {#if shown("added")}<div class="added faint clip">{ago(addedOf(track))}</div>{/if}
        {#if showPlays}<div class="plays right num quiet">{track.plays || "–"}</div>{/if}
        <div class={["heart", { show: track.liked }]}><HeartButton {track} size={16} /></div>
        {#if shown("time")}<div class="right num quiet">{time(track.duration)}</div>{/if}
        <button
          class={["icon-btn more", { open: ui.menu && selected.has(track.id) }]}
          aria-label="More for {track.title}"
          onclick={(event) => {
            event.stopPropagation();
            menu(event, track, index);
          }}><Icon name="dots-three" /></button
        >
      </div>
    {/snippet}
  </VirtualList>
</div>

<style>
  .table {
    container-type: inline-size;
    border-radius: var(--r-m);
    margin: 0 -12px;
  }
  .table:focus-visible {
    outline-offset: 4px;
  }
  .cols {
    display: grid;
    grid-template-columns: var(--cols);
    align-items: center;
    column-gap: 12px;
    padding: 0 8px 0 10px;
  }
  .header {
    height: 32px;
    margin-bottom: 4px;
    border-bottom: 1px solid var(--line);
    color: var(--text-3);
    font-size: 12.5px;
  }
  .title-head {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .head {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    height: 24px;
    color: var(--text-3);
    transition: color var(--fast);
  }
  .head:hover,
  .head.active {
    color: var(--text);
  }
  .right {
    justify-content: flex-end;
    text-align: right;
  }
  .row {
    position: relative;
    height: 100%;
    border-radius: var(--r-m);
    transition: background var(--fast);
  }
  :global([data-rows="lines"]) .row:not(.selected) {
    border-radius: 0;
    box-shadow: inset 0 -1px 0 var(--line-2);
  }
  .row:hover {
    background: var(--hover);
  }
  .row.selected {
    background: var(--press);
  }
  .index {
    display: grid;
    place-items: center;
    height: 32px;
    color: var(--text-3);
    border-radius: var(--r-s);
  }
  .index > span {
    grid-area: 1 / 1;
    display: grid;
    place-items: center;
  }
  .act {
    opacity: 0;
    color: var(--text);
  }
  .row:hover .act,
  .index:focus-visible .act {
    opacity: 1;
  }
  .row:hover .rest,
  .index:focus-visible .rest {
    opacity: 0;
  }
  .main {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
  }
  .names {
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
  .missing .name,
  .missing :global(.cover) {
    opacity: 0.45;
  }
  .warn {
    color: var(--danger);
  }
  .added {
    font-size: 12.5px;
  }
  .heart,
  .more {
    opacity: 0;
    transition: opacity var(--fast);
  }
  .heart.show,
  .row:hover .heart,
  .row:hover .more,
  .heart:focus-within,
  .more:focus-visible,
  .more.open {
    opacity: 1;
  }
  .before::before,
  .after::before {
    content: "";
    position: absolute;
    left: 10px;
    right: 10px;
    height: 2px;
    border-radius: min(1px, var(--r));
    background: var(--accent);
    pointer-events: none;
  }
  .before::before {
    top: -1px;
  }
  .after::before {
    bottom: -1px;
  }

  @container (max-width: 720px) {
    .added,
    .header :global(.added) {
      display: none;
    }
    .cols {
      grid-template-columns: var(--cols-m);
    }
  }
  @container (max-width: 520px) {
    .album,
    .header :global(.album) {
      display: none;
    }
    .cols {
      grid-template-columns: var(--cols-s);
    }
  }
</style>
