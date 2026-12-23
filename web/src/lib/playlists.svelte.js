import { api } from "./api.js";
import { createGate } from "./gate.js";
import { library } from "./library.svelte.js";
import { toast, toastError } from "./ui.svelte.js";

const MAX_COVER = 15 * 1024 * 1024;

let list = $state.raw([]);
const byId = $derived(new Map(list.map((playlist) => [playlist.id, playlist])));

const find = (id) => byId.get(Number(id)) ?? null;
const songs = new WeakMap(); // playlist -> {from, tracks}, valid while the library is the same

export const playlists = {
  /** In sidebar order. */
  get list() {
    return list;
  },
  get: find,
  tracks(id) {
    const playlist = find(id);
    if (!playlist) return [];
    const from = library.tracks;
    const known = songs.get(playlist);
    if (known?.from === from) return known.tracks;
    const tracks = playlist.trackIds.map(library.track).filter(Boolean);
    songs.set(playlist, { from, tracks });
    return tracks;
  },
};

function put(items) {
  const next = [...list];
  for (const item of items) {
    const at = next.findIndex((playlist) => playlist.id === item.id);
    if (at < 0) next.push(item);
    else next[at] = item;
  }
  list = next;
}

const gate = createGate(put);

export function setPlaylists(items) {
  list = items;
}

/** The `playlist` event. */
export function putPlaylist(playlist) {
  put(gate.pass([playlist]));
}

export function dropPlaylist(id) {
  list = list.filter((playlist) => playlist.id !== id);
}

/** The `playlists.order` event. Playlists that are not named stay at the end. */
export function sortPlaylists(ids) {
  const place = new Map(ids.map((id, i) => [id, i]));
  const at = (playlist) => place.get(playlist.id) ?? ids.length;
  list = [...list].sort((a, b) => at(a) - at(b));
}

/** Changes a playlist at once, then tells the server; puts the fields back when that fails. */
async function change(id, fields, request) {
  const before = find(id);
  if (!before) return false;
  const old = Object.fromEntries(Object.keys(fields).map((key) => [key, before[key]]));
  put([{ ...before, ...fields }]);
  try {
    await gate.run([before.id], request, () => find(id) && put([{ ...find(id), ...old }]));
    return true;
  } catch (error) {
    toastError(error);
    return false;
  }
}

/** Resolves to the new playlist, or null after an error toast. */
export async function createPlaylist(name, trackIds = []) {
  try {
    const playlist = await api.post("/api/playlists", { name, trackIds });
    put([playlist]);
    return playlist;
  } catch (error) {
    toastError(error);
    return null;
  }
}

export function renamePlaylist(id, name) {
  return change(id, { name }, () => api.patch(`/api/playlists/${id}`, { name }));
}

export async function deletePlaylist(id) {
  try {
    await api.del(`/api/playlists/${id}`);
    dropPlaylist(id);
    return true;
  } catch (error) {
    toastError(error);
    return false;
  }
}

/** Resolves to the number of songs that were not in the playlist yet. */
export async function addToPlaylist(id, ids) {
  const name = find(id)?.name ?? "the playlist";
  try {
    const { added } = await api.post(`/api/playlists/${id}/tracks`, { ids });
    toast(added ? `Added to ${name}` : `Already in ${name}`);
    return added;
  } catch (error) {
    toastError(error);
    return 0;
  }
}

/** `trackIds` and `addedAt` run side by side, so both follow the given order. */
function arranged(playlist, ids) {
  const added = new Map(playlist.trackIds.map((id, i) => [id, playlist.addedAt?.[i]]));
  return { trackIds: ids, addedAt: ids.map((id) => added.get(id)) };
}

export async function removeFromPlaylist(id, ids) {
  const playlist = find(id);
  if (!playlist) return false;
  const gone = new Set(ids);
  const left = playlist.trackIds.filter((trackId) => !gone.has(trackId));
  return change(id, arranged(playlist, left), () => api.post(`/api/playlists/${id}/remove`, { ids }));
}

export async function reorderPlaylist(id, ids) {
  const playlist = find(id);
  if (!playlist) return false;
  // The caller may not know about a song that was added a moment ago; it stays at the end.
  const known = new Set(playlist.trackIds);
  const named = new Set(ids);
  const order = [...ids.filter((i) => known.has(i)), ...playlist.trackIds.filter((i) => !named.has(i))];
  return change(id, arranged(playlist, order), () => api.put(`/api/playlists/${id}/order`, { ids: order }));
}

export async function arrangePlaylists(ids) {
  const before = list.map((playlist) => playlist.id);
  sortPlaylists(ids);
  try {
    await api.put("/api/playlists/order", { ids });
    return true;
  } catch (error) {
    sortPlaylists(before);
    toastError(error);
    return false;
  }
}

/** `file` is an image from a file picker or drop; null goes back to the automatic cover. */
export async function setPlaylistCover(id, file) {
  if (file && file.size > MAX_COVER) {
    toast("The image is larger than 15 MB. Choose a smaller one.", { kind: "error" });
    return false;
  }
  try {
    const path = `/api/playlists/${id}/cover`;
    await (file ? api.put(path, file) : api.del(path));
    return true;
  } catch (error) {
    toastError(error);
    return false;
  }
}
