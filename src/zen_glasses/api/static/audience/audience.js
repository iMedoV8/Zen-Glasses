import { BrainError, goToPair, pair, request } from "/js/api.js";
import { LiveConnection } from "/js/live.js";

/* Mission control (task 405): the laptop's view of the helmet, for the audience and the team.
 * It mirrors the camera picture with the same boxes as the helmet, lists what is in view,
 * today's sightings, reminders and models, and lets you type commands. It saves nothing. */

const REFRESH = 15000;
const LIVE_FOR = 2500; // No picture for this long: the phone is not streaming.
const MAX_EVERYDAY = 12;
const TICKS = 5;

const $ = (name) => document.querySelector(`[data-${name}]`);
const ui = {
  tally: $("tally"), tallyText: $("tally-text"), phoneText: $("phone-text"), cloud: $("cloud"), cloudText: $("cloud-text"),
  picture: $("picture"), boxes: $("boxes"), frame: $("frame"), empty: $("empty"), view: $("view"),
  teaching: $("teaching"), teachingTitle: $("teaching-title"), teachingTicks: $("teaching-ticks"),
  teachingNumber: $("teaching-number"), teachingNote: $("teaching-note"),
  said: $("said"), form: $("form"), input: $("input"),
  inView: $("in-view"), today: $("today"), reminders: $("reminders"), modelOurs: $("model-ours"), status: $("status"),
};
const slotButtons = [...document.querySelectorAll("[data-model-slot]")];

const names = new Map(); // entity id -> name, learned from what the brain sends.
let models = { object_model: null, models: [] };
let trainedBy = null;
let lastPicture = 0;
let fps = 0;
let latency = NaN;
let cloudOn = null;
let pending = null; // The newest detections, waiting for their picture.
let teachingTimer;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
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
  ui.boxes.replaceChildren();
  let everyday = 0;
  for (const item of items) {
    const kind = look(item);
    if (!kind || (kind === "everyday" && ++everyday > MAX_EVERYDAY)) continue;
    const [x1, y1, x2, y2] = item.box;
    const box = el("div", "mc-box");
    box.dataset.look = kind;
    Object.assign(box.style, {
      left: `${x1 * 100}%`, top: `${y1 * 100}%`, width: `${(x2 - x1) * 100}%`, height: `${(y2 - y1) * 100}%`,
    });
    const label = el("div", "mc-label");
    const score = Math.min(1, Math.max(0, item.confidence));
    if (kind === "mine") {
      label.append(el("p", "mc-label-name", item.label));
      const row = el("p", "mc-label-score");
      row.append(ticks(TICKS, Math.round(score * TICKS)), el("span", "", score.toFixed(2)));
      label.append(row);
      const who = item.type === "person" ? "face model · pretrained" : trainedBy === "us" ? "OURS · trained by us" : "pretrained model";
      label.append(el("p", "mc-label-who", who));
    } else if (kind === "unsure") {
      label.append(el("p", "mc-label-name", `unknown ${item.kind || "item"}`));
      const row = el("p", "mc-label-score");
      row.append(ticks(TICKS, Math.round(score * TICKS)), el("span", "", score.toFixed(2)));
      label.append(row, el("p", "mc-label-note", "below the cutoff · not named"));
    } else if (kind === "everyday") {
      label.append(el("p", "mc-label-name", `${item.kind} · detector`));
    } else {
      label.append(el("p", "mc-label-name", "unknown person"), el("p", "mc-label-note", "nothing saved"));
    }
    // Labels go below the box, or above it near the bottom of the picture.
    if (y2 > 0.72) box.dataset.labelAbove = "";
    box.append(label);
    ui.boxes.append(box);
  }
}

function listInView(items) {
  const rows = [];
  for (const item of items) {
    const kind = look(item);
    if (!kind) continue;
    if (item.entity_id && item.label) names.set(item.entity_id, item.label);
    const li = el("li");
    li.dataset.look = kind;
    const text = el("div");
    const score = Math.min(1, Math.max(0, item.confidence)).toFixed(2);
    if (kind === "mine") {
      text.append(el("strong", "", item.label), el("span", "", item.type === "person" ? "face model · pretrained" : trainedBy === "us" ? "ours" : "pretrained"));
      li.append(el("span", "mc-dot", ""), text, el("b", "mc-score", score));
    } else if (kind === "unsure") {
      text.append(el("strong", "", `unknown ${item.kind || "item"}`), el("span", "", "below the cutoff"));
      li.append(el("span", "mc-dot", ""), text, el("b", "mc-score", score));
    } else if (kind === "everyday") {
      text.append(el("strong", "", cap(item.kind)), el("span", "", "detector"));
      li.append(el("span", "mc-dot", ""), text);
    } else {
      text.append(el("strong", "", "unknown person"), el("span", "", "nothing saved"));
      li.append(el("span", "mc-dot", ""), text);
    }
    rows.push(li);
  }
  // Your own things first, then guesses, then everyday objects.
  const order = { mine: 0, unsure: 1, stranger: 2, everyday: 3 };
  rows.sort((a, b) => order[a.dataset.look] - order[b.dataset.look]);
  ui.inView.replaceChildren(...(rows.length ? rows.slice(0, 8) : [el("li", "mc-muted", "Nothing in view")]));
}

function showPicture(message) {
  if (!/^[A-Za-z0-9+/=]+$/.test(message.jpeg_b64)) return;
  ui.picture.src = `data:image/jpeg;base64,${message.jpeg_b64}`;
  ui.frame.textContent = `frame ${message.frame_id.toLocaleString()}`;
  ui.view.dataset.live = "";
  lastPicture = performance.now();
  if (pending && pending.frame_id === message.frame_id) {
    drawBoxes(pending.items);
    listInView(pending.items);
  }
  showStatus();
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

function say(lead, reply) {
  const block = el("div", "mc-said-entry");
  block.append(el("p", "mc-said-lead", lead), el("p", "mc-said-reply", reply));
  ui.said.replaceChildren(block);
  ui.status.textContent = `${lead} ${reply}`;
}

ui.form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = ui.input.value.trim();
  if (!text) return;
  ui.input.value = "";
  say(`You · typed “${text}”`, "…");
  try {
    const answer = await (await request("/api/assistant/chat", { method: "POST", json: { text } })).json();
    say(`You · typed “${text}”`, `Zen · ${answer.reply}`);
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
  ui.modelOurs.textContent = ours ? `trained by us · ${ours.name} · cutoff ${Number(ours.threshold).toFixed(2)}` : "not loaded";
}

for (const button of slotButtons) {
  button.addEventListener("click", async () => {
    if (button.getAttribute("aria-pressed") === "true") return;
    button.disabled = true;
    try {
      await request("/api/settings/object-model", { method: "PUT", json: { object_model: button.dataset.modelSlot } });
    } catch (error) {
      ui.status.textContent = error.message;
    }
    refreshModels();
  });
}

function showCloud() {
  ui.cloud.setAttribute("aria-pressed", String(cloudOn === true));
  ui.cloud.dataset.state = cloudOn === null ? "unknown" : cloudOn ? "on" : "off";
  ui.cloudText.textContent = cloudOn === false ? "Cloud off" : cloudOn ? "Cloud on" : "Cloud";
}

ui.cloud.addEventListener("click", async () => {
  const next = !(cloudOn ?? true);
  try {
    await request("/api/settings/cloud", { method: "PUT", json: { cloud_enabled: next } });
    cloudOn = next;
  } catch (error) {
    ui.status.textContent = error.message;
  }
  showCloud();
});

async function refreshMemory() {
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
        const li = el("li");
        let text = names.get(sighting.entity_id) ?? `Item ${sighting.entity_id}`;
        try {
          const answer = await (await request(`/api/entities/${sighting.entity_id}/last-seen`)).json();
          if (answer.answer) text = answer.answer;
        } catch {
          // Keep the short name.
        }
        li.append(el("time", "", clock(sighting.seen_at)), el("span", "", text));
        return li;
      }),
    );
    ui.today.replaceChildren(...(rows.length ? rows : [el("li", "mc-muted", "No sightings yet today")]));
  } catch {
    // The memory database may be off; keep the last list.
  }
  try {
    const { reminders } = await (await request("/api/reminders")).json();
    const waiting = reminders.filter((reminder) => reminder.status !== "done" && reminder.status !== "delivered").slice(0, 5);
    ui.reminders.replaceChildren(
      ...(waiting.length
        ? waiting.map((reminder) => {
            const li = el("li", "mc-reminder");
            const who = names.get(reminder.entity_id) ?? `item ${reminder.entity_id}`;
            const text = el("div");
            text.append(el("strong", "", reminder.text), el("span", "", `when I see ${who} · ${reminder.repeat ? "every time" : "once"}`));
            li.append(text);
            return li;
          })
        : [el("li", "mc-muted", "No reminders")]),
    );
  } catch {
    // Keep the last list.
  }
}

/* ---------- Status bar ---------- */

function showStatus() {
  const live = performance.now() - lastPicture < LIVE_FOR;
  ui.tally.dataset.state = live ? "live" : "off";
  ui.tallyText.textContent = live ? "LIVE · saving sightings" : "Waiting for the phone";
  ui.phoneText.textContent = live
    ? `iPhone connected · ${fps.toFixed(1)} fps${Number.isFinite(latency) ? ` · ${Math.round(latency)} ms` : ""}`
    : "No phone streaming";
  ui.empty.hidden = live || Boolean(ui.picture.getAttribute("src"));
  if (!live) delete ui.view.dataset.live;
}

/* ---------- Live connection ---------- */

const live = new LiveConnection("/ws/audience", {
  opened() {},
  closed() {
    ui.boxes.replaceChildren();
  },
  changed() {},
  message(message) {
    if (message.type === "detections") {
      pending = message;
      latency = message.latency_ms;
    } else if (message.type === "frame_preview") {
      showPicture(message);
    } else if (message.type === "metrics") {
      fps = message.fps;
      latency = message.latency_ms_p50;
      if (message.object_model?.trained_by) trainedBy = message.object_model.trained_by;
    } else if (message.type === "enrolment") {
      showTeaching(message);
    } else if (message.type === "assistant") {
      say("Zen", message.reply);
      refreshMemory();
    } else if (message.type === "reminder") {
      if (message.trigger?.id && message.trigger?.name) names.set(message.trigger.id, message.trigger.name);
      say(`Reminder · ${message.trigger?.name ?? ""}`, message.text);
      refreshMemory();
    } else if (message.type === "cloud") {
      if (message.state === "unavailable") cloudOn = false;
      else if (cloudOn === null) cloudOn = true;
      showCloud();
    }
  },
});

if (await ensurePaired()) {
  showCloud();
  await refreshModels();
  refreshMemory();
  live.start();
  window.setInterval(showStatus, 1000);
  window.setInterval(() => {
    refreshModels();
    refreshMemory();
  }, REFRESH);
}
