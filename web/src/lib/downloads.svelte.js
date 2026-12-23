import { api } from "./api.js";
import { describeDownload } from "./download-messages.js";
import { withRights } from "./rights.js";
import { toast, toastError } from "./ui.svelte.js";

const FINISHED = new Set(["done", "failed", "duplicate"]);

let jobs = $state.raw([]);
let paused = $state(false);

// Kept in step with `jobs`, which readers go through. Progress events arrive many times per second.
const slots = new Map(); // job id -> position
const videos = new Map(); // video id -> id of its newest job

const unfinished = $derived(jobs.filter((job) => !FINISHED.has(job.status)));
const progress = $derived(
  unfinished.length ? unfinished.reduce((sum, job) => sum + (job.progress || 0), 0) / unfinished.length : 0,
);

export const downloads = {
  /** In queue order. */
  get jobs() {
    return jobs;
  },
  get paused() {
    return paused;
  },
  /** How many are not finished yet. */
  get active() {
    return unfinished.length;
  },
  get progress() {
    return progress;
  },
  byVideo(videoId) {
    const list = jobs;
    return list[slots.get(videos.get(videoId))];
  },
};

/** The `downloads` event: the whole queue. */
export function setDownloads(data) {
  slots.clear();
  videos.clear();
  data.jobs.forEach((job, slot) => {
    slots.set(job.id, slot);
    videos.set(job.videoId, job.id);
  });
  jobs = data.jobs;
  paused = data.paused;
}

/** The `download` event: one job. */
export function putJob(job) {
  const next = jobs.slice();
  const slot = slots.get(job.id) ?? next.length;
  const newest = slots.get(videos.get(job.videoId)) ?? -1;
  slots.set(job.id, slot);
  if (slot >= newest) videos.set(job.videoId, job.id);
  next[slot] = job;
  jobs = next;
}

/**
 * @param {object[]} tracks OnlineTracks
 * @param {{playlist?: {id: number} | {name: string, sourceId: string}, force?: boolean}} [options]
 * @returns the server's {queued, duplicates, playlistId}, or null when nothing was sent
 */
export async function download(tracks, { playlist, force } = {}) {
  const available = tracks.filter((track) => track.available !== false);
  if (!available.length) {
    toast(tracks.length === 1 ? `${tracks[0].title} isn't available on YouTube` : "None of these songs are available on YouTube");
    return null;
  }
  try {
    const result = await withRights(() => api.post("/api/downloads", { tracks: available, playlist, force }));
    if (!result) return null;
    const { text, similar } = describeDownload(available, result);
    // The playlist exists by now; asking by name again could create a second one.
    const target = playlist && result.playlistId ? { id: result.playlistId } : playlist;
    const again = { label: "Download anyway", run: () => download(similar, { playlist: target, force: true }) };
    toast(text, { action: similar.length && !force ? again : null });
    return result;
  } catch (error) {
    toastError(error);
    return null;
  }
}

async function send(path) {
  try {
    await api.post(`/api/downloads/${path}`);
    return true;
  } catch (error) {
    toastError(error);
    return false;
  }
}

export const pauseJob = (id) => send(`${id}/pause`);
export const resumeJob = (id) => send(`${id}/resume`);
export const cancelJob = (id) => send(`${id}/cancel`);
export const retryJob = (id) => send(`${id}/retry`);
export const forceJob = (id) => send(`${id}/force`);
export const pauseAll = () => send("pause");
export const resumeAll = () => send("resume");
export const clearFinished = () => send("clear");
