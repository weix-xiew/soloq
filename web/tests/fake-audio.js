// A clockwork replacement for the audio parts of the browser: time only passes in `tick()`.
export const audios = [];
const broken = new Set();

/** Files that fail to load. */
export const breakFiles = (...ids) => ids.forEach((id) => broken.add(`/media/${id}`));

class FakeAudio extends EventTarget {
  #src = "";
  #now = 0;
  paused = true;
  ended = false;
  error = null;
  duration = NaN;
  buffered = { length: 0 };

  constructor() {
    super();
    audios.push(this);
  }
  get src() {
    return this.#src;
  }
  set src(url) {
    this.#src = url;
    this.#now = 0;
    this.paused = true;
    this.ended = false;
    this.error = null;
    this.duration = 200;
    if (broken.has(url)) {
      queueMicrotask(() => {
        this.error = { code: 4 };
        this.dispatchEvent(new Event("error"));
      });
    }
  }
  get currentTime() {
    return this.#now;
  }
  set currentTime(value) {
    this.#now = value;
    this.ended = false;
  }
  removeAttribute() {
    this.#src = "";
    this.duration = NaN;
  }
  load() {}
  async play() {
    if (broken.has(this.#src)) throw new DOMException("no", "NotSupportedError");
    this.paused = false;
  }
  pause() {
    this.paused = true;
  }
  pass(seconds) {
    if (this.paused || !this.#src) return;
    this.#now = Math.min(this.duration, this.#now + seconds);
    this.dispatchEvent(new Event("timeupdate"));
    if (this.#now < this.duration) return;
    this.paused = this.ended = true;
    this.dispatchEvent(new Event("ended"));
  }
}

class FakeParam {
  value = 0;
  cancelScheduledValues() {}
  setTargetAtTime(value) {
    this.value = value;
  }
  setValueCurveAtTime(curve) {
    this.value = curve.at(-1);
  }
}

const node = () => ({
  gain: new FakeParam(),
  heardBy: new Set(),
  connect(to) {
    this.heardBy.add(to);
    return to;
  },
  disconnect(to) {
    this.heardBy.delete(to);
  },
});

/** Every analyser that was made, with the loudness it reports. */
export const analysers = [];

export const gains = [];

class FakeContext {
  state = "running";
  currentTime = 0;
  sampleRate = 48000;
  createGain() {
    const made = node();
    gains.push(made);
    return made;
  }
  createAnalyser() {
    const made = { getByteFrequencyData: (bytes) => bytes.fill(200) };
    analysers.push(made);
    return made;
  }
  createMediaElementSource = node;
  async resume() {
    this.state = "running";
  }
  async suspend() {
    this.state = "suspended";
  }
}

export const settle = async () => {
  for (let i = 0; i < 5; i += 1) await new Promise(setImmediate);
};

/** Lets `seconds` of music play in quarter-second steps. */
export async function tick(seconds) {
  for (let t = 0; t < seconds; t += 0.25) {
    for (const audio of audios) audio.pass(0.25);
    await settle();
  }
}

export function install() {
  const session = { setActionHandler: (name, handler) => (session[name] = handler), setPositionState() {} };
  Object.defineProperty(navigator, "mediaSession", { value: session, configurable: true });
  Object.assign(globalThis, {
    Audio: FakeAudio,
    AudioContext: FakeContext,
    MediaMetadata: class {
      constructor(data) {
        Object.assign(this, data);
      }
    },
    document: Object.assign(new EventTarget(), { visibilityState: "visible" }),
    location: { href: "http://127.0.0.1/" },
    requestAnimationFrame: () => 0,
    addEventListener() {},
  });
  return session;
}
