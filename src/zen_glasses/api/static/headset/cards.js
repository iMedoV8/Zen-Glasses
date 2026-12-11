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
  if (ticks._filled === filled) return;
  ticks._filled = filled;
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
  if (card.box.dataset.look !== look) card.box.dataset.look = look;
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
  if (card.sure !== sure) {
    card.sure = sure;
    card.name.toggleAttribute("data-sure", sure);
  }
  if (card.score.hidden !== !scored) card.score.hidden = !scored;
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
  if (card.note.hidden !== !note) card.note.hidden = !note;
  setText(card.note, note);
  const hideReminder = !(sure && reminderText);
  if (card.reminder.hidden !== hideReminder) card.reminder.hidden = hideReminder;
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
        fit: find("fit"),
        fitSpacing: find("fit-spacing"),
        fitSize: find("fit-size"),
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

  /** fit: { mm, size } from the Fit panel: eye spacing in mm and picture size from 0.7 to 1. */
  setFit(fit) {
    this.fit = fit;
    this.layout();
  }

  layout() {
    const { innerWidth: width, innerHeight: height } = window;
    const { videoWidth, videoHeight } = this.videos[0];
    this.aspect = videoWidth && videoHeight ? videoWidth / videoHeight : 16 / 9;
    const { mm = 60, size = 1 } = this.fit ?? {};
    const stereo = eyeLayout(width, mm);
    if (this.mono) {
      this.pictureWidth = Math.min(width, height * this.aspect);
      this.pictureHeight = this.pictureWidth / this.aspect;
      this.videoWidth = this.pictureWidth;
      this.videoHeight = this.pictureHeight;
    } else {
      // At size 100% the whole camera picture spans the eye at about true size, so the world
      // moves as the head turns (magnifying it causes sickness, system §5). The camera's taller
      // 4:3 picture uses more of the round lens without magnifying. Above 100% it is magnified
      // and cut at the edges, by the wearer's choice. Eyes never cross the middle.
      const roomAcross = Math.min(stereo.spacing, width - stereo.spacing);
      this.videoWidth = Math.max(160, roomAcross * size);
      this.videoHeight = this.videoWidth / this.aspect;
      this.pictureWidth = Math.min(roomAcross, this.videoWidth);
      this.pictureHeight = Math.min(height - 8, this.videoHeight);
    }
    // Boxes follow the part of the picture that is shown.
    const fx = this.pictureWidth / this.videoWidth;
    const fy = this.pictureHeight / this.videoHeight;
    this.crop = { x0: (1 - fx) / 2, y0: (1 - fy) / 2, fx, fy };

    this.eyes.forEach((eye, index) => {
      const centre = this.mono ? width / 2 : stereo.centres[index];
      const { style } = eye.element;
      style.left = `${centre}px`;
      style.width = `${this.pictureWidth}px`;
      Object.assign(eye.video.style, {
        width: `${this.videoWidth}px`,
        height: `${this.videoHeight}px`,
        left: `${(this.pictureWidth - this.videoWidth) / 2}px`,
        top: `${(this.pictureHeight - this.videoHeight) / 2}px`,
      });
      style.height = `${this.pictureHeight}px`;
      // Small eyes get smaller type, never below 13 px (Decision 22).
      style.setProperty("--eye-scale", Math.max(0.62, Math.min(1, this.pictureWidth / 520)).toFixed(3));
    });
    this.positionTracks([...this.tracks.values()]);
  }

  showCamera(live) {
    for (const eye of this.eyes) eye.element.toggleAttribute("data-camera-off", !live);
  }

  /** link is "live", "connecting" or "off". */
  showLink(link, fps, latencyMs) {
    const words = { live: "LIVE", connecting: "LINKING", off: "OFFLINE" };
    for (const eye of this.eyes) {
      if (eye.tally.dataset.state !== link) eye.tally.dataset.state = link;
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

  /** Show or hide the Fit panel in both eyes, with the current values. */
  showFit(fit) {
    for (const eye of this.eyes) {
      eye.fit.hidden = !fit;
      if (!fit) continue;
      setText(eye.fitSpacing, `${fit.mm} mm`);
      setText(eye.fitSize, `${Math.round(fit.size * 100)}%`);
    }
  }

  showMic(state) {
    const words = {
      listening: "HEY ZEN", awake: "LISTENING", sending: "HEARING", speaking: "ZEN",
      thinking: "THINKING", restarting: "RESTARTING", unavailable: "UNAVAILABLE",
    };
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

  /** status: { status, message, collected?, wanted?, hint? } from an enrolment message, or null. */
  showTeaching(status) {
    const words = {
      collecting: "TEACHING", preparing: "TEACHING", reconnecting: "RECONNECTING…",
      saving: "SAVING", learned: "LEARNED", failed: "NOT LEARNED",
    };
    const hint = status?.status === "preparing" ? "preparing" :
      status?.status === "collecting" ? status.hint : null;
    for (const eye of this.eyes) {
      eye.teaching.hidden = !status;
      if (hint) eye.teaching.dataset.hint = hint;
      else delete eye.teaching.dataset.hint;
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

    // Skip things cut off at the sides of the square eye, so their cards don't take a place.
    const { x0, y0, fx, fy } = this.crop;
    const visible = items.filter((item) => {
      const cx = (item.box[0] + item.box[2]) / 2;
      const cy = (item.box[1] + item.box[3]) / 2;
      return cx >= x0 && cx <= x0 + fx && cy >= y0 && cy <= y0 + fy;
    });
    const activeTracks = [];
    for (const item of pickCards(visible, (this.pictureWidth / this.pictureHeight) || 1)) {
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
      activeTracks.push(track);
    }

    for (const [id, track] of this.tracks) {
      if (shown.has(id)) continue;
      for (const card of track.cards) card.box.remove();
      this.tracks.delete(id);
    }
    this.positionTracks(activeTracks);
    return items.some((item) => cardLook(item) === "mine");
  }

  /** Picture edges (0 to 1 of the sent frame) to pixels in the eye, after the cut at the sides. */
  toEye(edges) {
    const { x0, y0, fx, fy } = this.crop;
    const [left, top, right, bottom] = edges;
    return [
      ((left - x0) / fx) * this.pictureWidth,
      ((top - y0) / fy) * this.pictureHeight,
      ((right - x0) / fx) * this.pictureWidth,
      ((bottom - y0) / fy) * this.pictureHeight,
    ];
  }

  positionBox(track) {
    const [x, y, x2, y2] = this.toEye(track.edges);
    const width = Math.max(0, x2 - x);
    const height = Math.max(0, y2 - y);
    const centre = x + width / 2;
    for (const { box } of track.cards) {
      box.style.transform = `translate(${x}px, ${y}px)`;
      box.style.width = `${width}px`;
      box.style.height = `${height}px`;
      box.style.setProperty("--room-left", `${centre}px`);
      box.style.setProperty("--room-right", `${this.pictureWidth - centre}px`);
    }
    return [x, y, x2, y2];
  }

  // Labels sit beside the object, never on it: kind tags above, named cards below,
  // whichever side has room; inside the box only when neither side does.
  chooseLabelSide(track, left, top, right, bottom) {
    const { box } = track.cards[0];
    const label = box.firstElementChild;
    const needed = (label.offsetHeight || 40) + 8;
    const wide = (label.offsetWidth || 120) + 8;
    const strip = this.pictureHeight * 0.2;
    const edge = this.pictureHeight * 0.1; // The lens rim hides the outer edge of the picture.
    const room = {
      above: top - strip >= needed,
      below: this.pictureHeight - edge - bottom >= needed,
      right: this.pictureWidth - edge - right >= wide,
      left: left - edge >= wide,
    };
    const prefersAbove = box.dataset.look === "everyday" || box.dataset.look === "stranger";
    const order = prefersAbove ? ["above", "below", "right", "left"] : ["below", "above", "right", "left"];
    return order.find((name) => room[name]) ?? "inside";
  }

  applyLabelSide(track, side) {
    for (const card of track.cards) {
      if (card.box.dataset.labelSide !== side) card.box.dataset.labelSide = side;
    }
  }

  // Batch all geometry writes, then all layout reads, then all labelSide writes (one reflow per frame).
  positionTracks(tracks) {
    const placed = tracks.map((track) => ({ track, coords: this.positionBox(track) }));
    const sides = placed.map(({ track, coords }) => ({
      track,
      side: this.chooseLabelSide(track, coords[0], coords[1], coords[2], coords[3]),
    }));
    for (const { track, side } of sides) this.applyLabelSide(track, side);
  }

  clear() {
    this.hideCards(true);
    for (const eye of this.eyes) {
      eye.layer.textContent = "";
      eye.turningPill.hidden = true;
    }
    this.turning = false;
    this.tracks.clear();
  }
}
