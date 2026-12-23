export class ApiError extends Error {
  constructor(code, message, status) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
  }
}

/** `options` go to fetch, for example `{signal}` or `{keepalive: true}`. A Blob body is sent as it is. */
async function request(method, path, body, options) {
  const init = { method, headers: {}, ...options };
  if (body instanceof Blob) {
    init.body = body;
    init.headers["Content-Type"] = body.type || "application/octet-stream";
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers["Content-Type"] = "application/json";
  }
  let response;
  try {
    response = await fetch(path, init);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new ApiError("unreachable", "SoloQ stopped responding. Close it and open it again.", 0);
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(data?.error ?? "internal", data?.message ?? "Something went wrong. Try again.", response.status);
  }
  return data;
}

export const api = {
  get: (path, options) => request("GET", path, undefined, options),
  post: (path, body, options) => request("POST", path, body, options),
  put: (path, body, options) => request("PUT", path, body, options),
  patch: (path, body, options) => request("PATCH", path, body, options),
  del: (path, body, options) => request("DELETE", path, body, options),
};

export function coverUrl(id, small = false) {
  return id ? `/covers/${id}${small ? "?s" : ""}` : null;
}

const RESIZABLE = /^https?:\/\/[^/]*\.(?:googleusercontent|ggpht)\.com\//;

export function thumbUrl(url, size) {
  if (!url || !RESIZABLE.test(url)) return url ?? null;
  const px = Math.round(size);
  return `${url.replace(/=[^=/?#]*$/, "")}=w${px}-h${px}-p-l90-rj`;
}
