import { BrainError, goToPair, pair, request } from "/js/api.js";
import { LiveConnection } from "/js/live.js";

/* Mission control (task 405): the laptop's view of the helmet, for the audience and the team.
 * It mirrors the camera picture with the same boxes as the helmet, lists what is in view,
 * today's sightings, reminders and models, and lets you type commands. It saves nothing. */

const REFRESH = 30000;
const LIVE_FOR = 2500; // No picture for this long: the phone is not streaming.
const MAX_EVERYDAY = 12;
const MAX_PENDING_DETECTIONS = 8;
const TICKS = 5;

const $ = (name) => document.querySelector(`[data-${name}]`);
const ui = {
  tally: $("tally"), tallyText: $("tally-text"), phoneText: $("phone-text"), cloud: $("cloud"), cloudText: $("cloud-text"),
  voiceOutput: $("voice-output"), voiceOutputText: $("voice-output-text"),
  picture: $("picture"), boxes: $("boxes"), frame: $("frame"), empty: $("empty"), view: $("view"),
  teaching: $("teaching"), teachingTitle: $("teaching-title"), teachingTicks: $("teaching-ticks"),
  teachingNumber: $("teaching-number"), teachingNote: $("teaching-note"),
  said: $("said"), form: $("form"), input: $("input"),
  inView: $("in-view"), today: $("today"), reminders: $("reminders"), modelOurs: $("model-ours"), status: $("status"),
};
const slotButtons = [...document.querySelectorAll("[data-model-slot]")];

const names = new Map(); // entity id -> name, learned from what the brain sends.
const trackBoxes = new Map();
const detectionsByFrame = new Map();
// The Today and Reminders lists already have their empty rows in the page.
const listKeys = new WeakMap([[ui.today, "[]"], [ui.reminders, "[]"]]);
let models = { object_model: null, models: [] };
let trainedBy = null;
let lastPicture = -Infinity;
let fps = 0;
let latency = NaN;
let cloudOn = null;
let cloudState = null;
let voiceOutput = "phone";
let askPicture = null;
let askPictureTimer;
let newestPreview = null;
let shownFrameId = null;
let paintQueued = false;
let memoryRefreshing = false;
let memoryAgain = false;
let teachingTimer;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function updateList(list, rows, emptyText, makeRow) {
  const key = JSON.stringify(rows);
  if (listKeys.get(list) === key) return;
  list.replaceChildren(...(rows.length ? rows.map(makeRow) : [el("li", "mc-muted", emptyText)]));
  listKeys.set(list, key);
}

function ticks(count, filled) {
  const row = el("span", "mc-ticks");
  row.setAttribute("aria-hidden", "true");
  for (let i = 0; i < count; i += 1) {
    const tick = el("i");
    if (i < filled) tick.dataset.on = "";
    row.append(tick);
  }
  return row;
}

function clock(iso) {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function look(item) {
  if (item.state === "confirmed" && item.label) return "mine";
  if (item.type === "person") return item.state === "unknown" ? "stranger" : null;
  if (item.state === "unsure") return "unsure";
  if (item.state === "everyday" && item.kind) return "everyday";
  return null;
}

function cap(text) {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

/* ---------- Pairing: the laptop pairs itself with the code the brain shows only to the laptop. ---------- */

async function ensurePaired() {
  let token = null;
  try {
    token = window.localStorage.getItem("zen.token");
  } catch {
    // Storage blocked: fall through to pairing.
  }
  if (token) {
    const check = await fetch("/api/models", { headers: { Authorization: `Bearer ${token}` } }).catch(() => null);
    if (check?.ok) return true;
  }
  try {
    const status = await fetch("/api/connect/status", { cache: "no-store" });
    if (status.ok) {
      const { code } = await status.json();
      if (/^[0-9]{6}$/.test(code ?? "")) {
        await pair(code);
        return true;
      }
    }
  } catch {
    // Not on the laptop itself: use the pairing page.
  }
  goToPair();
  return false;
}

/* ---------- Live picture and boxes ---------- */

function drawBoxes(items) {
  const visible = new Set();
  let nextBox = ui.boxes.firstElementChild;
  let everyday = 0;
  for (const item of items) {
    const kind = look(item);
    if (!kind || (kind === "everyday" && ++everyday > MAX_EVERYDAY)) continue;
    visible.add(item.track_id);
    let entry = trackBoxes.get(item.track_id);
    if (!entry) {
      const box = el("div", "mc-box");
      const label = el("div", "mc-label");
      const name = el("p", "mc-label-name");
      box.append(label);
      entry = { box, label, name };
      trackBoxes.set(item.track_id, entry);
    }
    const { box } = entry;
    // Keep the detection order for overlapping boxes, moving elements only if needed.
    if (box === nextBox) nextBox = box.nextElementSibling;
    else ui.boxes.insertBefore(box, nextBox);
    const [x1, y1, x2, y2] = item.box;
    Object.assign(box.style, {
      left: `${x1 * 100}%`, top: `${y1 * 100}%`, width: `${(x2 - x1) * 100}%`, height: `${(y2 - y1) * 100}%`,
    });
    // Labels go below the box, or above it near the bottom of the picture.
    box.toggleAttribute("data-label-above", y2 > 0.72);
    updateBoxLabel(entry, item, kind);
  }
  for (const [trackId, { box }] of trackBoxes) {
    if (visible.has(trackId)) continue;
    box.remove();
    trackBoxes.delete(trackId);
  }
}

function updateBoxLabel(entry, item, kind) {
  const { box, label, name } = entry;
  const scored = kind === "mine" || kind === "unsure";
  if (box.dataset.look !== kind) {
    box.dataset.look = kind;
    label.replaceChildren(name);
    if (scored) {
      entry.ticks = ticks(TICKS, 0);
      entry.score = el("span");
      const row = el("p", "mc-label-score");
      row.append(entry.ticks, entry.score);
      label.append(row);
    }
    if (kind !== "everyday") {
      entry.detail = el("p", kind === "mine" ? "mc-label-who" : "mc-label-note");
      label.append(entry.detail);
    }
  }
  if (scored) {
    const score = Math.min(1, Math.max(0, item.confidence));
    const filled = Math.round(score * TICKS);
    for (let i = 0; i < TICKS; i += 1) {
      entry.ticks.children[i].toggleAttribute("data-on", i < filled);
    }
    setText(entry.score, score.toFixed(2));
  }
  if (kind === "mine") {
    setText(name, item.label);
    const who = item.type === "person" ? "face model · pretrained" : trainedBy === "us" ? "OURS · trained by us" : "pretrained model";
    setText(entry.detail, who);
  } else if (kind === "unsure") {
    setText(name, `unknown ${item.kind || "item"}`);
    setText(entry.detail, "below the cutoff · not named");
  } else if (kind === "everyday") {
    setText(name, `${item.kind} · detector`);
  } else {
    setText(name, "unknown person");
    setText(entry.detail, "nothing saved");
  }
}

function listInView(items) {
  const rows = [];
  for (const item of items) {
    const kind = look(item);
    if (!kind) continue;
    if (item.entity_id && item.label) names.set(item.entity_id, item.label);
    const score = Math.min(1, Math.max(0, item.confidence)).toFixed(2);
    if (kind === "mine") {
      const detail = item.type === "person" ? "face model · pretrained" : trainedBy === "us" ? "ours" : "pretrained";
      rows.push({ kind, name: item.label, detail, score });
    } else if (kind === "unsure") {
      rows.push({ kind, name: `unknown ${item.kind || "item"}`, detail: "below the cutoff", score });
    } else if (kind === "everyday") {
      rows.push({ kind, name: cap(item.kind), detail: "detector" });
    } else {
      rows.push({ kind, name: "unknown person", detail: "nothing saved" });
    }
  }
  // Your own things first, then guesses, then everyday objects.
  const order = { mine: 0, unsure: 1, stranger: 2, everyday: 3 };
  rows.sort((a, b) => order[a.kind] - order[b.kind]);
  updateList(ui.inView, rows.slice(0, 8), "Nothing in view", ({ kind, name, detail, score }) => {
    const li = el("li");
    li.dataset.look = kind;
    const text = el("div");
    text.append(el("strong", "", name), el("span", "", detail));
    li.append(el("span", "mc-dot", ""), text);
    if (score !== undefined) li.append(el("b", "mc-score", score));
    return li;
  });
}

function queueMirrorPaint() {
  if (paintQueued) return;
  paintQueued = true;
  requestAnimationFrame(() => {
    paintQueued = false;
    const preview = newestPreview;
    if (preview?.decoded && detectionsByFrame.has(preview.frameId)) {
      // Insert the decoded image itself so the browser can paint it with its boxes.
      for (const { name, value } of ui.picture.attributes) {
        if (name !== "src") preview.image.setAttribute(name, value);
      }
      ui.picture.replaceWith(preview.image);
      ui.picture = preview.image;
      shownFrameId = preview.frameId;
      newestPreview = null;
      setText(ui.frame, `frame ${shownFrameId.toLocaleString()}`);
      lastPicture = performance.now();
    } else if (preview?.frameId === shownFrameId) {
      return; // That ID already has a new picture on the way.
    }
    const items = detectionsByFrame.get(shownFrameId);
    if (!items) return;
    detectionsByFrame.delete(shownFrameId);
    drawBoxes(items);
    listInView(items);
    showStatus();
  });
}

async function showPicture(message) {
  if (newestPreview && newestPreview.frameId !== message.frame_id) {
    detectionsByFrame.delete(newestPreview.frameId);
  }
  newestPreview = null;
  if (!/^[A-Za-z0-9+/=]+$/.test(message.jpeg_b64)) return;
  const image = new Image();
  const preview = { frameId: message.frame_id, image, decoded: false };
  newestPreview = preview;
  const src = `data:image/jpeg;base64,${message.jpeg_b64}`;
  try {
    if (typeof image.decode === "function") {
      image.src = src;
      await image.decode();
    } else {
      await new Promise((resolve, reject) => {
        image.onload = resolve;
        image.onerror = reject;
        image.src = src;
      });
      image.onload = image.onerror = null;
    }
  } catch {
    if (preview === newestPreview) {
      newestPreview = null;
      detectionsByFrame.delete(preview.frameId);
    }
    return;
  }
  if (preview === newestPreview) {
    preview.decoded = true;
    if (detectionsByFrame.has(preview.frameId)) queueMirrorPaint();
  }
}

/* ---------- Teaching, replies, reminders ---------- */

function showTeaching(message) {
  window.clearTimeout(teachingTimer);
  const words = { collecting: "TEACHING", saving: "SAVING", learned: "LEARNED", failed: "NOT LEARNED" };
  ui.teaching.hidden = false;
  ui.teaching.dataset.status = message.status;
  ui.teachingTitle.textContent = words[message.status] ?? "TEACHING";
  ui.teachingNote.textContent = message.message ?? "";
  const counted = Number.isInteger(message.collected) && Number.isInteger(message.wanted) && message.wanted > 0;
  ui.teachingTicks.replaceChildren(...(counted ? ticks(10, Math.round((10 * message.collected) / message.wanted)).children : []));
  ui.teachingNumber.textContent = counted ? `${message.collected}/${message.wanted}` : "";
  if (message.status === "learned" || message.status === "failed") {
    teachingTimer = window.setTimeout(() => (ui.teaching.hidden = true), 6000);
    refreshMemory();
  }
}

function say(lead, reply, source) {
  if (source !== "cloud_vision" && cloudState !== "sending") clearAskPicture();
  if (source === "cloud_vision" || source === "cloud_language") lead += " · cloud model (pretrained)";
  const block = el("div", "mc-said-entry");
  block.append(el("p", "mc-said-lead", lead), el("p", "mc-said-reply", reply));
  ui.said.replaceChildren(block);
  if (askPicture) ui.said.append(askPicture);
  setText(ui.status, `${lead} ${reply}`);
}

function clearAskPicture() {
  window.clearTimeout(askPictureTimer);
  askPicture?.remove();
  askPicture = null;
}

function showAskPicture(jpeg) {
  if (typeof jpeg !== "string" || !/^[A-Za-z0-9+/=]+$/.test(jpeg)) return;
  clearAskPicture();
  askPicture = el("img", "mc-ask-picture");
  askPicture.alt = "Picture sent to the cloud";
  askPicture.src = `data:image/jpeg;base64,${jpeg}`;
  say("Zen", "Sending to cloud…");
  askPictureTimer = window.setTimeout(clearAskPicture, 20000);
}

ui.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = ui.input.value.trim();
  if (!text) return;
  ui.input.value = "";
  say(`You · typed “${text}”`, "…");
  try {
    const answer = await (await request("/api/assistant/chat", { method: "POST", json: { text } })).json();
    say(`You · typed “${text}”`, `Zen · ${answer.reply}`, answer.source);
    refreshMemory();
  } catch (error) {
    say(`You · typed “${text}”`, error instanceof BrainError ? error.message : "The brain did not answer.");
  }
});

/* ---------- Side panels from the brain's requests ---------- */

async function refreshModels() {
  try {
    models = await (await request("/api/models")).json();
  } catch {
    return;
  }
  const active = models.models.find((model) => model.slot === models.object_model);
  trainedBy = active?.trained_by ?? null;
  for (const button of slotButtons) {
    const has = models.models.some((model) => model.slot === button.dataset.modelSlot);
    button.disabled = !has;
    button.setAttribute("aria-pressed", String(button.dataset.modelSlot === models.object_model));
  }
  const ours = models.models.find((model) => model.slot === "trained");
  setText(ui.modelOurs, ours ? `trained by us · ${ours.name} · cutoff ${Number(ours.threshold).toFixed(2)}` : "not loaded");
}

for (const button of slotButtons) {
  button.addEventListener("click", async () => {
    if (button.getAttribute("aria-pressed") === "true") return;
    button.disabled = true;
    try {
      await request("/api/settings/object-model", { method: "PUT", json: { object_model: button.dataset.modelSlot } });
    } catch (error) {
      setText(ui.status, error.message);
    }
    refreshModels();
  });
}

function showCloud() {
  ui.cloud.setAttribute("aria-pressed", String(cloudOn === true));
  ui.cloud.dataset.state = cloudOn === null ? "unknown" : cloudOn ? "on" : "off";
  ui.cloudText.textContent = cloudState === "sending" ? "Sending to cloud"
    : cloudOn === false ? "Cloud off"
    : cloudState === "unavailable" ? "Cloud unavailable"
    : cloudOn ? "Cloud on" : "Cloud";
}

ui.cloud.addEventListener("click", async () => {
  const next = !(cloudOn ?? true);
  try {
    await request("/api/settings/cloud", { method: "PUT", json: { cloud_enabled: next } });
    cloudOn = next;
    cloudState = null;
    if (!next) clearAskPicture();
  } catch (error) {
    setText(ui.status, error.message);
  }
  showCloud();
});

function showVoiceOutput() {
  const laptop = voiceOutput === "laptop";
  ui.voiceOutput.setAttribute("aria-pressed", String(laptop));
  ui.voiceOutput.dataset.state = voiceOutput;
  setText(ui.voiceOutputText, laptop ? "Speaker: Laptop" : "Speaker: Phone");
}

async function refreshVoiceOutput() {
  try {
    const answer = await (await request("/api/settings/voice-output")).json();
    if (answer?.voice_output === "laptop" || answer?.voice_output === "phone") {
      voiceOutput = answer.voice_output;
    }
  } catch {
    // Keep the current display if the brain did not answer.
  }
  showVoiceOutput();
}

ui.voiceOutput.addEventListener("click", async () => {
  const next = voiceOutput === "laptop" ? "phone" : "laptop";
  try {
    const answer = await (await request("/api/settings/voice-output", { method: "PUT", json: { voice_output: next } })).json();
    voiceOutput = answer?.voice_output === "laptop" ? "laptop" : "phone";
  } catch (error) {
    setText(ui.status, error.message);
  }
  showVoiceOutput();
});

async function refreshMemory() {
  if (memoryRefreshing) {
    memoryAgain = true;
    return;
  }
  memoryRefreshing = true;
  try {
    do {
      memoryAgain = false;
      await loadMemory();
    } while (memoryAgain);
  } finally {
    memoryRefreshing = false;
  }
}

async function loadMemory() {
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  try {
    const since = encodeURIComponent(start.toISOString());
    const { sightings } = await (await request(`/api/sightings?since=${since}&limit=200`)).json();
    const latest = new Map();
    for (const sighting of sightings) {
      const seen = latest.get(sighting.entity_id);
      if (!seen || sighting.seen_at > seen.seen_at) latest.set(sighting.entity_id, sighting);
    }
    const newest = [...latest.values()].sort((a, b) => (a.seen_at < b.seen_at ? 1 : -1)).slice(0, 5);
    const rows = await Promise.all(
      newest.map(async (sighting) => {
        let text = names.get(sighting.entity_id) ?? `Item ${sighting.entity_id}`;
        try {
          const answer = await (await request(`/api/entities/${sighting.entity_id}/last-seen`)).json();
          if (answer.answer) text = answer.answer;
        } catch {
          // Keep the short name.
        }
        return { time: clock(sighting.seen_at), text };
      }),
    );
    updateList(ui.today, rows, "No sightings yet today", ({ time, text }) => {
      const li = el("li");
      li.append(el("time", "", time), el("span", "", text));
      return li;
    });
  } catch {
    // The memory database may be off; keep the last list.
  }
  try {
    const { reminders } = await (await request("/api/reminders")).json();
    const rows = reminders.filter((reminder) => reminder.status !== "done" && reminder.status !== "delivered").slice(0, 5)
      .map((reminder) => {
        const who = names.get(reminder.entity_id) ?? `item ${reminder.entity_id}`;
        return { text: reminder.text, detail: `when I see ${who} · ${reminder.repeat ? "every time" : "once"}` };
      });
    updateList(ui.reminders, rows, "No reminders", ({ text, detail }) => {
      const li = el("li", "mc-reminder");
      const words = el("div");
      words.append(el("strong", "", text), el("span", "", detail));
      li.append(words);
      return li;
    });
  } catch {
    // Keep the last list.
  }
}

/* ---------- Status bar ---------- */

function showStatus() {
  const live = performance.now() - lastPicture < LIVE_FOR;
  const state = live ? "live" : "off";
  if (ui.tally.dataset.state !== state) ui.tally.dataset.state = state;
  setText(ui.tallyText, live ? "LIVE · saving sightings" : "Waiting for the phone");
  setText(ui.phoneText, live
    ? `iPhone connected · ${fps.toFixed(1)} fps${Number.isFinite(latency) ? ` · ${Math.round(latency)} ms` : ""}`
    : "No phone streaming");
  ui.empty.toggleAttribute("hidden", live || ui.picture.hasAttribute("src"));
  ui.view.toggleAttribute("data-live", live);
}

/* ---------- Live connection ---------- */

const live = new LiveConnection("/ws/audience", {
  opened() {},
  closed() {
    newestPreview = null;
    shownFrameId = null;
    detectionsByFrame.clear();
    drawBoxes([]);
    clearAskPicture();
    cloudState = null;
    showCloud();
  },
  changed() {},
  message(message) {
    if (message.type === "detections") {
      // Keep a small window for detections that reach the page before their preview.
      detectionsByFrame.set(message.frame_id, message.items);
      if (detectionsByFrame.size > MAX_PENDING_DETECTIONS) {
        detectionsByFrame.delete(detectionsByFrame.keys().next().value);
      }
      latency = message.latency_ms;
      if (message.frame_id === shownFrameId || (newestPreview?.decoded && message.frame_id === newestPreview.frameId)) {
        queueMirrorPaint();
      }
    } else if (message.type === "frame_preview") {
      showPicture(message);
    } else if (message.type === "metrics") {
      fps = message.fps;
      latency = message.latency_ms_p50;
      if (message.object_model?.trained_by) trainedBy = message.object_model.trained_by;
    } else if (message.type === "enrolment") {
      showTeaching(message);
    } else if (message.type === "assistant") {
      say("Zen", message.reply, message.source);
      refreshMemory();
    } else if (message.type === "reminder") {
      if (message.trigger?.id && message.trigger?.name) names.set(message.trigger.id, message.trigger.name);
      say(`Reminder · ${message.trigger?.name ?? ""}`, message.text);
      refreshMemory();
    } else if (message.type === "cloud") {
      cloudState = message.state;
      if (cloudState === "unavailable") clearAskPicture();
      if (cloudState === "sending") {
        cloudOn = true;
        showAskPicture(message.jpeg_b64);
      } else if (cloudOn === null) {
        cloudOn = cloudState !== "unavailable";
      }
      showCloud();
    }
  },
});

if (await ensurePaired()) {
  showCloud();
  showVoiceOutput();
  await refreshModels();
  refreshVoiceOutput();
  refreshMemory();
  live.start();
  window.setInterval(showStatus, 1000);
  window.setInterval(() => {
    refreshModels();
    refreshMemory();
  }, REFRESH);
}
