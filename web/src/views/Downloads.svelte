<script>
  import { coverUrl, thumbUrl } from "../lib/api.js";
  import {
    cancelJob, clearFinished, downloads, forceJob, pauseAll, pauseJob, resumeAll, resumeJob, retryJob,
  } from "../lib/downloads.svelte.js";
  import { plural, speed, time } from "../lib/format.js";
  import { library } from "../lib/library.svelte.js";
  import { player, playTracks, toggle } from "../lib/player.svelte.js";
  import Cover from "../components/Cover.svelte";
  import EmptyState from "../components/EmptyState.svelte";
  import Icon from "../components/Icon.svelte";
  import HelperNotice from "../components/HelperNotice.svelte";
  import LinkField from "../components/LinkField.svelte";
  import VirtualList from "../components/VirtualList.svelte";

  const RUNNING = new Set(["resolving", "downloading", "converting"]);
  const RANK = { resolving: 0, downloading: 0, converting: 0, queued: 1, paused: 1, failed: 2, duplicate: 3, done: 4 };

  const jobs = $derived(
    downloads.jobs
      .map((job, i) => ({ job, i }))
      .sort((a, b) => RANK[a.job.status] - RANK[b.job.status] || (a.job.status === "done" ? b.i - a.i : a.i - b.i))
      .map(({ job }) => job),
  );
  const finished = $derived(downloads.jobs.some((job) => job.status === "done" || job.status === "duplicate"));

  function state(job) {
    switch (job.status) {
      case "queued":
        return downloads.paused ? "Waiting, the queue is paused" : "Waiting";
      case "resolving":
        return "Finding details";
      case "downloading": {
        const parts = [`${Math.round(job.progress * 100)}%`];
        if (job.speed) parts.push(speed(job.speed));
        if (job.eta) parts.push(`${time(job.eta)} left`);
        return parts.join(", ");
      }
      case "converting":
        return "Converting to MP3";
      case "paused":
        return `Paused at ${Math.round(job.progress * 100)}%`;
      case "failed":
        return job.error ?? "The download failed";
      case "duplicate":
        return "You already have this song";
      default:
        return "In your library";
    }
  }

  function play(job) {
    if (player.current?.id === job.trackId) toggle();
    else playTracks([job.trackId], { context: `download:${job.id}` });
  }
</script>

<div class="view">
  <header>
    <h1 class="title">Downloads</h1>
    <div class="actions">
      {#if downloads.active}
        <button class="btn" onclick={downloads.paused ? resumeAll : pauseAll}>
          <Icon name={downloads.paused ? "play" : "pause"} size={14} fill />
          {downloads.paused ? "Resume all" : "Pause all"}
        </button>
      {/if}
      {#if finished}<button class="btn" onclick={clearFinished}>Clear finished</button>{/if}
    </div>
  </header>

  <HelperNotice />
  <LinkField />

  {#if jobs.length}
    <p class="faint count">
      {downloads.active ? `${plural(downloads.active, "song")} to go` : "Everything is downloaded"}
    </p>
    <VirtualList items={jobs} rowHeight={62} key={(job) => job.id}>
      {#snippet row(job)}
        {const local = $derived(job.trackId && library.track(job.trackId))}
        <div class="row">
          <Cover src={local ? coverUrl(local.cover, true) : thumbUrl(job.thumb, 120)} size="44px" />
          <div class="names">
            <div class="clip"><span class="name">{job.title}</span> <span class="quiet">{job.artist}</span></div>
            <div class={["status num clip", { bad: job.status === "failed" }]} title={state(job)}>{state(job)}</div>
            {#if RUNNING.has(job.status) || job.status === "paused"}
              <div
                class={["track", { held: job.status === "paused", busy: job.status === "resolving" }]}
                role="progressbar"
                aria-label="Progress of {job.title}"
                aria-valuemin="0"
                aria-valuemax="100"
                aria-valuenow={Math.round(job.progress * 100)}
              >
                <i style:transform="scaleX({job.progress})"></i>
              </div>
            {/if}
          </div>
          <div class="buttons">
            {#if RUNNING.has(job.status) || job.status === "queued"}
              <button class="icon-btn" aria-label="Pause {job.title}" title="Pause" onclick={() => pauseJob(job.id)}><Icon name="pause" size={16} fill /></button>
            {:else if job.status === "paused"}
              <button class="icon-btn" aria-label="Resume {job.title}" title="Resume" onclick={() => resumeJob(job.id)}><Icon name="play" size={16} fill /></button>
            {:else if job.status === "failed"}
              <button class="btn" onclick={() => retryJob(job.id)}><Icon name="arrow-clockwise" size={15} /> Try again</button>
            {:else if job.status === "duplicate"}
              <button class="btn" onclick={() => forceJob(job.id)}>Download anyway</button>
            {/if}
            {#if local}
              <button class="icon-btn" aria-label="Play {job.title}" title="Play" onclick={() => play(job)}>
                <Icon name={player.playing && player.current?.id === job.trackId ? "pause" : "play"} size={16} fill />
              </button>
            {/if}
            <button
              class="icon-btn"
              aria-label={job.status === "done" ? `Remove ${job.title} from this list` : `Cancel ${job.title}`}
              title={job.status === "done" || job.status === "duplicate" ? "Remove from this list" : "Cancel"}
              onclick={() => cancelJob(job.id)}><Icon name="x" size={15} /></button
            >
          </div>
        </div>
      {/snippet}
    </VirtualList>
  {:else}
    <EmptyState icon="download-simple" title="No downloads">Paste a link above, or find a song in Search and press its download button.</EmptyState>
  {/if}
</div>

<style>
  header {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    margin: 6px 0 18px;
  }
  .actions {
    display: flex;
    gap: 8px;
  }
  .count {
    margin: 22px 0 6px;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 14px;
    height: 100%;
    border-bottom: 1px solid var(--line);
  }
  .names {
    position: relative;
    flex: 1;
    min-width: 0;
  }
  .name {
    margin-right: 6px;
    font-weight: 560;
    font-size: 14px;
  }
  .status {
    margin-top: 1px;
    font-size: 12.5px;
    color: var(--text-3);
  }
  .bad {
    color: var(--danger);
  }
  .track {
    position: relative;
    height: 3px;
    margin-top: 5px;
    border-radius: min(2px, var(--r));
    background: rgb(from var(--ink) r g b / 0.12);
    overflow: hidden;
  }
  .track i {
    position: absolute;
    inset: 0;
    background: var(--accent);
    transform-origin: left;
    transition: transform 260ms linear;
  }
  .held i {
    background: var(--text-3);
  }
  .busy::after {
    content: "";
    position: absolute;
    inset: 0;
    width: 30%;
    background: var(--accent);
    animation: scan 1.1s var(--ease) infinite;
  }
  @keyframes scan {
    from {
      transform: translateX(-100%);
    }
    to {
      transform: translateX(360%);
    }
  }
  .buttons {
    display: flex;
    align-items: center;
    gap: 2px;
  }
</style>
