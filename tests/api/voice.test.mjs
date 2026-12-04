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
  const detections = [];
  const alerts = [];
  const cancellations = [];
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
    sampleRate = sampleRate;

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
  const root = new EventTarget();
  root.querySelectorAll = (selector) => selector === "[data-fit-voice]" ? fit : [];
  const setup = {};
  const pageMessage = {};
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
    innerWidth: 852,
    innerHeight: 393,
    location: { search: "?mono=1", pathname: "/headset/", origin: "https://laptop.test", host: "laptop.test" },
    localStorage: { getItem: (key) => key === "zen.token" ? "fake" : null },
    setTimeout(callback, delay) {
      timers.set(++timerId, { callback, at: now + delay });
      return timerId;
    },
    clearTimeout: (id) => timers.delete(id),
    setInterval() {},
    clearInterval() {},
    speechSynthesis: {
      speak(line) {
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

    constructor() {
      super();
      sockets.push(this);
      this.openTimer = window.setTimeout(() => {
        this.readyState = WebSocket.OPEN;
        this.dispatchEvent(new Event("open"));
        if (heartbeat) this.pulse();
      }, 0);
    }

    pulse() {
      this.pulseTimer = window.setTimeout(() => {
        this.receive({ type: "heartbeat", t: now });
        this.pulse();
      }, 1000);
    }

    send(raw) {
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

    close() {
      this.closeCount += 1;
      this.readyState = 3;
      window.clearTimeout(this.openTimer);
      window.clearTimeout(this.pulseTimer);
      this.dispatchEvent(new Event("close"));
    }
  }

  const sandbox = vm.createContext({
    AbortController, Blob, FormData, Headers, URL, URLSearchParams, WebSocket, window, document,
    HTMLMediaElement: { HAVE_CURRENT_DATA: 2 },
    performance: { now: () => now },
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
        async getUserMedia({ audio }) {
          const track = new Track();
          if (audio) tracks.push(track);
          return { getAudioTracks: () => [track], getVideoTracks: () => [track], getTracks: () => [track] };
        },
      },
    },
    SpeechSynthesisUtterance: class {
      constructor(text) { this.text = text; }
    },
  });
  const fake = (exports) => new vm.SyntheticModule(Object.keys(exports), function () {
    for (const [key, value] of Object.entries(exports)) this.setExport(key, value);
  }, { context: sandbox });
  const script = (name) => new vm.SourceTextModule(source(name), { context: sandbox });
  const api = script("/js/api.js");
  const voiceModule = script("voice");
  let voice;
  if (page) {
    const video = new EventTarget();
    video.play = async () => {};
    Object.assign(video, { videoWidth: ready ? 640 : 0, videoHeight: ready ? 480 : 0, readyState: ready ? 2 : 0 });
    const modules = {
      "/js/api.js": api,
      "/headset/voice.js": voiceModule,
      "/js/live.js": script("/js/live.js"),
      "/headset/camera.js": script("camera"),
      "/headset/maths.js": script("maths"),
      "/headset/cards.js": fake({
        HeadsetView: class {
          videos = [video];
          setFit() {}
          layout() {}
          clear() {}
          showLink() {}
          showAlert(title) { alerts.push(title); }
          showTeaching(message) { teaching.push(message); }
          showCamera() {}
          showDetections(items) { detections.push(items); }
          showCloud() {}
          showModel() {}
          showMic(state) { states.push(state); }
          showMessage(text) { messages.push(text); }
        },
      }),
    };
    const pageModule = new vm.SourceTextModule(source("headset"), { context: sandbox });
    await pageModule.link((path) => modules[path]);
    await pageModule.evaluate();
    startButton.dispatchEvent(new Event("click"));
    await settle();
    if (!frameSendFails) advance(0);
  } else {
    await voiceModule.link(() => api);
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
      timers.delete(id);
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
    teaching, detections, alerts, cancellations, setup, pageMessage, startButton,
    receive: (message) => sockets.at(-1).receive(message),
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
  h.advance(249);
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
  h.advance(249);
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
