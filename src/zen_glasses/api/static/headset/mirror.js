import { diag } from "/headset/diag.js";

const PREVIEW_INTERVAL_MS = 66; // ~15 fps binary JPEG fallback when LAN UDP/WebRTC is blocked.
const PREVIEW_MAX_SIDE = 640;
const PREVIEW_QUALITY = 0.6;
const MAX_BUFFERED_BYTES = 128 * 1024;
const MAX_PEERS = 3;
const RTC_MAX_FRAMERATE = 30;
const RTC_MAX_BITRATE = 2_500_000;

export class HeadsetMirror {
  constructor(camera, live) {
    this.camera = camera;
    this.live = live;
    this.peers = new Map();
    this.fallbackViewers = new Set();
    this.canvas = null;
    this.context = null;
    this.previewTimer = null;
    this.previewBusy = false;
    this.previewToken = 0;
  }

  setStream(stream) {
    if (!stream) return;
    const track = stream.getVideoTracks?.()[0];
    if (!track) return;
    for (const peer of this.peers.values()) {
      if (peer.sender && typeof peer.sender.replaceTrack === "function") {
        Promise.resolve(peer.sender.replaceTrack(track)).catch(() => {});
      }
    }
  }

  async handleSignal(message) {
    const viewerId = message?.viewer_id;
    if (typeof viewerId !== "string" || !viewerId) return;
    if (message.action === "request") {
      this.fallbackViewers.delete(viewerId);
      this.syncFallback();
      await this.startPeer(viewerId);
      return;
    }
    if (message.action === "answer") {
      const peer = this.peers.get(viewerId);
      if (!peer || typeof message.sdp !== "string") return;
      try {
        await peer.pc.setRemoteDescription({ type: "answer", sdp: message.sdp });
        peer.remoteSet = true;
        const queued = peer.pendingCandidates.splice(0);
        for (const candidate of queued) {
          if (this.peers.get(viewerId) !== peer) return;
          try {
            await peer.pc.addIceCandidate(candidate);
          } catch {
            // Ignore late or unsupported ICE candidates.
          }
        }
      } catch {
        this.closePeer(viewerId);
      }
      return;
    }
    if (message.action === "candidate") {
      const peer = this.peers.get(viewerId);
      if (!peer || typeof message.candidate !== "string") return;
      const candidate = {
        candidate: message.candidate,
        sdpMid: message.sdp_mid ?? null,
        sdpMLineIndex: message.sdp_mline_index ?? null,
      };
      if (!peer.remoteSet) {
        if (peer.pendingCandidates.length < 64) peer.pendingCandidates.push(candidate);
        return;
      }
      try {
        await peer.pc.addIceCandidate(candidate);
      } catch {
        // Ignore late or unsupported ICE candidates.
      }
      return;
    }
    if (message.action === "fallback") {
      this.closePeer(viewerId);
      this.fallbackViewers.add(viewerId);
      this.syncFallback();
      return;
    }
    if (message.action === "close") {
      this.closePeer(viewerId);
      this.fallbackViewers.delete(viewerId);
      this.syncFallback();
    }
  }

  async startPeer(viewerId) {
    this.closePeer(viewerId);
    const Peer = window.RTCPeerConnection;
    if (typeof Peer !== "function") {
      this.fallbackViewers.add(viewerId);
      this.syncFallback();
      return;
    }
    const { stream } = this.camera;
    const track = stream?.getVideoTracks?.()[0];
    if (!track) return;
    if (this.peers.size >= MAX_PEERS) {
      const oldest = this.peers.keys().next().value;
      if (oldest) this.closePeer(oldest);
    }

    let pc;
    try {
      // Local LAN only: never contact external STUN/TURN servers (privacy-stays-on-laptop).
      pc = new Peer({ iceServers: [] });
    } catch {
      this.fallbackViewers.add(viewerId);
      this.syncFallback();
      return;
    }

    let sender = null;
    try {
      // Video only (sendonly): never opens an audio channel or disturbs iOS TTS/mic routing.
      if (typeof pc.addTransceiver === "function") {
        sender = pc.addTransceiver(track, { direction: "sendonly", streams: [stream] })?.sender ?? null;
      } else if (typeof pc.addTrack === "function") {
        sender = pc.addTrack(track, stream);
      }
    } catch {
      pc.close();
      return;
    }

    if (sender && typeof sender.getParameters === "function" && typeof sender.setParameters === "function") {
      try {
        const params = sender.getParameters() || {};
        const encodings = Array.isArray(params.encodings) && params.encodings.length ? params.encodings : [{}];
        encodings[0] = { ...encodings[0], maxFramerate: RTC_MAX_FRAMERATE, maxBitrate: RTC_MAX_BITRATE };
        params.encodings = encodings;
        await Promise.resolve(sender.setParameters(params)).catch(() => {});
      } catch {
        // Older browsers may reject bitrate/framerate hints; defaults still stream smoothly.
      }
    }

    const peer = { pc, sender, remoteSet: false, pendingCandidates: [] };
    this.peers.set(viewerId, peer);

    pc.onicecandidate = (event) => {
      if (this.peers.get(viewerId) !== peer || !event.candidate?.candidate) return;
      this.live.send({
        type: "rtc",
        action: "candidate",
        viewer_id: viewerId,
        candidate: event.candidate.candidate,
        sdp_mid: event.candidate.sdpMid ?? null,
        sdp_mline_index: event.candidate.sdpMLineIndex ?? null,
      });
    };
    pc.oniceconnectionstatechange = () => {
      if (this.peers.get(viewerId) !== peer) return;
      if (pc.iceConnectionState === "failed") this.closePeer(viewerId);
    };

    try {
      const offer = await pc.createOffer();
      if (this.peers.get(viewerId) !== peer) return;
      await pc.setLocalDescription(offer);
      if (this.peers.get(viewerId) !== peer) return;
      this.live.send({ type: "rtc", action: "offer", viewer_id: viewerId, sdp: offer.sdp });
    } catch {
      this.closePeer(viewerId);
      diag("js_error", "rtc_offer_failed");
    }
  }

  closePeer(viewerId) {
    const peer = this.peers.get(viewerId);
    if (!peer) return;
    this.peers.delete(viewerId);
    peer.pc.onicecandidate = null;
    peer.pc.oniceconnectionstatechange = null;
    try {
      peer.pc.close();
    } catch {
      // Already closed.
    }
  }

  syncFallback() {
    if (this.fallbackViewers.size === 0) {
      this.previewToken += 1;
      this.previewBusy = false;
      window.clearTimeout(this.previewTimer);
      this.previewTimer = null;
      return;
    }
    if (this.previewTimer == null && !this.previewBusy) {
      this.capturePreview();
    }
  }

  schedulePreview(delay = PREVIEW_INTERVAL_MS) {
    if (this.fallbackViewers.size === 0 || this.previewTimer != null) return;
    this.previewTimer = window.setTimeout(() => {
      this.previewTimer = null;
      this.capturePreview();
    }, delay);
  }

  capturePreview() {
    if (this.fallbackViewers.size === 0 || this.previewBusy) return;
    const video = this.camera.videos?.[0];
    if (!video || !this.camera.canSend() || this.camera.speaking || (this.live.bufferedAmount ?? 0) >= MAX_BUFFERED_BYTES) {
      this.schedulePreview();
      return;
    }
    const { videoWidth: width, videoHeight: height } = video;
    if (!width || !height) {
      this.schedulePreview();
      return;
    }
    if (!this.canvas) {
      this.canvas = document.createElement("canvas");
      this.context = this.canvas.getContext("2d");
    }
    if (typeof this.canvas.toBlob !== "function" || !this.context) return;

    const scale = Math.min(1, PREVIEW_MAX_SIDE / Math.max(width, height));
    const targetWidth = Math.max(1, Math.round(width * scale));
    const targetHeight = Math.max(1, Math.round(height * scale));
    if (this.canvas.width !== targetWidth) this.canvas.width = targetWidth;
    if (this.canvas.height !== targetHeight) this.canvas.height = targetHeight;

    try {
      this.context.drawImage(video, 0, 0, targetWidth, targetHeight);
    } catch {
      this.schedulePreview();
      return;
    }

    const token = ++this.previewToken;
    this.previewBusy = true;
    this.canvas.toBlob((blob) => {
      if (token !== this.previewToken) return;
      this.previewBusy = false;
      if (blob && this.fallbackViewers.size > 0 && (this.live.bufferedAmount ?? 0) < MAX_BUFFERED_BYTES) {
        this.live.sendBinary(blob);
      }
      this.schedulePreview();
    }, "image/jpeg", PREVIEW_QUALITY);
  }

  stop() {
    for (const viewerId of [...this.peers.keys()]) this.closePeer(viewerId);
    this.fallbackViewers.clear();
    this.syncFallback();
    if (this.canvas) {
      this.canvas.width = 0;
      this.canvas.height = 0;
    }
  }
}
