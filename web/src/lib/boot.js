import { api } from "./api.js";
import { putJob, setDownloads } from "./downloads.svelte.js";
import { library, like, putLibrary, removeTracks, setLibrary } from "./library.svelte.js";
import { next, player, previous, startPlayer, toggle } from "./player.svelte.js";
import { dropPlaylist, putPlaylist, setPlaylists, sortPlaylists } from "./playlists.svelte.js";
import { putRecommendations } from "./recommendations.svelte.js";
import { putInfo, putSettings } from "./settings.svelte.js";
import { putPhone } from "./phone.svelte.js";
import { putTools, putUpdate } from "./updates.svelte.js";
import { setMove, watchConnection } from "./ui.svelte.js";

function likeCurrent() {
  const track = player.current;
  if (track && !track.online) like([track.id], !track.liked);
}

const HANDLERS = {
  library: putLibrary,
  "library.removed": ({ ids }) => removeTracks(ids),
  "library.move": setMove,
  playlist: putPlaylist,
  "playlist.removed": ({ id }) => dropPlaylist(id),
  "playlists.order": ({ ids }) => sortPlaylists(ids),
  download: putJob,
  downloads: setDownloads,
  settings: putSettings,
  recommendations: putRecommendations,
  update: putUpdate,
  tools: putTools,
  phone: putPhone,
  player: ({ action }) => ({ toggle, next, previous, like: likeCurrent })[action]?.(),
};

let waiting = null; // events that arrive while a snapshot is being loaded

function receive(name, data) {
  if (waiting) waiting.push([name, data]);
  else HANDLERS[name](data);
}

async function load() {
  waiting ??= [];
  try {
    const data = await api.get("/api/bootstrap");
    putSettings(data.settings);
    putInfo({ version: data.version, desktop: data.desktop });
    putUpdate(data.update);
    putTools(data.tools);
    setLibrary(data.library);
    setPlaylists(data.playlists);
    setDownloads(data.downloads);
    return data;
  } finally {
    // Newer than the snapshot, or already in it; applying them again is harmless.
    const events = waiting;
    waiting = null;
    for (const [name, event] of events) HANDLERS[name](event);
  }
}

let stream = null;

/**
 * Listens to the server. EventSource reconnects by itself after a short drop, but gives up when the server answers
 * with an error, so that case is retried here. `onreturn` runs whenever the stream is back.
 */
function listen(onreturn) {
  let delay = 1000;
  let opened = false;
  return new Promise((resolve) => {
    (function connect() {
      stream = new EventSource("/api/events");
      for (const name of Object.keys(HANDLERS)) {
        stream.addEventListener(name, (event) => receive(name, JSON.parse(event.data)));
      }
      stream.onopen = () => {
        delay = 1000;
        if (opened) onreturn();
        opened = true;
        resolve();
      };
      stream.onerror = () => {
        resolve();
        if (stream.readyState !== EventSource.CLOSED) return;
        setTimeout(connect, delay);
        delay = Math.min(delay * 2, 15000);
      };
    })();
    setTimeout(resolve, 1500);
  });
}

let watching = false;

/** Loads everything and keeps it up to date. Rejects when the first load fails; calling it again retries. */
export async function boot() {
  waiting ??= [];
  if (!stream) {
    // Listen first: a change between the snapshot and the first event would be lost otherwise.
    await listen(() => load().catch(() => {}));
  }
  const data = await load();
  startPlayer(data.player);
  if (!watching) watchConnection();
  watching = true;
  // Builds the search index while nothing else is going on, so that the first key press is as fast as the others.
  requestIdleCallback(() => library.search("a"));
}
