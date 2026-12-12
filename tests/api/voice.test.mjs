import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = (name) => readFileSync(
  new URL(`../../src/zen_glasses/api/static${name.startsWith("/") ? name : `/headset/${name}.js`}`, import.meta.url),
  "utf8",
);
const WAKE = "/api/assistant/listen";
const COMMAND = "/api/assistant/voice";
const MODEL_NOT_READY = "Voice: laptop speech model not ready";
const TAP_TO_RESUME = "Tap to turn the mic back on";
const settle = () => new Promise((resolve) => setImmediate(resolve));

async function headset({
  sampleRate = 48000, blocked = false, page = false, heartbeat = true, ready = true, frameSendFails = false,
  streaming = false, audioOutcomes = [], workletFails = false,
  cameraOutcomes = [], videoFrames = false, eyes = 1, navigation = "navigate", memory,
  autoStart = true, motion, unlockError, clearView, stopError, performanceOverrides,
} = {}) {
  const requests = [];
  const tracks = [];
  const spoken = [];
  const states = [];
  const diagnostics = [];
  const replies = [];
  const fit = [{}, {}];
  const messages = [];
  let processor;
  let audio;
  const sockets = [];
  const teaching = [];
  const reminders = [];
  const detections = [];
  const alerts = [];
  const cancellations = [];
  const pageMessages = [];
  const workletModules = [];
  const micConstraints = [];
  const cameras = [];
  const videos = [];
  let worklet;
  let playing;
  let frameSendError;
  let now = 1000;

  class Track extends EventTarget {
    readyState = "live";
    muted = false;

    stop() {
      this.readyState = "ended";
    }
  }

  class AudioContext extends EventTarget {
    state = "suspended";
    resumes = 0;
    sampleRate = sampleRate;
    audioWorklet = streaming ? {
      async addModule(url) {
        workletModules.push(url);
        if (workletFails) throw new Error("Worklet could not load");
      },
    } : undefined;

    constructor() {
      super();
      audio = this;
    }

    change(state) {
      if (this.state === state) return;
      this.state = state;
      this.dispatchEvent(new Event("statechange"));
    }

    async resume() {
      this.resumes += 1;
      if (blocked === "pending") return new Promise(() => {});
      if (blocked) throw new Error("Needs a gesture");
      this.change("running");
    }

    async suspend() {
      this.change("suspended");
    }

    createScriptProcessor() {
      processor = { connect() {}, disconnect() {} };
      return processor;
    }

    createMediaStreamSource() {
      return { connect() {}, disconnect() {} };
    }
  }

  const document = new EventTarget();
  document.hidden = false;
  const startButton = new EventTarget();
  let started;
  const addStartListener = startButton.addEventListener.bind(startButton);
  startButton.addEventListener = (type, listener) => addStartListener(type, (event) => {
    started = listener(event);
    started?.catch(() => {}); // A failed click is asserted through the page below.
  });
  const root = new EventTarget();
  root.querySelectorAll = (selector) => selector === "[data-fit-voice]" ? fit : [];
  const setup = {};
  const pageMessage = {
    get textContent() { return pageMessages.at(-1); },
    set textContent(text) { pageMessages.push(text); },
  };
  const nodes = {
    "#headset-start": startButton, "#headset-view": root, "#headset-setup": setup, "#headset-message": pageMessage,
  };
  document.querySelector = (selector) => nodes[selector] ?? {};
  document.createElement = () => ({
    getContext: () => ({ drawImage() {} }),
    toDataURL: () => "data:image/jpeg;base64,AA==",
  });

  let timerId = 0;
  const timers = new Map();
  const window = new EventTarget();
  Object.assign(window, {
    AudioContext,
    DeviceMotionEvent: motion,
    AudioWorkletNode: streaming ? class {
      port = {};
      disconnected = false;
      constructor() { worklet = this; }
      connect() {}
      disconnect() { this.disconnected = true; }
    } : undefined,
    innerWidth: 852,
    innerHeight: 393,
    location: { search: "?mono=1", pathname: "/headset/", origin: "https://laptop.test", host: "laptop.test" },
    localStorage: { getItem: (key) => key === "zen.token" ? "fake" : null },
    setTimeout(callback, delay) {
      timers.set(++timerId, { callback, at: now + delay });
      return timerId;
    },
    clearTimeout: (id) => timers.delete(id),
    setInterval(callback, delay) {
      timers.set(++timerId, { callback, at: now + delay, delay });
      return timerId;
    },
    clearInterval: (id) => timers.delete(id),
    speechSynthesis: {
      speak(line) {
        if (unlockError && line.text === "") throw unlockError;
        spoken.push(line);
        playing = line;
      },
      cancel() {
        if (playing) cancellations.push(playing.text);
        playing = null;
      },
    },
  });

  class WebSocket extends EventTarget {
    static OPEN = 1;
    readyState = 0;
    sent = [];
    closeCount = 0;
    bufferedAmount = 0;

    constructor(url) {
      super();
      this.url = new URL(url);
      this.at = now;
      sockets.push(this);
      const isAudio = this.url.pathname === "/ws/audio";
      const outcome = isAudio ? audioOutcomes.shift() : undefined;
      if (outcome === "timeout") return;
      this.openTimer = window.setTimeout(() => {
        if (outcome === "refused") return this.close(1006);
        this.readyState = WebSocket.OPEN;
        this.dispatchEvent(new Event("open"));
        if (outcome === "busy") return this.close(4409);
        if (heartbeat && !isAudio) this.pulse();
      }, 0);
    }

    pulse() {
      this.pulseTimer = window.setTimeout(() => {
        this.receive({ type: "heartbeat", t: now });
        this.pulse();
      }, 1000);
    }

    send(raw) {
      if (typeof raw !== "string") {
        this.sent.push(raw);
        return;
      }
      const message = JSON.parse(raw);
      if (message.type === "frame" && frameSendFails) {
        frameSendFails = false;
        frameSendError = new Error("Send failed");
        throw frameSendError;
      }
      this.sent.push({ ...message, at: now });
    }

    receive(message) {
      this.dispatchEvent(new MessageEvent("message", { data: JSON.stringify(message) }));
    }

    close(code = 1000) {
      this.closeCount += 1;
      this.readyState = 3;
      window.clearTimeout(this.openTimer);
      window.clearTimeout(this.pulseTimer);
      this.dispatchEvent(Object.assign(new Event("close"), { code }));
    }
  }

  const sandbox = vm.createContext({
    AbortController, Blob, FormData, Headers, URL, URLSearchParams, WebSocket, window, document,
    HTMLMediaElement: { HAVE_CURRENT_DATA: 2 },
    performance: { now: () => now, getEntriesByType: () => [{ type: navigation }], memory },
    fetch(url, { body, signal }) {
      if (url.pathname === "/api/models") return Promise.resolve({ ok: true, json: async () => ({}) });
      return new Promise((resolve, reject) => {
        signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
        requests.push({
          path: url.pathname, clip: body.get("audio"), signal, reject, at: now,
          answer: (result) => resolve({ ok: true, json: async () => result }),
          hangBody: () => resolve({
            ok: true,
            json: () => new Promise((_, rejectBody) => {
              signal?.addEventListener("abort", () => rejectBody(signal.reason), { once: true });
            }),
          }),
        });
      });
    },
    navigator: {
      mediaDevices: {
        async getUserMedia(constraints) {
          const track = new Track();
          const { audio } = constraints;
          const stream = {
            getAudioTracks: () => audio ? [track] : [],
            getVideoTracks: () => audio ? [] : [track],
            getTracks: () => [track],
          };
          if (audio) {
            tracks.push(track);
            micConstraints.push({ ...audio });
          } else {
            cameras.push({ track, stream, constraints, at: now });
            const outcome = cameraOutcomes.shift();
            if (outcome === "fail") throw new Error("Camera busy");
            if (typeof outcome === "function") return outcome(stream);
          }
          return stream;
        },
      },
    },
    SpeechSynthesisUtterance: class {
      constructor(text) { this.text = text; }
    },
  });
  Object.defineProperties(sandbox.performance, performanceOverrides ?? {});
  const fake = (exports) => new vm.SyntheticModule(Object.keys(exports), function () {
    for (const [key, value] of Object.entries(exports)) this.setExport(key, value);
  }, { context: sandbox });
  const script = (name) => new vm.SourceTextModule(source(name), { context: sandbox });
  const api = script("/js/api.js");
  const voiceModule = script("voice");
  let diagnosticsModule;
  function moduleAt(path) {
    if (path === "/headset/diag.js") return diagnosticsModule ??= script("diag");
    return api;
  }
  let voice;
  let begin;
  if (page) {
    for (let index = 0; index < eyes; index += 1) {
      const video = new EventTarget();
      let stream;
      let attachedAt;
      let currentTime;
      Object.assign(video, { videoWidth: ready ? 640 : 0, videoHeight: ready ? 480 : 0,
        readyState: ready ? 2 : 0, paused: true, plays: 0, frameCallbacks: 0, frozen: false });
      Object.defineProperties(video, {
        srcObject: {
          get: () => stream,
          set(value) { stream = value; attachedAt = now; currentTime = 0; },
        },
        currentTime: {
          get() {
            if (stream && ready && !video.frozen && !video.paused) currentTime = (now - attachedAt) / 1000;
            return currentTime ?? 0;
          },
        },
      });
      video.play = async () => {
        video.plays += 1;
        if (video.playFails) throw new Error("Playback failed");
        if (!video.staysPaused) video.paused = false;
      };
      if (videoFrames) {
        video.requestVideoFrameCallback = (callback) => {
          if (videoFrames === "unavailable") throw new TypeError("Video callbacks are unavailable");
          video.frameCallbacks += 1;
          const id = window.setInterval(() => {
            if (video.frozen || video.paused || !video.srcObject) return;
            window.clearInterval(id);
            callback(now, { mediaTime: video.currentTime });
          }, 20);
          return id;
        };
        video.cancelVideoFrameCallback = (id) => window.clearInterval(id);
      }
      videos.push(video);
    }
    const modules = {
      "/js/api.js": api,
      "/headset/voice.js": voiceModule,
      "/js/live.js": script("/js/live.js"),
      "/headset/camera.js": script("camera"),
      "/headset/mirror.js": script("mirror"),
      "/headset/maths.js": script("maths"),
      "/headset/cards.js": fake({
        HeadsetView: class {
          videos = [...videos];
          setFit() {}
          layout() {}
          clear() { clearView?.(pageMessage.textContent); }
          showLink() {}
          showAlert(title) { alerts.push(title); }
          showTeaching(message) { teaching.push(message); }
          showReminder(id, text) { reminders.push({ id, text }); }
          showCamera() {}
          showDetections(items) { detections.push(items); }
          showCloud() {}
          showModel() {}
          showMic(state) { states.push(state); }
          showMessage(text) { messages.push(text); }
        },
      }),
    };
    const fault = stopError ? `
      const stopNormally = stop;
      stop = () => { stopNormally(); throw new TypeError("Unexpected cleanup failure"); };
    ` : "";
    const pageModule = new vm.SourceTextModule(`${source("headset")}\nexport { begin };\n${fault}`, { context: sandbox });
    await pageModule.link((path) => modules[path] ?? moduleAt(path));
    await pageModule.evaluate();
    begin = pageModule.namespace.begin;
    if (autoStart) startButton.dispatchEvent(new Event("click"));
    await settle();
    if (!frameSendFails) advance(0);
  } else {
    await voiceModule.link(moduleAt);
    await voiceModule.evaluate();
    voice = new voiceModule.namespace.Voice({
      state: (state) => states.push(state),
      heard() {},
      reply: (answer) => replies.push(answer.reply),
      problem() {},
      diagnostics: (counts, unavailable) => diagnostics.push({ ...counts, unavailable }),
    });
    await voice.start();
  }

  const frameTime = (4096 / sampleRate) * 1000;
  function advance(ms) {
    const until = now + ms;
    for (;;) {
      const next = [...timers.entries()]
        .filter(([, timer]) => timer.at <= until)
        .sort(([, a], [, b]) => a.at - b.at)[0];
      if (!next) break;
      const [id, timer] = next;
      now = timer.at;
      if (timer.delay) timer.at += timer.delay;
      else timers.delete(id);
      timer.callback();
    }
    now = until;
  }

  function feed(level, blocks) {
    const samples = new Float32Array(4096).fill(level);
    for (let block = 0; block < blocks; block += 1) {
      advance(frameTime);
      processor.onaudioprocess?.({ inputBuffer: { getChannelData: () => samples } });
    }
  }

  return {
    voice, requests, states, diagnostics, replies, spoken, tracks, fit, messages, sockets,
    teaching, reminders, detections, alerts, cancellations, setup, pageMessage, pageMessages, startButton, begin,
    start: () => {
      startButton.dispatchEvent(new Event("click"));
      return started;
    },
    receive: (message) => sockets.findLast((socket) => socket.url.pathname === "/ws/glasses").receive(message),
    audioSockets: () => sockets.filter((socket) => socket.url.pathname === "/ws/audio"),
    worklet: () => worklet,
    workletModules, micConstraints, cameras, videos, window,
    diag: (event, detail) => diagnosticsModule?.namespace.diag(event, detail),
    sampleMemory: () => diagnosticsModule?.namespace.sampleMemory(),
    setDiagnosticSender: (send) => diagnosticsModule?.namespace.setDiagnosticSender(send),
    sendError: () => frameSendError,
    audio: () => audio,
    blockResume: (value) => { blocked = value; },
    time: () => now,
    advance,
    feed,
    utterance(level = 0.1) {
      feed(level, 6);
      feed(0, 13);
    },
    visible(value) {
      document.hidden = !value;
      document.dispatchEvent(new Event("visibilitychange"));
    },
    pageHide: () => window.dispatchEvent(new Event("pagehide")),
    pageShow: () => window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true })),
    tap: () => root.dispatchEvent(new Event("click")),
  };
}

const collecting = (hint, message) => ({
  type: "enrolment", id: "en_8f2", status: "collecting", collected: 3, wanted: 10, hint, message,
});

const closer = collecting("too_small", "Hold it closer.");
const still = collecting("blurry", "Hold it still.");
const turn = collecting("same_view", "Turn it a little.");
const clearView = collecting(undefined, "Keep the item in view and turn it slowly.");
const heard = (h) => h.spoken.map(({ text }) => text).filter(Boolean);

test("the teaching note marks hints in both eyes only while collecting", async () => {
  const cards = new vm.SourceTextModule(source("cards"));
  const maths = new vm.SourceTextModule(source("maths"));
  await cards.link(() => maths);
  await cards.evaluate();
  const eyes = Array.from({ length: 2 }, () => ({
    teaching: { dataset: {} },
    teachingTitle: {},
    teachingNote: {},
    teachingCount: {},
    teachingTicks: { children: [] },
    teachingNumber: {},
  }));
  const showTeaching = (message) => cards.namespace.HeadsetView.prototype.showTeaching.call({ eyes }, message);
  const assertHints = (hint) => {
    for (const eye of eyes) {
      assert.equal(eye.teaching.dataset.hint, hint);
      assert.equal(Object.hasOwn(eye.teaching.dataset, "hint"), hint !== undefined);
    }
  };

  showTeaching(turn);
  assertHints("same_view");
  assert.equal(eyes[0].teachingNote.textContent, "Turn it a little.");
  assert.equal(eyes[0].teachingNumber.textContent, "3/10");
  showTeaching({ status: "collecting", message: clearView.message });
  assertHints(undefined);
  assert.equal(eyes[0].teachingCount.hidden, true);
  showTeaching(still);
  showTeaching({ ...still, status: "saving" });
  assertHints(undefined);
  showTeaching(closer);
  showTeaching(null);
  assertHints(undefined);
});

test("a flickering hint updates the card immediately and stays silent", async () => {
  const h = await headset({ page: true });
  h.receive(turn);
  assert.equal(h.teaching.at(-1)?.message, turn.message);
  h.advance(400);
  h.receive(still);
  assert.equal(h.teaching.at(-1)?.message, still.message);
  h.advance(399);
  h.receive(turn);
  assert.equal(h.teaching.at(-1)?.message, turn.message);
  h.advance(800);
  assert.deepEqual(heard(h), []);
});

test("a steady hint and repeated progress stay silent so the mic can hear cancel", async () => {
  const h = await headset({ page: true });
  h.receive(turn);
  h.advance(799);
  h.receive({ ...turn, collected: 4 });
  h.advance(1);
  h.utterance(); // Synthetic speech stands in for "Hey Zen, cancel teaching".
  assert.equal(h.requests.length, 1);
  assert.equal(h.requests[0].path, WAKE);
  h.advance(4000);
  h.receive({ ...turn, collected: 5 });
  h.advance(800);
  assert.equal(h.teaching.at(-1)?.collected, 5);
  assert.deepEqual(heard(h), []);
});

test("a different hint is shown immediately and stays silent past the old cooldown", async () => {
  const h = await headset({ page: true });
  h.receive(closer);
  h.advance(800);
  h.receive(still);
  assert.equal(h.teaching.at(-1)?.message, still.message);
  h.advance(4000);
  assert.deepEqual(heard(h), []);
});

for (const [status, message] of [["learned", "Got it."], ["failed", "Please try again."]]) {
  test(`the ${status} message is spoken once after a silent hint and reconnect`, async () => {
    const h = await headset({ page: true });
    h.receive({ ...turn, version: 1 });
    h.advance(800);
    const final = { ...turn, status, message, version: 2 };
    h.receive(final);
    assert.deepEqual(heard(h), [message]);
    h.spoken.at(-1).onend();
    h.advance(4000);
    h.sockets[0].close();
    h.advance(1000);
    h.receive(final);
    h.advance(800);
    assert.deepEqual(heard(h), [message]);
  });
}

test("hints stay silent during a voice reply and the final result speaks once after it", async () => {
  const h = await headset({ page: true });
  h.utterance();
  h.requests[0].answer({ wake: true, reply: "Here is your answer." });
  await settle();
  assert.deepEqual(heard(h), ["Here is your answer."]);
  h.receive(closer);
  h.advance(800);
  const final = { ...closer, status: "failed", message: "Please try again." };
  h.receive(final);
  h.receive(final);
  assert.deepEqual(heard(h), ["Here is your answer."]);
  h.spoken.at(-1).onend();
  assert.deepEqual(heard(h), ["Here is your answer.", final.message]);
  h.spoken.at(-1).onend();
  h.advance(4000);
  h.receive({ ...still, id: "en_new" });
  h.advance(800);
  assert.deepEqual(heard(h), ["Here is your answer.", final.message]);
});

test("a new enrolment with the same hint stays silent and accepts its own version", async () => {
  const h = await headset({ page: true });
  h.receive({ ...turn, version: 5 });
  h.advance(800);
  h.receive({ ...still, version: 6 });
  h.receive({ ...turn, id: "en_new", version: 1 });
  h.advance(800);
  assert.equal(h.teaching.at(-1)?.id, "en_new");
  assert.deepEqual(heard(h), []);
});

test("clearing and then restoring a hint updates the card and stays silent", async () => {
  const h = await headset({ page: true });
  h.receive(closer);
  h.advance(799);
  h.receive(clearView);
  assert.equal(h.teaching.at(-1)?.message, clearView.message);
  h.advance(1);
  h.receive(closer);
  assert.equal(h.teaching.at(-1)?.message, closer.message);
  h.advance(800);
  assert.deepEqual(heard(h), []);
});

test("preparing shows Getting ready… and stays silent", async () => {
  const h = await headset({ page: true });
  h.receive({ ...turn, hint: "preparing", message: "Getting ready…" });
  assert.equal(h.teaching.at(-1)?.message, "Getting ready…");
  h.advance(1000);
  assert.deepEqual(heard(h), []);
});

const frames = (socket) => socket.sent.filter(({ type }) => type === "frame");
const outcome = (frame, items = []) => ({
  type: "detections", frame_id: frame.frame_id, items, latency_ms: 30,
});
const busy = (frame, retry_ms) => ({
  type: "error", code: "BUSY", frame_id: frame.frame_id, retry_ms, message: "The brain is busy.",
});

test("heartbeats keep the socket open while a frame is slow and through the next frame", async () => {
  const h = await headset({ page: true });
  const [socket] = h.sockets;
  h.advance(5900);
  assert.equal(socket.closeCount, 0);
  const current = frames(socket).at(-1);
  socket.receive(outcome(current));
  assert.equal(h.detections.length, 1);
  h.advance(6000);
  assert.equal(h.sockets.length, 1);
});

test("silence reconnects at six seconds after the last message, even with no frame awaiting an outcome", async () => {
  const h = await headset({ page: true, heartbeat: false });
  const [socket] = h.sockets;
  h.advance(1000);
  socket.receive({ type: "cloud", state: "idle" });
  socket.receive(busy(frames(socket)[0], 9000));
  h.advance(5999);
  assert.equal(socket.closeCount, 0);
  h.advance(1);
  assert.equal(socket.closeCount, 1);
  h.advance(1000);
  assert.equal(h.sockets.length, 2);
});

test("a frame watchdog sends the next frame at four seconds without closing the socket", async () => {
  const h = await headset({ page: true, heartbeat: false });
  const [socket] = h.sockets;
  h.advance(3999);
  assert.equal(frames(socket).length, 1);
  h.advance(1);
  assert.equal(socket.closeCount, 0);
  assert.equal(frames(socket).length, 2);
  h.advance(500);
  socket.receive(busy(frames(socket)[0], 5000)); // The timed-out frame cannot release the next one.
  assert.equal(frames(socket).length, 2);
  socket.receive(outcome(frames(socket)[1]));
  assert.equal(h.detections.length, 1);
});

test("BUSY respects retry_ms and the normal frame spacing", async () => {
  const h = await headset({ page: true });
  const [socket] = h.sockets;
  socket.receive(busy(frames(socket)[0], 1800));
  h.advance(1799);
  assert.equal(frames(socket).length, 1);
  h.advance(1);
  assert.equal(frames(socket).length, 2);
  socket.receive(busy(frames(socket)[1], 50));
  h.advance(124);
  assert.equal(frames(socket).length, 2);
  h.advance(1);
  assert.equal(frames(socket).length, 3);
});

test("a late outcome from the old connection cannot release work on the new one", async () => {
  const h = await headset({ page: true });
  const [old] = h.sockets;
  old.close();
  h.advance(1000);
  const current = h.sockets.at(-1);
  const [frame] = frames(current);
  h.advance(250);
  // Use the new ID on the old socket so rejecting only by frame ID cannot pass the test.
  old.receive(busy(frame, 1500));
  old.receive(outcome(frame));
  h.advance(0);
  assert.equal(frames(current).length, 1);
  assert.equal(h.detections.length, 0);
  current.receive(busy(frame, 1500));
  h.advance(1499);
  assert.equal(frames(current).length, 1);
  h.advance(1);
  assert.equal(frames(current).length, 2);
});

test("a thrown frame send recovers on the next picture tick and arms the watchdog", async () => {
  const h = await headset({ page: true, frameSendFails: true });
  h.advance(0);
  assert.equal(h.sendError()?.message, "Send failed");
  const [socket] = h.sockets;
  h.advance(124);
  assert.equal(frames(socket).length, 0);
  h.advance(1);
  assert.equal(frames(socket).length, 1);
  h.advance(4000);
  assert.equal(socket.closeCount, 0);
  assert.equal(frames(socket).length, 2);
});

test("video still not ready at five seconds restores Start with the camera message", async () => {
  const h = await headset({ page: true, ready: false });
  h.advance(4999);
  assert.equal(h.setup.hidden, true);
  h.advance(1);
  assert.equal(h.pageMessage.textContent, "Camera not ready. Tap Start again.");
  assert.equal(h.setup.hidden, false);
  assert.equal(h.startButton.disabled, false);
});

test("socket close keeps the teaching card in reconnecting state and clears timer and speech", async () => {
  const h = await headset({ page: true });
  h.receive(turn);
  h.advance(400);
  h.sockets[0].close();
  h.advance(400);
  assert.deepEqual(heard(h), []);
  assert.equal(h.teaching.at(-1)?.status, "reconnecting");
  h.advance(600);
  h.receive({ ...turn, status: "learned", message: "Got it." });
  h.sockets.at(-1).close();
  assert.equal(h.cancellations.at(-1), "Got it.");
  h.advance(1500);
  assert.equal(h.teaching.at(-1)?.status, "reconnecting");
});

test("the connection alert leaves room for a reconnecting teaching card", async () => {
  const h = await headset({ page: true });
  h.receive(closer);
  h.sockets[0].close();
  assert.equal(h.teaching.at(-1)?.status, "reconnecting");
  assert.equal(h.alerts.at(-1), "");
});

test("a newer reconnect snapshot replaces the card and an older version is ignored", async () => {
  const h = await headset({ page: true });
  h.receive({ ...closer, version: 3 });
  h.sockets[0].close();
  h.advance(1000);
  h.receive({ ...still, version: 2 });
  assert.equal(h.teaching.at(-1)?.status, "reconnecting");
  h.receive({ ...still, version: 4, collected: 7 });
  assert.equal(h.teaching.at(-1)?.collected, 7);
  h.receive({ ...closer, version: 3 });
  h.advance(2000);
  assert.equal(h.teaching.at(-1)?.message, still.message);
  assert.equal(h.teaching.at(-1)?.status, "collecting");
});

test("an equal-version reconnect snapshot can restore the collecting card", async () => {
  const h = await headset({ page: true });
  const snapshot = { ...closer, version: 2 };
  h.receive(snapshot);
  h.sockets[0].close();
  assert.equal(h.teaching.at(-1)?.status, "reconnecting");
  h.advance(1000);
  h.receive(snapshot);
  h.advance(2000);
  assert.equal(h.teaching.at(-1)?.status, "collecting");
  assert.equal(h.teaching.at(-1)?.message, closer.message);
});

test("closing the socket clears a teaching result waiting behind a voice reply", async () => {
  const h = await headset({ page: true });
  h.utterance();
  h.requests[0].answer({ wake: true, reply: "Here is your answer." });
  await settle();
  const finishReply = h.spoken.at(-1).onend;
  h.receive({ ...turn, status: "learned", message: "Got it." });
  h.sockets[0].close();
  assert.equal(h.cancellations.at(-1), "Here is your answer.");
  finishReply(); // A late speech event cannot restart the queued result.
  assert.deepEqual(heard(h), ["Here is your answer."]);
  h.advance(1000);
  h.receive({ ...turn, status: "learned", message: "Got it." });
  assert.deepEqual(heard(h), ["Here is your answer.", "Got it."]);
});

test("a reconnect with no enrolment snapshot hides the teaching card after two seconds", async () => {
  const h = await headset({ page: true });
  h.receive(closer);
  h.sockets[0].close();
  h.advance(2999);
  assert.ok(h.teaching.at(-1));
  assert.equal(h.sockets.length, 2);
  h.advance(1);
  assert.equal(h.teaching.at(-1), null);
});

test("a hung voice upload is aborted after eight seconds and the next queued clip is sent", async () => {
  const h = await headset();
  h.utterance(0.1);
  h.utterance(0.2);
  const [first] = h.requests;
  h.advance(first.at + 7999 - h.time());
  assert.equal(h.requests.length, 1);
  assert.equal(first.signal?.aborted ?? false, false);
  h.advance(1);
  await settle();
  assert.equal(first.signal?.aborted, true);
  assert.equal(h.diagnostics.at(-1)?.uploadErrors, 1);
  assert.deepEqual(h.requests.map(({ path }) => path), [WAKE, WAKE]);
  assert.equal(await peak(h.requests[1]), 20);
});

test("the voice upload deadline also covers stalled response JSON", async () => {
  const h = await headset();
  h.utterance(0.1);
  const [first] = h.requests;
  first.hangBody();
  await settle();
  h.advance(8000);
  await settle();
  assert.equal(first.signal?.aborted, true);
  assert.equal(h.diagnostics.at(-1)?.uploadErrors, 1);
  h.utterance(0.2);
  assert.equal(h.requests.length, 2);
});

async function clipData(request) {
  return new DataView(await request.clip.arrayBuffer());
}

async function peak(request) {
  const data = await clipData(request);
  let value = 0;
  for (let i = 44; i < data.byteLength; i += 2) value = Math.max(value, data.getInt16(i, true));
  return Math.round(value / 0x7fff * 100);
}

test("a second utterance waits for the pending wake request", async () => {
  const h = await headset();
  h.utterance(0.1);
  h.utterance(0.2);
  assert.equal(h.requests.length, 1);
  h.requests[0].answer({ wake: false });
  await settle();
  assert.deepEqual(h.requests.map(({ path }) => path), [WAKE, WAKE]);
  assert.equal(await peak(h.requests[1]), 20);
});

test("routing uses speech onset and waits for the laptop's wake-only answer", async () => {
  const h = await headset();
  h.utterance();
  h.utterance(); // Already started before the laptop opened the command window.
  h.requests[0].answer({ wake: true });
  const wakeAt = h.time();
  await settle();
  assert.equal(h.requests[1]?.path, WAKE, "an older queued clip still needs its own wake check");
  h.advance(wakeAt + 6900 - h.time());
  h.feed(0.1, 6); // Starts before the command window closes.
  h.feed(0, 5);
  h.requests[1].answer({ wake: false });
  await settle();
  h.feed(0, 8); // Finishes after the window closes.
  assert.ok(h.time() > wakeAt + 7000);
  assert.equal(h.requests[2]?.path, COMMAND);
  h.requests[2].answer({});
  await settle();
  h.utterance();
  assert.equal(h.requests[3]?.path, WAKE);
});

test("an unused wake-only window expires and a tap still opens a command", async () => {
  const h = await headset();
  h.utterance();
  h.requests[0].answer({ wake: true });
  await settle();
  h.advance(7001);
  h.utterance();
  assert.equal(h.requests[1]?.path, WAKE);
  h.requests[1].answer({ wake: false });
  await settle();
  h.voice.wake();
  h.utterance();
  assert.equal(h.requests[2]?.path, COMMAND);
  h.requests[2].answer({});
  await settle();
  h.utterance();
  assert.equal(h.requests[3]?.path, WAKE, "one tap opens one command");
});

test("a newer wake-only answer does not invalidate a clip already in the queue", async () => {
  const h = await headset();
  h.utterance();
  h.utterance();
  h.requests[0].answer({ wake: true });
  await settle();
  assert.equal(h.requests[1]?.path, WAKE);
  h.utterance(0.3);
  h.requests[1].answer({ wake: true });
  await settle();
  assert.equal(h.requests[2]?.path, COMMAND);
  h.requests[2].answer({});
  await settle();
  h.utterance(0.4);
  assert.equal(h.requests[3]?.path, COMMAND);
});

test("queue overflow drops the oldest waiting clip and counts the drop", async () => {
  const h = await headset();
  for (const level of [0.1, 0.2, 0.3, 0.4, 0.5]) h.utterance(level);
  assert.equal(h.requests.length, 1);
  assert.equal(h.diagnostics.at(-1)?.dropped, 1);
  for (let i = 0; i < 4; i += 1) {
    assert.equal(h.requests.length, i + 1);
    h.requests[i].answer({ wake: false });
    await settle();
  }
  assert.deepEqual(await Promise.all(h.requests.map(peak)), [10, 30, 40, 50]);
});

test("stop clears the queue and ignores a reply from the previous start", async () => {
  const h = await headset();
  h.utterance(0.1);
  h.utterance(0.2);
  h.voice.stop();
  await h.voice.start();
  h.utterance(0.3);
  h.requests[0].answer({ wake: true, reply: "Old answer" });
  await settle();
  assert.deepEqual(h.replies, []);
  assert.deepEqual(h.spoken, []);
  assert.deepEqual(await Promise.all(h.requests.map(peak)), [10, 30]);
  assert.equal(h.diagnostics.at(-1)?.wakes, 0);
});

for (const sampleRate of [44100, 48000]) {
  test(`quiet synthetic speech makes a clip at ${sampleRate} Hz`, async () => {
    const h = await headset({ sampleRate });
    h.feed(0.002, 8);
    h.utterance(0.015);
    assert.equal(h.requests.length, 1);
    assert.equal(h.requests[0].path, WAKE);
    assert.equal(await peak(h.requests[0]), 1);
  });

  test(`wake clips stay within six seconds by sample count at ${sampleRate} Hz`, async () => {
    const h = await headset({ sampleRate });
    h.feed(0, 4);
    h.feed(0.1, 74);
    const samples = (await clipData(h.requests[0])).getUint32(40, true) / 2;
    assert.equal(samples, 6 * 16000);
  });
}

test("one quiet block inside speech is a grace block, and the full silence ends the clip", async () => {
  const h = await headset();
  h.feed(0.1, 6);
  h.feed(0, 1);
  h.feed(0.2, 6);
  assert.equal(h.requests.length, 0);
  h.feed(0, 10); // About 0.85 s including the one grace block.
  assert.equal(h.requests.length, 0);
  h.feed(0, 1);
  assert.equal(h.requests.length, 1);
  assert.equal(await peak(h.requests[0]), 20);
});

test("a command can keep up to twelve seconds of speech", async () => {
  const h = await headset();
  h.voice.wake();
  h.feed(0.1, 141);
  assert.equal(h.requests[0]?.path, COMMAND);
  assert.equal((await clipData(h.requests[0])).getUint32(40, true) / 2, 12 * 16000);
});

for (const event of ["onend", "onerror", "timeout"]) {
  test(`capture resumes after speech synthesis ${event}`, async () => {
    const h = await headset();
    h.utterance();
    h.requests[0].answer({ wake: true, reply: "Answer" });
    await settle();
    h.utterance(); // Simulated speaker audio must not wake Zen.
    assert.equal(h.requests.length, 1);
    if (event === "timeout") h.advance(15000);
    else h.spoken.at(-1)[event]();
    h.utterance();
    assert.equal(h.requests.length, 2);
  });
}

test("a rejected resume shows the tap message and a later tap recovers", async () => {
  const h = await headset({ page: true, blocked: true });
  assert.equal(h.audio().state, "suspended");
  assert.equal(h.messages.at(-1), TAP_TO_RESUME);
  assert.ok(!h.states.includes("listening"));
  h.blockResume(false);
  h.tap();
  await settle();
  assert.equal(h.audio().state, "running");
  assert.notEqual(h.messages.at(-1), TAP_TO_RESUME);
  h.utterance();
  assert.equal(h.requests.length, 1);
});

test("a pending resume still shows the tap message", async () => {
  const h = await headset({ page: true, blocked: "pending" });
  assert.equal(h.messages.at(-1), TAP_TO_RESUME);
  assert.ok(!h.states.includes("listening"));
  h.blockResume(false);
  h.tap();
  await settle();
  assert.equal(h.audio().state, "running");
  assert.notEqual(h.messages.at(-1), TAP_TO_RESUME);
  h.utterance();
  assert.equal(h.requests.length, 1);
});

test("an interruption or muted track updates the mic sign and an ended track is reopened", async () => {
  const h = await headset();
  assert.equal(h.states.at(-1), "listening");
  h.blockResume(true);
  h.audio().change("interrupted");
  await settle();
  assert.notEqual(h.states.at(-1), "listening");
  h.blockResume(false);
  await h.voice.unlock();
  assert.equal(h.states.at(-1), "listening");
  const [track] = h.tracks;
  track.muted = true;
  track.dispatchEvent(new Event("mute"));
  assert.notEqual(h.states.at(-1), "listening");
  track.muted = false;
  track.dispatchEvent(new Event("unmute"));
  assert.equal(h.states.at(-1), "listening");
  track.stop();
  track.dispatchEvent(new Event("ended"));
  await settle();
  assert.equal(h.tracks.length, 2);
  assert.equal(h.tracks[1].readyState, "live");
  h.utterance();
  assert.equal(h.requests.length, 1);
});

test("hiding the page stops the mic and clears queued clips, then showing it reopens the mic", async () => {
  const h = await headset({ page: true });
  h.utterance(0.1);
  h.utterance(0.2);
  h.visible(false);
  assert.equal(h.tracks[0].readyState, "ended");
  h.visible(true);
  h.advance(300);
  await settle();
  assert.equal(h.tracks[1].readyState, "live");
  h.requests[0].answer({ wake: true });
  await settle();
  h.utterance(0.3);
  assert.deepEqual(h.requests.map(({ path }) => path), [WAKE, WAKE]);
  assert.deepEqual(await Promise.all(h.requests.map(peak)), [10, 30]);
  assert.deepEqual(h.fit.map((eye) => eye.textContent), Array(2).fill(
    "Voice: 3 heard · 0 wakes · 0 errors · 0 dropped",
  ));
});

test("both eyes show the counters and the missing model message, which appears once in the strip", async () => {
  const h = await headset({ page: true });
  const check = (text) => assert.deepEqual(h.fit.map((eye) => eye.textContent), [text, text]);
  check("Voice: 0 heard · 0 wakes · 0 errors · 0 dropped");
  h.utterance();
  h.requests[0].reject(new Error("Lost the laptop"));
  await settle();
  check("Voice: 1 heard · 0 wakes · 1 error · 0 dropped");
  h.utterance();
  h.requests[1].answer({ wake: false, speech: "unavailable" });
  await settle();
  check(MODEL_NOT_READY);
  assert.equal(h.messages.at(-1), MODEL_NOT_READY);
  h.advance(8001);
  h.messages.length = 0;
  h.utterance();
  h.requests[2].answer({ wake: false, speech: "unavailable" });
  await settle();
  assert.ok(!h.messages.includes(MODEL_NOT_READY));
  h.utterance();
  h.requests[3].answer({ wake: true, heard: "Hey Zen" });
  await settle();
  check("Voice: 4 heard · 1 wake · 1 error · 0 dropped");
});

function collectPcm(rate, signal) {
  let Processor;
  const frames = [];
  vm.runInNewContext(source("audio-worklet"), {
    sampleRate: rate,
    AudioWorkletProcessor: class {
      port = {
        postMessage(buffer, transfer) {
          assert.equal(transfer.length, 1);
          assert.equal(transfer[0], buffer);
          assert.equal(buffer.byteLength, 640);
          frames.push(new DataView(buffer));
        },
      };
    },
    registerProcessor(_name, implementation) { Processor = implementation; },
  });
  const worklet = new Processor();
  for (let offset = 0; offset < rate * 2; offset += 128) {
    const length = Math.min(128, rate * 2 - offset);
    const input = Float32Array.from({ length }, (_, i) => signal((offset + i) / rate));
    const output = new Float32Array(length);
    assert.equal(worklet.process([[input]], [[output]]), true);
    assert.ok(output.every((sample) => sample === 0));
  }
  return frames;
}

function unpackPcm(frames) {
  return frames.flatMap((frame) => Array.from({ length: 320 }, (_, i) => frame.getInt16(i * 2, true)));
}

for (const rate of [48000, 44100]) {
  test(`live voice resamples ${rate} Hz continuously into 320-sample PCM frames`, () => {
    const frames = collectPcm(rate, (time) => 0.8 * Math.sin(2 * Math.PI * 1000 * time));
    assert.equal(frames.length, 100);
    const samples = unpackPcm(frames);
    const crossings = samples.filter((value, i) => value >= 0 && samples[i - 1] < 0).length;
    assert.ok(Math.abs(crossings - 2000) <= 1, `${crossings} positive zero crossings`);
    assert.ok(Math.max(...samples) > 22000, "the speech-band signal stays strong");
  });
}

test("live voice attenuates a tone above 8 kHz before resampling", () => {
  for (const rate of [48000, 44100]) {
    const samples = unpackPcm(collectPcm(rate, (time) => Math.sin(2 * Math.PI * 12000 * time)));
    assert.ok(samples.slice(320).every((value) => Math.abs(value) < 4800), `${rate} Hz input`);
  }
});

test("live voice packs signed little-endian PCM16 samples with clipping", () => {
  for (const [value, bytes] of [[0.5, [0, 64]], [-0.5, [0, 192]], [2, [255, 127]], [-2, [0, 128]]]) {
    const frame = collectPcm(44100, () => value)[1];
    assert.deepEqual([frame.getUint8(0), frame.getUint8(1)], bytes);
  }
});

function audioSocket(h) {
  const socket = h.audioSockets().at(-1);
  assert.ok(socket, "the headset opens the paired audio socket");
  return socket;
}

function audioControls(socket) {
  return socket.sent.filter((message) => typeof message.type === "string").map((message) => message.type);
}

function microphoneFrame(h, marker) {
  const frame = new ArrayBuffer(640);
  new DataView(frame).setInt16(0, marker, true);
  h.worklet().port.onmessage?.({ data: frame });
  return frame;
}

test("live voice uses the paired laptop socket and sends hello before binary frames", async () => {
  const h = await headset({ page: true, streaming: true });
  const socket = audioSocket(h);
  assert.equal(socket.url.href, "wss://laptop.test/ws/audio?token=fake");
  assert.deepEqual(h.workletModules, ["/headset/audio-worklet.js"]);
  assert.deepEqual(h.micConstraints, [{ echoCancellation: true, noiseSuppression: true, autoGainControl: true }]);
  const first = microphoneFrame(h, 1);
  const second = microphoneFrame(h, 2);
  assert.deepEqual(socket.sent, [
    { type: "hello", rate: 16000, format: "pcm16le", frame_ms: 20, at: socket.at },
    first, second,
  ]);
});

test("live voice replaces the oldest waiting frames when the socket is backed up", async () => {
  const h = await headset({ page: true, streaming: true });
  const socket = audioSocket(h);
  socket.bufferedAmount = 33000;
  microphoneFrame(h, 1);
  microphoneFrame(h, 2);
  const newestWaiting = microphoneFrame(h, 3);
  assert.equal(socket.sent.length, 1);
  assert.deepEqual(h.fit.map((eye) => eye.textContent), Array(2).fill(
    "Voice: live · 0 wakes · 0 commands · 2 dropped",
  ));
  socket.bufferedAmount = 0;
  const fresh = microphoneFrame(h, 4);
  assert.deepEqual(socket.sent.slice(1), [newestWaiting, fresh]);
  socket.bufferedAmount = 33000;
  microphoneFrame(h, 5);
  h.advance(1001);
  socket.bufferedAmount = 0;
  const afterStall = microphoneFrame(h, 6);
  assert.equal(socket.sent.at(-1), afterStall);
  assert.equal(socket.sent.length, 4, "stale audio never drains after a long stall");
});

test("hiding the page closes live audio and stops the mic, and showing it starts fresh", async () => {
  const h = await headset({ page: true, streaming: true });
  const socket = audioSocket(h);
  const node = h.worklet();
  const late = node.port.onmessage;
  h.visible(false);
  assert.equal(socket.closeCount, 1);
  assert.equal(h.tracks[0].readyState, "ended");
  assert.equal(node.disconnected, true);
  late({ data: new ArrayBuffer(640) });
  assert.deepEqual(audioControls(socket), ["hello"]);
  assert.equal(socket.sent.length, 1);
  h.advance(10000);
  assert.equal(h.audioSockets().length, 1);
  h.visible(true);
  h.advance(300);
  await settle();
  h.advance(0);
  assert.notEqual(audioSocket(h), socket);
  assert.equal(h.tracks[1].readyState, "live");
  assert.deepEqual(h.workletModules, ["/headset/audio-worklet.js"]);
});

test("live audio retries after 1, 2, and 4 seconds and then three failed opens use clips", async () => {
  const h = await headset({ page: true, streaming: true, audioOutcomes: ["open", "refused", "busy", "timeout"] });
  const connected = audioSocket(h);
  connected.close(1006);
  h.advance(999);
  assert.equal(h.audioSockets().length, 1);
  h.advance(1);
  assert.equal(h.audioSockets().length, 2);
  h.advance(1999);
  assert.equal(h.audioSockets().length, 2);
  h.advance(1);
  assert.equal(h.audioSockets().length, 3);
  h.advance(3999);
  assert.equal(h.audioSockets().length, 3);
  h.advance(1);
  assert.equal(h.audioSockets().length, 4);
  h.advance(3000);
  await settle();
  assert.deepEqual(h.fit.map((eye) => eye.textContent), Array(2).fill("Voice: clips mode"));
  assert.equal(h.tracks.filter((track) => track.readyState === "live").length, 1);
  h.tap();
  h.utterance();
  assert.deepEqual(h.requests.map(({ path }) => path), [COMMAND]);
  h.requests[0].answer({ reply: "Clips work.", speak: true });
  await settle();
  assert.deepEqual(heard(h), ["Clips work."]);
});

test("live audio falls back to clips if loading the AudioWorklet fails", async () => {
  const h = await headset({ page: true, streaming: true, workletFails: true });
  assert.equal(h.fit[0].textContent, "Voice: clips mode");
  assert.equal(h.audioSockets().length, 0);
  h.utterance();
  assert.deepEqual(h.requests.map(({ path }) => path), [WAKE]);
});

test("a live tap sends talk and speech sends speaking, quiet, and cancels on barge-in", async () => {
  const h = await headset({ page: true, streaming: true });
  const socket = audioSocket(h);
  h.tap();
  assert.deepEqual(audioControls(socket), ["hello", "talk"]);
  function startReply(reply) {
    h.receive({ type: "assistant", reply, speak: true });
    const line = h.spoken.at(-1);
    assert.equal(line.text, reply);
    const before = socket.sent.length;
    line.onstart();
    assert.equal(socket.sent.length, before + 1);
    assert.equal(socket.sent.at(-1).type, "speaking");
    return line;
  }
  startReply("First reply").onend();
  assert.equal(socket.sent.at(-1).type, "quiet");
  startReply("Second reply").onerror();
  assert.equal(socket.sent.at(-1).type, "quiet");
  const interrupted = startReply("Third reply");
  h.receive({ type: "voice", state: "listening" });
  assert.equal(h.cancellations.at(-1), "Third reply");
  assert.equal(socket.sent.at(-1).type, "quiet");
  interrupted.onend?.();
  startReply("Final reply");
  h.advance(15000);
  assert.equal(h.cancellations.at(-1), "Final reply");
  assert.equal(socket.sent.at(-1).type, "quiet");
  assert.deepEqual(audioControls(socket), ["hello", "talk", ...Array(4).fill(["speaking", "quiet"]).flat()]);
});

test("live voice shows command states and updates the counts in both eyes", async () => {
  const h = await headset({ page: true, streaming: true });
  h.receive({ type: "voice", state: "listening" });
  assert.equal(h.states.at(-1), "awake");
  assert.equal(h.messages.at(-1), "Listening…");
  h.receive({ type: "voice", state: "listening" });
  h.receive({ type: "voice", state: "thinking" });
  assert.equal(h.states.at(-1), "thinking");
  assert.equal(h.messages.at(-1), "Thinking…");
  assert.deepEqual(h.fit.map((eye) => eye.textContent), Array(2).fill(
    "Voice: live · 1 wakes · 1 commands · 0 dropped",
  ));
  h.receive({ type: "voice", state: "restarting" });
  assert.equal(h.states.at(-1), "restarting");
  assert.equal(h.messages.at(-1), "Voice restarting");
  h.receive({ type: "voice", state: "idle" });
  assert.equal(h.states.at(-1), "listening");
  h.receive({ type: "voice", state: "unavailable" });
  assert.equal(h.messages.at(-1), "Voice unavailable");
  assert.ok(h.states.includes("unavailable"));
  await settle();
  assert.equal(h.fit[0].textContent, "Voice: clips mode");
  h.tap();
  h.utterance();
  assert.equal(h.requests[0].path, COMMAND);
});

test("the headset mic sign labels each new voice state in both eyes", async () => {
  const cards = new vm.SourceTextModule(source("cards"));
  await cards.link(() => new vm.SourceTextModule(source("maths")));
  await cards.evaluate();
  const eyes = Array.from({ length: 2 }, () => ({ mic: { dataset: {} }, micText: {} }));
  for (const [state, label] of [
    ["awake", "LISTENING"], ["thinking", "THINKING"], ["restarting", "RESTARTING"], ["unavailable", "UNAVAILABLE"],
  ]) {
    cards.namespace.HeadsetView.prototype.showMic.call({ eyes }, state);
    for (const eye of eyes) {
      assert.equal(eye.mic.hidden, false);
      assert.equal(eye.micText.textContent, label);
    }
  }
});

test("a clip reply replaces the voice unavailable notice after fallback", async () => {
  const h = await headset({ page: true, streaming: true });
  h.receive({ type: "assistant", reply: "Earlier reply", speak: false });
  h.receive({ type: "voice", state: "unavailable" });
  assert.equal(h.messages.at(-1), "Voice unavailable");
  h.tap();
  h.utterance();
  h.requests[0].answer({ reply: "A reply from clips", speak: true });
  await settle();
  assert.equal(h.messages.at(-1), "A reply from clips");
});

test("assistant replies display as text and speak once per reply within two seconds", async () => {
  const h = await headset({ page: true, streaming: true });
  const reply = { type: "assistant", reply: "<b>Look by the door.</b>", heard: "Where are my keys?", speak: true };
  h.receive(reply);
  assert.equal(h.messages.at(-1), reply.reply);
  h.receive({ type: "assistant", reply: "Silent update", speak: false });
  h.receive(reply);
  assert.deepEqual(heard(h), [reply.reply]);
  h.advance(2000);
  h.receive(reply);
  assert.deepEqual(heard(h), [reply.reply, reply.reply]);
});


function changeTrack(track, event) {
  if (event === "ended") track.stop();
  if (event === "mute" || event === "unmute") track.muted = event === "mute";
  track.dispatchEvent(new Event(event));
}

const glasses = (h) => h.sockets.findLast(({ url }) => url.pathname === "/ws/glasses");
const diagMessages = (h) => glasses(h).sent.filter(({ type }) => type === "diag");

test("a camera track ending restarts capture with the same constraints and reattaches both eyes", async () => {
  const h = await headset({ page: true, eyes: 2 });
  const [old] = h.cameras;
  changeTrack(old.track, "ended");
  assert.equal(h.alerts.at(-1), "Camera restarting…");
  h.advance(999);
  assert.equal(h.cameras.length, 1);
  h.advance(1);
  await settle();
  assert.equal(h.cameras.length, 2);
  const replacement = h.cameras[1];
  assert.deepEqual(replacement.constraints, old.constraints);
  assert.ok(h.videos.every((video) => video.srcObject === replacement.stream && !video.paused));
  h.advance(500);
  assert.equal(h.alerts.at(-1), "");
});

for (const videoFrames of [false, true]) {
  test(`a frozen eye restarts the camera with ${videoFrames ? "frame callbacks" : "currentTime"}`, async () => {
    const h = await headset({ page: true, eyes: 2, videoFrames });
    h.videos[1].frozen = true;
    h.advance(1999);
    assert.notEqual(h.alerts.at(-1), "Camera restarting…");
    h.advance(1);
    assert.equal(h.alerts.at(-1), "Camera restarting…");
    h.advance(1000);
    await settle();
    assert.equal(h.cameras.length, 2);
  });
}

test("only a lasting camera mute triggers a restart", async () => {
  const h = await headset({ page: true });
  const [{ track }] = h.cameras;
  changeTrack(track, "mute");
  h.advance(1499);
  assert.notEqual(h.alerts.at(-1), "Camera restarting…");
  changeTrack(track, "unmute");
  h.advance(200);
  assert.equal(h.cameras.length, 1);
  changeTrack(track, "mute");
  h.advance(1500);
  assert.equal(h.alerts.at(-1), "Camera restarting…");
});

test("a paused eye plays first, then restarts capture if playback stays paused", async () => {
  const h = await headset({ page: true, eyes: 2 });
  const video = h.videos[1];
  const before = video.plays;
  video.paused = video.staysPaused = true;
  video.dispatchEvent(new Event("pause"));
  assert.equal(video.plays, before + 1);
  h.advance(1499);
  assert.notEqual(h.alerts.at(-1), "Camera restarting…");
  h.advance(1);
  assert.equal(h.alerts.at(-1), "Camera restarting…");
  h.advance(1000);
  await settle();
  assert.equal(h.cameras.length, 2);
});

test("a video play rejection starts camera recovery without waiting for the pause timer", async () => {
  const h = await headset({ page: true });
  h.videos[0].playFails = true;
  h.videos[0].dispatchEvent(new Event("stalled"));
  await settle();
  assert.equal(h.alerts.at(-1), "Camera restarting…");
});

test("camera recovery backs off 1, 2, and 4 seconds then restores Start", async () => {
  const h = await headset({ page: true, cameraOutcomes: ["ok", "fail", "fail", "fail"] });
  changeTrack(h.cameras[0].track, "ended");
  for (const delay of [1000, 2000, 4000]) {
    h.advance(delay);
    await settle();
  }
  h.advance(22000);
  assert.deepEqual(h.cameras.map(({ at }) => at), [1000, 2000, 4000, 8000]);
  assert.equal(h.pageMessage.textContent, "Camera stopped. Tap Start again.");
  assert.equal(h.setup.hidden, false);
  assert.equal(h.startButton.disabled, false);
});

test("camera recovery waits for visibility and showing the page rechecks capture", async () => {
  const h = await headset({ page: true, eyes: 2 });
  changeTrack(h.cameras[0].track, "ended");
  h.visible(false);
  h.advance(4000);
  assert.equal(h.cameras.length, 1);
  h.visible(true);
  h.advance(300);
  await settle();
  h.advance(0);
  assert.equal(h.cameras.length, 2);
  assert.ok(h.videos.every((video) => video.srcObject === h.cameras[1].stream));
  assert.ok(diagMessages(h).some(({ event }) => event === "page_visible"));
});

test("the picture sender skips a dead track even when video dimensions and ready state remain", async () => {
  const h = await headset({ page: true });
  const socket = glasses(h);
  const [first] = frames(socket);
  socket.receive(outcome(first));
  h.cameras[0].track.stop(); // Safari may keep the last image and delay the ended event.
  h.advance(250);
  assert.deepEqual(frames(socket), [first]);
});

test("a muted live mic stays open without requesting capture again", async () => {
  const h = await headset();
  changeTrack(h.tracks[0], "mute");
  assert.equal(await h.voice.unlock(), false);
  assert.equal(h.tracks.length, 1);
  assert.equal(h.tracks[0].readyState, "live");
  changeTrack(h.tracks[0], "unmute");
  assert.equal(h.states.at(-1), "listening");
  // Even when the old audio context needs replacing, mute itself must not open the mic.
  const page = await headset({ page: true });
  page.audio().change("closed");
  changeTrack(page.tracks[0], "mute");
  await settle();
  assert.equal(page.tracks.length, 1);
  assert.equal(page.tracks[0].readyState, "live");
  assert.ok(diagMessages(page).some(({ event, detail }) => event === "mic_muted" && detail === "live"));
});

test("an ended mic waits for camera recovery before opening again", async () => {
  const h = await headset({ page: true });
  changeTrack(h.cameras[0].track, "ended");
  changeTrack(h.tracks[0], "ended");
  await settle();
  assert.equal(h.tracks.length, 1);
  h.advance(1000);
  await settle();
  assert.equal(h.tracks.length, 1);
  h.advance(500);
  await settle();
  assert.equal(h.tracks.length, 2);
});

for (const timeout of [false, true]) {
  test(`speech ${timeout ? "safety timeout" : "end"} plays paused eye videos`, async () => {
    const h = await headset({ page: true, eyes: 2 });
    h.receive({ type: "assistant", reply: "Ready.", speak: true });
    const line = h.spoken.at(-1);
    line.onstart();
    if (timeout) h.advance(14999);
    const before = h.videos.map(({ plays }) => plays);
    h.videos.forEach((video) => { video.paused = true; });
    if (timeout) h.advance(1);
    else line.onend();
    assert.deepEqual(h.videos.map(({ plays }) => plays), before.map((count) => count + 1));
  });
}

test("page diagnostics use one page ID and safe fixed messages on the glasses socket", async () => {
  const h = await headset({ page: true, navigation: "reload", memory: { usedJSHeapSize: 42 * 1024 ** 2 } });
  const other = await headset({ page: true });
  const [first] = diagMessages(h);
  assert.ok(first, "page_start is sent after hello");
  assert.equal(glasses(h).sent[0].type, "hello");
  assert.equal(first.event, "page_start");
  assert.equal(first.detail, "reload");
  assert.match(first.page, /^[a-zA-Z0-9]{8}$/);
  assert.ok(Number.isInteger(first.t) && first.t >= 0);
  assert.equal(diagMessages(other)[0].detail, "navigate");
  assert.notEqual(first.page, diagMessages(other)[0].page);
  h.receive({ ...turn, status: "collecting", message: "private item name" });
  h.advance(10000);
  h.diag("camera_start", `live<> ${"x".repeat(100)}`);
  h.diag("unknown_event", "never sent");
  const sent = diagMessages(h);
  assert.ok(sent.some(({ event, detail }) => event === "teaching_status" && detail === "collecting"));
  assert.ok(sent.some(({ event, detail }) => event === "memory" && detail === "42 MB"));
  assert.ok(sent.some(({ detail }) => detail === `live__ ${"x".repeat(53)}`));
  for (const { at, ...message } of sent) {
    assert.deepEqual(Object.keys(message).sort(), ["detail", "event", "page", "t", "type"]);
    assert.equal(message.page, first.page);
    assert.match(message.detail, /^[A-Za-z0-9 ._:\/-]{0,60}$/);
    assert.notEqual(message.event, "unknown_event");
    assert.ok(!message.detail.includes("private"));
  }
});

test("diagnostics keep the latest 50 offline events and send at most 10 per second", async () => {
  const h = await headset({ page: true });
  const old = glasses(h);
  old.close();
  for (let i = 0; i < 60; i += 1) h.diag("memory", String(i));
  assert.equal(diagMessages(h).filter(({ event }) => event === "memory").length, 0);
  h.advance(1000);
  const fresh = glasses(h);
  assert.notEqual(fresh, old);
  assert.equal(fresh.sent[0].type, "hello");
  h.advance(6000);
  const sent = fresh.sent.filter(({ type }) => type === "diag");
  const memory = sent.filter(({ event }) => event === "memory").map(({ detail }) => Number(detail));
  assert.equal(memory.at(-1), 59);
  assert.ok(memory[0] >= 10 && memory[0] <= 11);
  assert.equal(memory.length, 60 - memory[0]);
  for (const { at } of sent) {
    assert.ok(sent.filter((item) => item.at >= at && item.at < at + 1000).length <= 10);
  }
});

test("unhandled errors and rejections report safe error details without URLs or user content", async () => {
  const h = await headset({ page: true });
  h.window.dispatchEvent(Object.assign(new Event("error"), {
    error: new TypeError("Cannot read properties of undefined (private name) https://laptop.test/?token=123"),
    filename: "https://laptop.test/?token=123",
  }));
  h.window.dispatchEvent(Object.assign(new Event("unhandledrejection"), {
    reason: new Error("The operation failed with error 42"),
  }));
  h.window.dispatchEvent(Object.assign(new Event("unhandledrejection"), { reason: "secret wearer transcript" }));
  h.advance(1000);
  const errors = diagMessages(h).filter(({ event }) => ["js_error", "promise_rejection"].includes(event));
  assert.deepEqual(errors.map(({ event, detail }) => [event, detail]), [
    ["js_error", "TypeError: Cannot read properties of undefined"],
    ["promise_rejection", "Error: The operation failed with error 42"],
    ["promise_rejection", "Error"],
  ]);
});

test("a camera mute reported only in track state still recovers", async () => {
  const h = await headset({ page: true });
  h.cameras[0].track.muted = true;
  h.advance(1999);
  assert.notEqual(h.alerts.at(-1), "Camera restarting…");
  h.advance(1);
  assert.equal(h.alerts.at(-1), "Camera restarting…");
  h.advance(1000);
  await settle();
  assert.equal(h.cameras.length, 2);
});

test("the old brain's diagnostics rejection leaves running headset messages alone", async () => {
  const h = await headset({ page: true });
  h.receive({
    type: "error", code: "VALIDATION_ERROR", message: "Send a valid hello, frame or tap.", frame_id: null,
  });
  assert.notEqual(h.messages.at(-1), "Send a valid hello, frame or tap.");
});

test("Start opens the camera when voice unlock throws", async () => {
  const h = await headset({ page: true, autoStart: false, unlockError: new TypeError("Sound unavailable") });
  await h.start().catch(() => {});
  await settle();
  assert.equal(h.cameras.length, 1);
  assert.equal(h.setup.hidden, true);
});

test("Start asks for motion in the tap and continues after four seconds without permission", async () => {
  let asked = false;
  const h = await headset({ page: true, autoStart: false, motion: {
    requestPermission() {
      asked = true;
      return new Promise(() => {});
    },
  } });
  h.start();
  assert.equal(asked, true);
  h.advance(3999);
  await settle();
  assert.equal(h.cameras.length, 0);
  h.advance(1);
  await settle();
  assert.equal(h.cameras.length, 1);
  h.advance(0);
  assert.equal(h.pageMessage.textContent, "Motion is off. Cards stay on when you turn.");
});

test("showing the page again keeps waiting for the motion prompt before opening the camera", async () => {
  let grantMotion;
  const cleanups = [];
  const h = await headset({ page: true, autoStart: false,
    motion: { requestPermission: () => new Promise((resolve) => { grantMotion = resolve; }) },
    clearView: (message) => cleanups.push(message),
  });
  h.start();
  h.visible(false);
  h.visible(true);
  await settle();
  assert.equal(h.cameras.length, 0);
  assert.deepEqual(cleanups, []);
  grantMotion("granted");
  await settle();
  assert.equal(h.cameras.length, 1);
  assert.equal(h.setup.hidden, true);
  assert.equal(h.videos[0].srcObject, h.cameras[0].stream);
});

test("permission resolving while hidden lets the tap open one camera when the page returns", async () => {
  let grantMotion;
  const h = await headset({ page: true, autoStart: false,
    motion: { requestPermission: () => new Promise((resolve) => { grantMotion = resolve; }) },
  });
  let tapFinished = false;
  const starting = h.start().then(() => { tapFinished = true; });
  h.visible(false);
  grantMotion("granted");
  await settle();
  h.advance(2999);
  await settle();
  assert.equal(tapFinished, false);
  assert.equal(h.cameras.length, 0);
  h.visible(true);
  await starting;
  assert.equal(h.cameras.length, 1);
  assert.equal(h.videos[0].srcObject, h.cameras[0].stream);
});

test("Start becomes retryable after waiting three seconds for the page to return", async () => {
  let grantMotion;
  const h = await headset({ page: true, autoStart: false,
    motion: { requestPermission: () => new Promise((resolve) => { grantMotion = resolve; }) },
  });
  const starting = h.start();
  h.visible(false);
  grantMotion("granted");
  await settle();
  h.advance(2999);
  await settle();
  assert.equal(h.startButton.disabled, true);
  h.advance(1);
  await starting;
  h.visible(true);
  h.advance(300);
  await settle();
  assert.equal(h.startButton.disabled, false);
  assert.equal(h.pageMessage.textContent, "The page stayed hidden. Tap Start again.");
  assert.equal(h.cameras.length, 0);
});

test("begin returns the same promise while the camera is opening", async () => {
  let grantCamera;
  const h = await headset({ page: true, autoStart: false, cameraOutcomes: [
    (stream) => new Promise((resolve) => { grantCamera = () => resolve(stream); }),
  ] });
  const starting = h.begin();
  await settle();
  assert.equal(h.begin(), starting);
  assert.equal(h.cameras.length, 1);
  grantCamera();
  await starting;
  assert.equal(h.videos[0].srcObject, h.cameras[0].stream);
});

test("prompt visibility changes during camera permission leave the camera request in flight", async () => {
  let grantCamera;
  const h = await headset({ page: true, autoStart: false, cameraOutcomes: [
    (stream) => new Promise((resolve) => { grantCamera = () => resolve(stream); }),
  ] });
  const starting = h.start();
  await settle();
  assert.equal(h.cameras.length, 1);
  h.visible(false);
  h.visible(true);
  h.pageShow();
  h.advance(300);
  await settle();
  assert.equal(h.cameras.length, 1);
  grantCamera();
  await starting;
  assert.equal(h.videos[0].srcObject, h.cameras[0].stream);
});

test("a real hide stops capture and the page waits 300 ms before restarting once", async () => {
  const h = await headset({ page: true });
  const firstSocket = glasses(h);
  h.visible(false);
  assert.equal(h.cameras[0].track.readyState, "ended");
  assert.equal(firstSocket.closeCount, 1);
  h.visible(true);
  h.pageShow();
  h.advance(299);
  await settle();
  assert.equal(h.cameras.length, 1);
  h.advance(1);
  await settle();
  h.advance(0);
  assert.equal(h.cameras.length, 2);
  assert.equal(h.videos[0].srcObject, h.cameras[1].stream);
  assert.notEqual(glasses(h), firstSocket);
});

test("returning from pagehide resumes after the interrupted tap's camera request settles", async () => {
  let grantCamera;
  const h = await headset({ page: true, autoStart: false, cameraOutcomes: [
    (stream) => new Promise((resolve) => { grantCamera = () => resolve(stream); }),
  ] });
  const starting = h.start();
  await settle();
  h.visible(false);
  h.pageHide();
  h.visible(true);
  h.pageShow();
  h.advance(300);
  await settle();
  assert.equal(h.cameras.length, 1);
  grantCamera();
  await starting;
  assert.equal(h.cameras[0].track.readyState, "ended");
  h.advance(299);
  await settle();
  assert.equal(h.cameras.length, 1);
  h.advance(1);
  await settle();
  assert.equal(h.cameras.length, 2);
  assert.equal(h.videos[0].srcObject, h.cameras[1].stream);
});

test("Start reports an unexpected failure in stop and makes Start usable again", async () => {
  const h = await headset({ page: true, autoStart: false, stopError: true });
  h.startButton.disabled = true;
  await h.begin().catch(() => {});
  assert.equal(h.pageMessage.textContent, "Start failed (TypeError). Tap Start again.");
  assert.equal(h.setup.hidden, false);
  assert.equal(h.startButton.disabled, false);
});

test("an individual cleanup failure leaves the other cleanup and camera startup working", async () => {
  let broken = false;
  const h = await headset({ page: true, autoStart: false, clearView() {
    if (broken) throw new TypeError("Cannot clear the cards");
  } });
  await h.start();
  await settle();
  const originalStream = h.cameras[0].track;
  broken = true;
  await h.begin().catch(() => {});
  assert.equal(originalStream.readyState, "ended");
  assert.equal(h.cameras.length, 2);
});

test("Start times out camera permission at ten seconds and stops a stream granted after timeout", async () => {
  let grantCamera;
  const h = await headset({ page: true, autoStart: false, cameraOutcomes: [
    (stream) => new Promise((resolve) => { grantCamera = () => resolve(stream); }),
  ] });
  h.start();
  await settle();
  assert.equal(h.cameras.length, 1);
  h.advance(9999);
  await settle();
  assert.equal(h.pageMessage.textContent, "Opening the camera…");
  h.advance(1);
  await settle();
  assert.equal(h.pageMessage.textContent, "The camera did not open. Tap Start again.");
  assert.equal(h.startButton.disabled, false);
  await h.start();
  await settle();
  const currentStream = h.cameras[1].stream;
  grantCamera();
  await settle();
  assert.equal(h.cameras[0].track.readyState, "ended");
  assert.equal(h.videos[0].srcObject, currentStream);
});

test("Start preserves the camera permission-denied message", async () => {
  const h = await headset({ page: true, cameraOutcomes: [() => { throw new DOMException("denied", "NotAllowedError"); }] });
  assert.equal(h.pageMessage.textContent, "Allow the camera in your browser, then press Start.");
  assert.equal(h.startButton.disabled, false);
});

test("Start publishes setup messages in order and announces the camera before cleanup", async () => {
  let duringCleanup;
  const h = await headset({ page: true, autoStart: false, motion: { requestPermission: () => "granted" },
    clearView: (message) => { duringCleanup = message; }, cameraOutcomes: [() => new Promise(() => {})],
  });
  h.start();
  await settle();
  assert.deepEqual(h.pageMessages.slice(1), ["Starting…", "Asking for motion…", "Opening the camera…"]);
  assert.equal(duringCleanup, "Opening the camera…");
});

test("Start queues a sanitized voice unlock error before the glasses socket opens", async () => {
  const h = await headset({ page: true, autoStart: false, unlockError: new TypeError(
    "Cannot read properties of undefined (private name) https://laptop.test/?token=123",
  ) });
  const starting = h.start();
  assert.equal(h.sockets.length, 0);
  await starting.catch(() => {});
  await settle();
  assert.deepEqual(glasses(h)?.sent, []);
  h.advance(0);
  assert.equal(glasses(h).sent[0].type, "hello");
  assert.deepEqual(diagMessages(h).filter(({ event }) => event === "js_error").map(({ detail }) => detail), [
    "TypeError: Cannot read properties of undefined",
  ]);
});

test("startup diagnostics tolerate unavailable or throwing optional performance APIs", async () => {
  const unavailable = () => { throw new TypeError("Unavailable"); };
  const h = await headset({ page: true, performanceOverrides: {
    getEntriesByType: { get: unavailable }, memory: { get: unavailable },
  } });
  assert.doesNotThrow(h.sampleMemory);
  assert.equal(diagMessages(h)[0].detail, "navigate");
});

test("diagnostics survive a missing clock and a throwing sender and flush when reconnected", async () => {
  const h = await headset({ page: true, autoStart: false, performanceOverrides: { now: { value: undefined } } });
  assert.doesNotThrow(() => h.setDiagnosticSender(() => { throw new Error("Socket closed"); }));
  assert.doesNotThrow(() => h.diag("js_error", "TypeError"));
  const sent = [];
  h.setDiagnosticSender((message) => { sent.push(message); return true; });
  assert.deepEqual(sent.map(({ event }) => event), ["page_start", "js_error"]);
  assert.ok(sent.every(({ t }) => Number.isInteger(t) && t >= 0));
});

test("older WebKit can clear the cards layer during startup", async () => {
  const cards = new vm.SourceTextModule(source("cards"));
  await cards.link(() => new vm.SourceTextModule(source("maths")));
  await cards.evaluate();
  const layer = { textContent: "old cards" };
  const eye = { layer, turningPill: { hidden: false } };
  const view = { eyes: [eye], hideCards() {}, turning: true, tracks: new Map([[1, {}]]) };
  cards.namespace.HeadsetView.prototype.clear.call(view);
  assert.equal(layer.textContent, "");
  assert.equal(eye.turningPill.hidden, true);
  assert.equal(view.tracks.size, 0);
});

test("a throwing video frame callback falls back to watching playback during startup", async () => {
  const h = await headset({ page: true, autoStart: false, videoFrames: "unavailable" });
  await h.begin().catch(() => {});
  h.advance(1000);
  assert.equal(glasses(h)?.readyState, 1);
  assert.equal(h.videos[0].paused, false);
});

test("headset startup modules avoid newer Safari APIs", () => {
  const newerApis = /\.\s*(?:at|hasOwn|replaceAll|replaceChildren)\s*\(|\bstructuredClone\s*\(|\b(?:crypto\s*\.\s*randomUUID|Promise\s*\.\s*withResolvers|AbortSignal\s*\.\s*(?:timeout|any))\b|\(\?<[=!]/;
  for (const name of ["headset", "camera", "mirror", "voice", "diag", "cards", "/js/live.js", "/js/api.js"]) {
    assert.doesNotMatch(source(name), newerApis, name);
  }
});

test("speech defers iOS audio/camera recovery until speech finishes so TTS is not cut off", async () => {
  const h = await headset({ page: true, streaming: true, eyes: 2 });
  h.receive({ type: "assistant", reply: "Your blue bottle was last seen on the desk.", speak: true });
  const line = h.spoken.at(-1);
  line.onstart();

  const resumesBefore = h.audio().resumes;
  const playsBefore = h.videos.map((v) => v.plays);
  const camerasBefore = h.cameras.length;

  // Simulate iOS Safari interrupting audio & pausing/muting camera during TTS.
  h.audio().change("interrupted");
  assert.equal(h.audio().resumes, resumesBefore, "must not reclaim AudioContext mid-speech");
  assert.equal(h.states.at(-1), "speaking", "must stay speaking during transient iOS interruption");

  h.videos[0].paused = h.videos[0].staysPaused = true;
  h.videos[0].playFails = true;
  h.videos[0].dispatchEvent(new Event("pause"));
  changeTrack(h.cameras[0].track, "mute");
  changeTrack(h.tracks[0], "ended");
  h.advance(2500);
  await settle();

  assert.deepEqual(h.videos.map((v) => v.plays), playsBefore, "must not call video.play() during speech");
  assert.notEqual(h.alerts.at(-1), "Camera restarting…", "must not restart camera during speech");
  assert.equal(h.cameras.length, camerasBefore);
  assert.equal(h.tracks.length, 1, "must defer mic getUserMedia until speech finishes");

  // Once speech finishes naturally, video, audio context, and mic recover cleanly.
  h.videos[0].playFails = false;
  h.videos[0].staysPaused = false;
  changeTrack(h.cameras[0].track, "unmute");
  line.onend();
  await settle();
  assert.equal(h.videos[0].plays, playsBefore[0] + 1);
  assert.ok(h.audio().resumes > resumesBefore, "AudioContext resumes after speech ends");
  assert.equal(h.tracks.length, 2, "deferred mic reopens after speech ends");
});

test("reminders appear visually and speak only when speak is not false", async () => {
  const h = await headset({ page: true, streaming: true });
  h.receive({
    type: "reminder",
    reminder_id: 1,
    text: "Refill your bottle",
    trigger: { id: 7, name: "Blue bottle" },
    speak: true,
  });
  assert.equal(h.reminders.length, 1);
  assert.equal(h.messages.at(-1), "Refill your bottle");
  assert.deepEqual(heard(h), ["Refill your bottle"]);

  h.spoken.at(-1).onend();
  h.receive({
    type: "reminder",
    reminder_id: 2,
    text: "Ask about deadline",
    trigger: { id: 8, name: "Dr. X" },
    speak: false,
  });
  assert.equal(h.reminders.length, 2);
  assert.equal(h.messages.at(-1), "Ask about deadline");
  assert.deepEqual(heard(h), ["Refill your bottle"]);
});

test("assistant confirm reply opens follow-up listening after speech ends naturally, not on barge-in", async () => {
  const h = await headset({ page: true, streaming: true });
  const socket = audioSocket(h);
  h.receive({ type: "assistant", reply: "Add views from here? Say yes or no.", speak: true, confirm: true });
  const line = h.spoken.at(-1);
  line.onstart();
  line.onend();
  assert.equal(audioControls(socket).at(-1), "talk");

  const talksBefore = audioControls(socket).filter((c) => c === "talk").length;
  h.receive({ type: "assistant", reply: "Add views again? Say yes or no.", speak: true, confirm: true });
  const second = h.spoken.at(-1);
  second.onstart();
  h.receive({ type: "voice", state: "listening" });
  second.onend?.();
  assert.equal(audioControls(socket).filter((c) => c === "talk").length, talksBefore);
});

test("enrolment result skips phone speech when speak is false", async () => {
  const h = await headset({ page: true, streaming: true });
  h.receive({
    type: "enrolment",
    id: "en_laptop",
    status: "learned",
    message: "The item is learned.",
    version: 2,
    collected: 10,
    wanted: 10,
    entity_id: 1,
    speak: false,
  });
  assert.deepEqual(heard(h), []);
});

test("requestVideoFrameCallback is throttled to watch interval instead of every video frame", async () => {
  const h = await headset({ page: true, eyes: 2, videoFrames: true });
  h.advance(1000);
  // 1 initial callback + 2 watch ticks (at 500ms and 1000ms) = 3 callbacks per eye (not ~50).
  for (const video of h.videos) {
    assert.ok(video.frameCallbacks <= 4, `expected throttled callbacks, got ${video.frameCallbacks}`);
  }
});

test("PictureSender uses async canvas.toBlob when available and drops stale callbacks on stop", async () => {
  let blobCallbacks = [];
  let now = 1000;
  let timerId = 0;
  const timers = new Map();
  class FakeFileReader {
    readAsDataURL(blob) {
      this.result = blob.dataUrl;
      queueMicrotask(() => this.onload?.());
    }
  }
  const canvas = {
    width: 0,
    height: 0,
    getContext: () => ({ drawImage() {} }),
    toBlob(cb) {
      blobCallbacks.push(cb);
    },
    toDataURL() {
      throw new Error("should use async toBlob when available");
    },
  };
  const sandbox = vm.createContext({
    FileReader: FakeFileReader,
    performance: { now: () => now },
    document: { createElement: () => canvas, hidden: false },
    window: {
      setTimeout(cb, delay) { timers.set(++timerId, cb); return timerId; },
      clearTimeout(id) { timers.delete(id); },
    },
    HTMLMediaElement: { HAVE_CURRENT_DATA: 2 },
  });
  const cameraMod = new vm.SourceTextModule(source("camera"), { context: sandbox });
  const diagMod = new vm.SourceTextModule(source("diag"), { context: sandbox });
  const mathsMod = new vm.SourceTextModule(source("maths"), { context: sandbox });
  await cameraMod.link((p) => (p === "/headset/diag.js" ? diagMod : mathsMod));
  await cameraMod.evaluate();

  const sent = [];
  const fakeCamera = {
    videos: [{ videoWidth: 640, videoHeight: 480 }],
    canSend: () => true,
    requestRestart() {},
  };
  const sender = new cameraMod.namespace.PictureSender(fakeCamera, (msg) => {
    sent.push(msg);
    return true;
  });
  sender.start();
  for (const cb of [...timers.values()]) cb();
  timers.clear();
  assert.equal(blobCallbacks.length, 1);

  // Stopping mid-encode must discard the stale callback.
  sender.stop();
  blobCallbacks.shift()({ dataUrl: "data:image/jpeg;base64,STALE" });
  await settle();
  assert.equal(sent.length, 0);

  // Starting again delivers the fresh async JPEG.
  sender.start();
  for (const cb of [...timers.values()]) cb();
  timers.clear();
  assert.equal(blobCallbacks.length, 1);
  blobCallbacks.shift()({ dataUrl: "data:image/jpeg;base64,FRESH" });
  await settle();
  assert.equal(sent.length, 1);
  assert.equal(sent[0].jpeg_b64, "FRESH");
});

test("HeadsetView.showDetections batches DOM box writes before layout reads", async () => {
  const ops = [];
  class FakeStyle {
    set transform(v) { ops.push("write"); }
    set width(v) { ops.push("write"); }
    set height(v) { ops.push("write"); }
    setProperty() { ops.push("write"); }
  }
  class FakeNode {
    constructor(tag) {
      this.tag = tag;
      this.children = [];
      this.dataset = new Proxy({}, {
        set(target, prop, value) {
          ops.push(`write:${String(prop)}`);
          target[prop] = value;
          return true;
        },
      });
      this.style = new FakeStyle();
      this.hidden = false;
      this.textContent = "";
    }
    get firstElementChild() { return this.children[0]; }
    get offsetHeight() { ops.push("read"); return 36; }
    get offsetWidth() { ops.push("read"); return 110; }
    append(...nodes) { this.children.push(...nodes); }
    prepend(...nodes) { this.children.unshift(...nodes); }
    setAttribute() {}
    toggleAttribute() {}
    remove() {}
  }
  const sandbox = vm.createContext({
    performance: { now: () => 2000 },
    document: {
      createElement: (tag) => new FakeNode(tag),
      createElementNS: (_ns, tag) => new FakeNode(tag),
    },
  });
  const cardsMod = new vm.SourceTextModule(source("cards"), { context: sandbox });
  const mathsMod = new vm.SourceTextModule(source("maths"), { context: sandbox });
  await cardsMod.link(() => mathsMod);
  await cardsMod.evaluate();

  const view = Object.create(cardsMod.namespace.HeadsetView.prototype);
  view.eyes = [{ layer: new FakeNode("div") }];
  view.tracks = new Map();
  view.reminders = new Map();
  view.trainedBy = "us";
  view.turning = false;
  view.lastTurnEnd = -Infinity;
  view.lastFrameId = 0;
  view.pictureWidth = 500;
  view.pictureHeight = 375;
  view.crop = { x0: 0, y0: 0, fx: 1, fy: 1 };

  const items = [
    { track_id: 1, entity_id: 10, label: "Bottle", type: "item", confidence: 0.9, state: "confirmed", box: [0.1, 0.2, 0.3, 0.6] },
    { track_id: 2, entity_id: 11, label: "Keys", type: "item", confidence: 0.88, state: "confirmed", box: [0.5, 0.2, 0.7, 0.6] },
    { track_id: 3, entity_id: null, label: null, type: "item", kind: "cup", confidence: 0.5, state: "unsure", box: [0.75, 0.2, 0.9, 0.6] },
  ];
  view.showDetections(items, { id: 1, capturedAt: 2000 });

  // All reads must occur in one contiguous block (no read -> write -> read reflow thrashing).
  const firstRead = ops.indexOf("read");
  const lastRead = ops.lastIndexOf("read");
  assert.ok(firstRead >= 0, "expected layout reads");
  for (let i = firstRead; i <= lastRead; i += 1) {
    assert.equal(ops[i], "read", `interleaved ${ops[i]} between layout reads at index ${i}`);
  }
});

test("PictureSender backs off spacing when the brain reports frames arriving too fast", async () => {
  let now = 1000;
  let timerId = 0;
  const timers = new Map();
  const canvas = {
    width: 0,
    height: 0,
    getContext: () => ({ drawImage() {} }),
    toDataURL: () => "data:image/jpeg;base64,TEST",
  };
  const sandbox = vm.createContext({
    performance: { now: () => now },
    document: { createElement: () => canvas, hidden: false },
    window: {
      setTimeout(cb, delay) { timers.set(++timerId, { cb, at: now + delay }); return timerId; },
      clearTimeout(id) { timers.delete(id); },
    },
    HTMLMediaElement: { HAVE_CURRENT_DATA: 2 },
  });
  const cameraMod = new vm.SourceTextModule(source("camera"), { context: sandbox });
  const diagMod = new vm.SourceTextModule(source("diag"), { context: sandbox });
  const mathsMod = new vm.SourceTextModule(source("maths"), { context: sandbox });
  await cameraMod.link((p) => (p === "/headset/diag.js" ? diagMod : mathsMod));
  await cameraMod.evaluate();

  const sent = [];
  const fakeCamera = { videos: [{ videoWidth: 640, videoHeight: 480 }], canSend: () => true, requestRestart() {} };
  const sender = new cameraMod.namespace.PictureSender(fakeCamera, (msg) => { sent.push(msg); return true; });
  sender.start();
  for (const [id, t] of [...timers]) { timers.delete(id); now = t.at; t.cb(); }
  assert.equal(sent.length, 1);

  now += 20;
  sender.answer({ type: "error", frame_id: 1, code: "VALIDATION_ERROR", message: "Frames are arriving too fast." });
  const scheduled = [...timers.values()][0];
  assert.ok(scheduled.at - 1000 >= 250, `expected backoff to >=250ms, got ${scheduled.at - 1000}`);
});

test("HeadsetMirror negotiates sendonly WebRTC video, swaps track on restart, and runs binary fallback only when needed", async () => {
  const peers = [];
  const sentJson = [];
  const sentBinary = [];
  let timerId = 0;
  const timers = new Map();
  let blobCalls = 0;

  class FakePeerConnection {
    constructor(config) {
      this.config = config;
      this.transceivers = [];
      this.replaced = [];
      this.closed = false;
      this.remote = null;
      this.addedCandidates = [];
      peers.push(this);
    }
    addTransceiver(track, init) {
      const sender = {
        track,
        getParameters: () => ({ encodings: [{}] }),
        setParameters: async (params) => { this.params = params; },
        replaceTrack: async (next) => { this.replaced.push(next); sender.track = next; },
      };
      this.transceivers.push({ track, init, sender });
      return { sender };
    }
    async createOffer() { return { type: "offer", sdp: "v=0\r\noffer" }; }
    async setLocalDescription(desc) { this.local = desc; }
    async setRemoteDescription(desc) { this.remote = desc; }
    async addIceCandidate(cand) { this.addedCandidates.push(cand); }
    close() { this.closed = true; }
  }

  const canvas = {
    width: 0,
    height: 0,
    getContext: () => ({ drawImage() {} }),
    toBlob(cb) {
      blobCalls += 1;
      cb({ size: 1200, type: "image/jpeg" });
    },
  };
  const sandbox = vm.createContext({
    RTCPeerConnection: FakePeerConnection,
    performance: { now: () => 1000 },
    document: { createElement: () => canvas, hidden: false },
    window: {
      RTCPeerConnection: FakePeerConnection,
      setTimeout(cb, delay) { timers.set(++timerId, { cb, delay }); return timerId; },
      clearTimeout(id) { timers.delete(id); },
    },
  });
  const mirrorMod = new vm.SourceTextModule(source("mirror"), { context: sandbox });
  const diagMod = new vm.SourceTextModule(source("diag"), { context: sandbox });
  await mirrorMod.link(() => diagMod);
  await mirrorMod.evaluate();

  const track1 = { kind: "video", readyState: "live", id: "t1" };
  const track2 = { kind: "video", readyState: "live", id: "t2" };
  const fakeCamera = {
    stream: { getVideoTracks: () => [track1] },
    videos: [{ videoWidth: 640, videoHeight: 480 }],
    speaking: false,
    canSend: () => true,
  };
  const fakeLive = {
    bufferedAmount: 0,
    send(msg) { sentJson.push(msg); return true; },
    sendBinary(blob) { sentBinary.push(blob); return true; },
  };
  const mirror = new mirrorMod.namespace.HeadsetMirror(fakeCamera, fakeLive);

  // Request starts a sendonly local-only WebRTC peer (iceServers: []).
  await mirror.handleSignal({ type: "rtc", action: "request", viewer_id: "a1b2" });
  assert.equal(peers.length, 1);
  assert.equal(JSON.stringify(peers[0].config), JSON.stringify({ iceServers: [] }));
  assert.equal(peers[0].transceivers[0].init.direction, "sendonly");
  assert.equal(sentJson[0].action, "offer");
  assert.equal(sentJson[0].viewer_id, "a1b2");

  // Early ICE candidate queues until answer arrives, then flushes.
  await mirror.handleSignal({ type: "rtc", action: "candidate", viewer_id: "a1b2", candidate: "c1", sdp_mid: "0", sdp_mline_index: 0 });
  assert.equal(peers[0].addedCandidates.length, 0);
  await mirror.handleSignal({ type: "rtc", action: "answer", viewer_id: "a1b2", sdp: "v=0\r\nanswer" });
  assert.equal(peers[0].addedCandidates.length, 1);

  // Camera restart swaps the video track cleanly without tearing down WebRTC.
  fakeCamera.stream = { getVideoTracks: () => [track2] };
  mirror.setStream(fakeCamera.stream);
  assert.deepEqual(peers[0].replaced, [track2]);

  // Fallback closes WebRTC for that viewer and starts binary preview loop.
  await mirror.handleSignal({ type: "rtc", action: "fallback", viewer_id: "a1b2" });
  assert.equal(peers[0].closed, true);
  assert.equal(sentBinary.length, 1);
  assert.equal(blobCalls, 1);

  // Backpressure pauses binary sends when bufferedAmount is high.
  fakeLive.bufferedAmount = 256 * 1024;
  for (const [id, t] of [...timers]) { timers.delete(id); t.cb(); }
  assert.equal(sentBinary.length, 1);

  // Close stops the fallback loop cleanly.
  await mirror.handleSignal({ type: "rtc", action: "close", viewer_id: "a1b2" });
  assert.equal(timers.size, 0);
});
