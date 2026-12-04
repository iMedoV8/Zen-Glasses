import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = (name) => readFileSync(
  new URL(`../../src/zen_glasses/api/static/headset/${name}.js`, import.meta.url), "utf8",
);
const WAKE = "/api/assistant/listen";
const COMMAND = "/api/assistant/voice";
const MODEL_NOT_READY = "Voice: laptop speech model not ready";
const TAP_TO_RESUME = "Tap to turn the mic back on";
const settle = () => new Promise((resolve) => setImmediate(resolve));

async function headset({ sampleRate = 48000, blocked = false, page = false } = {}) {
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
  const nodes = { "#headset-start": startButton, "#headset-view": root };
  document.querySelector = (selector) => nodes[selector] ?? {};

  let timerId = 0;
  const timers = new Map();
  const window = new EventTarget();
  Object.assign(window, {
    AudioContext,
    innerWidth: 852,
    innerHeight: 393,
    location: { search: "", pathname: "/headset/" },
    setTimeout(callback, delay) {
      timers.set(++timerId, { callback, at: now + delay });
      return timerId;
    },
    clearTimeout: (id) => timers.delete(id),
    setInterval() {},
    clearInterval() {},
    speechSynthesis: {
      speak: (line) => spoken.push(line),
      cancel() {},
    },
  });

  const sandbox = vm.createContext({
    Blob, FormData, URLSearchParams, window, document,
    performance: { now: () => now },
    navigator: {
      mediaDevices: {
        async getUserMedia() {
          const track = new Track();
          tracks.push(track);
          return { getAudioTracks: () => [track], getTracks: () => [track] };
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
  const api = fake({
    BrainError: Error,
    request(path, options) {
      if (path === "/api/models") return Promise.resolve({ json: async () => ({}) });
      return new Promise((resolve, reject) => requests.push({
        path, clip: options.form.get("audio"), reject,
        answer: (body) => resolve({ json: async () => body }),
      }));
    },
  });
  const voiceModule = new vm.SourceTextModule(source("voice"), { context: sandbox });
  let voice;
  if (page) {
    const video = new EventTarget();
    video.play = async () => {};
    const modules = {
      "/js/api.js": api,
      "/headset/voice.js": voiceModule,
      "/js/live.js": fake({
        LiveConnection: class {
          constructor(_path, handlers) { this.handlers = handlers; }
          start() { this.handlers.changed("open", ""); }
          stop() {}
        },
      }),
      "/headset/camera.js": fake({
        Camera: class { async start() { return true; } stop() {} },
        PictureSender: class { fps() { return 0; } stop() {} },
      }),
      "/headset/cards.js": fake({
        HeadsetView: class {
          videos = [video];
          setFit() {}
          layout() {}
          clear() {}
          showLink() {}
          showAlert() {}
          showTeaching() {}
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
    now += ms;
    for (const [id, timer] of timers) {
      if (timer.at > now) continue;
      timers.delete(id);
      timer.callback();
    }
  }

  function feed(level, blocks) {
    const samples = new Float32Array(4096).fill(level);
    for (let block = 0; block < blocks; block += 1) {
      advance(frameTime);
      processor.onaudioprocess?.({ inputBuffer: { getChannelData: () => samples } });
    }
  }

  return {
    voice, requests, states, diagnostics, replies, spoken, tracks, fit, messages,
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
  h.utterance(); // Starts before the deadline but qualifies and finishes after it.
  h.requests[1].answer({ wake: false });
  await settle();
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
