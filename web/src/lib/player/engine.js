/**
 * Two audio decks behind one master volume:  <audio> -> gain -> master -> speakers.
 * One deck plays, the other one loads the next song ahead of time, so songs can overlap or follow without a gap.
 *
 * An item is {uid, id, url, duration, loop, lazy}; a lazy one is only loaded when it is about to play. The queue lives elsewhere; the engine asks and tells through `hooks`:
 *   next()          the item that follows, or null; `loop` repeats the current one
 *   advanced(item)  moved on by itself, `item` is the current one now
 *   finished()      the last song ended
 *   failed(item)    the current song cannot be played
 *   halted()        playback stopped without being asked to
 *   time()          position, duration or buffer changed
 */
const FADE = 0.12; // s, pause, resume and manual skips: just long enough not to click
const CUT = 0.03; // s, when both decks are in use and one has to be freed
const AHEAD = 20; // s before the end (or the crossfade) when the next song is loaded
const REST = 15; // s of silence before the audio device is released

/** Equal power: the two sides of a crossfade always add up to the same loudness. */
function curve(from, to) {
  const a = Math.asin(Math.min(1, from));
  const b = Math.asin(to);
  return Float32Array.from({ length: 65 }, (_, i) => Math.sin(a + ((b - a) * i) / 64));
}

export function createEngine(hooks) {
  let context = null;
  let analyser = null; // only while someone watches the sound
  let watching = 0;
  let master = null;
  let active = null; // the deck of the current song
  let idle = null;

  let current = null; // the current item; its deck may need a moment until it is loaded
  let place = 0; // position to start from, and the last known one
  let wanted = false; // should there be sound
  let starting = false; // the next song was told to start, the crossfade begins with its first sound
  let fading = false; // a crossfade is audible; `idle` holds the song that is going away
  let attempt = 0; // outdates a crossfade that is still starting
  let alarm = 0;
  let rest = 0;

  let volume = 1;
  let crossfade = 0;

  // -- decks -------------------------------------------------------------------

  function createDeck() {
    const audio = new Audio();
    audio.preload = "auto";
    const deck = { audio, gain: null, item: null, timer: 0, failed: false };
    const mine = () => deck === active && deck.item !== null && deck.item === current;
    audio.addEventListener("timeupdate", () => mine() && tick());
    audio.addEventListener("durationchange", () => mine() && hooks.time());
    for (const event of ["progress", "waiting", "playing"]) audio.addEventListener(event, () => mine() && hooks.time());
    audio.addEventListener("ended", () => mine() && ended());
    audio.addEventListener("error", () => deck.item && audio.error && broken(deck));
    audio.addEventListener("pause", () => {
      if (!mine() || !wanted || !audio.paused || audio.ended) return;
      wanted = false;
      settle();
      hooks.halted();
    });
    return deck;
  }

  function wake() {
    clearTimeout(rest);
    if (!context) {
      context = new AudioContext({ latencyHint: "playback" });
      master = context.createGain();
      master.gain.value = volume;
      master.connect(context.destination);
      for (const deck of [active, idle]) {
        deck.gain = context.createGain();
        deck.gain.gain.value = 0;
        context.createMediaElementSource(deck.audio).connect(deck.gain).connect(master);
      }
    }
    if (context.state !== "running") context.resume();
  }

  /** Taps the sound before the master volume, so a quiet player moves as much as a loud one. */
  function tap() {
    if (analyser || !context) return;
    analyser = context.createAnalyser();
    analyser.fftSize = 2048;
    analyser.smoothingTimeConstant = 0.55;
    analyser.minDecibels = -78;
    analyser.maxDecibels = -16;
    for (const deck of [active, idle]) deck.gain.connect(analyser);
  }

  /** A running audio context keeps a thread busy even in silence. */
  function relax() {
    clearTimeout(rest);
    rest = setTimeout(() => !wanted && context?.suspend(), REST * 1000);
  }

  const level = (deck) => (deck.gain && deck.item && !deck.audio.paused ? deck.gain.gain.value : 0);

  function set(deck, value) {
    clearTimeout(deck.timer);
    deck.timer = 0;
    if (!deck.gain) return;
    deck.gain.gain.cancelScheduledValues(0);
    deck.gain.gain.value = value;
  }

  /** Fades on the audio clock. A deck has one fade at a time; a new one takes over from the level of the old one. */
  function ramp(deck, to, seconds, done) {
    const gain = deck.gain.gain;
    const from = gain.value;
    set(deck, from);
    if (Math.abs(from - to) < 0.001) gain.value = to;
    else {
      gain.cancelScheduledValues(0);
      gain.setValueCurveAtTime(curve(from, to), context.currentTime, seconds);
    }
    if (!done) return;
    deck.timer = setTimeout(() => {
      deck.timer = 0;
      done();
    }, seconds * 1000 + 20);
  }

  function attach(deck, item, position = 0) {
    set(deck, 0);
    deck.item = item;
    deck.failed = false;
    deck.audio.preload = item.lazy && !wanted ? "none" : "auto";
    deck.audio.src = item.url;
    if (position > 0) deck.audio.currentTime = position;
  }

  /** Empties a deck and lets go of the file. */
  function clear(deck) {
    set(deck, 0);
    if (!deck.item) return;
    deck.item = null;
    deck.failed = false;
    deck.audio.pause();
    deck.audio.removeAttribute("src");
    deck.audio.load();
  }

  function fadeAway(deck) {
    if (level(deck) < 0.01) clear(deck);
    else ramp(deck, 0, FADE, () => clear(deck));
  }

  function swap() {
    [active, idle] = [idle, active];
  }

  // -- playing -------------------------------------------------------------------

  /** Starts the current deck. A song from its very beginning needs no fade, and would lose its first beat to one. */
  async function start(fade = FADE) {
    const deck = active;
    const item = deck.item;
    clearTimeout(deck.timer);
    if (!fade) set(deck, 1);
    try {
      await deck.audio.play();
    } catch (error) {
      if (error.name !== "NotAllowedError" || deck !== active || !wanted) return;
      wanted = false;
      hooks.halted();
      return;
    }
    if (fade && wanted && deck === active && deck.item === item) ramp(deck, 1, fade);
  }

  function load(item, { position = 0, play = true } = {}) {
    active ??= createDeck();
    idle ??= createDeck();
    attempt += 1;
    clearTimeout(alarm);
    starting = fading = false;
    current = item;
    place = position;
    wanted = play;
    if (play) wake();
    else relax();

    const ready = idle.item?.uid === item.uid && !idle.failed && !idle.timer && !position;
    if (ready || level(idle) <= level(active)) swap();
    fadeAway(idle);
    if (ready) {
      current = active.item;
      if (play) start(0);
      return;
    }
    const begin = () => {
      attach(active, current, place);
      if (wanted) start(place > 0 ? FADE : 0);
    };
    if (level(active) < 0.01) begin();
    else ramp(active, 0, CUT, begin);
  }

  /** Ends a crossfade at once: the current song stays, the other one goes. */
  function settle() {
    attempt += 1;
    clearTimeout(alarm);
    if (starting || fading) fadeAway(idle);
    starting = fading = false;
  }

  function pause() {
    if (!wanted) return;
    wanted = false;
    settle();
    relax();
    const deck = active;
    if (deck.item === current) ramp(deck, 0, FADE, () => deck.audio.pause());
  }

  function resume() {
    if (!current || wanted) return;
    wanted = true;
    wake();
    if (active.item !== current) return; // still loading, starts by itself
    if (active.failed) attach(active, current, place);
    if (active.audio.ended) ended();
    else start();
  }

  function seek(seconds) {
    if (!current) return;
    settle();
    place = Math.max(0, Math.min(seconds, duration() || seconds));
    if (active.item !== current) return;
    active.audio.currentTime = place;
    if (wanted && !active.audio.paused) ramp(active, 1, FADE);
  }

  // -- moving on -------------------------------------------------------------------

  function duration() {
    const real = active?.item === current ? active?.audio.duration : NaN;
    return Number.isFinite(real) ? real : (current?.duration ?? 0);
  }

  function tick() {
    const { audio } = active;
    place = audio.currentTime;
    hooks.time();
    if (!wanted || starting || fading) return;
    const left = audio.duration - audio.currentTime;
    if (!(left < AHEAD + crossfade)) return;
    const next = hooks.next();
    if (idle.timer) return; // still fading out
    if (!next || next.loop) return clear(idle);
    if (idle.item?.uid !== next.uid) {
      clear(idle);
      attach(idle, next);
    }
    const length = Math.min(crossfade, audio.duration / 2, (next.duration || Infinity) / 2);
    if (length < 0.1 || idle.failed) return;
    clearTimeout(alarm);
    if (left <= length + 0.01) blend(length);
    else if (left < length + 1) alarm = setTimeout(() => wanted && active.audio === audio && tick(), (left - length) * 1000);
  }

  async function blend(seconds) {
    const token = (attempt += 1);
    const from = active;
    const to = idle;
    starting = true;
    try {
      await to.audio.play();
    } catch {
      if (token !== attempt) return;
      starting = false;
      to.failed = true;
      if (from.audio.ended) ended();
      return;
    }
    if (token !== attempt) return;
    const length = Math.max(0.02, Math.min(seconds, from.audio.duration - from.audio.currentTime));
    starting = false;
    fading = true;
    swap();
    current = to.item;
    place = 0;
    ramp(from, 0, length, () => {
      clear(from);
      fading = false;
    });
    ramp(to, 1, length);
    hooks.advanced(current);
  }

  function ended() {
    if (starting || !wanted) return; // `blend` or `resume` carry on
    const next = hooks.next();
    if (!next) {
      wanted = false;
      relax();
      hooks.finished();
      return;
    }
    if (next.loop) {
      place = active.audio.currentTime = 0;
      start(0);
    } else {
      load(next);
    }
    hooks.advanced(next);
  }

  function broken(deck) {
    deck.failed = true;
    // The other deck reports when its turn comes, a paused one when it is resumed.
    if (deck !== active || deck.item !== current || !wanted) return;
    settle();
    if (place > 0 && !current.retried) {
      // The file may have been rewritten under the player, for example with new tags.
      current.retried = true;
      attach(deck, current, place);
      start();
      return;
    }
    hooks.failed(current);
  }

  return {
    load,
    pause,
    resume,
    seek,
    /** The queue changed: forget a next song that is not next any more. */
    refresh() {
      if (!current) return;
      if (starting) settle();
      clearTimeout(alarm);
      if (!fading && !idle.timer && idle.item && hooks.next()?.uid !== idle.item.uid) clear(idle);
    },
    /** Closes the files of these songs. Returns whether the current one was among them. */
    release(ids) {
      if (!active) return false;
      if (idle.item && ids.has(idle.item.id)) {
        settle();
        clear(idle);
      }
      if (!current || !ids.has(current.id)) return false;
      this.unload();
      return true;
    },
    unload() {
      if (!current) return;
      settle();
      wanted = false;
      current = null;
      place = 0;
      clear(active);
      relax();
    },
    setVolume(value) {
      volume = value;
      master?.gain.setTargetAtTime(value, context.currentTime, 0.015);
    },
    /** Lets someone watch the sound until they call `stop`. `read` fills 1024 bytes, or returns false before the first sound. */
    listen() {
      let done = false;
      watching += 1;
      return {
        get rate() {
          return context.sampleRate;
        },
        read(bytes) {
          tap();
          analyser?.getByteFrequencyData(bytes);
          return analyser !== null;
        },
        stop() {
          if (done) return;
          done = true;
          watching -= 1;
          if (watching || !analyser) return;
          for (const deck of [active, idle]) deck.gain.disconnect(analyser);
          analyser = null;
        },
      };
    },
    setCrossfade(seconds) {
      crossfade = seconds;
      clearTimeout(alarm);
    },
    get position() {
      return current && active.item === current && !active.failed ? active.audio.currentTime : place;
    },
    get duration() {
      return duration();
    },
    /** There should be sound, but not enough of the song has arrived yet. */
    get waiting() {
      return wanted && current !== null && (active.item !== current || active.audio.readyState < 3);
    },
    /** End of the loaded part around the position, in seconds. */
    get buffered() {
      if (!current || active.item !== current) return 0;
      const { buffered, currentTime } = active.audio;
      for (let i = 0; i < buffered.length; i += 1) {
        if (buffered.start(i) <= currentTime + 0.1 && buffered.end(i) >= currentTime) return buffered.end(i);
      }
      return 0;
    },
    /** For tests and debugging. */
    inspect: () => ({
      wanted,
      starting,
      fading,
      context: context?.state ?? null,
      decks: [active, idle].map((d) => d && { id: d.item?.id ?? null, gain: d.gain?.gain.value ?? 0, paused: d.audio.paused, at: d.audio.currentTime }),
    }),
  };
}
