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

async function page({ reply = async () => ({}), imageDecode = true } = {}) {
  const nodes = new Map();
  function node(name) {
    if (!nodes.has(name)) nodes.set(name, new Element());
    return nodes.get(name);
  }
  node("picture").setAttribute("class", "mc-picture");
  node("picture").setAttribute("data-picture", "");
  node("picture").setAttribute("alt", "What the helmet camera sees now");
  node("view").append(node("picture"));
  for (const [name, text] of [["today", "No sightings yet today"], ["reminders", "No reminders"]]) {
    const empty = new Element();
    empty.textContent = text;
    node(name).append(empty);
  }

  let handlers;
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
    fetch: async () => ({ ok: true }),
    performance: { now: () => 10000 },
    requestAnimationFrame: (callback) => paints.push(callback),
    window: {
      localStorage: { getItem: () => "test-token" },
      setInterval: (callback, ms) => intervals.set(ms, callback),
      clearTimeout() {},
      setTimeout() {},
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
    node, images, intervals, apiCalls,
    message: handlers.message,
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
