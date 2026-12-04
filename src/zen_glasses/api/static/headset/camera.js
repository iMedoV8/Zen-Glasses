import { nextDelay } from "/headset/maths.js";

const FRAME_LIMIT = 4000;
const VIDEO_READY_LIMIT = 5000;

function stopTracks(stream) {
  for (const track of stream.getTracks()) track.stop();
}

export class Camera {
  constructor(videos, showCamera) {
    this.videos = videos;
    this.showCamera = showCamera;
    this.stream = null;
    this.startNumber = 0;
  }

  async start(mono) {
    this.stop();
    const startNumber = this.startNumber;
    const media = navigator.mediaDevices;
    if (!media?.getUserMedia) throw new Error("Camera access is unavailable on this page.");
    if (!mono && !media.getSupportedConstraints().facingMode) {
      throw new Error("Stereo needs a rear camera.");
    }

    const facingMode = mono ? { ideal: "environment" } : { exact: "environment" };
    let stream;
    try {
      stream = await media.getUserMedia({
        // 60 pictures a second where the camera allows it: smoother motion, less VR sickness.
        // 4:3 is the iPhone camera's full picture: taller than 16:9 at the same width.
        video: { facingMode, width: { ideal: 1280 }, height: { ideal: 960 }, frameRate: { ideal: 60 } },
        audio: false,
      });
    } catch (error) {
      if (startNumber !== this.startNumber) return false;
      throw error;
    }
    if (startNumber !== this.startNumber) {
      stopTracks(stream);
      return false;
    }

    const tracks = stream.getVideoTracks();
    if (!tracks.some((track) => track.readyState === "live")) {
      stopTracks(stream);
      throw new Error("No live camera is available.");
    }
    if (!mono && tracks.some((track) => {
      const direction = track.getSettings().facingMode;
      return direction && direction !== "environment";
    })) {
      stopTracks(stream);
      throw new Error("Stereo needs a rear camera.");
    }

    this.stream = stream;
    const updateSign = () => {
      if (startNumber !== this.startNumber) return;
      this.showCamera(tracks.some((track) => track.readyState === "live"));
    };
    for (const track of tracks) track.addEventListener("ended", updateSign);
    updateSign();
    for (const video of this.videos) video.srcObject = stream;
    return true;
  }

  stop() {
    this.startNumber += 1;
    if (this.stream) stopTracks(this.stream);
    this.stream = null;
    for (const video of this.videos) video.srcObject = null;
    this.showCamera(false);
  }
}

export class PictureSender {
  constructor(video, send, captureFailed) {
    this.video = video;
    this.send = send;
    this.captureFailed = captureFailed;
    this.canvas = document.createElement("canvas");
    this.context = this.canvas.getContext("2d");
    this.timer = null;
    this.waiting = null;
    this.active = false;
    this.notReadySince = null;
    this.lastSend = -Infinity;
    this.frameId = 0;
    this.answers = [];
  }

  start() {
    this.stop();
    this.active = true;
    this.schedule();
  }

  stop() {
    this.active = false;
    window.clearTimeout(this.timer);
    this.timer = null;
    this.waiting = null;
    this.notReadySince = null;
    this.answers = [];
    this.canvas.width = 0;
    this.canvas.height = 0;
  }

  schedule(delay = nextDelay(this.lastSend, performance.now())) {
    this.timer = window.setTimeout(() => {
      this.timer = null;
      this.sendPicture();
    }, Math.ceil(delay));
  }

  sendPicture() {
    const { videoWidth: width, videoHeight: height, readyState } = this.video;
    if (!width || !height || readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
      const now = performance.now();
      this.notReadySince ??= now;
      const remaining = VIDEO_READY_LIMIT - (now - this.notReadySince);
      if (remaining > 0) {
        this.schedule(Math.min(50, remaining));
      } else {
        this.stop();
        this.captureFailed("Camera not ready. Tap Start again.");
      }
      return;
    }
    this.notReadySince = null;

    let jpeg;
    let capturedAt;
    try {
      const scale = Math.min(1, 640 / Math.max(width, height));
      const canvasWidth = Math.max(1, Math.round(width * scale));
      const canvasHeight = Math.max(1, Math.round(height * scale));
      if (this.canvas.width !== canvasWidth) this.canvas.width = canvasWidth;
      if (this.canvas.height !== canvasHeight) this.canvas.height = canvasHeight;
      this.context.drawImage(this.video, 0, 0, canvasWidth, canvasHeight);
      capturedAt = performance.now();
      const encoded = this.canvas.toDataURL("image/jpeg", 0.7);
      const prefix = "data:image/jpeg;base64,";
      if (!encoded.startsWith(prefix)) throw new Error("The camera picture is unavailable.");
      jpeg = encoded.slice(prefix.length);
    } catch {
      this.stop();
      this.captureFailed("Could not read the camera picture.");
      return;
    }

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

  answer(message) {
    const frame = this.waiting;
    if (!frame || message.frame_id !== frame.id) return null;

    window.clearTimeout(this.timer);
    this.waiting = null;
    const now = performance.now();
    this.answers.push(now);
    const retry = message.code === "BUSY" && Number.isFinite(message.retry_ms) ? message.retry_ms : 0;
    this.schedule(Math.max(nextDelay(this.lastSend, now), retry));
    return frame;
  }

  fps(now = performance.now()) {
    this.answers = this.answers.filter((time) => time > now - 3000);
    return this.answers.length / 3;
  }
}
