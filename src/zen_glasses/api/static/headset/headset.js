import { BrainError, request } from "/js/api.js";
import { LiveConnection } from "/js/live.js";
import { Camera, PictureSender } from "/headset/camera.js";
import { HeadsetView } from "/headset/cards.js";
import { Voice } from "/headset/voice.js";

const PAIRING_RETRY = 2000;
const BREAK_AFTER = 10 * 60 * 1000;
const NOTICE_TIME = 8000;
const REPLY_TIME = 10000;
const TEACHING_DONE_TIME = 4000;
const TEACH_HINT_STEADY = 800;
const TEACH_HINT_COOLDOWN = 4000;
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
let micState = "off";
let warnedSpeechUnavailable = false;
let teaching = null;
let teachingTimer;
let teachingHintTimer;
let lastSpokenHint;
let lastSpokenHintAt = -Infinity;
let teachingResultId = null;
let breakTimer;
let statusTimer;
let modelTimer;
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
const camera = new Camera(view.videos, cameraChanged);
const live = new LiveConnection("/ws/glasses", {
  opened() {
    live.send({ type: "hello", device: "phone-headset", mode: "headset" });
    sender.start();
  },
  closed() {
    sender.stop();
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
const sender = new PictureSender(view.videos[0], sendPicture, fail);
const voice = new Voice({
  state(state) {
    micState = state;
    view.showMic(state);
    showStatus();
  },
  reply(answer) {
    const said = answer.heard ? `\u201c${answer.heard}\u201d` : "Zen";
    spoken = { lead: { icon: answer.heard ? "mic" : "speech", text: said }, text: answer.reply, until: performance.now() + REPLY_TIME };
    showStatus();
  },
  diagnostics({ heard, wakes, uploadErrors, dropped }, speechUnavailable) {
    const wakeCount = `${wakes} ${wakes === 1 ? "wake" : "wakes"}`;
    const errorCount = `${uploadErrors} ${uploadErrors === 1 ? "error" : "errors"}`;
    const text = speechUnavailable ? SPEECH_UNAVAILABLE :
      `Voice: ${heard} heard · ${wakeCount} · ${errorCount} · ${dropped} dropped`;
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

function sendPicture(picture) {
  if (!live.send(picture)) return false;
  live.expectAnswer();
  return true;
}

function showAnswer(message) {
  if (message.type === "enrolment") return showTeaching(message);
  if (message.type === "cloud") return view.showCloud(message.state);
  if (message.type === "reminder") {
    view.showReminder(message.trigger?.id, message.text);
    spoken = { lead: { icon: "bell", text: message.trigger?.name ?? "Reminder" }, text: message.text, until: performance.now() + NOTICE_TIME };
    return showStatus();
  }
  if (message.type === "assistant") {
    if (spoken?.text === message.reply) return; // The voice reply already shows it.
    spoken = { lead: { icon: "speech", text: "Zen" }, text: message.reply, until: performance.now() + REPLY_TIME };
    return showStatus();
  }
  if (message.type !== "detections" && message.type !== "error") return;
  const picture = sender.answer(message);
  if (picture) live.answered();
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
  const previous = teaching;
  const sameEnrolment = previous && previous.id === message.id;
  if (!sameEnrolment) resetTeachingHints();
  if (teachingResultId !== message.id) teachingResultId = null;

  window.clearTimeout(teachingTimer);
  teaching = message;
  view.showTeaching(message);
  if (message.status === "learned" || message.status === "failed") {
    resetTeachingHints();
    // Keep the result ID after the panel hides so a late copy stays silent.
    if (teachingResultId !== message.id) {
      teachingResultId = message.id;
      if (message.message && !voice.isSpeaking) voice.speak(message.message);
    }
    if (message.status === "learned") seenMine = true;
    teachingTimer = window.setTimeout(() => {
      teaching = null;
      view.showTeaching(null);
    }, TEACHING_DONE_TIME);
    return;
  }

  const hint = message.status === "collecting" ? message.hint : null;
  // Repeated progress messages for the same hint leave its timer in place.
  if (hint && sameEnrolment && previous.status === "collecting" && hint === previous.hint) return;
  window.clearTimeout(teachingHintTimer);
  if (!hint || hint === lastSpokenHint) return;

  const delay = Math.max(TEACH_HINT_STEADY, lastSpokenHintAt + TEACH_HINT_COOLDOWN - performance.now());
  teachingHintTimer = window.setTimeout(() => {
    const text = teaching.message;
    if (!text || voice.isSpeaking) return;
    lastSpokenHint = hint;
    lastSpokenHintAt = performance.now();
    voice.speak(text);
  }, delay);
}

function resetTeachingHints() {
  window.clearTimeout(teachingHintTimer);
  lastSpokenHint = undefined;
  lastSpokenHintAt = -Infinity;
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
  if (!isOn && running) fail("The camera stopped. Press Start.");
}

function showStatus() {
  if (!running) return;
  const open = connection.state === "open";
  if (open) wasLive = true;
  view.showLink(open ? "live" : wasLive ? "off" : "connecting", sender.fps(), latency);
  // Labels disappear at once when the laptop is lost, so nothing out of date stays (Decision 22).
  const lost = !open && wasLive;
  view.showAlert(lost ? "Connection lost" : "", lost ? connection.reason || "Reconnecting… labels paused" : "");

  const now = performance.now();
  if (spoken && spoken.until < now) spoken = null;
  const portrait = !mono && window.innerHeight > window.innerWidth;
  let text = "";
  let lead = null;
  if (portrait) text = "Turn the phone sideways.";
  else if (lost) text = "";
  else if (micState === "needs-tap") text = "Tap to turn the mic back on";
  else if (!open) text = connection.reason || "Connecting to the laptop…";
  else if (notice === SPEECH_UNAVAILABLE) text = notice;
  else if (problem) text = problem;
  else if (micState === "awake") ({ text, lead } = { text: "Listening\u2026", lead: { icon: "mic", text: "Say a command" } });
  else if (spoken) ({ text, lead } = spoken);
  else if (notice) text = notice;
  else if (!seenMine && !teaching) text = TEACH_HINT;
  view.showMessage(text, lead);
  // Screen readers read this one. The two pictures cover it.
  const said = lost ? "Connection lost. Reconnecting." : lead ? `${lead.text}: ${text}` : text;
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
  for (const video of view.videos) video.play().catch(() => {}); // Muted videos can also start by themselves.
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
  window.removeEventListener("devicemotion", noteMotion);
  window.clearTimeout(teachingTimer);
  resetTeachingHints();
  teachingResultId = null;
  notice = "";
  problem = "";
  wasLive = false;
  latency = NaN;
  spoken = null;
  teaching = null;
  view.showTeaching(null);
  view.showAlert("");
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
