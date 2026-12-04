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
 * @property {Evidence[] | null} [evidence]
 * @property {"cloud_language" | "cloud_vision" | null} [source]
 * @property {"pretrained" | null} [trained_by]
 */

/**
 * @typedef {object} Cloud
 * @property {"cloud"} type
 * @property {"sending" | "idle" | "unavailable"} state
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

export {};
