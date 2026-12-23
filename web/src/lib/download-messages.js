import { plural } from "./format.js";

/**
 * What to say after a download request.
 * @returns {{text: string, similar: object[]}} `similar` are songs that can still be downloaded on request
 */
export function describeDownload(tracks, { queued, duplicates }) {
  const reasons = new Map(duplicates.map((d) => [d.videoId, d]));
  const similar = tracks.filter((t) => reasons.get(t.videoId)?.reason === "similar");
  const same = duplicates.filter((d) => d.reason !== "similar");
  const waiting = same.filter((d) => d.trackId == null).length;
  const place = !waiting ? "in your library" : waiting === same.length ? "in your downloads" : "in your library or downloads";
  const lookAlike = similar.length === 1 ? "1 looks like a song you already have" : `${similar.length} look like songs you already have`;

  const parts = [];
  if (queued) {
    const single = queued === 1 && tracks.find((t) => !reasons.has(t.videoId));
    parts.push(`Downloading ${single ? single.title : plural(queued, "song")}`);
    if (same.length) parts.push(`${same.length === 1 ? "1 is" : `${same.length} are`} already ${place}`);
    if (similar.length) parts.push(lookAlike);
  } else if (!duplicates.length) {
    parts.push("There is nothing to download here");
  } else if (!similar.length) {
    const many = same.length === 2 ? "Both songs are already" : `All ${plural(same.length, "song")} are already`;
    parts.push(same.length === 1 ? `Already ${place}` : `${many} ${place}`);
  } else if (duplicates.length === 1) {
    parts.push(`You seem to have ${similar[0].title} already`);
  } else {
    if (same.length) parts.push(`${same.length === 1 ? "1 song is" : `${plural(same.length, "song")} are`} already ${place}`);
    parts.push(same.length ? lookAlike : `These ${plural(similar.length, "song")} look like ones you already have`);
  }
  return { text: parts.length > 1 ? `${parts.join(". ")}.` : parts[0], similar };
}
