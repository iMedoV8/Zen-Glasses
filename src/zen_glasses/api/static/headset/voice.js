import { request } from "/js/api.js";

/* Talking to Zen (task 404): say "Hey Zen …", or tap the view and speak.
 *
 * The phone holds speech only long enough to send it to the laptop. Each
 * wake check sends at most 6 seconds as a small WAV clip. The laptop's own speech model checks it for "Hey Zen" and drops
 * anything else (POST /api/assistant/listen; it never uses the cloud for this).
 * After "Hey Zen" alone, or after a tap, the next stretch is a command
 * (POST /api/assistant/voice), handled like typing.
 */

const RATE = 16000; // Whisper's sample rate.
const MIN_LEVEL = 0.008; // Quiet speech can still get through.
const MAX_QUEUE = 3; // Waiting clips, not counting the upload in progress.
const PRE_ROLL = 0.4; // Seconds kept from before the speech started, so "Hey" is not cut.
const START_AFTER = 0.12; // Seconds of loud sound that count as speech.
const END_AFTER = 0.8; // Seconds of quiet that end a stretch.
const SHORTEST = 0.45; // Shorter stretches are noise.
const LONGEST_WAKE = 6; // The laptop refuses longer wake clips.
const LONGEST_COMMAND = 12;
const AWAKE_TIME = 7000; // After "Hey Zen" or a tap, wait this long for the command.
const UPLOAD_LIMIT = 8000;

const SPEAK_TIMEOUT = 15000; // Safari may miss the end event.

function wav(samples) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (offset, value) => [...value].forEach((char, i) => view.setUint8(offset + i, char.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((value, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, value)) * 0x7fff, true));
  return new Blob([view], { type: "audio/wav" });
}

export class Voice {
  /** handlers: state(state), reply(answer), problem(text), diagnostics(counts, speechUnavailable). */
  constructor(handlers) {
    this.handlers = handlers;
    this.active = false;
    this.session = 0;
    this.context = null;
    this.state = "off";
    this.commandWindow = null;
    this.queue = [];
    this.sendingSession = null;
    this.pendingTeaching = new Map();
    this.spokenTeaching = new Set();
    this.counts = { heard: 0, wakes: 0, uploadErrors: 0, dropped: 0 };
    this.speechUnavailable = false;
    this.resetClip();
  }

  resetClip() {
    this.chunks = [];
    this.sampleCount = 0;
    this.preRoll = [];
    this.clipWindow = null;
    this.loudFor = 0;
    this.quietFor = 0;
    this.quietBlock = false;
  }

  /** Call straight from a tap: iPhone Safari allows sound and speech only after one. */
  unlock() {
    const recovery = this.active ? this.recoverMic() : this.resumeContext();
    const synth = window.speechSynthesis;
    if (synth && !this.spokeOnce) {
      synth.speak(new SpeechSynthesisUtterance(""));
      this.spokeOnce = true;
    }
    return recovery;
  }

  resumeContext() {
    if (!this.context || this.context.state === "closed") {
      const Context = window.AudioContext || window.webkitAudioContext;
      if (!Context) return;
      const context = new Context();
      this.context = context;
      context.addEventListener("statechange", () => {
        if (context !== this.context || !this.active || document.hidden) return;
        this.refreshState();
        if (context.state === "suspended" || context.state === "interrupted") this.resumeContext();
      });
    }
    if (this.context.state === "running") return;
    // Some blocked resumes stay pending, so opening the mic and showing its state cannot wait.
    return this.context.resume().then(() => this.refreshState(), () => this.refreshState());
  }

  start() {
    if (!this.active) {
      this.active = true;
      this.session += 1;
      this.floor = MIN_LEVEL / 3;
      this.reportDiagnostics();
    }
    return this.recoverMic();
  }

  async recoverMic() {
    if (!this.active || document.hidden) return false;
    this.resumeContext();
    if (!this.context) {
      this.handlers.problem("This browser cannot open the microphone. Typing on the laptop still works.");
      return false;
    }
    if (this.track?.readyState === "live" && this.micContext === this.context) {
      this.refreshState();
      return this.micRunning();
    }
    if (!this.opening) {
      const session = this.session;
      this.releaseMic();
      this.opening = this.openMic(session).finally(() => {
        if (session === this.session) this.opening = null;
      });
    }
    return this.opening;
  }

  async openMic(session) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: false,
      });
      if (session !== this.session || document.hidden) {
        for (const track of stream.getTracks()) track.stop();
        return false;
      }
      this.stream = stream;
      const track = stream.getAudioTracks()[0];
      this.track = track;
      this.micContext = this.context;
      this.source = this.context.createMediaStreamSource(stream);
      // ScriptProcessor works in Safari without an extra file.
      this.processor = this.context.createScriptProcessor(4096, 1, 1);
      this.processor.onaudioprocess = (event) => {
        if (track === this.track) this.hear(event.inputBuffer.getChannelData(0));
      };
      this.source.connect(this.processor);
      this.processor.connect(this.context.destination);

      const trackChanged = (event) => {
        if (track !== this.track) return;
        this.refreshState();
        if (event.type === "ended" || event.type === "mute") this.recoverMic();
      };
      for (const event of ["ended", "mute", "unmute"]) track.addEventListener(event, trackChanged);
      this.refreshState();
      return this.micRunning();
    } catch {
      if (session === this.session) {
        this.releaseMic();
        this.handlers.problem("Allow the microphone to talk to Zen. Typing on the laptop still works.");
      }
      return false;
    }
  }

  releaseMic() {
    this.track = null;
    if (this.processor) this.processor.onaudioprocess = null;
    this.processor?.disconnect();
    this.source?.disconnect();
    for (const track of this.stream?.getTracks() ?? []) track.stop();
    this.stream = this.processor = this.source = this.micContext = null;
  }

  stop() {
    const wasActive = this.active;
    this.active = false;
    this.session += 1;
    this.opening = null;
    this.commandWindow = null;
    this.queue.length = 0;
    this.resetClip();
    this.releaseMic();
    // Keep the unlocked context for when the page is shown again.
    if (wasActive) this.context?.suspend().catch(() => {});
    this.cancelSpeech();
  }

  /** Tap to talk (Decision 15), or restore sound after an interruption. */
  wake() {
    const needsTap = this.state === "needs-tap";
    this.unlock();
    if (needsTap || !this.micRunning() || this.speech || this.sendingSession === this.session) return;
    this.openCommandWindow();
    this.refreshState();
  }

  openCommandWindow() {
    this.commandWindow = { until: performance.now() + AWAKE_TIME, used: false };
  }

  micRunning() {
    return this.context?.state === "running" && this.micContext === this.context &&
      this.track?.readyState === "live" && !this.track.muted;
  }

  refreshState() {
    if (!this.active || document.hidden) return this.setState("off");
    if (!this.micRunning()) {
      this.resetClip();
      if (this.track || this.state !== "off") this.setState("needs-tap");
      return;
    }
    if (this.speech) return this.setState("speaking");
    if (this.windowAt(performance.now()) || (this.clipWindow && !this.clipWindow.used)) {
      return this.setState("awake");
    }
    this.setState(this.sendingSession === this.session ? "sending" : "listening");
  }

  setState(state) {
    if (this.state === state) return;
    this.state = state;
    this.handlers.state(state);
  }

  windowAt(time) {
    const current = this.commandWindow;
    return current && !current.used && time < current.until ? current : null;
  }

  downsample(input) {
    const step = this.context.sampleRate / RATE;
    const out = new Float32Array(Math.floor(input.length / step));
    for (let i = 0; i < out.length; i += 1) {
      const from = Math.floor(i * step);
      const to = Math.min(input.length, Math.floor((i + 1) * step));
      let sum = 0;
      for (let j = from; j < to; j += 1) sum += input[j];
      out[i] = sum / Math.max(1, to - from);
    }
    return out;
  }

  hear(input) {
    if (!this.active || document.hidden || !this.micRunning() || this.speech) return;
    if (this.state === "awake") this.refreshState();
    const samples = this.downsample(input);
    const seconds = samples.length / RATE;
    let energy = 0;
    for (const value of samples) energy += value * value;
    const loudness = Math.sqrt(energy / Math.max(1, samples.length));
    const loud = loudness > Math.max(MIN_LEVEL, this.floor * 3);

    if (!this.sampleCount) {
      if (!loud) this.floor = 0.95 * this.floor + 0.05 * loudness; // Follow the room's noise.
      this.preRoll.push(samples);
      while (this.preRoll.length * seconds > PRE_ROLL) this.preRoll.shift();
      if (loud && !this.loudFor) this.clipWindow = this.windowAt(performance.now());
      if (!loud) this.clipWindow = null;
      this.loudFor = loud ? this.loudFor + seconds : 0;
      if (this.loudFor >= START_AFTER) {
        this.chunks = this.preRoll;
        this.preRoll = [];
        this.sampleCount = this.chunks.reduce((total, chunk) => total + chunk.length, 0);
      }
      return;
    }

    this.chunks.push(samples);
    this.sampleCount += samples.length;
    this.quietFor = loud ? 0 : this.quietFor + (this.quietBlock ? seconds : 0);
    this.quietBlock = !loud;
    const limit = (this.clipWindow && !this.clipWindow.used ? LONGEST_COMMAND : LONGEST_WAKE) * RATE;
    if (this.quietFor >= END_AFTER || this.sampleCount >= limit) this.finish(Math.min(this.sampleCount, limit));
  }

  finish(length) {
    const { chunks, clipWindow } = this;
    this.resetClip();
    if (length < SHORTEST * RATE) return;
    const all = new Float32Array(length);
    let offset = 0;
    for (const chunk of chunks) {
      const part = chunk.subarray(0, length - offset);
      all.set(part, offset);
      offset += part.length;
      if (offset === length) break;
    }
    this.counts.heard += 1;
    if (this.queue.length === MAX_QUEUE) {
      this.queue.shift();
      this.counts.dropped += 1;
    }
    this.queue.push({ samples: all, clipWindow });
    this.reportDiagnostics();
    this.sendNext();
  }

  reportDiagnostics() {
    this.handlers.diagnostics(this.counts, this.speechUnavailable);
  }

  async upload(samples, command) {
    const form = new FormData();
    const cap = (command ? LONGEST_COMMAND : LONGEST_WAKE) * RATE;
    form.append("audio", wav(samples.subarray(0, cap)), "speech.wav");
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), UPLOAD_LIMIT);
    try {
      const response = await request(command ? "/api/assistant/voice" : "/api/assistant/listen", {
        method: "POST",
        form,
        signal: controller.signal,
      });
      return await response.json();
    } catch (error) {
      if (controller.signal.aborted) throw new Error("Zen took too long to hear that. Try again.");
      throw error;
    } finally {
      window.clearTimeout(timer);
    }
  }

  async sendNext() {
    this.refreshState();
    if (!this.active || document.hidden || this.sendingSession !== null || this.speech || !this.queue.length) return;

    const session = this.session;
    const { samples, clipWindow } = this.queue.shift();
    // A clip can only use a window that was open at its first loud block.
    const command = clipWindow !== null && !clipWindow.used;
    if (command) clipWindow.used = true; // One wake or tap authorizes one command.
    this.sendingSession = session;
    this.refreshState();
    try {
      const answer = await this.upload(samples, command).catch((error) => {
        if (session === this.session && !document.hidden) {
          this.counts.uploadErrors += 1;
          this.reportDiagnostics();
          if (command) this.handlers.problem(error.message || "Zen could not hear that.");
        }
        return null;
      });
      if (!answer || session !== this.session || document.hidden) return;
      if (!command) {
        this.speechUnavailable = answer.speech === "unavailable";
        if (answer.wake === true) {
          this.counts.wakes += 1;
          if (!answer.reply) this.openCommandWindow();
        }
        this.reportDiagnostics();
        if (answer.wake === false) return;
      }
      if (answer.reply) {
        this.handlers.reply(answer);
        if (answer.speak !== false) this.speak(answer.reply);
      }
    } finally {
      this.sendingSession = null;
      this.sendNext();
    }
  }

  speakTeachingResult(id, text) {
    if (!text || !window.speechSynthesis || this.spokenTeaching.has(id)) return;
    this.pendingTeaching.set(id, text);
    if (!this.speech) this.nextSpeech();
  }

  nextSpeech() {
    const result = this.pendingTeaching.entries().next();
    if (result.done) return this.sendNext();
    const [id, text] = result.value;
    this.pendingTeaching.delete(id);
    this.spokenTeaching.add(id); // A reconnect can repeat the same result.
    this.speak(text);
  }

  cancelSpeech() {
    this.pendingTeaching.clear();
    this.stopSpeech();
    this.sendNext();
  }

  stopSpeech() {
    if (!this.speech) return;
    window.clearTimeout(this.speechTimer);
    this.speech.onend = this.speech.onerror = null;
    this.speech = null;
    window.speechSynthesis.cancel();
  }

  speak(text) {
    const synth = window.speechSynthesis;
    if (!synth) return;
    this.stopSpeech();
    this.resetClip();
    const line = new SpeechSynthesisUtterance(text);
    this.speech = line;
    this.refreshState();
    line.lang = "en-US";
    line.rate = 1.05;
    const done = () => {
      if (this.speech !== line) return;
      window.clearTimeout(this.speechTimer);
      this.speech = null;
      this.nextSpeech();
    };
    line.onend = done;
    line.onerror = done;
    this.speechTimer = window.setTimeout(() => {
      if (this.speech !== line) return;
      this.stopSpeech();
      this.nextSpeech();
    }, SPEAK_TIMEOUT);
    synth.speak(line);
  }
}
