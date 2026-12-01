import { BrainError, request } from "/js/api.js";
import { LiveConnection } from "/js/live.js";
import { Camera, PictureSender } from "/headset/camera.js";
import { HeadsetView } from "/headset/cards.js";

const PAIRING_RETRY = 2000;
const BREAK_AFTER = 10 * 60 * 1000;
const NOTICE_TIME = 8000;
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
let problem = "";
let notice = "";
let noticeTimer;
let breakTimer;
let statusTimer;
let wakeLock = null;

const view = new HeadsetView(root, document.querySelector("#headset-eye"), mono);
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

function sendPicture(picture) {
  if (!live.send(picture)) return false;
  live.expectAnswer();
  return true;
}

function showAnswer(message) {
  if (message.type !== "detections" && message.type !== "error") return; // Task 404 shows the others.
  const picture = sender.answer(message);
  if (picture) live.answered();
  if (message.type === "error") {
    view.clear();
    problem = message.code === "MODEL_NOT_READY" ? "Getting ready…" : message.message;
  } else if (picture) {
    problem = "";
    view.showDetections(message.items, picture);
  }
  showStatus();
}

function cameraChanged(isOn) {
  pageCameraSign.hidden = !isOn;
  view.showCamera(isOn);
  if (!isOn && running) fail("The camera stopped. Press Start.");
}

function showStatus() {
  if (!running) return;
  const names = { connecting: "Connecting…", reconnecting: "Reconnecting…" };
  view.showConnection(names[connection.state] ?? `Connected · ${sender.fps().toFixed(1)} fps`);
  const portrait = !mono && window.innerHeight > window.innerWidth;
  const text = portrait ? "Turn the phone sideways." : connection.reason || problem || notice;
  view.showMessage(text);
  // Screen readers read this one. The two pictures cover it.
  if (pageMessage.textContent !== text) pageMessage.textContent = text;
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
  keepAwake(number);
  live.start();
}

function stop() {
  running = false;
  runNumber += 1;
  window.clearTimeout(noticeTimer);
  window.clearTimeout(breakTimer);
  window.clearInterval(statusTimer);
  window.removeEventListener("devicemotion", noteMotion);
  notice = "";
  problem = "";
  live.stop();
  sender.stop();
  view.clear();
  view.showMessage("");
  camera.stop();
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
  motionAllowed = await askForMotion();
  if (wanted && !document.hidden) begin();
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
