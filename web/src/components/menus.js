import { navigate } from "../lib/router.svelte.js";
import { deleteTracks, library, like, redownload, reveal } from "../lib/library.svelte.js";
import { addToQueue, next, player, playNext, playOnline, playTracks, removeFromQueue } from "../lib/player.svelte.js";
import {
  addToPlaylist, createPlaylist, deletePlaylist, playlists, removeFromPlaylist, renamePlaylist, setPlaylistCover,
} from "../lib/playlists.svelte.js";
import { download } from "../lib/downloads.svelte.js";
import { settings } from "../lib/settings.svelte.js";
import { adopt, song } from "../lib/songs.svelte.js";
import { askConfirm, askText, openDialog, openNowPlaying, toast } from "../lib/ui.svelte.js";
import { change, look } from "../lib/theme.svelte.js";
import { plural } from "../lib/format.js";

const SEPARATOR = "separator";

/** Drop empty entries and separators that would touch each other or an edge. */
function tidy(items) {
  const kept = items.filter(Boolean);
  return kept.filter((item, i) => item !== SEPARATOR || (i > 0 && i < kept.length - 1 && kept[i - 1] !== SEPARATOR));
}

export async function newPlaylist(trackIds = []) {
  const name = await askText({ title: "New playlist", placeholder: "Playlist name", confirm: "Create" });
  if (!name) return;
  const created = await createPlaylist(name, trackIds);
  if (!created) return;
  if (trackIds.length) toast(`Added to ${created.name}`);
  else navigate(`/playlist/${created.id}`);
}

function addToPlaylistItem(ids) {
  return {
    label: "Add to playlist",
    icon: "plus",
    items: tidy([
      { label: "New playlist", icon: "plus", action: () => newPlaylist(ids) },
      SEPARATOR,
      ...playlists.list.map((playlist) => ({ label: playlist.name, action: () => addToPlaylist(playlist.id, ids) })),
    ]),
  };
}

export async function confirmDelete(ids) {
  const one = ids.length === 1 ? library.track(ids[0]) : null;
  const sure = await askConfirm({
    title: one ? `Delete “${one.title}”?` : `Delete ${plural(ids.length, "song")}?`,
    body: "This also deletes the MP3 from your disk. You can download it again later.",
    confirm: "Delete",
    danger: true,
  });
  if (sure) deleteTracks(ids);
}

function goToItems(track) {
  const artists = track.artistIds.map((id) => library.artist(id)).filter(Boolean);
  return [
    track.albumId && { label: "Go to album", icon: "disc", action: () => navigate(`/album/${track.albumId}`) },
    artists.length === 1 && { label: "Go to artist", icon: "user", action: () => navigate(`/artist/${artists[0].id}`) },
    artists.length > 1 && {
      label: "Go to artist",
      icon: "user",
      items: artists.map((artist) => ({ label: artist.name, action: () => navigate(`/artist/${artist.id}`) })),
    },
  ];
}

/** Opens the page of a song with its lyrics. Another song starts now, and the queue goes on after it. */
function showLyrics(id) {
  if (player.current?.id !== id) {
    if (player.current) {
      playNext([id], { quiet: true });
      next();
    } else playTracks([id]);
  }
  if (!look.theme.lyrics) change({ lyrics: true });
  openNowPlaying();
}

const lyricsItem = (id) => ({ label: player.current?.id === id ? "Show lyrics" : "Play with lyrics", icon: "microphone-stage", action: () => showLyrics(id) });

/** `tracks` from the library. */
export function sharePlaylist(name, tracks) {
  openDialog("share", { name, videoIds: tracks.map((track) => track.videoId) });
}

export function trackMenu(ids, { playlistId = null } = {}) {
  const tracks = ids.map((id) => library.track(id)).filter(Boolean);
  const one = tracks.length === 1 ? tracks[0] : null;
  const allLiked = tracks.length > 0 && tracks.every((track) => track.liked);
  return tidy([
    { label: "Play next", icon: "arrow-elbow-down-right", action: () => playNext(ids) },
    { label: "Add to queue", icon: "queue", action: () => addToQueue(ids) },
    one && !one.missing && lyricsItem(one.id),
    SEPARATOR,
    addToPlaylistItem(ids),
    {
      label: allLiked ? "Remove from Liked Songs" : "Add to Liked Songs",
      icon: "heart",
      action: () => like(ids, !allLiked),
    },
    playlistId && {
      label: "Remove from this playlist",
      icon: "minus-circle",
      action: () => removeFromPlaylist(playlistId, ids),
    },
    SEPARATOR,
    ...(one ? goToItems(one) : []),
    SEPARATOR,
    one?.missing && { label: "Download again", icon: "arrow-clockwise", action: () => redownload(one.id) },
    one && { label: "Edit details", icon: "pencil-simple", action: () => openDialog("editTrack", { track: one }) },
    one && !one.missing && settings.info?.desktop && { label: "Show in folder", icon: "folder-open", action: () => reveal(one.id) },
    SEPARATOR,
    {
      label: one ? "Delete from library" : `Delete ${plural(ids.length, "song")}`,
      icon: "trash",
      danger: true,
      action: () => confirmDelete(ids),
    },
  ]);
}

export function queueMenu(entry) {
  const track = song(entry.id);
  const remove = { label: "Remove from queue", icon: "minus-circle", action: () => removeFromQueue(entry.uid) };
  if (track?.online) return tidy([remove, SEPARATOR, ...keepItems(track), SEPARATOR, ...onlineGoToItems(track)]);
  return tidy([remove, SEPARATOR, ...(track ? [addToPlaylistItem([track.id]), ...goToItems(track)] : [])]);
}

/** For the song that plays, which may come from the library or from YouTube. */
export const songMenu = (track) => (track.online ? onlineTrackMenu(track) : trackMenu([track.id]));

export function pickPlaylistCover(id) {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = "image/*";
  input.onchange = () => input.files[0] && setPlaylistCover(id, input.files[0]);
  input.click();
}

export async function askRename(playlist) {
  const name = await askText({ title: "Rename playlist", value: playlist.name, confirm: "Rename" });
  if (name && name !== playlist.name) renamePlaylist(playlist.id, name);
}

export async function askDeletePlaylist(playlist) {
  const sure = await askConfirm({
    title: `Delete the playlist “${playlist.name}”?`,
    body: "The songs stay in your library.",
    confirm: "Delete",
    danger: true,
  });
  if (!sure) return;
  await deletePlaylist(playlist.id);
  if (location.hash === `#/playlist/${playlist.id}`) navigate("/library");
}

export function playlistMenu(playlist) {
  const ids = playlist.trackIds;
  return tidy([
    ids.length > 0 && { label: "Play", icon: "play", action: () => playTracks(ids, { context: `playlist:${playlist.id}` }) },
    ids.length > 0 && { label: "Play next", icon: "arrow-elbow-down-right", action: () => playNext(ids) },
    ids.length > 0 && { label: "Add to queue", icon: "queue", action: () => addToQueue(ids) },
    SEPARATOR,
    ids.length > 0 && { label: "Share", icon: "share-network", action: () => sharePlaylist(playlist.name, playlists.tracks(playlist.id)) },
    SEPARATOR,
    { label: "Rename", icon: "pencil-simple", action: () => askRename(playlist) },
    { label: "Change cover", icon: "image", action: () => pickPlaylistCover(playlist.id) },
    playlist.cover && { label: "Remove cover", icon: "x", action: () => setPlaylistCover(playlist.id, null) },
    playlist.sourceId && {
      label: "Open the source playlist",
      icon: "globe-simple",
      action: () => navigate(`/yt/playlist/${encodeURIComponent(playlist.sourceId)}`),
    },
    SEPARATOR,
    { label: "Delete playlist", icon: "trash", danger: true, action: () => askDeletePlaylist(playlist) },
  ]);
}

/** Albums and artists: everything that acts on their songs. */
export function collectionMenu(ids, context, extra = []) {
  return tidy([
    { label: "Play", icon: "play", action: () => playTracks(ids, { context }) },
    { label: "Shuffle", icon: "shuffle", action: () => playTracks(ids, { context, shuffle: true }) },
    { label: "Play next", icon: "arrow-elbow-down-right", action: () => playNext(ids) },
    { label: "Add to queue", icon: "queue", action: () => addToQueue(ids) },
    SEPARATOR,
    addToPlaylistItem(ids),
    SEPARATOR,
    ...extra,
    SEPARATOR,
    { label: `Delete ${plural(ids.length, "song")}`, icon: "trash", danger: true, action: () => confirmDelete(ids) },
  ]);
}

/** Ways to download an online song. */
function keepItems(track) {
  if (track.available === false) return [];
  return [
    { label: "Download", icon: "download-simple", action: () => download([track]) },
    playlists.list.length > 0 && {
      label: "Download to playlist",
      icon: "playlist",
      items: playlists.list.map((playlist) => ({
        label: playlist.name,
        action: () => download([track], { playlist: { id: playlist.id } }),
      })),
    },
  ];
}

function onlineGoToItems(track) {
  const { album, artists = [] } = track;
  return [
    album?.id && { label: "Go to album", icon: "disc", action: () => navigate(`/yt/album/${encodeURIComponent(album.id)}`) },
    artists[0]?.id && {
      label: "Go to artist",
      icon: "user",
      action: () => navigate(`/yt/artist/${encodeURIComponent(artists[0].id)}`),
    },
  ];
}

export function onlineTrackMenu(track) {
  const local = library.byVideo(track.videoId);
  if (local && !local.missing) return trackMenu([local.id]);
  const there = track.available !== false;
  return tidy([
    there && { label: "Play", icon: "play", action: () => playOnline([track], { shuffle: false }) },
    there && { label: "Play next", icon: "arrow-elbow-down-right", action: () => playNext([adopt(track)]) },
    there && { label: "Add to queue", icon: "queue", action: () => addToQueue([adopt(track)]) },
    there && lyricsItem(adopt(track)),
    SEPARATOR,
    ...keepItems(track),
    SEPARATOR,
    ...onlineGoToItems(track),
  ]);
}
