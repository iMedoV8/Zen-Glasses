import { cardLook, eyeLayout, OneEuro, pickCards } from "/headset/maths.js";

const FAST_TURN = 60; // Degrees per second. Check in the box before tuning.
const TICKS = 5;
const REMINDER_TIME = 8000;
const ICONS = {
  bell: "M10 2.5a5 5 0 0 0-5 5v3.2L3.5 14h13L15 10.7V7.5a5 5 0 0 0-5-5ZM8 16.5a2 2 0 0 0 4 0M3 4.5l1.5 1M17 4.5l-1.5 1",
  speech: "M3 4.5h14v9H8l-4 3v-3H3Z",
  info: "M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15ZM10 9v5M10 6.2v.1",
  mic: "M10 2.5a2.5 2.5 0 0 0-2.5 2.5v5a2.5 2.5 0 0 0 5 0V5A2.5 2.5 0 0 0 10 2.5ZM5 9.5a5 5 0 0 0 10 0M10 14.5v3",
};

function element(tag, className, parent) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  parent?.append(node);
  return node;
}

function makeTicks(parent, count) {
  const ticks = element("span", "helmet-ticks", parent);
  ticks.setAttribute("aria-hidden", "true");
  for (let index = 0; index < count; index += 1) element("i", "", ticks);
  return ticks;
}

function setTicks(ticks, filled) {
  [...ticks.children].forEach((tick, index) => tick.toggleAttribute("data-on", index < filled));
}

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function makeCard(layer) {
  const box = element("div", "helmet-box", layer);
  const label = element("div", "helmet-label", box);
  const name = element("p", "helmet-label-name", label);
  const score = element("p", "helmet-label-score", label);
  const ticks = makeTicks(score, TICKS);
  const value = element("span", "helmet-label-value", score);
  const source = element("span", "helmet-label-source", score);
  const note = element("p", "helmet-label-note", label);
  const reminder = element("p", "helmet-label-reminder", label);
  const bell = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  bell.setAttribute("viewBox", "0 0 20 20");
  bell.setAttribute("aria-hidden", "true");
  const bellPath = document.createElementNS("http://www.w3.org/2000/svg", "path");
  bellPath.setAttribute("d", ICONS.bell);
  bell.append(bellPath);
  const reminderText = element("span", "", reminder);
  reminder.prepend(bell);
  return { box, name, score, ticks, value, source, note, reminder, reminderText };
}

function fillCard(card, item, look, trainedBy, reminderText) {
  card.box.dataset.look = look;
  const kind = item.kind?.trim() || (item.type === "person" ? "person" : "item");
  const sure = look === "mine";
  const scored = look === "mine" || look === "unsure";
  let name = "";
  let note = "";
  if (look === "mine") name = item.label.trim();
  else if (look === "unsure") name = `unknown ${kind}`;
  else if (look === "everyday") {
    name = kind;
    note = "pretrained"; // Found by the ready-made detector, never by our model.
  }
  else if (look === "stranger") {
    name = "unknown person";
    note = "nothing saved";
  }
  setText(card.name, name);
  card.name.toggleAttribute("data-sure", sure);
  card.score.hidden = !scored;
  if (scored) {
    const confidence = Math.min(1, Math.max(0, item.confidence));
    setTicks(card.ticks, Math.round(confidence * TICKS));
    setText(card.value, confidence.toFixed(2));
    let source = "";
    // Until the brain says which model is active, show no source rather than a guess.
    const objectSource = { us: "ours", pretrained: "pretrained" }[trainedBy] ?? "";
    if (look === "mine") source = item.type === "person" ? "face model, pretrained" : objectSource;
    setText(card.source, source ? `· ${source}` : "");
  }
  card.note.hidden = !note;
  setText(card.note, note);
  card.reminder.hidden = !(sure && reminderText);
  setText(card.reminderText, sure && reminderText ? reminderText : "");
}

export class HeadsetView {
  constructor(root, template, mono) {
    this.root = root;
    this.mono = mono;
    this.tracks = new Map();
    this.reminders = new Map();
    this.trainedBy = null;
    this.turning = false;
    this.lastTurnEnd = -Infinity;
    this.lastFrameId = 0;
    this.eyes = [];

    root.classList.toggle("headset-mono", mono);
    for (let index = 0; index < (mono ? 1 : 2); index += 1) {
      const eye = template.content.firstElementChild.cloneNode(true);
      if (index > 0) eye.setAttribute("aria-hidden", "true");
      root.append(eye);

      // iPhone Safari does not draw camera videos cloned from a <template>.
      const video = document.createElement("video");
      video.muted = true;
      video.playsInline = true;
      video.autoplay = true;
      video.setAttribute("playsinline", "");
      eye.querySelector("video").replaceWith(video);

      const find = (name) => eye.querySelector(`[data-${name}]`);
      const teachingTicks = find("teaching-ticks");
      this.eyes.push({
        element: eye,
        video,
        layer: eye.querySelector(".headset-cards"),
        tally: find("tally"),
        tallyText: find("tally-text"),
        fps: find("fps"),
        latency: find("latency"),
        model: find("model"),
        modelWord: find("model-word"),
        cloud: find("cloud"),
        mic: find("mic"),
        micText: find("mic-text"),
        teaching: find("teaching"),
        teachingTitle: find("teaching-title"),
        teachingCount: find("teaching-count"),
        teachingTicks,
        teachingNumber: find("teaching-number"),
        teachingNote: find("teaching-note"),
        alert: find("alert"),
        alertTitle: find("alert-title"),
        alertNote: find("alert-note"),
        turningPill: find("turning"),
        bar: find("bar"),
        barLead: find("bar-lead"),
        barIcon: find("bar-icon"),
        barLeadText: find("bar-lead-text"),
        message: find("message"),
      });
      for (let tick = 0; tick < 10; tick += 1) element("i", "", teachingTicks);
    }
    this.videos = this.eyes.map((eye) => eye.video);
    this.layout();
  }

  layout() {
    const { innerWidth: width, innerHeight: height } = window;
    const { videoWidth, videoHeight } = this.videos[0];
    this.aspect = videoWidth && videoHeight ? videoWidth / videoHeight : 16 / 9;
    const stereo = eyeLayout(width, 60);
    const maxWidth = this.mono ? width : stereo.width;
    this.pictureWidth = Math.min(maxWidth, height * this.aspect);
    this.pictureHeight = this.pictureWidth / this.aspect;

    this.eyes.forEach((eye, index) => {
      const centre = this.mono ? width / 2 : stereo.centres[index];
      const { style } = eye.element;
      style.left = `${centre}px`;
      style.width = `${this.pictureWidth}px`;
      style.height = `${this.pictureHeight}px`;
      // Small eyes get smaller type, never below 13 px (Decision 22).
      style.setProperty("--eye-scale", Math.max(0.62, Math.min(1, this.pictureWidth / 520)).toFixed(3));
    });
    for (const track of this.tracks.values()) this.position(track);
  }

  showCamera(live) {
    for (const eye of this.eyes) eye.element.toggleAttribute("data-camera-off", !live);
  }

  /** link is "live", "connecting" or "off". */
  showLink(link, fps, latencyMs) {
    const words = { live: "LIVE", connecting: "LINKING", off: "OFFLINE" };
    for (const eye of this.eyes) {
      eye.tally.dataset.state = link;
      setText(eye.tallyText, words[link]);
      setText(eye.fps, link === "live" ? `${fps.toFixed(1)} fps` : "0 fps");
      setText(eye.latency, link === "live" && Number.isFinite(latencyMs) ? `${Math.round(latencyMs)} ms` : "– ms");
    }
  }

  showModel(trainedBy) {
    this.trainedBy = trainedBy;
    const word = trainedBy === "us" ? "OURS" : trainedBy === "pretrained" ? "PRETRAINED" : "–";
    for (const eye of this.eyes) {
      setText(eye.modelWord, word);
      eye.model.dataset.trainedBy = trainedBy ?? "";
    }
  }

  /** state is "idle", "sending" or "unavailable", from the brain's cloud messages. */
  showCloud(state) {
    const words = { idle: "CLOUD READY", sending: "CLOUD · SENDING", unavailable: "CLOUD OFF" };
    for (const eye of this.eyes) {
      eye.cloud.hidden = !words[state];
      eye.cloud.dataset.state = state;
      setText(eye.cloud, words[state] ?? "");
    }
  }

  /** state is "off", "listening", "awake", "sending" or "speaking", from voice.js. */
  showMic(state) {
    const words = { listening: "HEY ZEN", awake: "LISTENING", sending: "HEARING", speaking: "ZEN" };
    for (const eye of this.eyes) {
      eye.mic.hidden = !words[state];
      eye.mic.dataset.state = state;
      setText(eye.micText, words[state] ?? "");
    }
  }

  /** lead is optional: { icon: "speech" | "bell" | "info", text }. */
  showMessage(text, lead = null) {
    for (const eye of this.eyes) {
      setText(eye.message, text);
      eye.bar.hidden = !text;
      eye.barLead.hidden = !lead;
      eye.bar.dataset.icon = lead?.icon ?? "";
      if (lead) {
        eye.barIcon.setAttribute("d", ICONS[lead.icon] ?? ICONS.info);
        setText(eye.barLeadText, lead.text);
      }
    }
  }

  showAlert(title, note = "") {
    for (const eye of this.eyes) {
      eye.alert.hidden = !title;
      setText(eye.alertTitle, title);
      setText(eye.alertNote, note);
    }
  }

  /** status: { status, message, collected?, wanted? } from an enrolment message, or null. */
  showTeaching(status) {
    const words = { collecting: "TEACHING", saving: "SAVING", learned: "LEARNED", failed: "NOT LEARNED" };
    for (const eye of this.eyes) {
      eye.teaching.hidden = !status;
      if (!status) continue;
      eye.teaching.dataset.status = status.status;
      setText(eye.teachingTitle, words[status.status] ?? "TEACHING");
      setText(eye.teachingNote, status.message ?? "");
      const counted = Number.isInteger(status.collected) && Number.isInteger(status.wanted) && status.wanted > 0;
      eye.teachingCount.hidden = !counted;
      if (counted) {
        const filled = Math.round((10 * Math.min(status.collected, status.wanted)) / status.wanted);
        setTicks(eye.teachingTicks, filled);
        setText(eye.teachingNumber, `${status.collected}/${status.wanted}`);
      }
    }
  }

  showReminder(entityId, text, now = performance.now()) {
    if (Number.isInteger(entityId)) this.reminders.set(entityId, { text, until: now + REMINDER_TIME });
  }

  noteMotion(rotationRate, now = performance.now()) {
    if (!rotationRate) return;
    const rates = [rotationRate.alpha, rotationRate.beta, rotationRate.gamma].filter(Number.isFinite);
    if (!rates.length) return;

    if (Math.hypot(...rates) > FAST_TURN) {
      if (!this.turning) for (const eye of this.eyes) eye.turningPill.hidden = false;
      this.turning = true;
      this.hideCards(true);
    } else if (this.turning) {
      this.turning = false;
      this.lastTurnEnd = now;
      for (const eye of this.eyes) eye.turningPill.hidden = true;
    }
  }

  hideCards(hidden) {
    for (const eye of this.eyes) eye.layer.hidden = hidden;
  }

  showDetections(items, frame) {
    if (this.turning || frame.capturedAt <= this.lastTurnEnd || frame.id <= this.lastFrameId) return;
    this.lastFrameId = frame.id;
    const shown = new Set();
    const now = frame.capturedAt;
    const clock = performance.now();
    for (const [id, reminder] of this.reminders) if (reminder.until < clock) this.reminders.delete(id);
    this.hideCards(false); // Shown first, so label sizes can be measured.

    for (const item of pickCards(items, this.aspect)) {
      const look = cardLook(item);
      const id = `${item.type}:${item.track_id}`;
      shown.add(id);
      let track = this.tracks.get(id);
      if (!track) {
        track = { filters: item.box.map(() => new OneEuro()), cards: this.eyes.map((eye) => makeCard(eye.layer)) };
        this.tracks.set(id, track);
      }
      track.edges = item.box.map((edge, index) => track.filters[index].filter(edge, now));
      const reminder = this.reminders.get(item.entity_id)?.text ?? "";
      for (const card of track.cards) fillCard(card, item, look, this.trainedBy, reminder);
      this.position(track);
    }

    for (const [id, track] of this.tracks) {
      if (shown.has(id)) continue;
      for (const card of track.cards) card.box.remove();
      this.tracks.delete(id);
    }
    return items.some((item) => cardLook(item) === "mine");
  }

  position(track) {
    const [left, top, right, bottom] = track.edges;
    const x = left * this.pictureWidth;
    const y = top * this.pictureHeight;
    const width = Math.max(0, right - left) * this.pictureWidth;
    const height = Math.max(0, bottom - top) * this.pictureHeight;
    const centre = x + width / 2;
    for (const { box } of track.cards) {
      box.style.transform = `translate(${x}px, ${y}px)`;
      box.style.width = `${width}px`;
      box.style.height = `${height}px`;
      box.style.setProperty("--room-left", `${centre}px`);
      box.style.setProperty("--room-right", `${this.pictureWidth - centre}px`);
    }
    this.placeLabels(track, y, y + height);
  }

  // Labels sit beside the object, never on it: kind tags above, named cards below,
  // whichever side has room; inside the box only when neither side does.
  placeLabels(track, top, bottom) {
    const { box } = track.cards[0];
    const label = box.firstElementChild;
    const needed = (label.offsetHeight || 40) + 8;
    const wide = (label.offsetWidth || 120) + 8;
    const strip = this.pictureHeight * 0.16;
    const [left, , right] = track.edges;
    const room = {
      above: top - strip >= needed,
      below: this.pictureHeight - bottom >= needed,
      right: this.pictureWidth * (1 - right) >= wide,
      left: this.pictureWidth * left >= wide,
    };
    const prefersAbove = box.dataset.look === "everyday" || box.dataset.look === "stranger";
    const order = prefersAbove ? ["above", "below", "right", "left"] : ["below", "above", "right", "left"];
    const side = order.find((name) => room[name]) ?? "inside";
    for (const card of track.cards) card.box.dataset.labelSide = side;
  }

  clear() {
    this.hideCards(true);
    for (const eye of this.eyes) {
      eye.layer.replaceChildren();
      eye.turningPill.hidden = true;
    }
    this.turning = false;
    this.tracks.clear();
  }
}
