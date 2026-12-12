import { BrainError, goToPair, liveUrl, request } from "/js/api.js";

const OPEN_LIMIT = 3000;
const SILENCE_LIMIT = 6000;
const RETRY_DELAY = 1000;
const EXPLAIN_AFTER = 5000;

/** Keep one live connection open, and ignore everything from older ones.
 *
 * handlers.opened() and handlers.closed() follow the connection.
 * handlers.message(message) gets each message.
 * handlers.changed(state, reason) gets "connecting", "reconnecting" or "open".
 * The reason is empty until the connection has been missing for 5 seconds.
 */
export class LiveConnection {
  constructor(path, handlers) {
    this.path = path;
    this.handlers = handlers;
    this.socket = null;
    this.generation = 0;
    this.isOpen = false;
    this.wasOpen = false;
    this.stopped = true;
    this.outage = 0;
    this.explain = false;
    this.brainAnswered = false;
    this.checking = false;
    this.visibilityChanged = () => this.watchSilence();
  }

  start() {
    this.stop();
    this.stopped = false;
    this.wasOpen = false;
    document.addEventListener("visibilitychange", this.visibilityChanged);
    this.beginOutage();
    this.connect();
  }

  stop() {
    this.stopped = true;
    document.removeEventListener("visibilitychange", this.visibilityChanged);
    window.clearTimeout(this.retryTimer);
    this.endOutage();
    this.dropSocket();
  }

  get bufferedAmount() {
    return this.socket?.bufferedAmount ?? 0;
  }

  /** Send one message, or return false if the connection is not open. */
  send(message) {
    if (!this.isOpen) return false;
    if (this.socket.readyState !== WebSocket.OPEN) {
      this.lost(this.generation); // Its close event can come much later.
      return false;
    }
    this.socket.send(JSON.stringify(message));
    return true;
  }

  /** Send one binary payload (such as a JPEG preview), or return false if not open. */
  sendBinary(data) {
    if (!this.isOpen) return false;
    if (this.socket.readyState !== WebSocket.OPEN) {
      this.lost(this.generation);
      return false;
    }
    this.socket.send(data);
    return true;
  }

  watchSilence() {
    window.clearTimeout(this.silenceTimer);
    if (!this.isOpen || document.hidden) return;
    const { generation } = this;
    this.silenceTimer = window.setTimeout(() => {
      if (!document.hidden) this.lost(generation);
    }, SILENCE_LIMIT);
  }

  connect() {
    let socket;
    try {
      socket = new WebSocket(liveUrl(this.path));
    } catch (error) {
      if (error instanceof BrainError && error.status === 401) {
        goToPair();
        return;
      }
      throw error;
    }
    this.socket = socket;
    const { generation } = this;
    this.openTimer = window.setTimeout(() => this.lost(generation), OPEN_LIMIT);

    socket.addEventListener("open", () => {
      if (generation !== this.generation) return;
      window.clearTimeout(this.openTimer);
      this.isOpen = true;
      this.wasOpen = true;
      this.endOutage();
      this.watchSilence();
      this.showState();
      this.handlers.opened();
    });
    socket.addEventListener("message", (event) => {
      if (generation !== this.generation) return;
      this.watchSilence();
      if (typeof event.data !== "string") {
        this.handlers.binary?.(event.data);
        return;
      }
      let message;
      try {
        message = JSON.parse(event.data);
      } catch {
        return;
      }
      this.handlers.message(message);
    });
    socket.addEventListener("close", () => this.lost(generation));
  }

  lost(generation) {
    if (generation !== this.generation) return;
    const { isOpen } = this;
    this.dropSocket();
    if (isOpen) {
      this.beginOutage();
      this.handlers.closed();
    } else {
      this.checkBrain();
    }
    if (!this.stopped) this.retryTimer = window.setTimeout(() => this.connect(), RETRY_DELAY);
  }

  dropSocket() {
    const { socket } = this;
    this.generation += 1; // Later events from the old connection are ignored.
    this.socket = null;
    this.isOpen = false;
    window.clearTimeout(this.openTimer);
    window.clearTimeout(this.silenceTimer);
    if (socket) socket.close();
  }

  beginOutage() {
    this.endOutage();
    this.explainTimer = window.setTimeout(() => {
      this.explain = true;
      this.showState();
    }, EXPLAIN_AFTER);
    this.showState();
  }

  endOutage() {
    window.clearTimeout(this.explainTimer);
    this.outage += 1; // A late answer from checkBrain() cannot change the next outage.
    this.explain = false;
    this.brainAnswered = false;
  }

  /** Browsers hide why a connection was refused, so ask the brain. A 401 opens /pair. */
  async checkBrain() {
    if (this.checking || this.stopped) return;
    this.checking = true;
    const { outage } = this;
    let answered = false;
    try {
      await request("/api/models");
      answered = true;
    } catch (error) {
      answered = error instanceof BrainError && error.status !== 0;
    } finally {
      this.checking = false;
    }
    if (outage !== this.outage || answered === this.brainAnswered) return;
    this.brainAnswered = answered;
    this.showState();
  }

  showState() {
    if (this.isOpen) {
      this.handlers.changed("open", "");
      return;
    }
    let reason = "";
    if (this.explain) {
      reason = this.brainAnswered ? "Another headset may be connected." : "Lost the laptop. Check Wi-Fi.";
    }
    this.handlers.changed(this.wasOpen ? "reconnecting" : "connecting", reason);
  }
}
