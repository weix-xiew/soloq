import { untrack } from "svelte";
import { api, coverUrl } from "./api.js";
import { createGate } from "./gate.js";
import { withRights } from "./rights.js";
import { indexEntry, searchIndex } from "./search.js";
import { toast, toastError } from "./ui.svelte.js";

const SHELF = 30;

let loaded = $state(false);
let tracks = $state.raw([]);
let albums = $state.raw(new Map());
let artists = $state.raw(new Map());
/** Goes up when songs come, go or move to another album or artist, but not for likes and plays. */
let layout = $state(0);

// Plain maps kept in step with `tracks`. Readers go through `tracks`, so they still notice changes.
const slots = new Map(); // track id -> position in `tracks`
const videos = new Map(); // video id -> track id

const byName = new Intl.Collator(undefined, { sensitivity: "base", numeric: true }).compare;
const find = (id) => tracks[slots.get(Number(id))] ?? null;
const pick = (ids) => (ids ?? []).map(find).filter(Boolean);

function sameValue(a, b) {
  return a === b || (Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every((v, i) => v === b[i]));
}

function same(a, b) {
  return Object.keys(b).every((key) => sameValue(a[key], b[key]));
}

function merge(map, items) {
  const changed = items.filter((item) => !map.has(item.id) || !same(map.get(item.id), item));
  if (!changed.length) return map;
  const next = new Map(map);
  for (const item of changed) next.set(item.id, item);
  return next;
}

// -- derived lists -------------------------------------------------------------

/** Track ids per album (in album order) and per artist (in library order). */
const groups = $derived.by(() => {
  void layout;
  const list = untrack(() => tracks);
  const inAlbum = new Map();
  const byArtist = new Map();
  const add = (map, key, track) => (map.has(key) ? map.get(key).push(track) : map.set(key, [track]));
  for (const track of list) {
    if (track.albumId) add(inAlbum, track.albumId, track);
    for (const id of track.artistIds) add(byArtist, id, track);
  }
  for (const songs of inAlbum.values()) songs.sort((a, b) => (a.trackNo ?? 1e6) - (b.trackNo ?? 1e6) || a.id - b.id);
  const ids = (map) => new Map([...map].map(([key, songs]) => [key, songs.map((track) => track.id)]));
  return { albums: ids(inAlbum), artists: ids(byArtist) };
});

/** YouTube Music gives every single an album of its own, so one song alone does not make an album here. */
const isSingle = (id) => (groups.albums.get(id)?.length ?? 0) < 2;
const releases = $derived(
  [...groups.albums.keys()].map((id) => albums.get(id)).filter(Boolean).sort((a, b) => byName(a.title, b.title)),
);
const albumList = $derived(releases.filter((album) => !isSingle(album.id)));
const singleList = $derived(releases.filter((album) => isSingle(album.id)));
const artistList = $derived(
  [...groups.artists.keys()].map((id) => artists.get(id)).filter(Boolean).sort((a, b) => byName(a.name, b.name)),
);

const newest = (field) => (a, b) => b[field] - a[field] || b.id - a.id;
const liked = $derived(tracks.filter((t) => t.liked).sort(newest("liked")));
const recentlyPlayed = $derived(tracks.filter((t) => t.lastPlayed).sort(newest("lastPlayed")).slice(0, SHELF));
const mostPlayed = $derived(tracks.filter((t) => t.plays > 0).sort(newest("plays")).slice(0, SHELF));
const recentlyAdded = $derived([...tracks].sort(newest("added")).slice(0, SHELF));
const stats = $derived({ count: tracks.length, seconds: tracks.reduce((sum, t) => sum + (t.duration || 0), 0) });

const topArtists = $derived.by(() => {
  const points = new Map();
  for (const track of tracks) {
    const value = track.plays + (track.liked ? 3 : 0);
    if (value) for (const id of track.artistIds) points.set(id, (points.get(id) ?? 0) + value);
  }
  return [...points]
    .sort((a, b) => b[1] - a[1])
    .map(([id]) => artists.get(id))
    .filter(Boolean)
    .slice(0, 12);
});

// Entries are remembered per track object, so a change costs one entry instead of the whole index.
const entries = new WeakMap();

function trackEntry(track) {
  const album = albums.get(track.albumId)?.title ?? "";
  const known = entries.get(track);
  if (known?.album === album) return known;
  const entry = { ...indexEntry(track, track.title, `${track.artist} ${album}`, track.plays), album };
  entries.set(track, entry);
  return entry;
}

const trackIndex = $derived(tracks.map(trackEntry));
const albumIndex = $derived(albumList.map((album) => indexEntry(album, album.title, album.artist)));
const artistIndex = $derived(artistList.map((artist) => indexEntry(artist, artist.name)));

export const library = {
  get loaded() {
    return loaded;
  },
  get tracks() {
    return tracks;
  },
  /** Albums with two or more songs in the library, sorted by title. */
  get albums() {
    return albumList;
  },
  /** The other releases: singles, and albums of which only one song is here. */
  get singles() {
    return singleList;
  },
  /** Sorted by name. */
  get artists() {
    return artistList;
  },
  get liked() {
    return liked;
  },
  get recentlyPlayed() {
    return recentlyPlayed;
  },
  get mostPlayed() {
    return mostPlayed;
  },
  get recentlyAdded() {
    return recentlyAdded;
  },
  get topArtists() {
    return topArtists;
  },
  /** {count, seconds} */
  get stats() {
    return stats;
  },
  track: find,
  album: (id) => albums.get(Number(id)) ?? null,
  artist: (id) => artists.get(Number(id)) ?? null,
  byVideo(videoId) {
    void tracks;
    return find(videos.get(videoId));
  },
  albumTracks: (id) => pick(groups.albums.get(Number(id))),
  artistTracks: (id) => pick(groups.artists.get(Number(id))),
  /** Albums (no singles) with at least one song by the artist, newest first. */
  artistAlbums(id) {
    const ids = new Set(library.artistTracks(id).map((track) => track.albumId));
    return [...ids]
      .map((albumId) => albums.get(albumId))
      .filter((album) => album && !isSingle(album.id))
      .sort((a, b) => (b.year ?? 0) - (a.year ?? 0) || byName(a.title, b.title));
  },
  /** The artist's picture, or a cover of one of their songs. */
  artistCover(artist, small = false) {
    if (!artist) return null;
    return coverUrl(artist.image ?? library.artistTracks(artist.id).find((track) => track.cover)?.cover, small);
  },
  search: (text) => ({
    tracks: searchIndex(trackIndex, text, 50),
    albums: searchIndex(albumIndex, text, 12),
    artists: searchIndex(artistIndex, text, 12),
  }),
};

// -- changes from the server ---------------------------------------------------

function putTracks(items) {
  let next = null;
  let moved = false;
  for (const item of items) {
    const slot = slots.get(item.id);
    const old = slot === undefined ? null : (next ?? tracks)[slot];
    if (old && same(old, item)) continue;
    next ??= tracks.slice();
    if (old) {
      next[slot] = item;
      if (old.videoId !== item.videoId) videos.delete(old.videoId);
    } else {
      slots.set(item.id, next.length);
      next.push(item);
    }
    videos.set(item.videoId, item.id);
    moved ||=
      !old || old.albumId !== item.albumId || old.trackNo !== item.trackNo || !sameValue(old.artistIds, item.artistIds);
  }
  if (next) tracks = next;
  if (moved) layout += 1;
}

const gate = createGate(putTracks);

function fill(list) {
  slots.clear();
  videos.clear();
  list.forEach((track, slot) => {
    slots.set(track.id, slot);
    videos.set(track.videoId, track.id);
  });
  tracks = list;
  layout += 1;
}

/** The whole library, at start and after a lost connection. */
export function setLibrary(data) {
  albums = new Map(data.albums.map((album) => [album.id, album]));
  artists = new Map(data.artists.map((artist) => [artist.id, artist]));
  const present = new Set(data.tracks.map((track) => track.id));
  notifyRemoved(tracks.filter((track) => !present.has(track.id)).map((track) => track.id));
  // Unchanged songs keep their object, and with it their search entry.
  fill(data.tracks.map((track) => (find(track.id) && same(find(track.id), track) ? find(track.id) : track)));
  loaded = true;
}

/** The `library` event: insert or replace by id. */
export function putLibrary(data) {
  albums = merge(albums, data.albums ?? []);
  artists = merge(artists, data.artists ?? []);
  putTracks(gate.pass(data.tracks ?? []));
}

const removalListeners = new Set();

function notifyRemoved(ids) {
  const gone = new Set(ids);
  if (gone.size) for (const listener of removalListeners) listener(gone);
}

/** `listener(ids: Set)` runs before songs leave the library, and before their files are deleted. */
export function onTracksRemoved(listener) {
  removalListeners.add(listener);
  return () => removalListeners.delete(listener);
}

export function removeTracks(ids) {
  const gone = new Set(ids.filter((id) => slots.has(id)));
  if (!gone.size) return;
  notifyRemoved(gone);
  fill(tracks.filter((track) => !gone.has(track.id)));
}

// -- actions -------------------------------------------------------------------

export async function like(ids, value) {
  const now = Math.floor(Date.now() / 1000);
  const before = pick(ids).filter((track) => Boolean(track.liked) !== value);
  if (!before.length) return;
  const setLiked = (track, stamp) => {
    const current = find(track.id);
    return current && { ...current, liked: stamp };
  };
  putTracks(before.map((track) => setLiked(track, value ? now : null)));
  const changed = before.map((track) => track.id);
  try {
    await gate.run(
      changed,
      () => api.post("/api/tracks/like", { ids: changed, liked: value }),
      () => putTracks(before.map((track) => setLiked(track, track.liked)).filter(Boolean)),
    );
  } catch (error) {
    toastError(error);
  }
}

async function attempt(request) {
  try {
    return (await request()) !== null;
  } catch (error) {
    toastError(error);
    return false;
  }
}

/** The server finds or creates the album and artists, so the result arrives as a `library` event. */
export function editTrack(id, fields) {
  return attempt(() => api.patch(`/api/tracks/${id}`, fields));
}

/** The player lets go of the files first: Windows cannot delete a file that is still open. */
export function deleteTracks(ids) {
  notifyRemoved(ids);
  return attempt(async () => {
    await api.post("/api/tracks/delete", { ids });
    removeTracks(ids);
  });
}

export async function redownload(id) {
  const done = await attempt(() => withRights(() => api.post(`/api/tracks/${id}/redownload`)));
  if (!done) return false;
  // When the file is back, for example with a reconnected drive, the server only says so in an event.
  await new Promise((resolve) => setTimeout(resolve, 200));
  const track = find(id);
  if (track) toast(track.missing ? `Downloading ${track.title} again` : `The file of ${track.title} is back`);
  return true;
}

export function reveal(id) {
  return attempt(() => api.post(`/api/tracks/${id}/reveal`));
}
