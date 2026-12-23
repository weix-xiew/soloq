import { api } from "./api.js";
import { playlists } from "./playlists.svelte.js";
import { toastError } from "./ui.svelte.js";

const RUNNING_OUT = 4; // fewer left than this, and it is time for new ones
const FULL = 8; // a list that started shorter than this is all there is

const EMPTY = { tracks: null, basedOn: [], loading: false, error: null, open: false };

let entries = $state.raw(new Map());

// A new playlist may get the id of a deleted one, but not its creation time as well.
const keyOf = (playlist) => `${playlist.id}:${playlist.created}`;

function put(key, fields) {
  entries = new Map(entries).set(key, { ...(entries.get(key) ?? EMPTY), ...fields });
}

/**
 * What goes with a playlist, kept while the app runs:
 * {tracks: OnlineTrack[] | null, basedOn, loading, error, open}. Songs that were added by now are left out.
 */
export function suggestionsFor(playlist) {
  const entry = entries.get(keyOf(playlist)) ?? EMPTY;
  if (!entry.tracks) return entry;
  const there = new Set(playlists.tracks(playlist.id).map((track) => track.videoId));
  return { ...entry, tracks: entry.tracks.filter((track) => !there.has(track.videoId)) };
}

/** `more` asks for others. When that fails, the ones on screen stay. */
export async function loadSuggestions(playlist, { more = false } = {}) {
  const key = keyOf(playlist);
  const before = entries.get(key) ?? EMPTY;
  if (before.loading) return;
  put(key, { loading: true, error: null });
  try {
    const found = await api.get(`/api/playlists/${playlist.id}/recommendations${more ? "?more=1" : ""}`);
    put(key, { tracks: found.tracks, basedOn: found.basedOn, loading: false });
  } catch (error) {
    put(key, { loading: false, error: before.tracks ? null : error });
    if (more) toastError(error);
  }
}

/** Loads the first list, and new songs when most were added. One that failed is only repeated with `retry`. */
export function keepSuggesting(playlist, { retry = false } = {}) {
  const { tracks: all, error } = entries.get(keyOf(playlist)) ?? EMPTY;
  if (error && !retry) return;
  if (!all || (all.length >= FULL && suggestionsFor(playlist).tracks.length < RUNNING_OUT)) return loadSuggestions(playlist);
}

export const openSuggestions = (playlist) => put(keyOf(playlist), { open: true });
