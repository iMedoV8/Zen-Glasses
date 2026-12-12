/**
 * @typedef {object} Hello
 * @property {"hello"} type
 * @property {string} device
 * @property {"headset"} mode
 */

/**
 * @typedef {object} Frame
 * @property {"frame"} type
 * @property {number} frame_id
 * @property {number} ts
 * @property {string} jpeg_b64
 */

/**
 * @typedef {object} Tap
 * @property {"tap"} type
 * @property {number} track_id
 */

/**
 * @typedef {object} DetectionItem
 * @property {number} track_id
 * @property {number | null} entity_id
 * @property {string | null} label
 * @property {"item" | "person"} type
 * @property {number} confidence - From 0 to 1.
 * @property {"confirmed" | "unsure" | "unknown" | "everyday"} state - "everyday": found by the pretrained detector, never named.
 * @property {[number, number, number, number]} box - [x1, y1, x2, y2], each from 0 to 1.
 * @property {string | null} [kind] - The detector's word, such as "cup"; null for people.
 */

/**
 * @typedef {object} Detections
 * @property {"detections"} type
 * @property {number} frame_id
 * @property {number} latency_ms
 * @property {DetectionItem[]} items
 */

/**
 * @typedef {object} Trigger
 * @property {number} id
 * @property {string} name
 */

/**
 * @typedef {object} Reminder
 * @property {"reminder"} type
 * @property {number} reminder_id
 * @property {string} text
 * @property {Trigger} trigger
 * @property {boolean} speak
 */

/**
 * @typedef {object} Enrolment
 * @property {"enrolment"} type
 * @property {string} id
 * @property {string} status
 * @property {string} message
 * @property {number} version - Grows with every change; a reconnect replays the newest.
 * @property {number} collected
 * @property {number} wanted
 * @property {number | null} [entity_id] - Set when learned.
 * @property {"too_small"|"blurry"|"same_view"|"lost"|"two_items"|"preparing"|null} [hint] - Why the last picture was skipped.
 * @property {boolean | null} [speak] - False when the laptop speaker speaks instead.
 */

/**
 * @typedef {object} Heartbeat
 * @property {"heartbeat"} type
 * @property {number} t - Server time in milliseconds, sent every second.
 */

/**
 * @typedef {object} Evidence
 * @property {string} snapshot_url
 */

/**
 * @typedef {object} Assistant
 * @property {"assistant"} type
 * @property {string} reply
 * @property {boolean} speak
 * @property {boolean | null} [confirm] - True when Zen is waiting for a yes or no.
 * @property {string | null} [heard] - What the laptop heard, for spoken commands.
 * @property {Evidence[] | null} [evidence]
 * @property {"cloud_language" | "cloud_vision" | null} [source]
 * @property {"pretrained" | null} [trained_by]
 */

/**
 * @typedef {object} Diag
 * @property {"diag"} type
 * @property {string} page - A random id for this page load.
 * @property {number} t - Milliseconds since the page loaded.
 * @property {"page_start" | "page_hidden" | "page_visible" | "socket_open" | "socket_close" | "camera_start" | "camera_ended" | "camera_muted" | "camera_unmuted" | "camera_restart" | "camera_failed" | "video_pause" | "video_stalled" | "video_frozen" | "video_play_failed" | "mic_start" | "mic_ended" | "mic_muted" | "mic_unmuted" | "audio_context" | "speech_start" | "speech_end" | "teaching_status" | "voice_state" | "js_error" | "promise_rejection" | "memory"} event
 * @property {string} detail - Short and safe: never pictures, audio, words or names.
 */

/**
 * @typedef {object} Voice
 * @property {"voice"} type
 * @property {"listening" | "thinking" | "idle" | "restarting" | "unavailable"} state - The laptop voice assistant's state.
 */

/**
 * @typedef {object} AudioHello
 * @property {"hello"} type
 * @property {number} rate - 16000.
 * @property {"pcm16le"} format
 * @property {number} frame_ms - 20.
 */

/**
 * @typedef {object} AudioControl
 * @property {"talk" | "speaking" | "quiet"} type - Tap to talk, or the phone's own speech starting and ending.
 */

/**
 * @typedef {object} Cloud
 * @property {"cloud"} type
 * @property {"sending" | "idle" | "unavailable"} state
 * @property {string | null} [jpeg_b64] - The exact JPEG sent for an ask. Audience only.
 */

/**
 * @typedef {object} LiveError
 * @property {"error"} type
 * @property {"VALIDATION_ERROR" | "NOT_PAIRED" | "FILE_TOO_LARGE" | "UNSUPPORTED_MEDIA" | "MODEL_NOT_READY" | "BUSY"} code
 * @property {string} message
 * @property {number | null} [frame_id] - The picture this answers.
 * @property {number | null} [retry_ms] - When busy: wait this long before the next picture.
 */

/**
 * @typedef {object} FramePreview
 * @property {"frame_preview"} type
 * @property {number} frame_id
 * @property {string} jpeg_b64
 */

/**
 * @typedef {object} Log
 * @property {"log"} type
 * @property {string} ts
 * @property {string} line
 */

/**
 * @typedef {object} ObjectModel
 * @property {string} name
 * @property {"us" | "pretrained"} trained_by
 */

/**
 * @typedef {object} Metrics
 * @property {"metrics"} type
 * @property {number} fps
 * @property {number} latency_ms_p50
 * @property {ObjectModel} object_model
 */

/**
 * @typedef {object} RtcSignal
 * @property {"rtc"} type
 * @property {"request" | "offer" | "answer" | "candidate" | "connected" | "fallback" | "close" | "reset"} action
 * @property {string | null} [viewer_id] - Server-assigned audience viewer identifier.
 * @property {string | null} [sdp] - Local-LAN WebRTC session description.
 * @property {string | null} [candidate] - Local-LAN ICE candidate string.
 * @property {string | null} [sdp_mid]
 * @property {number | null} [sdp_mline_index]
 */

export {};
