import { api, coverUrl, thumbUrl } from "./api.js";
import { library } from "./library.svelte.js";
import { ui } from "./ui.svelte.js";

// The player's queue holds plain numbers. Songs that are not downloaded get numbers far above every library id;
// they last until the window closes, and are saved together with the queue.
const FIRST = 2 ** 40;

const known = new Map(); // id -> song
const numbers = new Map(); // video id -> id
let last = FIRST;
let version = $state(0); // goes up when a known song learns something new

/** The library's track of a video, if its file is there. */
export const downloaded = (videoId) => {
  const track = library.byVideo(videoId);
  return track && !track.missing ? track : null;
};

function register(id, track) {
  const artists = track.artists ?? [];
  known.set(id, {
    id,
    videoId: track.videoId,
    title: track.title,
    artist: artists.map((a) => a.name).join(", ") || "Unknown artist",
    artists,
    artistIds: [],
    album: track.album ?? null,
    albumId: null,
    duration: track.duration ?? 0,
    thumb: track.thumb ?? null,
    cover: null,
    color: track.color ?? null,
    liked: null,
    missing: false,
    online: true,
  });
  numbers.set(track.videoId, id);
  last = Math.max(last, id);
}

/** The queue id of an online song: its library id when it is downloaded. */
export function adopt(track) {
  const local = downloaded(track.videoId);
  if (local) return local.id;
  if (!numbers.has(track.videoId)) register(last + 1, track);
  return numbers.get(track.videoId);
}

/** What a queue id stands for. An online song turns into the library's track as soon as it is downloaded. */
export function song(id) {
  if (!(id > FIRST)) return library.track(id);
  void version;
  const online = known.get(id);
  return online ? (downloaded(online.videoId) ?? online) : null;
}

export const playable = (id) => {
  const found = song(id);
  return found !== null && (found.online ? ui.online : !found.missing);
};

/** The picture of a song from the library or from YouTube. `size` in pixels; up to 160 uses the small cover. */
export function artUrl(track, size = 720) {
  return track?.online ? thumbUrl(track.thumb, size) : coverUrl(track?.cover, size <= 160);
}

/** Where the title of a song leads: its album here or on YouTube Music. */
export function albumHref(track) {
  if (track.albumId) return `#/album/${track.albumId}`;
  return track.album?.id ? `#/yt/album/${encodeURIComponent(track.album.id)}` : null;
}

/** Asks the server to look the song up now. Rejects with the reason when it can't be played. */
export const prepare = (track) => api.post(`/api/yt/stream/${track.videoId}`);

/** Library tracks know the colour of their cover, others have to ask for it once. */
export async function learnColor(id) {
  const track = known.get(id);
  if (!track?.thumb || track.color || track.asked) return;
  track.asked = true;
  const found = await api.get(`/api/yt/color?url=${encodeURIComponent(thumbUrl(track.thumb, 160))}`).catch(() => null);
  if (!found?.color) return;
  known.set(id, { ...track, color: found.color });
  version += 1;
}

// -- saving --------------------------------------------------------------------

const KEPT = 100;

/** The online songs of a queue, those around the current one when there are many. */
export function packOnline({ entries, index }) {
  const ids = new Set();
  for (const entry of [...entries.slice(Math.max(0, index)), ...entries.slice(0, Math.max(0, index)).reverse()]) {
    if (entry.id > FIRST && known.has(entry.id)) ids.add(entry.id);
    if (ids.size === KEPT) break;
  }
  return [...ids].map((id) => {
    const { videoId, title, artists, album, duration, thumb, color } = known.get(id);
    return [id, { videoId, title, artists, album, duration, thumb, color }];
  });
}

export function unpackOnline(saved) {
  for (const [id, track] of Array.isArray(saved) ? saved : []) {
    if (Number.isSafeInteger(id) && id > FIRST && track?.videoId && track.title) register(id, track);
  }
}
