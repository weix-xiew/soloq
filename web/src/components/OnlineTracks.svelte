<script>
  import { thumbUrl } from "../lib/api.js";
  import { time } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { player, playOnline, toggle } from "../lib/player.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import { openMenu } from "../lib/ui.svelte.js";
  import ArtistLinks from "./ArtistLinks.svelte";
  import Bars from "./Bars.svelte";
  import Cover from "./Cover.svelte";
  import DownloadButton from "./DownloadButton.svelte";
  import Icon from "./Icon.svelte";
  import VirtualList from "./VirtualList.svelte";
  import { onlineTrackMenu } from "./menus.js";

  /**
   * Songs from YouTube Music. They play without being downloaded, followed by the rest of the list unless `solo`.
   * With `selected` (a Set of video ids) each row gets a checkbox; `playlistId` is where downloads go.
   */
  let { tracks, context = "online", solo = false, selected = $bindable(null), numbers = false, showAlbum = true, playlistId = null } = $props();

  const columns = $derived(look.theme.columns);
  const withAlbum = $derived(showAlbum && columns.includes("album"));
  const withCover = $derived(columns.includes("cover"));

  let last = null;
  const inLibrary = (track) => {
    const local = library.byVideo(track.videoId);
    return local && !local.missing ? local : null;
  };

  function play(track) {
    if (player.current?.videoId === track.videoId) toggle();
    else playOnline(solo ? [track] : tracks, { start: track, shuffle: solo ? false : undefined, context });
  }

  function pick(index, event) {
    event.stopPropagation();
    const next = new Set(selected);
    const on = !next.has(tracks[index].videoId);
    const from = event.shiftKey && last !== null ? Math.min(last, index) : index;
    const to = event.shiftKey && last !== null ? Math.max(last, index) : index;
    for (const track of tracks.slice(from, to + 1)) {
      if (track.available === false || inLibrary(track)) continue;
      if (on) next.add(track.videoId);
      else next.delete(track.videoId);
    }
    last = index;
    selected = next;
  }
</script>

<div class={["table", { picking: selected, "with-album": withAlbum }]}>
  <VirtualList items={tracks} rowHeight={look.rows.track} key={(track, index) => `${index}:${track.videoId}`}>
    {#snippet row(track, index)}
      {const local = $derived(inLibrary(track))}
      {const off = $derived(track.available === false && !local)}
      {const current = $derived(player.current?.videoId === track.videoId)}
      <!-- svelte-ignore a11y_no_static_element_interactions -->
      <!-- svelte-ignore a11y_click_events_have_key_events -->
      <div
        class={["cols row", { off, current }]}
        onclick={(event) => selected && !local && !off && pick(index, event)}
        ondblclick={() => !off && play(track)}
        oncontextmenu={(event) => openMenu(event, onlineTrackMenu(track))}
      >
        {#if selected}
          <button
            class="check"
            role="checkbox"
            aria-checked={selected.has(track.videoId)}
            aria-label="Select {track.title}"
            disabled={off || Boolean(local)}
            onclick={(event) => pick(index, event)}
          >
            <span class={{ on: selected.has(track.videoId), have: local }}>
              {#if local || selected.has(track.videoId)}<Icon name="check" size={12} />{/if}
            </span>
          </button>
        {:else if numbers}
          <span class="number num faint">{track.trackNo ?? index + 1}</span>
        {/if}
        <button
          class={["art", { bare: !withCover }]}
          disabled={off}
          aria-label="{current && player.playing ? 'Pause' : 'Play'} {track.title}"
          onclick={(event) => {
            event.stopPropagation();
            play(track);
          }}
          ondblclick={(event) => event.stopPropagation()}
        >
          {#if withCover}<Cover src={thumbUrl(track.thumb, 120)} size="{look.rows.cover}px" />{:else}<span class="blank"></span>{/if}
          {#if current}<span class="state"><Bars playing={player.playing && !player.waiting} /></span>{/if}
          {#if !off}<span class="act"><Icon name={current && player.playing ? "pause" : "play"} size={15} fill /></span>{/if}
        </button>
        <div class="names">
          <div class="name clip" title={track.title}>{track.title}</div>
          <div class="clip quiet sub">
            {#if off}Not available on YouTube · {/if}<ArtistLinks artists={track.artists} />
          </div>
        </div>
        {#if withAlbum}
          <div class="album clip quiet">
            {#if track.album?.id}
              <a class="link" href="#/yt/album/{encodeURIComponent(track.album.id)}">{track.album.name}</a>
            {:else}{track.album?.name ?? ""}{/if}
          </div>
        {/if}
        {#if columns.includes("time")}<div class="time num quiet">{track.duration ? time(track.duration) : ""}</div>{/if}
        <DownloadButton {track} {playlistId} />
      </div>
    {/snippet}
  </VirtualList>
</div>

<style>
  .table {
    container-type: inline-size;
    margin: 0 -12px;
    --lead: ;
  }
  .cols {
    display: flex;
    align-items: center;
    gap: 12px;
    height: 100%;
    padding: 0 8px 0 12px;
    border-radius: var(--r-m);
    transition: background var(--fast);
  }
  .row:hover {
    background: var(--hover);
  }
  .art {
    position: relative;
    flex: none;
    border-radius: var(--art-s);
    overflow: hidden;
  }
  .art:disabled {
    opacity: 1;
  }
  .art > span:not(:first-child) {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    background: rgb(from var(--shade) r g b / 0.58);
    color: var(--on-shade);
  }
  .act {
    opacity: 0;
    transition: opacity var(--fast);
  }
  .row:hover .act,
  .art:focus-visible .act {
    opacity: 1;
  }
  .row:hover .state {
    opacity: 0;
  }
  .blank {
    display: block;
    width: 28px;
    height: 28px;
  }
  .bare > span:not(:first-child) {
    background: none;
    color: var(--text);
  }
  .bare .act {
    opacity: 0.55;
  }
  .bare .state + .act {
    opacity: 0;
  }
  .names {
    flex: 1.5;
    min-width: 0;
  }
  .album {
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
  .time {
    width: 48px;
    text-align: right;
  }
  .number {
    width: 22px;
    text-align: center;
  }
  .off {
    opacity: 0.45;
  }
  .check {
    display: grid;
    place-items: center;
    width: 24px;
    height: 32px;
  }
  .check:disabled {
    opacity: 1;
  }
  .check span {
    display: grid;
    place-items: center;
    width: 17px;
    height: 17px;
    border-radius: var(--r-s);
    box-shadow: inset 0 0 0 1.5px var(--text-3);
    transition:
      background var(--fast),
      box-shadow var(--fast);
  }
  .check span.on {
    background: var(--accent);
    color: var(--on-accent);
    box-shadow: none;
  }
  .check span.have {
    box-shadow: none;
    color: var(--text-3);
  }
  .off .check span {
    opacity: 0.3;
  }
  @container (max-width: 520px) {
    .album {
      display: none;
    }
  }
</style>
