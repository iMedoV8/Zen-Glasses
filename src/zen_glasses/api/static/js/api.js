const TOKEN_KEY = "zen.token";
const RETURN_PAGES = new Set(["/headset/", "/audience/", "/memory/"]);
const LIVE_PATHS = new Set(["/ws/glasses", "/ws/audience", "/ws/audio"]);

export class BrainError extends Error {
  constructor(status, code, message, retryAfter = null, details = null) {
    super(message);
    this.name = "BrainError";
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
    this.details = details;
  }
}

function savedToken() {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

function apiUrl(path) {
  const error = new BrainError(0, "INVALID_ADDRESS", "Use this brain's API address.");
  let url;
  try {
    url = new URL(path, window.location.origin);
  } catch {
    throw error;
  }
  if (url.origin !== window.location.origin || !url.pathname.startsWith("/api/") ||
      url.username || url.password) {
    throw error;
  }
  return url;
}

async function send(url, { method = "GET", json, form, signal }, token = null) {
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body = form;
  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(json);
  }

  let response;
  try {
    response = await fetch(url, { method, headers, body, signal, mode: "same-origin", redirect: "error" });
  } catch {
    throw new BrainError(0, "CONNECTION_LOST", "Lost the laptop. Check Wi-Fi.");
  }
  if (response.ok) return response;

  const payload = await response.json().catch(() => null);
  const { code, message, details } = payload?.error ?? {};
  const seconds = Number(response.headers.get("Retry-After"));
  throw new BrainError(
    response.status,
    typeof code === "string" ? code : "HTTP_ERROR",
    typeof message === "string" ? message : "The brain could not answer this request.",
    Number.isSafeInteger(seconds) && seconds > 0 ? seconds : null,
    details,
  );
}

export async function request(path, options = {}) {
  const url = apiUrl(path);
  try {
    const token = savedToken();
    if (!token) throw new BrainError(401, "NOT_PAIRED", "Pair with the brain first.");
    return await send(url, options, token);
  } catch (error) {
    if (error instanceof BrainError && error.status === 401) goToPair();
    throw error;
  }
}

export async function pair(code) {
  const response = await send(apiUrl("/api/pair"), { method: "POST", json: { code } });
  const result = await response.json().catch(() => null);
  if (typeof result?.token !== "string" || !result.token) {
    throw new BrainError(response.status, "INVALID_RESPONSE", "The brain did not send a pairing token.");
  }
  try {
    window.localStorage.setItem(TOKEN_KEY, result.token);
  } catch {
    throw new BrainError(0, "STORAGE_UNAVAILABLE", "This browser could not save the pairing token.");
  }
}

export function goToPair() {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Open pairing even when storage is unavailable.
  }
  const path = window.location.pathname;
  const next = path.endsWith("/") ? path : `${path}/`;
  const query = RETURN_PAGES.has(next) ? `?${new URLSearchParams({ next })}` : "";
  window.location.replace(`/pair/${query}`);
}

export function nextPage() {
  const path = new URLSearchParams(window.location.search).get("next");
  return RETURN_PAGES.has(path) ? path : null;
}

export function liveUrl(path) {
  if (!LIVE_PATHS.has(path)) {
    throw new BrainError(0, "INVALID_ADDRESS", "Use this brain's live connection address.");
  }
  const token = savedToken();
  if (!token) throw new BrainError(401, "NOT_PAIRED", "Pair with the brain first.");

  const url = new URL(path, `wss://${window.location.host}`);
  url.searchParams.set("token", token);
  return url.href;
}
