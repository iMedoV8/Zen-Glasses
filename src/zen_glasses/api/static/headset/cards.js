import { eyeLayout, OneEuro, pickCards } from "/headset/maths.js";

const FAST_TURN = 60; // Degrees per second. Check in the box before tuning.

function makeCard(layer) {
  const box = document.createElement("div");
  box.className = "headset-box";
  const card = document.createElement("span");
  card.className = "glass-card headset-label";
  const icon = document.createElement("span");
  icon.className = "headset-label-icon";
  icon.setAttribute("aria-hidden", "true");
  const name = document.createElement("span");
  card.append(icon, name);
  box.append(card);
  layer.append(box);
  return { box, icon, name };
}

export class HeadsetView {
  constructor(root, template, mono) {
    this.root = root;
    this.mono = mono;
    this.tracks = new Map();
    this.turning = false;
    this.lastTurnEnd = -Infinity;
    this.lastFrameId = 0;
    this.eyes = [];

    root.classList.toggle("headset-mono", mono);
    for (let index = 0; index < (mono ? 1 : 2); index += 1) {
      const eye = template.content.firstElementChild.cloneNode(true);
      // iPhone Safari plays a camera video copied from a <template> but never draws it, so make each one here.
      const video = document.createElement("video");
      video.muted = true;
      video.playsInline = true;
      video.autoplay = true;
      video.setAttribute("playsinline", ""); // Older iPhones read only the attribute.
      eye.querySelector("video").replaceWith(video);
      if (index > 0) eye.setAttribute("aria-hidden", "true");
      root.append(eye);

      // iPhone Safari does not draw camera videos cloned from a <template>.
      const video = document.createElement("video");
      video.muted = true;
      video.playsInline = true;
      video.autoplay = true;
      video.setAttribute("playsinline", "");
      eye.querySelector("video").replaceWith(video);

      this.eyes.push({
        element: eye,
        video,
        layer: eye.querySelector(".headset-cards"),
        camera: eye.querySelector("[data-camera-sign]"),
        connection: eye.querySelector("[data-connection]"),
        message: eye.querySelector("[data-message]"),
      });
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
      eye.element.toggleAttribute("data-tight", height - this.pictureHeight < 88);
    });
    for (const track of this.tracks.values()) this.position(track);
  }

  showCamera(live) {
    for (const eye of this.eyes) eye.camera.hidden = !live;
  }

  showConnection(text) {
    for (const eye of this.eyes) eye.connection.textContent = text;
  }

  showMessage(text) {
    for (const eye of this.eyes) {
      eye.message.textContent = text;
      eye.message.hidden = !text;
    }
  }

  noteMotion(rotationRate, now = performance.now()) {
    if (!rotationRate) return;
    const rates = [rotationRate.alpha, rotationRate.beta, rotationRate.gamma].filter(Number.isFinite);
    if (!rates.length) return;

    if (Math.hypot(...rates) > FAST_TURN) {
      this.turning = true;
      this.hideCards(true);
    } else if (this.turning) {
      this.turning = false;
      this.lastTurnEnd = now;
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

    for (const item of pickCards(items, this.aspect)) {
      const id = item.track_id;
      shown.add(id);
      let track = this.tracks.get(id);
      if (!track) {
        track = { filters: item.box.map(() => new OneEuro()), cards: this.eyes.map((eye) => makeCard(eye.layer)) };
        this.tracks.set(id, track);
      }
      track.edges = item.box.map((edge, index) => track.filters[index].filter(edge, now));
      const unsure = item.state === "unsure";
      for (const card of track.cards) {
        card.box.classList.toggle("headset-unsure", unsure);
        card.icon.textContent = unsure ? "?" : "";
        const label = unsure ? "Not sure" : item.label;
        if (card.name.textContent !== label) card.name.textContent = label;
      }
      this.position(track);
    }

    for (const [id, track] of this.tracks) {
      if (shown.has(id)) continue;
      for (const card of track.cards) card.box.remove();
      this.tracks.delete(id);
    }
    this.hideCards(false);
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
      box.toggleAttribute("data-label-inside", y < 42);
    }
  }

  clear() {
    this.hideCards(true);
    for (const eye of this.eyes) eye.layer.replaceChildren();
    this.tracks.clear();
  }
}
