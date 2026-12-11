/* Hand checks for T010
 * eyeLayout(852, 60) gives spacing 348, width 323.76, centres 252 and 600.
 * eyeLayout(852, 54) gives spacing 313, centres 269.5 and 582.5.
 * eyeLayout(852, 70) gives spacing 406, centres 223 and 629.
 * nextDelay(1000, 1050) is 75, and nextDelay(1000, 1200) is 0.
 * Give pickCards a named confirmed item, an unnamed confirmed item, an unknown
 * item, an unknown person, two unsure items and eight everyday items. Back come
 * the named item, the unsure item nearer the dot, the unknown person and the six
 * everyday items nearest the dot, in that order (Decision 22).
 * With const edge = new OneEuro(1, 0), edge.filter(0, 0) is 0 and
 * edge.filter(1, 250) is about 0.611. A fresh filter given the same value
 * at both times returns that value both times.
 */

export function eyeLayout(screenWidth, mm) {
  const spacing = Math.round(screenWidth * mm / 147);
  const width = 0.95 * Math.min(spacing, screenWidth * 0.4);
  return { spacing, width, centres: [(screenWidth - spacing) / 2, (screenWidth + spacing) / 2] };
}

export const DEFAULT_FRAME_INTERVAL_MS = 125;

export function nextDelay(lastSend, now, intervalMs = DEFAULT_FRAME_INTERVAL_MS) {
  return Math.max(0, intervalMs - (now - lastSend));
}

export const MAX_EVERYDAY = 6;
export const MAX_STRANGERS = 3;

/* The helmet look (Decision 22) has four kinds of card:
 * "mine"     a named item or person the wearer taught: pink outline, name and score;
 * "unsure"   a taught kind below the cutoff: amber dashed lines, never a name;
 * "everyday" an everyday object the pretrained detector found: corner brackets and its kind;
 * "stranger" a face never named: "unknown person", no score, nothing saved.
 */
export function cardLook(item) {
  if (item.state === "confirmed" && item.label?.trim()) return "mine";
  if (item.type === "person") return item.state === "unknown" ? "stranger" : null;
  if (item.state === "unsure") return "unsure";
  if (item.state === "everyday" && item.kind?.trim()) return "everyday";
  return null;
}

function distanceToDot(item, aspect) {
  const [left, top, right, bottom] = item.box;
  const dx = ((left + right) / 2 - 0.5) * aspect;
  const dy = (top + bottom) / 2 - 0.5;
  return dx * dx + dy * dy;
}

export function pickCards(items, aspect = 1) {
  const byLook = { mine: [], unsure: [], everyday: [], stranger: [] };
  for (const item of items) {
    const look = cardLook(item);
    if (look) byLook[look].push(item);
  }
  const nearest = (list, count) =>
    list
      .map((item) => [distanceToDot(item, aspect), item])
      .sort((a, b) => a[0] - b[0])
      .slice(0, count)
      .map(([, item]) => item);
  // Only the "not sure" box nearest the dot shows, so a guess never crowds the view.
  return [
    ...byLook.mine,
    ...nearest(byLook.unsure, 1),
    ...nearest(byLook.stranger, MAX_STRANGERS),
    ...nearest(byLook.everyday, MAX_EVERYDAY),
  ];
}

function weight(cutoff, seconds) {
  return 1 / (1 + 1 / (2 * Math.PI * cutoff * seconds));
}

export class OneEuro {
  constructor(minCutoff = 1, beta = 0.5, speedCutoff = 1) {
    this.minCutoff = minCutoff;
    this.beta = beta;
    this.speedCutoff = speedCutoff;
    this.value = null;
    this.speed = 0;
  }

  filter(value, now) {
    if (this.value === null) {
      this.value = this.lastInput = value;
      this.lastTime = now;
      return value;
    }
    const seconds = (now - this.lastTime) / 1000;
    if (seconds <= 0) return this.value;

    const speed = (value - this.lastInput) / seconds;
    this.speed += weight(this.speedCutoff, seconds) * (speed - this.speed);
    const cutoff = this.minCutoff + this.beta * Math.abs(this.speed);
    this.value += weight(cutoff, seconds) * (value - this.value);
    this.lastInput = value;
    this.lastTime = now;
    return this.value;
  }
}
