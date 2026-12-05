import { BrainError, request } from "/js/api.js";
import { LiveConnection } from "/js/live.js";
import { Camera, PictureSender } from "/headset/camera.js";
import { HeadsetView } from "/headset/cards.js";
import { Voice } from "/headset/voice.js";
import { diag, sampleMemory, setDiagnosticSender } from "/headset/diag.js";

const PAIRING_RETRY = 2000;
const BREAK_AFTER = 10 * 60 * 1000;
const NOTICE_TIME = 8000;
const REPLY_TIME = 10000;
const REPLY_DEDUP_TIME = 2000;
const TEACHING_DONE_TIME = 4000;
const TEACHING_RECONNECT_LIMIT = 2000;
const TEACHING_STATES = new Set(["preparing", "collecting", "saving", "learned", "failed"]);
const TEACH_HINT = "Hold an item on the dot · say “Hey Zen, this is my …”";
const SPEECH_UNAVAILABLE = "Voice: laptop speech model not ready";
const CAMERA_ERRORS = {
  NotAllowedError: "Allow the camera in your browser, then press Start.",
  NotFoundError: "No camera was found.",
  NotReadableError: "Another app may be using the camera. Close it, then press Start.",
  OverconstrainedError: "Stereo needs a rear camera.",
};

const setup = document.querySelector("#headset-setup");
const startButton = document.querySelector("#headset-start");
const pageMessage = document.querySelector("#headset-message");
const pageCameraSign = document.querySelector("#camera-sign");
const root = document.querySelector("#headset-view");
const mono = new URLSearchParams(window.location.search).get("mono") === "1";

// The phone stays in the box, so a hidden page starts again by itself when it is shown.
let wanted = false;
let running = false;
let runNumber = 0; // Work that finishes after a newer start or stop is dropped.
let motionAllowed = false;
let motionNoticeShown = false;
let connection = { state: "connecting", reason: "" };
let wasLive = false;
let problem = "";
let notice = "";
let noticeTimer;
let latency = NaN;
let seenMine = false;
let spoken = null; // The latest reply or reminder: { lead, text, until }.
const assistantReplies = new Map();
let micState = "off";
let warnedSpeechUnavailable = false;
let teaching = null;
let teachingTimer;
const teachingVersions = new Map();
let breakTimer;
let statusTimer;
let modelTimer;
let memoryTimer;
let wakeLock = null;

const FIT_KEY = "zen.fit";
const HOLD_FOR_FIT = 900; // Press and hold the view this long to open the Fit panel.

// The eye spacing and picture size are saved on this phone only (screen-stereo-view).
function loadFit() {
  try {
    const saved = JSON.parse(window.localStorage.getItem(FIT_KEY) ?? "null");
    if (saved && Number.isFinite(saved.mm) && Number.isFinite(saved.size)) {
      return { mm: Math.min(75, Math.max(50, Math.round(saved.mm))), size: Math.min(1.4, Math.max(0.7, saved.size)), saved: true };
    }
  } catch {
    // A private window may refuse storage; the defaults still work.
  }
  return { mm: 60, size: 1, saved: false };
}

function saveFit(fit) {
  try {
    window.localStorage.setItem(FIT_KEY, JSON.stringify({ mm: fit.mm, size: fit.size }));
  } catch {
    // Not saved; it still applies until the page closes.
  }
}

const view = new HeadsetView(root, document.querySelector("#headset-eye"), mono);
const fitVoice = root.querySelectorAll("[data-fit-voice]");
let fit = loadFit();
let fitOpen = false;
view.setFit(fit);
const camera = new Camera(view.videos, cameraChanged, (restarting) => {
  if (restarting) view.clear();
  else voice.cameraReady();
  showStatus();
}, fail);
const live = new LiveConnection("/ws/glasses", {
  opened() {
    if (teaching) teachingTimer = window.setTimeout(clearTeaching, TEACHING_RECONNECT_LIMIT);
    if (!live.send({ type: "hello", device: "phone-headset", mode: "headset" })) return;
    diag("socket_open", "glasses");
    setDiagnosticSender((message) => live.send(message));
    sender.start();
  },
  closed() {
    setDiagnosticSender(null);
    diag("socket_close", "glasses");
    sender.stop();
    window.clearTimeout(teachingTimer);
    if (teaching) {
      teaching = { ...teaching, status: "reconnecting", message: "", hint: undefined };
      diag("teaching_status", "reconnecting");
      view.showTeaching(teaching);
    }
    voice.cancelSpeech();
    view.clear();
    problem = "";
    showStatus();
  },
  message: showAnswer,
  changed(state, reason) {
    connection = { state, reason };
    showStatus();
  },
});
const sender = new PictureSender(camera, (picture) => live.send(picture));
const voice = new Voice({
  cameraRecovering: () => camera.restarting,
  resumeVideo: () => camera.resumePaused(),
  state(state) {
    micState = state;
    if (state === "unavailable") spoken = null;
    view.showMic(state);
    showStatus();
  },
  reply: showReply,
  diagnostics({ heard, wakes, commands, uploadErrors, dropped }, speechUnavailable, mode) {
    let text;
    if (mode === "live") text = `Voice: live · ${wakes} wakes · ${commands} commands · ${dropped} dropped`;
    else if (mode === "clips") text = "Voice: clips mode";
    else if (speechUnavailable) text = SPEECH_UNAVAILABLE;
    else {
      const wakeCount = `${wakes} ${wakes === 1 ? "wake" : "wakes"}`;
      const errorCount = `${uploadErrors} ${uploadErrors === 1 ? "error" : "errors"}`;
      text = `Voice: ${heard} heard · ${wakeCount} · ${errorCount} · ${dropped} dropped`;
    }
    for (const eye of fitVoice) {
      if (eye.textContent !== text) eye.textContent = text;
    }
    if (speechUnavailable && !warnedSpeechUnavailable) {
      warnedSpeechUnavailable = true;
      showNotice(SPEECH_UNAVAILABLE);
    }
  },
  problem: (text) => showNotice(text),
});

function showReply(answer) {
  const said = answer.heard ? `\u201c${answer.heard}\u201d` : "Zen";
  spoken = { lead: { icon: answer.heard ? "mic" : "speech", text: said }, text: answer.reply, until: performance.now() + REPLY_TIME };
  showStatus();
}

function showAnswer(message) {
  if (message.type === "enrolment") return showTeaching(message);
  if (message.type === "cloud") return view.showCloud(message.state);
  if (message.type === "voice") return voice.receiveVoiceState(message.state);
  if (message.type === "reminder") {
    view.showReminder(message.trigger?.id, message.text);
    spoken = { lead: { icon: "bell", text: message.trigger?.name ?? "Reminder" }, text: message.text, until: performance.now() + NOTICE_TIME };
    return showStatus();
  }
  if (message.type === "assistant") {
    const { reply } = message;
    if (typeof reply !== "string" || !reply) return;
    const now = performance.now();
    for (const [text, until] of assistantReplies) {
      if (until <= now) assistantReplies.delete(text);
    }
    if (assistantReplies.has(reply)) return;
    assistantReplies.set(reply, now + REPLY_DEDUP_TIME);
    showReply(message);
    if (message.speak === true) voice.speak(reply);
    return;
  }
  if (message.type !== "detections" && message.type !== "error") return;
  // An older brain gives this reply for diagnostics it does not understand.
  if (message.type === "error" && message.frame_id == null && message.code === "VALIDATION_ERROR" &&
      message.message === "Send a valid hello, frame or tap.") return;
  const picture = sender.answer(message);
  if (message.frame_id != null && !picture) return; // The frame has already timed out.
  if (message.type === "error") {
    view.clear();
    problem = message.code === "MODEL_NOT_READY" ? "Getting ready…" : message.message;
  } else if (picture) {
    problem = "";
    latency = message.latency_ms;
    if (view.showDetections(message.items, picture)) seenMine = true;
  }
  showStatus();
}

function showTeaching(message) {
  const version = message.version ?? 0; // The earlier brain can still send unversioned progress.
  if (version < (teachingVersions.get(message.id) ?? 0)) return;
  teachingVersions.set(message.id, version);

  window.clearTimeout(teachingTimer);
  if (teaching?.status !== message.status && TEACHING_STATES.has(message.status)) {
    diag("teaching_status", message.status);
  }
  teaching = message;
  view.showTeaching(message);
  if (message.status === "learned" || message.status === "failed") {
    voice.speakTeachingResult(message.id, message.message);
    if (message.status === "learned") seenMine = true;
    teachingTimer = window.setTimeout(clearTeaching, TEACHING_DONE_TIME);
  }
}

function clearTeaching() {
  teaching = null;
  view.showTeaching(null);
}

async function showModel() {
  try {
    const answer = await (await request("/api/models")).json();
    const active = answer.models?.find((model) => model.slot === answer.object_model);
    view.showModel(active?.trained_by ?? null);
  } catch {
    view.showModel(null);
  }
}

function cameraChanged(isOn) {
  pageCameraSign.hidden = !isOn;
  view.showCamera(isOn);
}

function showStatus() {
  if (!running) return;
  const open = connection.state === "open";
  if (open) wasLive = true;
  view.showLink(open ? "live" : wasLive ? "off" : "connecting", sender.fps(), latency);
  // Labels disappear at once when the laptop is lost, so nothing out of date stays (Decision 22).
  const lost = !open && wasLive;
  const showLostAlert = lost && !teaching; // The centre alert would cover the teaching card.
  const cameraAlert = camera.restarting ? "Camera restarting…" : "";
  view.showAlert(cameraAlert || (showLostAlert ? "Connection lost" : ""),
    !cameraAlert && showLostAlert ? connection.reason || "Reconnecting… labels paused" : "");

  const now = performance.now();
  if (spoken && spoken.until < now) spoken = null;
  const portrait = !mono && window.innerHeight > window.innerWidth;
  let text = "";
  let lead = null;
  if (portrait) text = "Turn the phone sideways.";
  else if (lost) text = teaching ? connection.reason : "";
  else if (micState === "needs-tap") text = "Tap to turn the mic back on";
  else if (!open) text = connection.reason || "Connecting to the laptop…";
  else if (notice === SPEECH_UNAVAILABLE) text = notice;
  else if (problem) text = problem;
  else if (micState === "awake") ({ text, lead } = { text: "Listening\u2026", lead: { icon: "mic", text: "Say a command" } });
  else if (micState === "thinking") text = "Thinking…";
  else if (micState === "restarting") text = "Voice restarting";
  else if (micState === "unavailable") text = "Voice unavailable";
  else if (spoken) ({ text, lead } = spoken);
  else if (notice) text = notice;
  else if (!seenMine && !teaching) text = TEACH_HINT;
  view.showMessage(text, lead);
  // Screen readers read this one. The two pictures cover it.
  const said = cameraAlert || (lost ? "Connection lost. Reconnecting." : lead ? `${lead.text}: ${text}` : text);
  if (pageMessage.textContent !== said) pageMessage.textContent = said;
}

function showNotice(text) {
  notice = text;
  window.clearTimeout(noticeTimer);
  noticeTimer = window.setTimeout(() => {
    notice = "";
    showStatus();
  }, NOTICE_TIME);
  showStatus();
}

async function askForMotion() {
  const Motion = window.DeviceMotionEvent;
  if (!Motion) return false;
  if (typeof Motion.requestPermission !== "function") return true;
  try {
    return (await Motion.requestPermission()) === "granted"; // iPhone asks only after a tap.
  } catch {
    return false;
  }
}

async function keepAwake(number) {
  try {
    const lock = await navigator.wakeLock?.request("screen");
    if (!lock) return;
    if (number === runNumber && running) wakeLock = lock;
    else await lock.release();
  } catch {
    // Some browsers cannot keep the screen awake.
  }
}

function noteMotion(event) {
  view.noteMotion(event.rotationRate);
}

async function begin() {
  stop();
  const number = runNumber;
  startButton.disabled = true;
  pageMessage.textContent = "Opening the camera…";
  try {
    if (!(await camera.start(mono)) || number !== runNumber) return;
  } catch (error) {
    if (number === runNumber) fail(CAMERA_ERRORS[error.name] ?? error.message ?? "Could not open the camera.");
    return;
  }

  running = true;
  setup.hidden = true;
  root.hidden = false;
  camera.activate();
  view.layout();
  if (motionAllowed) {
    window.addEventListener("devicemotion", noteMotion);
  } else if (!motionNoticeShown) {
    motionNoticeShown = true;
    showNotice("Motion is off. Cards stay on when you turn.");
  }
  breakTimer = window.setTimeout(() => showNotice("10 minutes so far. Take a short break."), BREAK_AFTER);
  statusTimer = window.setInterval(showStatus, 500);
  modelTimer = window.setInterval(showModel, 15000); // Follows a model switch on the laptop.
  memoryTimer = window.setInterval(() => {
    if (running && !document.hidden) sampleMemory();
  }, 10000);
  keepAwake(number);
  showModel();
  live.start();
  voice.start();
  if (!fit.saved && !mono) showNotice("Hold the view for a second to fit it to your VR box.");
}

function stop() {
  running = false;
  runNumber += 1;
  window.clearTimeout(noticeTimer);
  window.clearTimeout(breakTimer);
  window.clearInterval(statusTimer);
  window.clearInterval(modelTimer);
  window.clearInterval(memoryTimer);
  window.removeEventListener("devicemotion", noteMotion);
  window.clearTimeout(teachingTimer);
  notice = "";
  problem = "";
  wasLive = false;
  latency = NaN;
  spoken = null;
  clearTeaching();
  view.showAlert("");
  if (live.isOpen) diag("socket_close", "glasses stopped");
  setDiagnosticSender(null);
  live.stop();
  sender.stop();
  view.clear();
  view.showMessage("");
  camera.stop();
  voice.stop();
  wakeLock?.release().catch(() => {});
  wakeLock = null;
}

function fail(text) {
  wanted = false;
  stop();
  root.hidden = true;
  setup.hidden = false;
  startButton.disabled = false;
  pageMessage.textContent = text;
}

async function checkPairing() {
  try {
    await request("/api/models"); // A 401 opens /pair.
    startButton.disabled = false;
    pageMessage.textContent = "";
  } catch (error) {
    pageMessage.textContent = error instanceof BrainError ? error.message : "Could not check pairing.";
    if (!(error instanceof BrainError && error.status === 401)) window.setTimeout(checkPairing, PAIRING_RETRY);
  }
}

startButton.addEventListener("click", async () => {
  startButton.disabled = true;
  wanted = true;
  voice.unlock(); // Sound and speech need this tap on iPhone.
  motionAllowed = await askForMotion();
  if (wanted && !document.hidden) begin();
});

// Tap anywhere on the view to talk (Decision 15). Press and hold to fit the view to the VR box.
let holdTimer;
let held = false;
root.addEventListener("pointerdown", () => {
  held = false;
  window.clearTimeout(holdTimer);
  holdTimer = window.setTimeout(() => {
    held = true;
    fitOpen = true;
    view.showFit(fit);
  }, HOLD_FOR_FIT);
});
for (const name of ["pointerup", "pointercancel", "pointerleave"]) {
  root.addEventListener(name, () => window.clearTimeout(holdTimer));
}
root.addEventListener("click", (event) => {
  const action = event.target.closest?.("[data-action]")?.dataset.action;
  if (micState === "needs-tap" && (action || held || fitOpen)) voice.unlock();
  if (action) {
    const steps = {
      "spacing-down": () => (fit.mm = Math.max(50, fit.mm - 1)),
      "spacing-up": () => (fit.mm = Math.min(75, fit.mm + 1)),
      "size-down": () => (fit.size = Math.max(0.7, Math.round((fit.size - 0.05) * 100) / 100)),
      "size-up": () => (fit.size = Math.min(1.4, Math.round((fit.size + 0.05) * 100) / 100)),
      "fit-done": () => {
        fitOpen = false;
        fit.saved = true;
      },
    };
    steps[action]?.();
    saveFit(fit);
    view.setFit(fit);
    view.showFit(fitOpen ? fit : null);
    return;
  }
  if (held || fitOpen) return; // A long press opens Fit; it does not talk.
  voice.wake();
});

document.addEventListener("visibilitychange", () => {
  diag(document.hidden ? "page_hidden" : "page_visible");
  if (document.hidden) stop();
  else if (wanted) begin();
});
window.addEventListener("pagehide", stop);
window.addEventListener("pageshow", (event) => {
  if (event.persisted && wanted && !document.hidden) begin(); // The browser kept the page in memory.
});
window.addEventListener("resize", () => {
  view.layout();
  showStatus();
});
for (const event of ["loadedmetadata", "resize"]) {
  view.videos[0].addEventListener(event, () => view.layout());
}

if (window.location.pathname === "/headset") {
  const { search, hash } = window.location;
  window.history.replaceState(null, "", `/headset/${search}${hash}`);
}
checkPairing();
