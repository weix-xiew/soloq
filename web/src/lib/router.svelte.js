import { parseRoute } from "./routes.js";

// The Navigation API already knows what a hash router needs: a stable key per history entry
// and whether there is anything to go back or forward to.
function read() {
  return {
    ...parseRoute(location.hash),
    path: location.hash.slice(1) || "/",
    entry: navigation.currentEntry?.key ?? "",
    canBack: navigation.canGoBack,
    canForward: navigation.canGoForward,
  };
}

let route = $state.raw(read());

function sync() {
  const now = read();
  if (now.entry !== route.entry || now.path !== route.path || now.canForward !== route.canForward) route = now;
}

navigation.addEventListener("currententrychange", sync);

export const router = {
  get name() {
    return route.name;
  },
  get params() {
    return route.params;
  },
  get query() {
    return route.query;
  },
  /** The whole route, for example "/search?q=abc". */
  get path() {
    return route.path;
  },
  get entry() {
    return route.entry;
  },
  get canBack() {
    return route.canBack;
  },
  get canForward() {
    return route.canForward;
  },
};

export function navigate(path) {
  if (path === (location.hash.slice(1) || "/")) return;
  history.pushState(null, "", `#${path}`);
  sync();
}

export function replace(path) {
  history.replaceState(null, "", `#${path}`);
  sync();
}

export function back() {
  if (navigation.canGoBack) history.back();
}

export function forward() {
  if (navigation.canGoForward) history.forward();
}
