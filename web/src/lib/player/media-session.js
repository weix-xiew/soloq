const STEP = 10; // seconds for seek keys without their own offset

/** Connects media keys and the Windows media overlay. `controls`: {play, pause, previous, next, seek, position}. */
export function bindMediaKeys(controls) {
  const session = navigator.mediaSession;
  const handlers = {
    play: controls.play,
    pause: controls.pause,
    stop: controls.pause,
    previoustrack: controls.previous,
    nexttrack: controls.next,
    seekto: ({ seekTime }) => controls.seek(seekTime),
    seekbackward: ({ seekOffset }) => controls.seek(controls.position() - (seekOffset || STEP)),
    seekforward: ({ seekOffset }) => controls.seek(controls.position() + (seekOffset || STEP)),
  };
  for (const [action, handler] of Object.entries(handlers)) session.setActionHandler(action, handler);
}

export function showTrack(track) {
  navigator.mediaSession.metadata = track
    ? new MediaMetadata({
        title: track.title,
        artist: track.artist,
        album: track.album,
        artwork: track.art ? [{ src: new URL(track.art, location.href).href, sizes: "720x720", type: "image/jpeg" }] : [],
      })
    : null;
}

export function showState(playing, active) {
  navigator.mediaSession.playbackState = playing ? "playing" : active ? "paused" : "none";
}

export function showPosition(position, duration) {
  if (duration > 0) {
    navigator.mediaSession.setPositionState({ duration, playbackRate: 1, position: Math.min(Math.max(0, position), duration) });
  } else {
    navigator.mediaSession.setPositionState();
  }
}
