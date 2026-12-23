<script>
  import { draggable } from "../lib/drag.svelte.js";
  import { player } from "../lib/player.svelte.js";
  import { albumHref, artUrl } from "../lib/songs.svelte.js";
  import { look } from "../lib/theme.svelte.js";
  import { openMenu, openNowPlaying, toggleQueue, ui } from "../lib/ui.svelte.js";
  import ArtistLinks from "./ArtistLinks.svelte";
  import Cover from "./Cover.svelte";
  import DownloadButton from "./DownloadButton.svelte";
  import HeartButton from "./HeartButton.svelte";
  import Icon from "./Icon.svelte";
  import Timeline from "./Timeline.svelte";
  import Transport from "./Transport.svelte";
  import Volume from "./Volume.svelte";
  import { songMenu } from "./menus.js";

  const track = $derived(player.current);
  const shown = (button) => look.theme.buttons.includes(button);
  const size = $derived(look.theme.density === "compact" ? 46 : look.theme.density === "roomy" ? 60 : 52);
  const href = $derived(track && albumHref(track));
</script>

<footer aria-label="Player">
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    class="now"
    oncontextmenu={(event) => track && openMenu(event, songMenu(track))}
    {@attach draggable(() => (track && !track.online ? { type: "tracks", ids: [track.id], label: track.title } : null))}
  >
    {#if track}
      <button class="art" aria-label="Open full screen" title="Open full screen" onclick={openNowPlaying}>
        {#key artUrl(track, 120)}<Cover src={artUrl(track, 120)} size="{size}px" lazy={false} />{/key}
        <span><Icon name="corners-out" size={17} /></span>
      </button>
      <div class="names">
        <div class="name clip">
          {#if href}<a class="link" {href} title={track.title}>{track.title}</a>{:else}{track.title}{/if}
        </div>
        <div class="clip quiet sub"><ArtistLinks {track} /></div>
      </div>
      {#if track.online}<DownloadButton {track} />{:else if shown("like")}<HeartButton {track} />{/if}
    {:else}
      <p class="faint">Nothing playing</p>
    {/if}
  </div>

  <div class="centre">
    <Transport />
    <Timeline />
  </div>

  <div class="side">
    {#if shown("queue")}
      <button class={["icon-btn", { on: ui.queueOpen }]} aria-pressed={ui.queueOpen} aria-label="Queue" title="Queue" onclick={toggleQueue}>
        <Icon name="queue" />
      </button>
    {/if}
    {#if shown("volume")}<Volume />{/if}
    {#if shown("fullscreen")}
      <button class="icon-btn" aria-label="Full screen" title="Full screen" disabled={!track} onclick={openNowPlaying}>
        <Icon name="corners-out" />
      </button>
    {/if}
  </div>
</footer>

<style>
  footer {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(300px, 1.35fr) minmax(0, 1fr);
    align-items: center;
    gap: 20px;
    padding: 0 16px 0 14px;
  }
  .now {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
  }
  .art {
    position: relative;
    border-radius: var(--art-s);
    overflow: hidden;
  }
  .art span:last-child {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    background: rgb(from var(--shade) r g b / 0.55);
    color: var(--on-shade);
    opacity: 0;
    transition: opacity var(--fast);
  }
  .art:hover span:last-child {
    opacity: 1;
  }
  .names {
    min-width: 0;
  }
  .name {
    font-weight: 580;
    font-size: 14px;
  }
  .sub {
    font-size: 12.5px;
  }
  .now p {
    padding-left: 4px;
  }
  .centre {
    display: grid;
    gap: 3px;
    max-width: 620px;
    width: 100%;
    justify-self: center;
  }
  .side {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 4px;
  }
</style>
