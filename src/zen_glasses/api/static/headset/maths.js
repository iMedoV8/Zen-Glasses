/* Hand checks for T010
 * eyeLayout(852, 60) gives spacing 348, width 323.76, centres 252 and 600.
 * eyeLayout(852, 54) gives spacing 313, centres 269.5 and 582.5.
 * eyeLayout(852, 70) gives spacing 406, centres 223 and 629.
 * nextDelay(1000, 1100) is 150, and nextDelay(1000, 1300) is 0.
 * Give pickCards a named confirmed item, an unnamed confirmed item, an unknown
 * item, a confirmed person and two unsure items. Only the named confirmed item
 * and the unsure item whose box centre is nearer the dot should come back.
 * With const edge = new OneEuro(1, 0), edge.filter(0, 0) is 0 and
 * edge.filter(1, 250) is about 0.611. A fresh filter given the same value
 * at both times returns that value both times.
 */

export function eyeLayout(screenWidth, mm) {
  const spacing = Math.round(screenWidth * mm / 147);
  const width = 0.95 * Math.min(spacing, screenWidth * 0.4);
  return { spacing, width, centres: [(screenWidth - spacing) / 2, (screenWidth + spacing) / 2] };
}

export function nextDelay(lastSend, now) {
  return Math.max(0, 250 - (now - lastSend));
}

export function pickCards(items, aspect = 1) {
  const picked = [];
  let nearest = null;
  let nearestDistance = Infinity;
  for (const item of items) {
    if (item.type !== "item") continue;
    if (item.state === "confirmed" && item.label?.trim()) picked.push(item);
    if (item.state !== "unsure") continue;

    const [left, top, right, bottom] = item.box;
    const dx = ((left + right) / 2 - 0.5) * aspect;
    const dy = (top + bottom) / 2 - 0.5;
    const distance = dx * dx + dy * dy;
    if (distance < nearestDistance) {
      nearest = item;
      nearestDistance = distance;
    }
  }
  if (nearest) picked.push(nearest);
  return picked;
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
