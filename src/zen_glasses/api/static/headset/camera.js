import { diag, diagnosticError } from "/headset/diag.js";
import { DEFAULT_FRAME_INTERVAL_MS, nextDelay } from "/headset/maths.js";

const FRAME_LIMIT = 4000;
const CAMERA_OPEN_LIMIT = 10000;
const VIDEO_READY_LIMIT = 5000;
const INTERRUPTED_LIMIT = 1500;
const FREEZE_LIMIT = 2000;
const WATCH_INTERVAL = 500;
const RESTART_DELAYS = [1000, 2000, 4000];
const RESTART_WINDOW = 30000;
const VIDEO_EVENTS = {
  pause: "video_pause", stalled: "video_stalled", suspend: "video_stalled", emptied: "video_stalled",
};

function stopTracks(stream) {
  for (const track of stream.getVideoTracks()) track.stop();
}

function hasPicture(video) {
  return video.videoWidth > 0 && video.videoHeight > 0 && video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA;
}

export class CameraError extends Error {}

export class Camera {
  constructor(videos, showCamera, showRecovery, fail, onStream = null) {
    this.videos = videos;
    this.showCamera = showCamera;
    this.showRecovery = showRecovery;
    this.fail = fail;
    this.onStream = onStream;
    this.stream = null;
    this.capture = null;
    this.startNumber = 0;
    this.active = false;
    this.restarting = false;
    this.speaking = false;
  }

  setSpeaking(active) {
    const next = Boolean(active);
    if (this.speaking === next) return;
    this.speaking = next;
    const { capture } = this;
    if (!capture) return;
    if (next) {
      for (const state of capture.tracks) {
        window.clearTimeout(state.muteTimer);
        state.muteTimer = null;
      }
      for (const eye of capture.eyes) {
        window.clearTimeout(eye.resumeTimer);
        eye.resumeTimer = null;
      }
    } else if (!document.hidden) {
      const now = performance.now();
      for (const eye of capture.eyes) {
        eye.lastFrame = now;
        eye.scheduleFrame?.();
      }
      for (const state of capture.tracks) this.checkMute(capture, state);
    }
  }

  async start(mono) {
    this.stop();
    this.mono = mono;
    this.attempts = [];
    const number = this.startNumber;
    let timer;
    let timedOut = false;
    try {
      const opening = this.open(mono).then((stream) => {
        // getUserMedia cannot be canceled. Release a stream granted after the deadline.
        if (timedOut) stopTracks(stream);
        return stream;
      });
      const deadline = new Promise((_, reject) => {
        timer = window.setTimeout(() => {
          timedOut = true;
          reject(new CameraError("The camera did not open. Tap Start again."));
        }, CAMERA_OPEN_LIMIT);
      });
      const stream = await Promise.race([opening, deadline]);
      if (number !== this.startNumber || document.hidden) {
        stopTracks(stream);
        return false;
      }
      this.attach(stream);
      return true;
    } catch (error) {
      if (number !== this.startNumber) return false;
      diag("camera_failed", diagnosticError(error));
      throw error;
    } finally {
      window.clearTimeout(timer);
    }
  }

  async open(mono) {
    const media = navigator.mediaDevices;
    if (!media?.getUserMedia) throw new CameraError("Camera access is unavailable on this page.");
    if (!mono && !media.getSupportedConstraints?.()?.facingMode) {
      throw new CameraError("Stereo needs a rear camera.");
    }

    const facingMode = mono ? { ideal: "environment" } : { exact: "environment" };
    const stream = await media.getUserMedia({
      // 60 pictures a second where the camera allows it: smoother motion, less VR sickness.
      // 4:3 is the iPhone camera's full picture: taller than 16:9 at the same width.
      video: { facingMode, width: { ideal: 1280 }, height: { ideal: 960 }, frameRate: { ideal: 60 } },
      audio: false,
    });
    try {
      const tracks = stream.getVideoTracks();
      if (!tracks.some((track) => track.readyState === "live")) {
        throw new CameraError("No live camera is available.");
      }
      if (!mono && tracks.some((track) => {
        const direction = track.getSettings?.()?.facingMode;
        return direction && direction !== "environment";
      })) {
        throw new CameraError("Stereo needs a rear camera.");
      }
    } catch (error) {
      stopTracks(stream);
      throw error;
    }
    return stream;
  }

  attach(stream) {
    this.stream = stream;
    for (const video of this.videos) video.srcObject = stream;
    this.onStream?.(stream);
    diag("camera_start", "live");
  }

  // Start playback after the headset view has been shown.
  activate() {
    this.active = true;
    const startedAt = performance.now();
    const capture = {
      startedAt,
      seenPicture: this.videos.some(hasPicture),
      cleanup: [],
      tracks: this.stream.getVideoTracks().map((track) => ({ track, muteTimer: null })),
      eyes: this.videos.map((video) => ({
        video, time: video.currentTime, lastFrame: startedAt, hasFrame: false,
      })),
    };
    this.capture = capture;
    for (const track of capture.tracks) this.watchTrack(capture, track);
    for (const eye of capture.eyes) this.watchEye(capture, eye);
    const timer = window.setInterval(() => this.check(capture), WATCH_INTERVAL);
    capture.cleanup.push(() => window.clearInterval(timer));
    if (!this.restarting) this.showCamera(true);
  }

  watchTrack(capture, state) {
    const { track } = state;
    const changed = ({ type }) => {
      if (capture !== this.capture) return;
      if (type === "ended") {
        diag("camera_ended", track.readyState);
        this.requestRestart();
      } else {
        this.checkMute(capture, state);
      }
    };
    const events = ["ended", "mute", "unmute"];
    for (const event of events) track.addEventListener(event, changed);
    capture.cleanup.push(() => {
      window.clearTimeout(state.muteTimer);
      for (const event of events) track.removeEventListener(event, changed);
    });
    this.checkMute(capture, state);
  }

  checkMute(capture, state) {
    const { track, muteTimer } = state;
    if (track.muted && muteTimer == null) {
      diag("camera_muted", track.readyState);
      if (this.speaking) return;
      state.muteTimer = window.setTimeout(() => {
        if (capture === this.capture && !this.speaking && track.muted) this.requestRestart();
      }, INTERRUPTED_LIMIT);
    } else if (!track.muted && muteTimer != null) {
      window.clearTimeout(muteTimer);
      state.muteTimer = null;
      diag("camera_unmuted", track.readyState);
    }
  }

  watchEye(capture, eye) {
    const { video } = eye;
    const interrupted = ({ type }) => {
      if (capture !== this.capture || document.hidden) return;
      diag(VIDEO_EVENTS[type], type);
      if (this.speaking) return;
      this.resumeEye(capture, eye);
    };
    const events = Object.keys(VIDEO_EVENTS);
    for (const event of events) video.addEventListener(event, interrupted);
    eye.usesFrameCallback = false;
    eye.callback = null;
    const next = (now) => {
      eye.callback = null;
      if (capture !== this.capture) return;
      if (!document.hidden && !video.paused) this.noteFrame(eye, now);
    };
    eye.scheduleFrame = () => {
      if (eye.callback != null || typeof video.requestVideoFrameCallback !== "function") return;
      try {
        eye.callback = video.requestVideoFrameCallback(next);
        eye.usesFrameCallback = true;
      } catch {
        // The playback check also works by reading currentTime.
        eye.callback = null;
        eye.usesFrameCallback = false;
      }
    };
    eye.scheduleFrame();
    capture.cleanup.push(() => {
      for (const event of events) video.removeEventListener(event, interrupted);
      window.clearTimeout(eye.resumeTimer);
      try {
        if (eye.callback != null) video.cancelVideoFrameCallback?.(eye.callback);
      } catch {
        // The callback drops itself once this capture is no longer current.
      }
    });
    this.playEye(capture, eye);
  }

  async playEye(capture, eye) {
    try {
      await eye.video.play();
    } catch (error) {
      if (capture !== this.capture || document.hidden || this.speaking) return;
      diag("video_play_failed", diagnosticError(error));
      this.requestRestart();
    }
  }

  resumeEye(capture, eye, afterSpeech = false) {
    if (this.speaking && !afterSpeech) return;
    if (eye.resumeTimer != null) {
      if (afterSpeech) this.playEye(capture, eye);
      return;
    }
    const previous = eye.lastFrame;
    eye.scheduleFrame?.();
    eye.resumeTimer = window.setTimeout(() => {
      eye.resumeTimer = null;
      if (capture !== this.capture || document.hidden || this.speaking) return;
      this.sampleEye(eye, performance.now());
      if (eye.video.paused || eye.lastFrame <= previous) {
        diag("video_frozen", "playback did not resume");
        this.requestRestart();
      }
    }, INTERRUPTED_LIMIT);
    this.playEye(capture, eye);
  }

  resumePaused() {
    const { capture } = this;
    if (!capture || document.hidden) return;
    for (const eye of capture.eyes) if (eye.video.paused) this.resumeEye(capture, eye, true);
  }

  noteFrame(eye, now) {
    eye.lastFrame = now;
    eye.hasFrame = true;
  }

  sampleEye(eye, now) {
    const { video } = eye;
    if (eye.usesFrameCallback) {
      if (!video.paused) eye.scheduleFrame?.();
      return;
    }
    if (video.paused || !hasPicture(video) || video.currentTime === eye.time) return;
    eye.time = video.currentTime;
    this.noteFrame(eye, now);
  }

  check(capture) {
    if (capture !== this.capture || document.hidden) return;
    if (capture.tracks.some(({ track }) => track.readyState !== "live")) {
      diag("camera_ended", "ended");
      this.requestRestart();
      return;
    }
    if (this.speaking) return;
    for (const state of capture.tracks) this.checkMute(capture, state);
    if (capture.tracks.some(({ track }) => track.muted)) return; // Let the mute timer handle this.
    const now = performance.now();
    for (const eye of capture.eyes) this.sampleEye(eye, now);
    capture.seenPicture ||= this.videos.some(hasPicture);
    if (!this.restarting && !capture.seenPicture) {
      // Keep the existing Start-screen error when the initial stream never becomes usable.
      if (now - capture.startedAt >= VIDEO_READY_LIMIT) {
        diag("camera_failed", "not ready");
        this.fail("Camera not ready. Tap Start again.");
      }
      return;
    }
    if (capture.eyes.some((eye) => eye.resumeTimer == null && now - eye.lastFrame >= FREEZE_LIMIT)) {
      diag("video_frozen", "no new frame");
      this.requestRestart();
      return;
    }
    if (this.restarting && capture.eyes.every((eye) => eye.hasFrame && !eye.video.paused && hasPicture(eye.video))) {
      this.restarting = false;
      this.showCamera(true);
      this.showRecovery(false);
    }
  }

  canSend() {
    const { capture } = this;
    const eye = capture?.eyes[0];
    return this.active && !document.hidden && !this.restarting && eye &&
      eye.video.srcObject === this.stream && !eye.video.paused && hasPicture(eye.video) &&
      performance.now() - eye.lastFrame < FREEZE_LIMIT &&
      capture.tracks.every(({ track }) => track.readyState === "live" && !track.muted);
  }

  requestRestart() {
    if (!this.active || document.hidden || this.restartTimer != null || this.openTimer != null) return;
    const now = performance.now();
    this.attempts = this.attempts.filter((at) => now - at < RESTART_WINDOW);
    const delay = RESTART_DELAYS[this.attempts.length];
    if (delay == null) {
      diag("camera_failed", "retry limit");
      this.fail("Camera stopped. Tap Start again.");
      return;
    }
    if (!this.restarting) {
      this.restarting = true;
      this.showRecovery(true);
    }
    this.dropStream();
    this.restartTimer = window.setTimeout(() => {
      this.restartTimer = null;
      if (!this.active || document.hidden) return;
      this.restart();
    }, delay);
  }

  async restart() {
    this.attempts.push(performance.now());
    diag("camera_restart", `attempt ${this.attempts.length}`);
    const number = ++this.startNumber;
    // A browser prompt or interrupted capture can leave getUserMedia pending.
    this.openTimer = window.setTimeout(() => {
      this.openTimer = null;
      this.startNumber += 1;
      diag("camera_failed", "capture timeout");
      this.requestRestart();
    }, VIDEO_READY_LIMIT);
    let stream;
    try {
      stream = await this.open(this.mono);
    } catch (error) {
      if (number !== this.startNumber) return;
      diag("camera_failed", diagnosticError(error));
    }
    if (number !== this.startNumber || document.hidden) {
      if (stream) stopTracks(stream);
      return;
    }
    window.clearTimeout(this.openTimer);
    this.openTimer = null;
    if (!stream) {
      this.requestRestart();
      return;
    }
    this.attach(stream);
    this.activate();
  }

  dropStream() {
    const { capture, stream } = this;
    this.capture = this.stream = null;
    for (const clean of capture?.cleanup ?? []) clean();
    if (stream) stopTracks(stream);
    for (const video of this.videos) video.srcObject = null;
    this.onStream?.(null);
    this.showCamera(false);
  }

  stop() {
    this.active = this.restarting = this.speaking = false;
    this.startNumber += 1;
    window.clearTimeout(this.restartTimer);
    window.clearTimeout(this.openTimer);
    this.restartTimer = this.openTimer = null;
    this.dropStream();
  }
}

export class PictureSender {
  constructor(camera, send) {
    this.camera = camera;
    this.video = camera.videos[0];
    this.send = send;
    this.canvas = document.createElement("canvas");
    this.context = this.canvas.getContext("2d");
    this.timer = null;
    this.waiting = null;
    this.active = false;
    this.lastSend = -Infinity;
    this.frameId = 0;
    this.captureToken = 0;
    this.intervalMs = DEFAULT_FRAME_INTERVAL_MS;
    this.answers = [];
  }

  start() {
    this.stop();
    this.active = true;
    this.intervalMs = DEFAULT_FRAME_INTERVAL_MS;
    this.schedule();
  }

  stop() {
    this.active = false;
    this.captureToken += 1;
    window.clearTimeout(this.timer);
    this.timer = null;
    this.waiting = null;
    this.answers = [];
    this.canvas.width = 0;
    this.canvas.height = 0;
  }

  schedule(delay = nextDelay(this.lastSend, performance.now(), this.intervalMs)) {
    this.timer = window.setTimeout(() => {
      this.timer = null;
      this.sendPicture();
    }, Math.ceil(delay));
  }

  failCapture() {
    this.camera.requestRestart();
    if (this.active) this.schedule(250);
  }

  deliver(jpeg, capturedAt) {
    if (!this.active) return;
    const id = ++this.frameId;
    this.lastSend = performance.now();
    let sent = false;
    try {
      sent = this.send({ type: "frame", frame_id: id, ts: Date.now(), jpeg_b64: jpeg });
    } catch {
      // A failed send has no outcome. Try again at the normal picture rate.
    }
    if (!this.active) return; // send() may have handled a lost connection and stopped us.
    if (!sent) return this.schedule();

    this.waiting = { id, capturedAt };
    this.timer = window.setTimeout(() => {
      this.waiting = null;
      this.schedule();
    }, FRAME_LIMIT);
  }

  sendPicture() {
    if (!this.camera.canSend()) {
      this.schedule(250);
      return;
    }
    const { videoWidth: width, videoHeight: height } = this.video;
    const prefix = "data:image/jpeg;base64,";
    let capturedAt;
    try {
      const scale = Math.min(1, 640 / Math.max(width, height));
      const canvasWidth = Math.max(1, Math.round(width * scale));
      const canvasHeight = Math.max(1, Math.round(height * scale));
      if (this.canvas.width !== canvasWidth) this.canvas.width = canvasWidth;
      if (this.canvas.height !== canvasHeight) this.canvas.height = canvasHeight;
      this.context.drawImage(this.video, 0, 0, canvasWidth, canvasHeight);
      capturedAt = performance.now();
      if (typeof this.canvas.toBlob === "function" && typeof FileReader === "function") {
        const token = ++this.captureToken;
        this.canvas.toBlob((blob) => {
          if (!this.active || token !== this.captureToken) return;
          if (!blob) return this.failCapture();
          const reader = new FileReader();
          reader.onload = () => {
            if (!this.active || token !== this.captureToken) return;
            const encoded = reader.result;
            if (typeof encoded !== "string" || !encoded.startsWith(prefix)) return this.failCapture();
            this.deliver(encoded.slice(prefix.length), capturedAt);
          };
          reader.onerror = () => {
            if (!this.active || token !== this.captureToken) return;
            this.failCapture();
          };
          reader.readAsDataURL(blob);
        }, "image/jpeg", 0.7);
        return;
      }
      const encoded = this.canvas.toDataURL("image/jpeg", 0.7);
      if (!encoded.startsWith(prefix)) throw new Error("The camera picture is unavailable.");
      this.deliver(encoded.slice(prefix.length), capturedAt);
    } catch {
      this.failCapture();
    }
  }

  answer(message) {
    const frame = this.waiting;
    if (!frame || message.frame_id !== frame.id) return null;

    window.clearTimeout(this.timer);
    this.waiting = null;
    const now = performance.now();
    this.answers.push(now);
    if (message.code === "VALIDATION_ERROR" && typeof message.message === "string" &&
        message.message.toLowerCase().includes("too fast")) {
      this.intervalMs = Math.min(250, this.intervalMs * 2);
    }
    const retry = message.code === "BUSY" && Number.isFinite(message.retry_ms) ? message.retry_ms : 0;
    this.schedule(Math.max(nextDelay(this.lastSend, now, this.intervalMs), retry));
    return frame;
  }

  fps(now = performance.now()) {
    this.answers = this.answers.filter((time) => time > now - 3000);
    return this.answers.length / 3;
  }
}
