// The paired laptop receives lifecycle events only, with no media or command content.
const EVENTS = new Set([
  "page_start", "page_hidden", "page_visible", "socket_open", "socket_close",
  "camera_start", "camera_ended", "camera_muted", "camera_unmuted", "camera_restart", "camera_failed",
  "video_pause", "video_stalled", "video_frozen", "video_play_failed",
  "mic_start", "mic_ended", "mic_muted", "mic_unmuted", "audio_context",
  "speech_start", "speech_end", "teaching_status", "voice_state", "js_error", "promise_rejection", "memory",
]);
const QUEUE_LIMIT = 50;
const RATE_LIMIT = 10;
const SECOND = 1000;
const page = Math.floor(Math.random() * 36 ** 8).toString(36).padStart(8, "0");
const queue = [];
const sentAt = [];
let send = null;
let timer;
let flushing = false;
const loadedAt = Date.now();

function clock() {
  try {
    const now = typeof performance !== "undefined" ? performance.now?.() : undefined;
    if (Number.isFinite(now)) return now;
  } catch {
    // Use elapsed wall time if the browser does not provide a performance clock.
  }
  return Math.max(0, Date.now() - loadedAt);
}

export function setDiagnosticSender(sender) {
  send = sender;
  try {
    window.clearTimeout(timer);
    flush();
  } catch {
    // Leave queued messages for the next flush.
  }
}

export function diag(event, detail = "") {
  try {
    if (!EVENTS.has(event)) return;
    // Callers supply fixed states or numbers. Strip URLs before replacing punctuation.
    const safe = typeof detail === "string" ? detail
      .replace(/(?:\b[a-z][a-z\d+.-]*:\/\/|\b(?:blob|data|mailto):|\bwww\.)\S+/gi, "")
      .replace(/[^a-z\d ._:/-]/gi, "_").slice(0, 60) : "";
    if (queue.length === QUEUE_LIMIT) queue.shift();
    queue.push({ type: "diag", page, t: Math.round(clock()), event, detail: safe });
    flush();
  } catch {
    // Diagnostics must never interrupt the page.
  }
}

function flush() {
  if (flushing || !send || !queue.length) return;
  flushing = true;
  try {
    window.clearTimeout(timer);
    while (send && queue.length) {
      const now = clock();
      while (sentAt.length && now - sentAt[0] >= SECOND) sentAt.shift();
      if (sentAt.length === RATE_LIMIT) {
        timer = window.setTimeout(flush, Math.ceil(SECOND - (now - sentAt[0])));
        return;
      }
      const pending = queue[0];
      if (!send(pending)) return;
      if (queue[0] === pending) queue.shift();
      sentAt.push(now);
    }
  } catch {
    // Diagnostics must never interrupt capture. A new connection will try the queue again.
  } finally {
    flushing = false;
  }
}

const ERROR_NAMES = new Set([
  "Error", "TypeError", "ReferenceError", "RangeError", "SyntaxError", "URIError", "EvalError",
  "AggregateError", "DOMException", "AbortError", "NotAllowedError", "NotFoundError",
  "NotReadableError", "NotSupportedError", "OverconstrainedError", "InvalidStateError",
  "SecurityError", "NetworkError", "QuotaExceededError", "OperationError", "TimeoutError",
]);
// A message can contain a value from a command, a file, or a URL. Keep only known browser
// wording and bounded numeric error codes. Arbitrary messages contribute only an error name.
const BROWSER_MESSAGE = /^(?:Cannot read propert(?:y|ies) of (?:undefined|null)|undefined is not an object|null is not an object|The operation (?:was aborted|is insecure|failed with error [0-9]{1,6})|Load failed|Failed to fetch|Script error)(?=$|[ .:(])/;

export function diagnosticErrorName(error) {
  try {
    const name = error?.name;
    return ERROR_NAMES.has(name) ? name : "Error";
  } catch {
    return "Error";
  }
}

export function diagnosticError(error) {
  const name = diagnosticErrorName(error);
  try {
    const message = error?.message;
    const prefix = typeof message === "string" ? BROWSER_MESSAGE.exec(message)?.[0] : "";
    return prefix ? `${name}: ${prefix.slice(0, 40)}` : name;
  } catch {
    return name;
  }
}

export function sampleMemory() {
  try {
    const used = performance.memory?.usedJSHeapSize;
    if (Number.isFinite(used)) diag("memory", `${Math.round(used / 1024 ** 2)} MB`);
  } catch {
    // Memory statistics are optional.
  }
}

try {
  window.addEventListener("error", (event) => diag("js_error", diagnosticError(event.error ?? event)));
  window.addEventListener("unhandledrejection", (event) => diag("promise_rejection", diagnosticError(event.reason)));
} catch {
  // Call sites can still report errors without global listeners.
}

let navigation = "navigate";
try {
  if (performance.getEntriesByType?.("navigation")?.[0]?.type === "reload") navigation = "reload";
} catch {
  // Navigation timing is optional.
}
diag("page_start", navigation);
