import { liveUrl, request } from "/js/api.js";
import { diag } from "/headset/diag.js";

/* Talking to Zen: say "Hey Zen …", or tap the view and speak.
 *
 * The worklet streams audio to the paired laptop. In clip mode, each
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
const AUDIO_OPEN_LIMIT = 3000;
const AUDIO_RETRY_DELAYS = [1000, 2000, 4000];
const AUDIO_BUFFER_LIMIT = 32000; // One second of mono PCM16 at 16 kHz.
const LIVE_STATES = {
  idle: "listening",
  listening: "awake",
  thinking: "thinking",
  restarting: "restarting",
  unavailable: "unavailable",
};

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
  /** handlers: state(state), reply(answer), problem(text), diagnostics(counts, speechUnavailable, mode). */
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
    this.liveCounts = { wakes: 0, commands: 0, dropped: 0 };
    this.voiceMode = null;
    this.audioState = "idle";
    this.failedAudioOpens = 0;
    this.audioRetryStep = 0;
    this.speechUnavailable = false;
    this.micRecoveryPending = false;
    this.pendingConfirm = false;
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
        if (context !== this.context) return;
        diag("audio_context", context.state);
        if (!this.active || document.hidden) return;
        this.refreshState();
        if (this.speech) return;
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
    if (this.handlers.cameraRecovering?.()) {
      this.micDeferred = true;
      this.refreshState();
      return false;
    }
    this.micDeferred = false;
    if (!this.opening) {
      const session = this.session;
      this.releaseMic();
      this.opening = this.openMic(session).finally(() => {
        if (session === this.session) this.opening = null;
      });
    }
    return this.opening;
  }

  cameraReady() {
    if (this.micDeferred) this.recoverMic();
  }

  async openMic(session) {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: false,
      });
      if (session !== this.session || document.hidden) {
        for (const track of stream.getAudioTracks()) track.stop();
        return false;
      }
      this.stream = stream;
      const track = stream.getAudioTracks()[0];
      const context = this.context;
      let worklet = null;
      if (this.voiceMode !== "clips" && context.audioWorklet && window.AudioWorkletNode &&
          typeof WebSocket === "function") {
        try {
          if (this.workletContext !== context) {
            this.workletContext = context;
            this.workletReady = context.audioWorklet.addModule("/headset/audio-worklet.js");
          }
          await this.workletReady;
          if (session !== this.session || document.hidden) return false;
          if (this.voiceMode !== "clips") {
            worklet = new window.AudioWorkletNode(context, "zen-audio", {
              channelCount: 1, channelCountMode: "explicit", outputChannelCount: [1],
            });
            worklet.port.onmessage = ({ data }) => {
              if (this.processor === worklet) this.sendAudioFrame(data);
            };
            this.voiceMode = "live";
            this.reportDiagnostics();
          }
        } catch {
          if (session !== this.session || document.hidden) return false;
          this.useClips();
        }
      }
      this.track = track;
      diag("mic_start", track.readyState);
      this.micContext = context;
      this.source = context.createMediaStreamSource(stream);
      if (worklet) {
        this.connectProcessor(worklet);
        if (!this.audioSocket && this.audioRetryTimer == null) this.openAudioSocket();
      } else {
        this.connectClipProcessor();
      }

      const events = { ended: "mic_ended", mute: "mic_muted", unmute: "mic_unmuted" };
      const trackChanged = ({ type }) => {
        if (track !== this.track) return;
        diag(events[type], track.readyState);
        this.refreshState();
        if (type === "ended") {
          if (this.speech) this.micRecoveryPending = true;
          else this.recoverMic();
        }
      };
      for (const event of Object.keys(events)) track.addEventListener(event, trackChanged);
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
    this.disconnectProcessor();
    for (const track of this.stream?.getAudioTracks() ?? []) track.stop();
    this.stream = this.source = this.micContext = null;
  }

  connectProcessor(processor) {
    this.processor = processor;
    this.source.connect(processor);
    processor.connect(this.micContext.destination);
  }

  connectClipProcessor() {
    const track = this.track;
    const processor = this.micContext.createScriptProcessor(4096, 1, 1);
    processor.onaudioprocess = (event) => {
      if (track === this.track) this.hear(event.inputBuffer.getChannelData(0));
    };
    this.connectProcessor(processor);
  }

  disconnectProcessor() {
    if (!this.processor) return;
    if (this.processor.port) this.processor.port.onmessage = null;
    else this.processor.onaudioprocess = null;
    this.processor.disconnect();
    this.source?.disconnect();
    this.processor = null;
  }

  openAudioSocket() {
    if (!this.active || document.hidden || this.voiceMode !== "live") return;
    let socket;
    try {
      socket = new WebSocket(liveUrl("/ws/audio"));
    } catch {
      this.retryAudio(false);
      return;
    }
    this.audioSocket = socket;
    let opened = false;
    const lost = (event) => {
      if (this.audioSocket !== socket) return;
      this.closeAudioSocket();
      this.retryAudio(opened && event?.code !== 4409);
    };
    this.audioOpenTimer = window.setTimeout(lost, AUDIO_OPEN_LIMIT);
    socket.addEventListener("close", lost);
    socket.addEventListener("open", () => {
      if (this.audioSocket !== socket || document.hidden) return;
      window.clearTimeout(this.audioOpenTimer);
      socket.send(JSON.stringify({ type: "hello", rate: RATE, format: "pcm16le", frame_ms: 20 }));
      opened = true;
      diag("socket_open", "audio");
      this.audioRecovering = false;
      if (this.speechStarted) this.sendAudioControl("speaking");
      this.refreshState();
    });
  }

  closeAudioSocket() {
    window.clearTimeout(this.audioOpenTimer);
    window.clearTimeout(this.audioRetryTimer);
    this.audioRetryTimer = null;
    this.pendingFrame = null;
    const socket = this.audioSocket;
    this.audioSocket = null;
    if (socket) {
      diag("socket_close", "audio");
      socket.close();
    }
  }

  retryAudio(wasOpen) {
    if (wasOpen) {
      this.failedAudioOpens = 0;
      this.audioRetryStep = 0;
    } else if (++this.failedAudioOpens === AUDIO_RETRY_DELAYS.length) {
      this.useClips();
      return;
    }
    this.audioState = "idle";
    this.audioRecovering = true;
    this.refreshState();
    const step = Math.min(this.audioRetryStep++, AUDIO_RETRY_DELAYS.length - 1);
    this.audioRetryTimer = window.setTimeout(() => {
      this.audioRetryTimer = null;
      this.openAudioSocket();
    }, AUDIO_RETRY_DELAYS[step]);
  }

  useClips() {
    this.closeAudioSocket();
    this.voiceMode = "clips";
    if (this.processor?.port) {
      this.disconnectProcessor();
      this.connectClipProcessor();
    }
    this.reportDiagnostics();
    this.refreshState();
  }

  sendAudioControl(type) {
    const socket = this.audioSocket;
    if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type }));
  }

  sendAudioFrame(frame) {
    const socket = this.audioSocket;
    if (!this.active || document.hidden || !this.micRunning() || socket?.readyState !== WebSocket.OPEN) return;
    let waiting = this.pendingFrame;
    const now = performance.now();
    // WebSocket cannot take back bytes it has accepted. Keep only the freshest
    // frame waiting on our side, and drop it if it is stale when the link drains.
    if (waiting && (now - waiting.at >= 1000 || socket.bufferedAmount + 2 * frame.byteLength > AUDIO_BUFFER_LIMIT)) {
      waiting = null;
      this.liveCounts.dropped += 1;
      this.reportDiagnostics();
    }
    if (socket.bufferedAmount + frame.byteLength > AUDIO_BUFFER_LIMIT) {
      this.pendingFrame = { frame, at: now };
      return;
    }
    this.pendingFrame = null;
    if (waiting) socket.send(waiting.frame);
    socket.send(frame);
  }

  receiveVoiceState(state) {
    if (!this.active || document.hidden || this.voiceMode === "clips" ||
        !Object.prototype.hasOwnProperty.call(LIVE_STATES, state)) return;
    if (state === "unavailable") {
      this.setState("unavailable");
      this.handlers.problem("Voice unavailable");
      this.useClips();
      return;
    }
    if (state !== this.audioState) {
      if (state === "listening") this.liveCounts.wakes += 1;
      if (state === "thinking") this.liveCounts.commands += 1;
      this.audioState = state;
      this.reportDiagnostics();
    }
    if (state === "listening" && this.speech) this.cancelSpeech();
    this.refreshState();
  }

  stop() {
    const wasActive = this.active;
    this.active = false;
    this.session += 1;
    this.opening = null;
    this.micDeferred = false;
    this.micRecoveryPending = false;
    this.pendingConfirm = false;
    this.commandWindow = null;
    this.queue.length = 0;
    this.resetClip();
    this.cancelSpeech();
    this.closeAudioSocket();
    this.audioState = "idle";
    this.audioRecovering = false;
    this.failedAudioOpens = 0;
    this.audioRetryStep = 0;
    this.releaseMic();
    // Keep the unlocked context for when the page is shown again.
    if (wasActive) this.context?.suspend().catch(() => {});
  }

  /** Tap to talk (Decision 15), or restore sound after an interruption. */
  wake() {
    const needsTap = this.state === "needs-tap";
    this.unlock();
    if (needsTap || !this.micRunning()) return;
    if (this.voiceMode === "live") return this.sendAudioControl("talk");
    if (this.speech || this.sendingSession === this.session) return;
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
    if (this.speech) return this.setState("speaking");
    if (!this.micRunning()) {
      this.resetClip();
      if (this.track || this.state !== "off") this.setState("needs-tap");
      return;
    }
    if (this.voiceMode === "live") return this.setState(this.audioRecovering ? "restarting" : LIVE_STATES[this.audioState]);
    if (this.windowAt(performance.now()) || (this.clipWindow && !this.clipWindow.used)) {
      return this.setState("awake");
    }
    this.setState(this.sendingSession === this.session ? "sending" : "listening");
  }

  setState(state) {
    if (this.state === state) return;
    this.state = state;
    diag("voice_state", state);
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
    const live = this.voiceMode === "live";
    this.handlers.diagnostics(live ? this.liveCounts : this.counts, !live && this.speechUnavailable, this.voiceMode);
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
        if (answer.speak !== false) this.speak(answer.reply, { confirm: answer.confirm === true });
      }
    } finally {
      this.sendingSession = null;
      this.sendNext();
    }
  }

  speakTeachingResult(id, text, speak = true) {
    if (!text || speak === false || !window.speechSynthesis || this.spokenTeaching.has(id)) return;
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

  stopSpeech(reason = "cancelled") {
    this.finishSpeech(reason, true);
  }

  finishSpeech(reason, cancel = false) {
    if (!this.speech) return;
    const followUp = !cancel && this.pendingConfirm;
    this.pendingConfirm = false;
    window.clearTimeout(this.speechTimer);
    this.speech.onstart = this.speech.onend = this.speech.onerror = null;
    this.speech = null;
    this.speechStarted = false;
    if (cancel) window.speechSynthesis.cancel();
    diag("speech_end", reason);
    this.handlers.speaking?.(false);
    if (this.active) this.handlers.resumeVideo?.();
    this.sendAudioControl("quiet");
    if (this.active && !document.hidden) {
      if (this.micRecoveryPending) {
        this.micRecoveryPending = false;
        this.recoverMic();
      } else if (this.context && (this.context.state === "suspended" || this.context.state === "interrupted")) {
        this.resumeContext();
      }
      if (followUp && !this.pendingTeaching.size) {
        if (this.voiceMode === "live") this.sendAudioControl("talk");
        else this.openCommandWindow();
      }
    }
    this.refreshState();
  }

  speak(text, { confirm = false } = {}) {
    const synth = window.speechSynthesis;
    if (!synth) return;
    this.stopSpeech();
    this.resetClip();
    const line = new SpeechSynthesisUtterance(text);
    this.speech = line;
    this.pendingConfirm = confirm === true;
    this.handlers.speaking?.(true);
    this.refreshState();
    line.lang = "en-US";
    line.rate = 1.05;
    const done = (reason) => {
      if (this.speech !== line) return;
      this.finishSpeech(reason);
      this.nextSpeech();
    };
    line.onstart = () => {
      if (this.speech !== line) return;
      this.speechStarted = true;
      diag("speech_start");
      this.sendAudioControl("speaking");
    };
    line.onend = () => done("ended");
    line.onerror = () => done("error");
    this.speechTimer = window.setTimeout(() => {
      if (this.speech !== line) return;
      this.stopSpeech("timeout");
      this.nextSpeech();
    }, SPEAK_TIMEOUT);
    synth.speak(line);
  }
}
