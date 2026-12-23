import { api } from "./api.js";

let data = $state.raw({ tracks: [], basedOn: [], updated: null });
let loading = $state(false);
let request = null;

export const recommendations = {
  get tracks() {
    return data.tracks;
  },
  get basedOn() {
    return data.basedOn;
  },
  get updated() {
    return data.updated;
  },
  get loading() {
    return loading;
  },
};

export function putRecommendations(next) {
  data = next;
}

/** Quiet on failure: the home screen simply has no suggestions then. */
export function loadRecommendations() {
  request ??= (async () => {
    loading = true;
    try {
      putRecommendations(await api.get("/api/recommendations"));
    } catch {
      // Offline or nothing to go by. The `recommendations` event fills this in later.
    } finally {
      loading = false;
      request = null;
    }
  })();
  return request;
}
