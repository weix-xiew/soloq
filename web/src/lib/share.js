import { api } from "./api.js";

const PREFIX = "SOLOQLIST1";
const CODE = new RegExp(`${PREFIX}/([\\w.-]*)/(\\d+)/([A-Za-z0-9.-]*)`);
const ID = 11; // characters of a YouTube video id
export const MAX_SHARED = 1000;
const YOUTUBE_LIST = 50; // songs YouTube takes in one address

// Chats read _ as the start of italics and swallow it, so the code has none.
const hide = (text) => text.replaceAll("_", ".");
const show = (text) => text.replaceAll(".", "_");

/** A playlist as one word: its name, the number of songs and their YouTube ids. */
export function toShareCode(name, videoIds) {
  const ids = videoIds.slice(0, MAX_SHARED);
  const title = new TextEncoder().encode(name).toBase64({ alphabet: "base64url", omitPadding: true });
  return `${PREFIX}/${hide(title)}/${ids.length}/${hide(ids.join(""))}`;
}

/** The code in a pasted text, or null. It may be damaged; readShareCode finds out. */
export const findShareCode = (text) => text?.match(CODE)?.[0] ?? null;

/** {name, ids}, or null when the code isn't complete. */
export function readShareCode(code) {
  const [, title, count, joined] = code.match(CODE) ?? [];
  if (!joined || joined.length !== Number(count) * ID || Number(count) > MAX_SHARED) return null;
  let name = "";
  try {
    name = new TextDecoder().decode(Uint8Array.fromBase64(show(title), { alphabet: "base64url" }));
  } catch {
    // a name is nice to have
  }
  const ids = show(joined).match(/.{11}/g);
  return { name: name.replace(/\s+/g, " ").trim().slice(0, 200) || "Shared playlist", ids };
}

/** The songs behind a code, in the shape of a YouTube playlist. */
export async function openShareCode(code) {
  const found = readShareCode(code);
  if (!found) throw new Error("This code isn't complete. Copy the whole code and try again.");
  const tracks = await api.post("/api/yt/songs", { ids: found.ids });
  const thumb = tracks.find((track) => track.thumb)?.thumb ?? null;
  return { id: null, title: found.name, author: "Shared playlist", thumb, count: tracks.length, tracks };
}

export const sharePath = (code) => `/shared/${encodeURIComponent(code)}`;

/** Opens on YouTube for anyone, without SoloQ. */
export const youtubeLink = (videoIds) => `https://www.youtube.com/watch_videos?video_ids=${videoIds.slice(0, YOUTUBE_LIST).join(",")}`;
export const youtubeLimit = YOUTUBE_LIST;
