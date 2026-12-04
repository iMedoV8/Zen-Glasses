import { request } from "/js/api.js";

/* Talking to Zen (task 404): say "Hey Zen …", or tap the view and speak.
 *
 * The phone listens for speech with a simple loudness check and keeps nothing
 * itself. Each spoken stretch, at most 6 seconds, goes to the laptop as a small
 * WAV clip. The laptop's own speech model checks it for "Hey Zen" and drops
 * anything else (POST /api/assistant/listen; it never uses the cloud for this).
 * After "Hey Zen" alone, or after a tap, the next stretch is a command
 * (POST /api/assistant/voice), handled like typing.
 */

const RATE = 16000; // Whisper's sample rate.
const PRE_ROLL = 0.4; // Seconds kept from before the speech started, so "Hey" is not cut.
const START_AFTER = 0.12; // Seconds of loud sound that count as speech.
const END_AFTER = 0.8; // Seconds of quiet that end a stretch.
const SHORTEST = 0.45; // Shorter stretches are noise.
const LONGEST_WAKE = 6; // The laptop refuses longer wake clips.
const LONGEST_COMMAND = 12;
const AWAKE_TIME = 7000; // After "Hey Zen" or a tap, wait this long for the command.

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
  /** handlers: state(state) with "off" | "listening" | "awake" | "sending" | "speaking",
   *  heard(text), reply(answer), problem(text). */
  constructor(handlers) {
    this.handlers = handlers;
    this.stream = null;
    this.context = null;
    this.state = "off";
    this.awakeUntil = 0;
    this.chunks = [];
    this.preRoll = [];
    this.loudFor = 0;
    this.quietFor = 0;
    this.recording = false;
    this.floor = 0.01;
  }

  /** Call straight from a tap: iPhone Safari allows sound and speech only after one. */
  unlock() {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!this.context && Context) this.context = new Context();
    this.context?.resume().catch(() => {});
    const synth = window.speechSynthesis;
    if (synth && !this.spokeOnce) {
      synth.speak(new SpeechSynthesisUtterance(""));
      this.spokeOnce = true;
    }
  }

  async start() {
    if (this.stream) return true;
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
        video: false,
      });
    } catch {
      this.handlers.problem("Allow the microphone to talk to Zen. Typing on the laptop still works.");
      return false;
    }
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!this.context || this.context.state === "closed") this.context = new Context();
    await this.context.resume().catch(() => {});
    const source = this.context.createMediaStreamSource(this.stream);
    // ScriptProcessor is old but works in every Safari without an extra file.
    this.processor = this.context.createScriptProcessor(4096, 1, 1);
    this.processor.onaudioprocess = (event) => this.hear(event.inputBuffer.getChannelData(0));
    source.connect(this.processor);
    this.processor.connect(this.context.destination);
    this.setState("listening");
    return true;
  }

  stop() {
    this.processor?.disconnect();
    // Kept but paused: iPhone Safari only lets a tap start a new one.
    this.context?.suspend().catch(() => {});
    for (const track of this.stream?.getTracks() ?? []) track.stop();
    window.speechSynthesis?.cancel();
    this.stream = this.processor = null;
    this.recording = false;
    this.chunks = [];
    this.preRoll = [];
    this.setState("off");
  }

  /** Tap to talk (Decision 15): the next stretch of speech is a command. */
  wake() {
    this.unlock();
    if (!this.stream || this.state === "sending" || this.state === "speaking") return;
    this.awakeUntil = performance.now() + AWAKE_TIME;
    this.setState("awake");
  }

  setState(state) {
    if (this.state === state) return;
    this.state = state;
    this.handlers.state(state);
  }

  awake() {
    return performance.now() < this.awakeUntil;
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
    if (this.state === "awake" && !this.recording && !this.awake()) this.setState("listening");
    if (this.state !== "listening" && this.state !== "awake") return; // Never hear our own reply.
    const samples = this.downsample(input);
    const seconds = samples.length / RATE;
    let energy = 0;
    for (const value of samples) energy += value * value;
    const loudness = Math.sqrt(energy / Math.max(1, samples.length));
    const loud = loudness > Math.max(0.02, this.floor * 3);
    if (!this.recording && !loud) this.floor = 0.95 * this.floor + 0.05 * loudness; // Follow the room's noise.

    if (!this.recording) {
      this.preRoll.push(samples);
      while (this.preRoll.length * seconds > PRE_ROLL) this.preRoll.shift();
      this.loudFor = loud ? this.loudFor + seconds : 0;
      if (this.loudFor >= START_AFTER) {
        this.recording = true;
        this.chunks = [...this.preRoll];
        this.preRoll = [];
        this.quietFor = 0;
        this.command = this.state === "awake";
      }
      return;
    }

    this.chunks.push(samples);
    this.quietFor = loud ? 0 : this.quietFor + seconds;
    const length = this.chunks.reduce((total, chunk) => total + chunk.length, 0) / RATE;
    const longest = this.command ? LONGEST_COMMAND : LONGEST_WAKE - 0.2;
    if (this.quietFor >= END_AFTER || length >= longest) this.finish(length);
  }

  finish(length) {
    this.recording = false;
    this.loudFor = 0;
    const chunks = this.chunks;
    this.chunks = [];
    if (length < SHORTEST) return;
    const all = new Float32Array(chunks.reduce((total, chunk) => total + chunk.length, 0));
    let offset = 0;
    for (const chunk of chunks) {
      all.set(chunk, offset);
      offset += chunk.length;
    }
    this.send(wav(all), this.command);
  }

  async send(clip, command) {
    this.setState("sending");
    const form = new FormData();
    form.append("audio", clip, "speech.wav");
    let answer = null;
    try {
      const response = await request(command ? "/api/assistant/voice" : "/api/assistant/listen", {
        method: "POST",
        form,
      });
      answer = await response.json();
    } catch (error) {
      if (command) this.handlers.problem(error.message || "Zen could not hear that.");
    }
    if (!this.stream) return;

    if (answer && !command && answer.wake === false) return this.setState("listening");
    if (answer && answer.heard) this.handlers.heard(answer.heard);
    if (answer && !command && answer.wake === true && !answer.reply) {
      this.awakeUntil = performance.now() + AWAKE_TIME; // "Hey Zen" alone: now say the command.
      return this.setState("awake");
    }
    if (answer && answer.reply) {
      this.handlers.reply(answer);
      if (answer.speak !== false) return this.speak(answer.reply);
    }
    this.setState("listening");
  }

  speak(text) {
    const synth = window.speechSynthesis;
    if (!synth || !text) return this.setState("listening");
    this.setState("speaking");
    synth.cancel();
    const line = new SpeechSynthesisUtterance(text);
    line.lang = "en-US";
    line.rate = 1.05;
    const done = () => {
      if (this.stream) this.setState("listening");
    };
    line.onend = done;
    line.onerror = done;
    synth.speak(line);
  }
}
