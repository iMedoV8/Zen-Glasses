import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { setImmediate as settle } from "node:timers/promises";
import { createContext, SourceTextModule, SyntheticModule } from "node:vm";

// Run the real page with controlled image decodes, paint callbacks and API replies.
const source = readFileSync(new URL("../../src/zen_glasses/api/static/audience/audience.js", import.meta.url), "utf8");

function deferred() {
  let resolve, reject;
  const promise = new Promise((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}

class Element {
  constructor() {
    this.children = [];
    this.dataset = {};
    this.style = {};
    this.attrs = new Map();
    this.text = "";
    this.textWrites = 0;
    this.replacements = 0;
    this.listeners = new Map();
  }
  set textContent(value) { this.text = value; this.textWrites += 1; }
  get textContent() { return this.text; }
  set src(value) { this.setAttribute("src", value); }
  get src() { return this.getAttribute("src"); }
  get attributes() { return Array.from(this.attrs, ([name, value]) => ({ name, value })); }
  get firstElementChild() { return this.children[0] ?? null; }
  get nextElementSibling() { return this.parent.children[this.parent.children.indexOf(this) + 1] ?? null; }
  setAttribute(name, value) { this.attrs.set(name, value); }
  getAttribute(name) { return this.attrs.get(name) ?? null; }
  hasAttribute(name) { return this.attrs.has(name); }
  toggleAttribute(name, on) {
    if (on) this.attrs.set(name, "");
    else this.attrs.delete(name);
  }
  append(...nodes) {
    this.children.push(...nodes);
    for (const node of nodes) node.parent = this;
  }
  replaceChildren(...nodes) {
    this.replacements += 1;
    for (const child of this.children) child.parent = null;
    this.children = [];
    this.append(...nodes);
  }
  replaceWith(node) {
    const parent = this.parent;
    parent.children[parent.children.indexOf(this)] = node;
    node.parent = parent;
    this.parent = null;
  }
  insertBefore(node, before) {
    if (node.parent) node.remove();
    this.children.splice(before ? this.children.indexOf(before) : this.children.length, 0, node);
    node.parent = this;
  }
  remove() {
    this.parent.children.splice(this.parent.children.indexOf(this), 1);
    this.parent = null;
  }
  addEventListener(type, fn) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(fn);
  }
  async click() {
    for (const fn of this.listeners.get("click") ?? []) await fn({ preventDefault() {} });
  }
}

async function page({ reply = async () => ({}), imageDecode = true, rtc = null, bitmap = null } = {}) {
  const nodes = new Map();
  let now = 10000;
  let timerId = 0;
  const timeouts = new Map();
  const drawn = [];
  function node(name) {
    if (!nodes.has(name)) nodes.set(name, new Element());
    return nodes.get(name);
  }
  node("picture").setAttribute("class", "mc-picture");
  node("picture").setAttribute("data-picture", "");
  node("picture").setAttribute("alt", "What the helmet camera sees now");
  node("video").hidden = true;
  node("video").play = async () => {};
  node("canvas").hidden = true;
  node("canvas").getContext = () => ({ drawImage(img, x, y) { drawn.push({ img, x, y }); } });
  node("view").append(node("picture"), node("video"), node("canvas"));
  for (const [name, text] of [["today", "No sightings yet today"], ["reminders", "No reminders"]]) {
    const empty = new Element();
    empty.textContent = text;
    node(name).append(empty);
  }

  let handlers;
  const sent = [];
  const images = [];
  const paints = [];
  const intervals = new Map();
  const context = createContext({
    document: {
      querySelector: (selector) => node(selector.slice(6, -1)),
      querySelectorAll: () => [],
      createElement: () => new Element(),
    },
    Image: class extends Element {
      constructor() {
        super();
        this.decoding = deferred();
        if (imageDecode) this.decode = () => this.decoding.promise;
        images.push(this);
      }
    },
    createImageBitmap: bitmap ?? undefined,
    RTCPeerConnection: rtc ?? undefined,
    MediaStream: class { constructor(tracks) { this.tracks = tracks; } },
    fetch: async () => ({ ok: true }),
    performance: { now: () => now },
    requestAnimationFrame: (callback) => paints.push(callback),
    window: {
      RTCPeerConnection: rtc ?? undefined,
      localStorage: { getItem: () => "test-token" },
      setInterval: (callback, ms) => intervals.set(ms, callback),
      clearTimeout(id) { timeouts.delete(id); },
      setTimeout(cb, ms) { const id = ++timerId; timeouts.set(id, { cb, at: now + ms }); return id; },
    },
  });

  const apiCalls = [];
  const api = {
    BrainError: Error, goToPair() {}, pair() {},
    request: async (url, options) => ({ json: async () => {
      apiCalls.push({ url, options });
      if (url === "/api/models") return { models: [], object_model: null };
      if (url === "/api/settings/voice-output") {
        const custom = await reply(url, options);
        return custom && "voice_output" in custom ? custom : { voice_output: options?.json?.voice_output ?? "phone" };
      }
      return reply(url, options);
    } }),
  };
  const live = {
    LiveConnection: class {
      constructor(_path, callbacks) { handlers = callbacks; }
      start() {}
      send(msg) { sent.push(msg); return true; }
    },
  };
  const script = new SourceTextModule(source, { context });
  await script.link((path) => {
    assert.ok(path === "/js/api.js" || path === "/js/live.js", path);
    const exports = path === "/js/api.js" ? api : live;
    return new SyntheticModule(Object.keys(exports), function () {
      for (const [name, value] of Object.entries(exports)) this.setExport(name, value);
    }, { context });
  });
  await script.evaluate();
  return {
    node, images, intervals, apiCalls, sent, drawn,
    opened: () => handlers.opened?.(),
    closed: () => handlers.closed?.(),
    binary: (data) => handlers.binary?.(data),
    message: handlers.message,
    advance: (ms) => {
      now += ms;
      for (const [id, t] of [...timeouts]) {
        if (t.at <= now) { timeouts.delete(id); t.cb(); }
      }
    },
    picture: () => node("view").children[0],
    paint: () => { for (const callback of paints.splice(0)) callback(); },
  };
}

function detections(frame_id, items = [item(`frame ${frame_id}`)]) {
  return { type: "detections", frame_id, latency_ms: 100, items };
}

function item(label, box = [0.1, 0.1, 0.2, 0.3]) {
  return { track_id: 7, type: "item", state: "confirmed", label, confidence: 0.82, box };
}

function preview(frame_id) {
  return { type: "frame_preview", frame_id, jpeg_b64: `TEST${frame_id}` };
}

function expectPair(screen, frame) {
  assert.equal(screen.picture().src, `data:image/jpeg;base64,TEST${frame}`, "visible picture");
  assert.equal(screen.node("boxes").children[0].children[0].children[0].textContent, `frame ${frame}`, "visible box");
}

test("clears the ask picture as soon as the cloud becomes unavailable", async () => {
  const screen = await page();
  screen.message({ type: "cloud", state: "sending", jpeg_b64: "/9j/4AAQ" });
  assert.equal(screen.node("said").children[1].src, "data:image/jpeg;base64,/9j/4AAQ");
  screen.message({ type: "cloud", state: "unavailable" });
  assert.equal(screen.node("said").children.length, 1);
  screen.message({ type: "assistant", reply: "I can't reach the cloud right now." });
  assert.equal(screen.node("said").children.length, 1);
});

test("keeps the ask picture during sending and clears it on a later non-vision reply", async () => {
  const screen = await page();
  screen.message({ type: "cloud", state: "sending", jpeg_b64: "/9j/4AAQ" });
  screen.message({ type: "assistant", reply: "One moment, I'm still looking." });
  assert.equal(screen.node("said").children[1].src, "data:image/jpeg;base64,/9j/4AAQ");
  screen.message({ type: "cloud", state: "idle" });
  screen.message({ type: "assistant", source: "cloud_vision", reply: "It looks like a sign." });
  assert.equal(screen.node("said").children[1].src, "data:image/jpeg;base64,/9j/4AAQ");
  screen.message({ type: "assistant", source: "cloud_language", reply: "Last seen at 08:12." });
  assert.equal(screen.node("said").children.length, 1);
});

async function decode(screen, frame) {
  screen.images.find((image) => image.src.endsWith(`TEST${frame}`))?.decoding.resolve();
  await settle();
}

test("keeps a picture and its boxes together when a newer decode passes an older one", async () => {
  const screen = await page();
  screen.message(detections(1));
  screen.message(preview(1));
  assert.equal(screen.picture().src, null, "before decode");
  await decode(screen, 1);
  assert.equal(screen.picture().src, null, "before animation frame");
  screen.paint();
  expectPair(screen, 1);

  screen.message(detections(2));
  screen.message(preview(2));
  screen.message(preview(3)); // Decode can finish before detections for the same picture arrive.
  await decode(screen, 3);
  screen.paint();
  expectPair(screen, 1);
  screen.message(detections(3));
  screen.paint();
  expectPair(screen, 3);
  assert.equal(screen.picture().getAttribute("class"), "mc-picture");
  assert.equal(screen.picture().getAttribute("data-picture"), "");
  assert.equal(screen.picture().getAttribute("alt"), "What the helmet camera sees now");

  await decode(screen, 2);
  screen.paint();
  expectPair(screen, 3);
  screen.message(detections(2));
  screen.paint();
  expectPair(screen, 3);
  screen.message(detections(3, [item("new label")]));
  screen.paint();
  assert.equal(screen.node("boxes").children[0].children[0].children[0].textContent, "new label");
  assert.equal(screen.picture().src, "data:image/jpeg;base64,TEST3");
});

test("keeps the last good pair on decode failure", async () => {
  const screen = await page();
  screen.message(detections(1));
  screen.message(preview(1));
  await decode(screen, 1);
  screen.paint();
  screen.message(detections(2));
  screen.message(preview(2));
  screen.images[1]?.decoding.reject(new Error("bad JPEG"));
  await settle();
  screen.paint();
  expectPair(screen, 1);
});

test("drops a queued paint if a newer preview arrives before it runs", async () => {
  const screen = await page();
  screen.message(detections(1));
  screen.message(preview(1));
  await decode(screen, 1);
  screen.message(detections(2));
  screen.message(preview(2));
  screen.paint();
  assert.equal(screen.picture().src, null);
  await decode(screen, 2);
  screen.paint();
  expectPair(screen, 2);
});

test("uses the load event when the image has no decode method", async () => {
  const screen = await page({ imageDecode: false });
  screen.message(detections(1));
  screen.message(preview(1));
  assert.equal(screen.picture().src, null);
  screen.images[0].onload();
  await settle();
  screen.paint();
  expectPair(screen, 1);
});

test("reuses track boxes and leaves identical rows and status text alone", async () => {
  const screen = await page();
  const send = async (frame, items) => {
    screen.message(detections(frame, items));
    screen.message(preview(frame));
    await decode(screen, frame);
    screen.paint();
  };
  await send(1, [item("keys", [0.1, 0.1, 0.2, 0.8])]);
  const [box] = screen.node("boxes").children;
  assert.equal(box.getAttribute("data-label-above"), "");
  const [label] = box.children;
  const [row] = screen.node("in-view").children;
  const phone = screen.node("phone-text");
  const tally = screen.node("tally-text");
  const writes = [phone.textWrites, tally.textWrites];
  await send(2, [item("keys", [0.2, 0.1, 0.3, 0.4])]);
  assert.equal(screen.node("boxes").children[0], box);
  assert.equal(box.children[0], label);
  assert.equal(box.style.left, "20%");
  assert.equal(box.getAttribute("data-label-above"), null);
  assert.equal(screen.node("in-view").children[0], row);
  assert.deepEqual([phone.textWrites, tally.textWrites], writes);
  await send(3, [{ ...item("bottle"), track_id: 8 }, { ...item("keys"), state: "unsure", kind: "keys" }]);
  assert.equal(screen.node("boxes").children[1], box);
  assert.equal(box.dataset.look, "unsure");
  assert.equal(label.children[0].textContent, "unknown keys");
  assert.equal(screen.node("in-view").children[1].children[1].children[0].textContent, "unknown keys");
  await send(4, []);
  assert.equal(screen.node("boxes").children.length, 0);
});

test("coalesces memory refreshes and keeps identical panel rows", async () => {
  const firstSightings = deferred();
  const sightings = [{ entity_id: 7, seen_at: "2026-12-04T09:00:00Z" }];
  let reminderText = "Pack the charger";
  let refreshes = 0;
  const screen = await page({ reply: async (url) => {
    if (url.startsWith("/api/sightings?")) {
      refreshes += 1;
      if (refreshes === 1) return firstSightings.promise;
      return { sightings };
    }
    if (url.endsWith("/last-seen")) return { answer: "Last seen by the laptop" };
    assert.equal(url, "/api/reminders");
    return { reminders: [{ entity_id: 7, text: reminderText, status: "pending" }] };
  } });
  screen.message({ type: "assistant", reply: "A reply" });
  screen.message({ type: "enrolment", status: "learned" });
  await settle();
  assert.equal(refreshes, 1, "only one refresh runs while the first is held");
  firstSightings.resolve({ sightings });
  await settle();
  assert.equal(refreshes, 2);
  const today = screen.node("today");
  const reminders = screen.node("reminders");
  assert.equal(today.replacements, 1);
  assert.equal(reminders.replacements, 1);
  const [sightingRow] = today.children;
  const [reminderRow] = reminders.children;
  screen.intervals.get(30000)();
  await settle();
  assert.equal(refreshes, 3);
  assert.equal(today.children[0], sightingRow);
  assert.equal(reminders.children[0], reminderRow);
  reminderText = "Pack the keys";
  screen.message({ type: "reminder", text: "Done" });
  await settle();
  assert.equal(refreshes, 4);
  assert.equal(today.children[0], sightingRow);
  assert.equal(reminders.children[0].children[0].children[0].textContent, reminderText);
});

test("speaker toggle loads and updates voice output setting", async () => {
  let saved = "phone";
  const screen = await page({
    reply: async (url, options) => {
      if (url === "/api/settings/voice-output") {
        if (options?.method === "PUT") saved = options.json.voice_output;
        return { voice_output: saved };
      }
      if (url.startsWith("/api/sightings?")) return { sightings: [] };
      if (url === "/api/reminders") return { reminders: [] };
      return {};
    },
  });
  await settle();
  const button = screen.node("voice-output");
  const label = screen.node("voice-output-text");
  assert.equal(label.textContent, "Speaker: Phone");
  assert.equal(button.dataset.state, "phone");
  assert.equal(button.getAttribute("aria-pressed"), "false");

  await button.click();
  await settle();
  assert.equal(saved, "laptop");
  assert.equal(label.textContent, "Speaker: Laptop");
  assert.equal(button.dataset.state, "laptop");
  assert.equal(button.getAttribute("aria-pressed"), "true");
  assert.ok(
    screen.apiCalls.some(
      ({ url, options }) => url === "/api/settings/voice-output" && options?.method === "PUT" && options.json.voice_output === "laptop",
    ),
  );
});

test("WebRTC offer connects video, notifies connected, and renders OneEuro-smoothed boxes without frame_preview", async () => {
  const peers = [];
  class FakePeerConnection {
    constructor(config) {
      this.config = config;
      this.iceConnectionState = "new";
      this.closed = false;
      peers.push(this);
    }
    async setRemoteDescription(desc) { this.remote = desc; }
    async createAnswer() { return { type: "answer", sdp: "v=0\r\nanswer" }; }
    async setLocalDescription(desc) { this.local = desc; }
    async addIceCandidate() {}
    close() { this.closed = true; }
  }
  const screen = await page({ rtc: FakePeerConnection });
  screen.opened();
  assert.equal(JSON.stringify(screen.sent[0]), JSON.stringify({ type: "rtc", action: "request" }));

  screen.message({ type: "rtc", action: "offer", sdp: "v=0\r\noffer" });
  await settle();
  assert.equal(peers.length, 1);
  assert.equal(JSON.stringify(peers[0].config), JSON.stringify({ iceServers: [] }));
  assert.equal(JSON.stringify(screen.sent[1]), JSON.stringify({ type: "rtc", action: "answer", sdp: "v=0\r\nanswer" }));

  // Simulate track arriving and video starting playback.
  const video = screen.node("video");
  video.videoWidth = 640;
  video.videoHeight = 480;
  peers[0].ontrack?.({ streams: [{ id: "live-stream" }], track: { kind: "video" } });
  for (const fn of video.listeners.get("playing") ?? []) fn();
  assert.equal(video.hidden, false);
  assert.equal(screen.node("picture").hidden, true);
  assert.ok(screen.sent.some((m) => m.type === "rtc" && m.action === "connected"));

  // Detections render immediately without frame_preview, and OneEuro smooths movement.
  screen.message(detections(10, [item("bottle", [0.1, 0.1, 0.2, 0.3])]));
  screen.paint();
  assert.equal(screen.node("boxes").children.length, 1);
  assert.equal(screen.node("boxes").children[0].style.left, "10%");
  screen.advance(125);
  screen.message(detections(11, [item("bottle", [0.5, 0.1, 0.6, 0.3])]));
  screen.paint();
  const smoothedLeft = Number.parseFloat(screen.node("boxes").children[0].style.left);
  assert.ok(smoothedLeft > 10 && smoothedLeft < 50, `expected OneEuro smoothing between 10% and 50%, got ${smoothedLeft}%`);

  // Headset close resets video and clears boxes.
  screen.message({ type: "rtc", action: "close" });
  assert.equal(peers[0].closed, true);
  assert.equal(video.hidden, true);
  assert.equal(screen.node("boxes").children.length, 0);
});

test("WebRTC failure triggers binary fallback and paints binary JPEG blobs on canvas without leaks", async () => {
  const peers = [];
  const closedBitmaps = [];
  class FakePeerConnection {
    constructor() { this.iceConnectionState = "checking"; this.closed = false; peers.push(this); }
    async setRemoteDescription() {}
    async createAnswer() { return { type: "answer", sdp: "v=0" }; }
    async setLocalDescription() {}
    close() { this.closed = true; }
  }
  const screen = await page({
    rtc: FakePeerConnection,
    bitmap: async (blob) => ({
      width: 640,
      height: 480,
      id: blob.id,
      close() { closedBitmaps.push(blob.id); },
    }),
  });
  screen.opened();
  screen.message({ type: "rtc", action: "offer", sdp: "v=0" });
  await settle();
  peers[0].iceConnectionState = "failed";
  peers[0].oniceconnectionstatechange?.();
  assert.ok(screen.sent.some((m) => m.type === "rtc" && m.action === "fallback"));

  screen.binary({ id: "b1" });
  await settle();
  screen.paint();
  assert.equal(screen.node("canvas").hidden, false);
  assert.equal(screen.node("picture").hidden, true);
  assert.equal(screen.drawn.length, 1);
  assert.deepEqual(closedBitmaps, ["b1"]);

  // Detections render on top of the binary canvas immediately.
  screen.message(detections(20, [item("keys", [0.2, 0.2, 0.4, 0.5])]));
  screen.paint();
  assert.equal(screen.node("boxes").children.length, 1);
});

test("ICE connected unhides WebRTC video even when Safari defers playing on hidden video elements", async () => {
  const peers = [];
  let playCalls = 0;
  class FakePeerConnection {
    constructor() { this.iceConnectionState = "checking"; peers.push(this); }
    async setRemoteDescription() {}
    async createAnswer() { return { type: "answer", sdp: "v=0" }; }
    async setLocalDescription() {}
    close() {}
  }
  const screen = await page({ rtc: FakePeerConnection });
  screen.node("video").play = async () => { playCalls += 1; };
  screen.opened();
  screen.message({ type: "rtc", action: "offer", sdp: "v=0" });
  await settle();
  peers[0].ontrack?.({ streams: [{ id: "s1" }], track: { kind: "video" } });
  assert.equal(screen.node("video").hidden, true);
  peers[0].iceConnectionState = "connected";
  peers[0].oniceconnectionstatechange?.();
  assert.equal(screen.node("video").hidden, false);
  assert.ok(playCalls >= 2, "expected play() re-invoked after unhiding video");
  assert.ok(screen.sent.some((m) => m.type === "rtc" && m.action === "connected"));
});
