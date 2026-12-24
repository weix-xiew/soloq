const ROUTES = [
  ["home", "/"],
  ["search", "/search"],
  ["library", "/library"],
  ["liked", "/liked"],
  ["downloads", "/downloads"],
  ["playlist", "/playlist/:id"],
  ["album", "/album/:id"],
  ["artist", "/artist/:id"],
  ["ytArtist", "/yt/artist/:id"],
  ["ytAlbum", "/yt/album/:id"],
  ["ytPlaylist", "/yt/playlist/:id"],
  ["shared", "/shared/:id"],
  ["settings", "/settings"],
].map(([name, pattern]) => ({ name, parts: pattern.split("/").filter(Boolean) }));

// Ids of our own playlists, albums and artists are numbers; YouTube ids are text.
const NUMERIC = new Set(["playlist", "album", "artist"]);

function decode(text) {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
}

/** "#/yt/album/MPRE?x=1" -> {name, params, query}. Anything unknown is home. */
export function parseRoute(hash) {
  const [path, ...rest] = hash.replace(/^#/, "").split("?");
  const given = path.split("/").filter(Boolean).map(decode);
  const query = Object.fromEntries(new URLSearchParams(rest.join("?")));
  for (const { name, parts } of ROUTES) {
    if (parts.length !== given.length) continue;
    if (!parts.every((part, i) => part === ":id" || part === given[i])) continue;
    const params = {};
    if (parts.at(-1) === ":id") {
      const id = given.at(-1);
      if (NUMERIC.has(name) && !/^\d+$/.test(id)) break;
      params.id = NUMERIC.has(name) ? Number(id) : id;
    }
    return { name, params, query };
  }
  return { name: "home", params: {}, query: {} };
}
