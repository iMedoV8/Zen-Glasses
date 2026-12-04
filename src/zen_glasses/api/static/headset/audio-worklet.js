const RATE = 16000;
const FRAME_BYTES = 320 * 2;

class ZenAudioProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    // A short moving average followed by a weighted box average reduces aliasing.
    this.history = new Float32Array(Math.ceil(sampleRate / RATE));
    this.historyIndex = 0;
    this.sum = 0;
    // Count time in whole units so the fractional phase survives each input block.
    this.remaining = sampleRate;
    this.weightedSum = 0;
    this.frame = new DataView(new ArrayBuffer(FRAME_BYTES));
    this.offset = 0;
  }

  process(inputs) {
    const input = inputs[0]?.[0];
    if (!input) return true;
    for (const sample of input) {
      this.sum += sample - this.history[this.historyIndex];
      this.history[this.historyIndex] = sample;
      this.historyIndex = (this.historyIndex + 1) % this.history.length;
      const filtered = this.sum / this.history.length;
      let duration = RATE;
      while (duration >= this.remaining) {
        this.weightedSum += filtered * this.remaining;
        this.writeSample(this.weightedSum / sampleRate);
        duration -= this.remaining;
        this.remaining = sampleRate;
        this.weightedSum = 0;
      }
      this.weightedSum += filtered * duration;
      this.remaining -= duration;
    }
    // The output stays silent. The destination only keeps the processor running.
    return true;
  }

  writeSample(sample) {
    const clamped = Math.max(-1, Math.min(1, sample));
    const pcm = Math.round(clamped * (clamped < 0 ? 32768 : 32767));
    this.frame.setInt16(this.offset, pcm, true);
    this.offset += 2;
    if (this.offset === FRAME_BYTES) {
      const { buffer } = this.frame;
      this.port.postMessage(buffer, [buffer]);
      this.frame = new DataView(new ArrayBuffer(FRAME_BYTES));
      this.offset = 0;
    }
  }
}

registerProcessor("zen-audio", ZenAudioProcessor);
