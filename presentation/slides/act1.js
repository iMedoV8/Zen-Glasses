/* Act 1: why and how we trained. Slides: title, features, data, learn, ladder (the three rung slides are in rungs.js).
   Every number comes from window.ZEN_NUMBERS (made by tools/export_numbers.py from results/*.csv)
   and window.ZEN_FINGERPRINTS (tools/export_fingerprints.py). A rung with no score reads "training now"; nothing is guessed. */
(() => {
'use strict';
const {def} = ZEN;
const N = window.ZEN_NUMBERS || null;
const FP = window.ZEN_FINGERPRINTS || null;

/* ---------- shared drawing: glass bottles ---------- */
const BOTTLE = 'M-40 0Q-56 0-56-20V-205Q-56-242-26-262L-18-268V-298L-22-302V-320Q-22-330-12-330H12Q22-330 22-320V-302L18-298V-268L26-262Q56-242 56-205V-20Q56 0 40 0Z';
ZEN.defs = p => `<defs>
  <linearGradient id="${p}glass" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity=".34"/><stop offset=".45" stop-color="#fff" stop-opacity=".06"/><stop offset="1" stop-color="#fff" stop-opacity=".2"/></linearGradient>
  <linearGradient id="${p}water" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#dff2ff" stop-opacity=".45"/><stop offset="1" stop-color="#8cc4ee" stop-opacity=".28"/></linearGradient>
  <linearGradient id="${p}sweep" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".2"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <clipPath id="${p}clip"><path d="${BOTTLE}"/></clipPath>
  <filter id="${p}soft" x="-50%" y="-200%" width="200%" height="500%"><feGaussianBlur stdDeviation="7"/></filter></defs>`;
ZEN.bottles = (p, xs, base, scale = 1) => {
  let wires = '';
  for (let y = -22; y > -330; y -= 17) wires += `<path d="M-62 ${y}Q0 ${y + 7} 62 ${y}"/>`;
  return xs.map((x, i) => `<g transform="translate(${x} ${base}) scale(${scale})"><ellipse class="shadow" style="filter:url(#${p}soft)" cx="0" cy="4" rx="66" ry="10"/>
    <g class="btl"><path class="body" style="fill:url(#${p}glass)" d="${BOTTLE}"/>
    <g clip-path="url(#${p}clip)"><rect class="liq" style="fill:url(#${p}water)" x="-62" y="-148" width="124" height="150"/><rect class="liq-top" x="-62" y="-150" width="124" height="3"/></g>
    <rect class="band" x="-56" y="-175" width="112" height="62"/>
    <rect class="spec" x="-43" y="-236" width="9" height="206" rx="4.5"/><rect class="spec2" x="33" y="-218" width="4" height="160" rx="2"/>
    <g class="wire" data-i="${i}" clip-path="url(#${p}clip)">${wires}</g></g></g>`).join('');
};
const bracket = (x0, y0, x1, y1, a = 22) => `M${x0} ${y0 + a}V${y0}H${x0 + a}M${x1 - a} ${y0}H${x1}V${y0 + a}M${x1} ${y1 - a}V${y1}H${x1 - a}M${x0 + a} ${y1}H${x0}V${y1 - a}`;
ZEN.bracket = bracket;

/* ---------- numbers helpers ---------- */
const RUNG_TEXT = [
  ['ResNet-18 from scratch', 'trained by us'],
  ['Frozen DINOv3, nearest match', 'pretrained'],
  ['Frozen + logistic regression', 'pretrained + probe trained by us'],
  ['Fine-tune the last 2 blocks', 'trained by us'],
  ['Train on the hardest lookalikes', 'trained by us'],
  ['Best of five losses', 'trained by us'],
  ['Fine-tuning style + blend', 'trained by us'],
  ['Head-camera augmentation', 'trained by us'],
  ['Second stage on CORe50', 'trained by us']
];
const score = (rung, test, metric = 'recall_at_1') => {
  const r = N && N.rungs && N.rungs[String(rung)];
  return r && r.scores && r.scores[test] && r.scores[test][metric] || null;
};
const findTest = (rung, re, metric = 'recall_at_1', not = null) => {
  const r = N && N.rungs && N.rungs[String(rung)];
  if (!r || !r.scores) return null;
  const k = Object.keys(r.scores).sort().find(x => re.test(x) && !(not && not.test(x)) && r.scores[x][metric]);
  return k ? Object.assign({test: k}, r.scores[k][metric]) : null;
};
ZEN.score = score; ZEN.findTest = findTest; ZEN.RUNG_TEXT = RUNG_TEXT;
const isUs = by => /us/.test(by || '') && !/^pretrained$/.test(by || '');
const trainedBy = n => RUNG_TEXT[n][1];  /* the plain label for each rung, as in docs/README.md */

/* ---------- a headset view: a real photo with an SVG layer on top, in the photo's own pixels ---------- */
ZEN.photoView = (src, w, h, overlay, style, label = 'Headset view', cls = '') => `<div class="view glass ${cls}" style="${style}"><div class="ph" style="background-image:url(${src})"></div>
  <svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${overlay}</svg><span class="lbl">${label}</span></div>`;

/* =====================================================================
   1 · Title: the phone and the VR box assemble into the glasses
   ===================================================================== */
def('title', {
  dim: .25,
  html: () => `
    <div class="depth"><svg viewBox="0 0 1600 900" aria-hidden="true">
      <defs><linearGradient id="t2screen" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffd9ec"/><stop offset=".5" stop-color="#ff5ca8"/><stop offset="1" stop-color="#7a5cff"/></linearGradient>
        <radialGradient id="t2lens"><stop offset="0" stop-color="#fff" stop-opacity=".95"/><stop offset=".55" stop-color="#ffd9ec" stop-opacity=".35"/><stop offset="1" stop-color="#ff5ca8" stop-opacity="0"/></radialGradient>
        <clipPath id="t2slot"><rect x="566" y="120" width="468" height="300"/></clipPath></defs>
      <g class="strap"><path d="M566 290C500 292 470 330 452 380" fill="none" stroke="#ffffff8c" stroke-width="10" stroke-linecap="round"/><path d="M1034 290C1100 292 1130 330 1148 380" fill="none" stroke="#ffffff8c" stroke-width="10" stroke-linecap="round"/></g>
      <g clip-path="url(#t2slot)"><g class="phone"><rect x="590" y="176" width="420" height="206" rx="30" fill="#14131a" stroke="#ffffffb3" stroke-width="3"/>
        <rect class="screen" x="604" y="190" width="392" height="178" rx="20" fill="url(#t2screen)" opacity=".9"/></g></g>
      <rect class="box" x="560" y="170" width="480" height="230" rx="92" fill="#ffffff14" stroke="#fff" stroke-width="3"/>
      <path class="nose" d="M748 400Q800 330 852 400" fill="none" stroke="#fff" stroke-width="3"/>
      <circle class="lensL" cx="702" cy="282" r="62" fill="#00000059" stroke="#fff" stroke-width="3"/>
      <circle class="lensR" cx="898" cy="282" r="62" fill="#00000059" stroke="#fff" stroke-width="3"/>
      <circle class="glowL" cx="702" cy="282" r="62" fill="url(#t2lens)"/><circle class="glowR" cx="898" cy="282" r="62" fill="url(#t2lens)"/>
      <path class="lockbk" d="${bracket(520, 136, 1080, 434, 30)}"/>
    </svg></div>
    <div class="title" style="top:500px"><h1>Zen Glasses</h1><p>Glasses that remember what you see, and know <span class="pinkt">your</span> things.</p>
      <div class="meta">CS366 · Introduction to Artificial Intelligence · December 2026</div></div>`,
  init(h){ ['.box', '.nose', '.lensL', '.lensR'].forEach(s => { const e = h.q(s), L = e.getTotalLength(); e.style.strokeDasharray = `${L} ${L}`; e.dataset.len = L; }); },
  build(t, h){
    /* the 3-D headset (three/headset.js) reads these; the drawing below is the no-WebGL fallback */
    h.g = {on: 0, strap: 0, phone: 0, glow: 0};
    t.set(h.g, {on: 0, strap: 0, phone: 0, glow: 0}, 0)
     .to(h.g, {on: 1, duration: 1.9, ease: 'power3.out'}, .1)
     .to(h.g, {strap: 1, duration: 1.3, ease: 'power2.inOut'}, .55)
     .to(h.g, {phone: 1, duration: 1.7, ease: 'power2.inOut'}, .9)
     .to(h.g, {glow: 1, duration: 1.2, ease: 'power2.out'}, 2.45);
    const draw = (s, at, d = 1.1) => { const e = h.q(s); t.fromTo(e, {strokeDashoffset: +e.dataset.len}, {strokeDashoffset: 0, duration: d, ease: 'power2.inOut'}, at); };
    t.set([h.q('.glowL'), h.q('.glowR'), h.q('.lockbk')], {opacity: 0}, 0).set(h.q('.title'), {opacity: 0}, 0);
    draw('.box', .1, 1.3); draw('.lensL', .6); draw('.lensR', .7); draw('.nose', .8, .8);
    t.fromTo(h.q('.strap'), {opacity: 0, scale: .8, transformOrigin: '50% 30%'}, {opacity: 1, scale: 1, duration: 1}, .9)
     .fromTo(h.q('.phone'), {y: -330}, {y: 0, duration: 1.1, ease: 'back.out(1.1)'}, 1.1)
     .call(() => h.sound('lock'), null, 2)
     .fromTo([h.q('.glowL'), h.q('.glowR')], {opacity: 0, scale: .3, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .9, stagger: .08}, 2.05)
     .fromTo(h.q('.lockbk'), {opacity: 0, scale: 1.15, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .8}, 2.3)
     .fromTo(h.q('.title'), {opacity: 0, y: 30, filter: 'blur(14px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: 1.2}, 2.5)
     .fromTo(h.q('.title h1'), {letterSpacing: '0em'}, {letterSpacing: '-0.045em', duration: 1.6}, 2.5);
  }
});

/* =====================================================================
   2 · What it does: the features in one ring; ours light up pink
   ===================================================================== */
const FEATS = [
  ['Which one is mine?', 'our trained model', 1],
  ['Where did I leave it?', 'our model + sightings log', 1],
  ['Teach a new item', 'our model, no retraining', 1],
  ['Item reminders', 'our model + saved reminders', 1],
  ['Video search', 'our model on the video', 1],
  ['Did I do it today?', 'a simple rule', 0],
  ['Forget', 'the memory database', 0],
  ['Ask about what I see', 'cloud vision model', 0],
  ['Voice assistant', 'cloud speech + rules', 0],
  ['People', 'ready-made face models', 0]
];
def('features', {
  dim: .5,
  html: () => `
    <div class="tilt"><div class="cap glass">
      <h2>What it does</h2>
      <p>Ten things the glasses do. The pink ones run on the model we trained.</p>
      <div class="tag sure"><i></i>Pink: our trained model</div>
      <div class="tag"><i></i>White: ready-made models, the cloud on request, or simple rules</div>
    </div></div>
    <div class="depth"><svg viewBox="0 0 1600 900" aria-hidden="true"><ellipse class="orbit" cx="1060" cy="470" rx="390" ry="300" fill="none" stroke="#ffffff2e" stroke-width="1.5" stroke-dasharray="4 10"/></svg>
      <div class="ring"><div class="lens glass">Zen<br>Glasses</div>
      ${FEATS.map(([n, w, us], i) => { const a = -Math.PI / 2 + i / FEATS.length * Math.PI * 2, x = Math.cos(a) * 390, y = Math.sin(a) * 300;
        return `<div class="feat" data-us="${us}" style="left:${x.toFixed(0)}px;top:${y.toFixed(0)}px"><b>${n}</b><span class="who">${w}</span></div>`; }).join('')}
      </div></div>`,
  build(t, h){
    const feats = h.qa('.feat');
    t.call(() => { feats.forEach(f => f.classList.remove('us')); h.ro([['features', String(FEATS.length)], ['ours', String(FEATS.filter(f => f[2]).length), 'hot'], ['cloud', 'on request'], ['faces', 'ready-made']]); }, null, 0);
    h.capIn(t, h.q('.cap'));
    t.fromTo(h.q('.lens'), {opacity: 0, scale: .6}, {opacity: 1, scale: 1, duration: 1.2}, .2)
     .fromTo(h.q('.orbit'), {opacity: 0, rotation: -40, transformOrigin: '1060px 470px'}, {opacity: 1, rotation: 0, duration: 1.6}, .3)
     .fromTo(feats, {opacity: 0, scale: .6}, {opacity: 1, scale: 1, duration: .7, stagger: .09, ease: 'back.out(1.8)'}, .6);
    h.roShow(t, 1);
    h.beat(t, 1.9);
    feats.forEach((f, i) => {
      if (f.dataset.us !== '1') { t.to(f, {opacity: .55, duration: .5}, 2); return; }
      const at = 2 + i * .2;
      t.call(() => { f.classList.toggle('us', t.time() >= at); h.sound('tick'); }, null, at)
       .fromTo(f.querySelector('b'), {scale: 1}, {scale: 1.08, duration: .22, ease: 'power2.out', yoyo: true, repeat: 1}, at);
    });
  }
});

/* =====================================================================
   3 · Data: four sources flow into three splits; nothing crosses
   ===================================================================== */
const SRC = [
  ['Stanford Online Products', '120,053 pictures of 22,634 products. Learn "same item" vs "lookalike".'],
  ['CORe50', '50 objects, 5 lookalikes per kind, filmed in 11 sessions.'],
  ['PODS', '100 household objects; 70 are kept for the final test.'],
  ['Room photos', 'Hypersim and ARKitScenes rooms: new backgrounds for rung 7.']
];
const SPL = [['train', 'Training', 'Learn from these'], ['check', 'Validation', 'Every choice is made here'], ['test', 'Test', 'Used once, at the end']];
const SRC_Y = [118, 300, 482, 664], SPL_Y = [150, 360, 570];
const FLOWS = [[0, 0], [0, 1], [0, 2], [1, 0], [1, 1], [1, 2], [2, 2], [3, 0]];
const SPL_COL = ['#ffffff', '#9fdcff', '#ffcf5c'];
/* each route runs like a metro line: out of the source card, along to its split's own lane, down or up the lane,
   and into its own spot on the split card, with rounded corners. One lane per split keeps the lines from tangling. */
const LANE = [1158, 1118, 1078];
function route([s, d]){
  const x0 = 1020, y0 = SRC_Y[s] + 75, xl = LANE[d], x1 = 1200, y1 = SPL_Y[d] + 52 + s * 26, r = Math.min(14, Math.abs(y1 - y0) / 2);
  const pts = [[x0, y0]];
  if (r < 1) pts.push([x1, y1]);
  else {
    const sg = Math.sign(y1 - y0), arc = (cx, cy, a0, a1) => { for (let k = 0; k <= 8; k++) { const a = a0 + (a1 - a0) * k / 8; pts.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); } };
    arc(xl - r, y0 + sg * r, -sg * Math.PI / 2, 0);
    arc(xl + r, y1 - sg * r, Math.PI, sg > 0 ? Math.PI / 2 : Math.PI * 1.5);
    pts.push([x1, y1]);
  }
  const len = [0]; for (let k = 1; k < pts.length; k++) len.push(len[k - 1] + Math.hypot(pts[k][0] - pts[k - 1][0], pts[k][1] - pts[k - 1][1]));
  return {pts, len, L: len[len.length - 1]};
}
/* the point a fraction u along a route */
const bez = (R, u) => {
  const want = Math.max(0, Math.min(1, u)) * R.L; let k = 1; while (k < R.len.length - 1 && R.len[k] < want) k++;
  const a = R.pts[k - 1], b = R.pts[k], f = (want - R.len[k - 1]) / (R.len[k] - R.len[k - 1] || 1);
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f];
};
const ROUTES = FLOWS.map(route);
/* the routes draw on one after another while h.flow.a runs 0 to 1; route fi is complete at DONE(fi) */
const LAG = .075, SPAN = .42, DONE = fi => Math.min(1, fi * LAG + SPAN);
const reveal = (a, fi) => Math.max(0, Math.min(1, (a - fi * LAG) / SPAN));
def('data', {
  dim: .55,
  html: () => `
    <div class="tilt"><div class="cap glass">
      <h2>The data</h2>
      <p>Public datasets only. Split by product (SOP), object (PODS) or session (CORe50), so no picture is in two splits.</p>
      <div class="tag sure"><i></i>A test proves no product, object, picture or session is in two splits</div>
      <div class="note">Choices use validation data only. Each test set is touched once.</div>
    </div></div>
    <div class="depth"><canvas class="fx" width="1600" height="900"></canvas>
      ${SRC.map(([b, s], i) => `<div class="src glass" style="top:${SRC_Y[i]}px"><b>${b}</b><span>${s}</span><i class="port"></i></div>`).join('')}
      ${SPL.map(([k, b, s], i) => `<div class="split glass ${k}" style="top:${SPL_Y[i]}px"><b>${b}</b><span>${s}</span><div class="chips">${'<i></i>'.repeat(14)}</div><i class="ping"></i></div>`).join('')}
    </div>`,
  init(h){ h.ctx = h.q('canvas').getContext('2d'); h.flow = {a: 0}; },
  build(t, h){
    t.set(h.flow, {a: 0}, 0).call(() => h.ro([['split by', 'product · object · session'], ['overlap', 'tested', 'hot'], ['choices', 'validation only'], ['test sets', 'used once']]), null, 0);
    h.capIn(t, h.q('.cap'));
    t.fromTo(h.qa('.src'), {opacity: 0, y: 26, scale: .96}, {opacity: 1, y: 0, scale: 1, duration: .95, stagger: .1}, .3)
     .fromTo(h.qa('.split'), {opacity: 0, y: 26, scale: .96}, {opacity: 1, y: 0, scale: 1, duration: .95, stagger: .1}, .55)
     .fromTo(h.qa('.port'), {opacity: 0, scale: 0}, {opacity: 1, scale: 1, duration: .4, stagger: .05, ease: 'back.out(2.5)'}, 1);
    h.roShow(t, .9);
    h.beat(t, 1.6);
    /* the routes draw on in order; when the first route reaches a split, the split lights up and its tiles fill */
    const T0 = 1.62, DUR = 2.4;
    t.to(h.flow, {a: 1, duration: DUR, ease: 'none'}, T0);
    SPL.forEach((_, d) => {
      const first = Math.min(...FLOWS.map((f, fi) => f[1] === d ? DONE(fi) : 9)), at = T0 + first * DUR, card = h.qa('.split')[d];
      t.fromTo(card.querySelector('.ping'), {opacity: 1}, {opacity: 0, duration: 1.1, ease: 'power2.out'}, at)
       .fromTo(card, {scale: 1}, {scale: 1.025, duration: .2, ease: 'power2.out', yoyo: true, repeat: 1}, at)
       .fromTo(card.querySelectorAll('.chips i'), {opacity: 0, scale: 0}, {opacity: 1, scale: 1, duration: .3, stagger: .045, ease: 'back.out(2)'}, at + .05);
    });
  },
  draw(h, now){
    const c = h.ctx, a = h.flow.a; c.clearRect(0, 0, 1600, 900);
    if (a <= .001) return;
    const tt = (h.reduce ? 0 : now) / 1000;
    c.lineCap = 'round'; c.lineJoin = 'round';
    FLOWS.forEach((f, fi) => {
      const r = reveal(a, fi); if (r <= 0) return;
      const P = ROUTES[fi], col = SPL_COL[f[1]], want = r * P.L;
      c.beginPath(); c.moveTo(P.pts[0][0], P.pts[0][1]);
      for (let k = 1; k < P.pts.length && P.len[k - 1] < want; k++) { const [x, y] = P.len[k] <= want ? P.pts[k] : bez(P, r); c.lineTo(x, y); }
      /* a soft ribbon under a fine core line */
      c.strokeStyle = col; c.globalAlpha = .09; c.lineWidth = 7; c.stroke();
      c.globalAlpha = .5; c.lineWidth = 1.4; c.stroke();
      if (r < 1) {
        /* the bright head while the route is drawing */
        const [x, y] = bez(P, r); c.globalAlpha = 1; c.fillStyle = col; c.shadowColor = col; c.shadowBlur = 14;
        c.beginPath(); c.arc(x, y, 4.5, 0, 7); c.fill(); c.shadowBlur = 0;
        return;
      }
      /* once drawn, pictures keep flowing along it, each with a short fading tail */
      for (let k = 0; k < 3; k++) {
        const u = (tt * .3 + k / 3 + fi * .17) % 1, fade = Math.sin(u * Math.PI);
        for (let j = 0; j < 5; j++) {
          const uu = u - j * .012; if (uu < 0) break;
          const [x, y] = bez(P, uu); c.globalAlpha = fade * (1 - j / 5) * .9; c.fillStyle = col;
          c.beginPath(); c.arc(x, y, 3.4 - j * .45, 0, 7); c.fill();
        }
      }
    });
    c.globalAlpha = 1;
  }
});

/* =====================================================================
   4 · Watch it learn: real fingerprints in 3-D, from pretrained to ours
   ===================================================================== */
const DOTS = ['#ff5ca8', '#ffffff', '#f1dcc4', '#b9d3e4', '#d7c4ff'];
/* the morph: every point starts a little after the one before (o in 0..LAG_PT), so the cloud flows instead of sliding as a block */
const LAG_PT = .35;
const smooth = k => k * k * (3 - 2 * k);
ZEN.learnAt = (p, P, S) => {
  const i0 = Math.min(Math.floor(P), S - 1), i1 = Math.min(i0 + 1, S - 1), e = P - i0;
  const k = smooth(Math.max(0, Math.min(1, (e - p.o) / (1 - LAG_PT)))), A = p.s[i0], B = p.s[i1];
  return [A[0] + (B[0] - A[0]) * k, A[1] + (B[1] - A[1]) * k, A[2] + (B[2] - A[2]) * k];
};
/* the view turns slowly, and swings a little further while the points move */
ZEN.learnAngle = L => L.a + L.p * .7;
function fingerprintData(){
  if (FP && FP.points && FP.points.length && FP.states && FP.states.length) {
    const S = FP.states.length;
    const pts = FP.points.map(r => ({g: r[0], s: Array.from({length: S}, (_, j) => [r[1 + j * 3], r[2 + j * 3], r[3 + j * 3]])}));
    /* centre each model's cloud on the screen and use one shared scale: a shift and a zoom only, never a change of shape */
    const cen = Array.from({length: S}, (_, j) => [0, 1, 2].map(k => pts.reduce((a, p) => a + p.s[j][k], 0) / pts.length));
    pts.forEach(p => p.s = p.s.map((v, j) => v.map((x, k) => x - cen[j][k])));
    const radii = pts.flatMap(p => p.s.map(v => Math.hypot(...v))).sort((a, b) => a - b), r95 = radii[Math.floor(radii.length * .95)] || 1;
    pts.forEach(p => p.s = p.s.map(v => v.map(x => x * .9 / r95)));
    pts.forEach((p, i) => { p.o = ((i * 2654435761) % 1000) / 1000 * LAG_PT; });
    return {real: true, states: FP.states, groups: FP.groups, pts};
  }
  /* stand-in, clearly labelled on the slide, only until the export has been run */
  let a = 7; const R = () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const g = () => { let u = 0, v = 0; while (!u) u = R(); while (!v) v = R(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
  const C = [[-.7, .15, .5], [.7, -.35, .2], [.2, .6, -.6], [-.3, -.5, -.65], [.55, .45, .55]];
  const pts = [];
  for (let k = 0; k < 5; k++) for (let i = 0; i < 50; i++) pts.push({g: k, o: R() * LAG_PT, s: [[g() * .5, g() * .4, g() * .5], C[k].map(c => c + g() * .1)]});
  return {real: false, states: [{key: 'a', label: 'Before training', trained_by: 'pretrained'}, {key: 'b', label: 'After training', trained_by: 'trained by us'}], groups: [{role: 'yours'}, {role: 'lookalike'}, {role: 'lookalike'}, {role: 'lookalike'}, {role: 'lookalike'}], pts};
}
/* plain names for the model states: "before" is the pretrained model, "after" is ours (with the rung when there are several) */
const stateName = (s, i, n) => !isUs(s.trained_by) ? 'Before · pretrained' : n > 2 ? `After · ${s.label}, trained by us` : 'After · trained by us';
def('learn', {
  dim: 1,
  html: () => {
    const D = fingerprintData();
    return `<canvas class="fx" width="1600" height="900"></canvas>
    <div class="tilt"><div class="cap glass">
      <h2>Watch it learn</h2>
      <p>Each dot is a photo. <span class="pinkt">Pink: your item.</span> White: four items that look just like it. Training pulls the pink photos together, away from the others.</p>
      <div class="states">${D.states.map((s, i) => `<span data-i="${i}" class="${isUs(s.trained_by) ? 'us' : ''}">${stateName(s, i, D.states.length)}</span>`).join('')}</div>
      <div class="note">${D.real ? 'Real photos the model never trained on (CORe50). The scores come next, on the training ladder.' : 'Stand-in dots: the fingerprint export has not been run yet.'}</div>
    </div></div>`;
  },
  init(h){ h.D = fingerprintData(); h.ctx = h.q('canvas').getContext('2d'); h.L = {p: 0, show: 0, a: .6}; },
  build(t, h){
    const D = h.D, S = D.states.length, spans = h.qa('.states > span');
    const mark = i => spans.forEach((s, j) => s.classList.toggle('on', j === i));
    const roFor = i => [['items', `${D.groups.length}, one is yours`], ['photos', D.real ? 'never trained on' : 'stand-in'], ['model', stateName(D.states[i], i, S), isUs(D.states[i].trained_by) ? 'hot' : ''], ['your photos', i === 0 ? 'mixed in' : 'pulled together', i === 0 ? 'live' : 'hot']];
    t.set(h.L, {p: 0}, 0).call(() => { mark(0); h.ro(roFor(0)); }, null, 0);
    h.capIn(t, h.q('.cap'));
    t.fromTo(h.L, {show: 0}, {show: 1, duration: 1, ease: 'power2.out'}, .2);
    h.roShow(t, .5);
    for (let i = 1; i < S; i++) {
      const at = 1.2 + (i - 1) * 4.2;
      h.beat(t, at);
      t.to(h.L, {p: i, duration: 3.6, ease: 'power2.inOut'}, at + .02)
       .call(() => { mark(i); h.ro(roFor(i)); h.sound('soft'); }, null, at + 1.9);
    }
  },
  draw(h, now){
    const c = h.ctx, L = h.L, D = h.D; c.clearRect(0, 0, 1600, 900);
    if (!h.reduce) L.a += .0032;
    if (L.show <= .001) return;
    const S = D.states.length, ang = ZEN.learnAngle(L);
    const ca = Math.cos(ang), sa = Math.sin(ang), ct = Math.cos(.34), st = Math.sin(.34), SC = 300;
    const cx = 1072, cy = 430;
    /* with the 3-D layer on (three/learn.js) the points and grid are drawn in WebGL; this canvas keeps the spokes and labels */
    const gl = h.gl3;
    const proj = gl ? gl.proj : v => { const x = v[0] * ca + v[2] * sa, z = -v[0] * sa + v[2] * ca, y = v[1] * ct - z * st, zz = v[1] * st + z * ct, f = 900 / (900 + zz); return [cx + x * f * 1.25, cy + y * f * 1.25, f]; };
    if (!gl) {
      c.globalAlpha = L.show; c.lineWidth = 1; c.strokeStyle = '#ffffff1c'; c.beginPath();
      for (let i = -5; i <= 5; i++) {
        let a = proj([i * 80, 300, -400]), b = proj([i * 80, 300, 400]); c.moveTo(a[0], a[1]); c.lineTo(b[0], b[1]);
        a = proj([-400, 300, i * 80]); b = proj([400, 300, i * 80]); c.moveTo(a[0], a[1]); c.lineTo(b[0], b[1]);
      }
      c.stroke();
    }
    /* every point's place now, its group's centre, and the screen spread of each group (for the label) */
    const G = D.groups.map(() => ({sum: [0, 0, 0], n: 0, scr: []}));
    const all = D.pts.map(p => {
      const v = ZEN.learnAt(p, L.p, S).map(x => x * SC), g = G[p.g];
      g.sum[0] += v[0]; g.sum[1] += v[1]; g.sum[2] += v[2]; g.n++;
      const q = (gl && p.g !== 0) ? null : proj(v);
      if (q) g.scr.push(q);
      return [p.g, q];
    });
    if (!gl) {
      all.filter(d => d[1]).sort((p, q) => p[1][2] - q[1][2] || (p[0] === 0) - (q[0] === 0)).forEach(([g, [x, y, f]]) => {
        const col = DOTS[g % DOTS.length], near = Math.min(1, Math.max(0, (f - .78) / .45)), r = (3 + 3.4 * near) * (g === 0 ? 1.2 : 1);
        c.globalAlpha = L.show * (.32 + .68 * near); c.fillStyle = col;
        if (g === 0) { c.shadowColor = col; c.shadowBlur = 6; }
        c.beginPath(); c.arc(x, y, r, 0, 7); c.fill(); c.shadowBlur = 0;
      });
    }
    const ctr = G.map(g => g.n ? proj(g.sum.map(x => x / g.n)) : null);
    /* pink spokes from each photo of your item to its centre: they shorten as training pulls the photos together */
    const yc = ctr[0];
    if (yc && G[0].scr.length) {
      c.globalAlpha = L.show * .22; c.strokeStyle = '#ff5ca8'; c.lineWidth = 1; c.beginPath();
      for (const [x, y] of G[0].scr) { c.moveTo(yc[0], yc[1]); c.lineTo(x, y); }
      c.stroke();
      c.globalAlpha = L.show; c.fillStyle = '#fff'; c.shadowColor = '#ff5ca8'; c.shadowBlur = 12;
      c.beginPath(); c.arc(yc[0], yc[1], 4, 0, 7); c.fill(); c.shadowBlur = 0;
    }
    /* labels: "your item" from the start, the lookalikes once training has pulled them apart.
       Each sits above its group; overlapping labels are pushed apart, then eased so they never jump. */
    const last = S - 1, late = Math.max(0, Math.min(1, (L.p - (last - .25)) / .25));
    c.font = '700 19px "Instrument Sans", sans-serif';
    const labs = ctr.map((q, g) => {
      if (!q) return null;
      const yours = g === 0, a = (yours ? 1 : late) * L.show; if (a <= .001) return null;
      const text = yours ? 'your item' : 'lookalike', w = c.measureText(text).width + 28;
      /* the spread of the group on screen (yours is known exactly; others from the 3-D layout) */
      const sp = yours && G[0].scr.length ? Math.sqrt(G[0].scr.reduce((t, [x, y]) => t + (x - q[0]) ** 2 + (y - q[1]) ** 2, 0) / G[0].scr.length) : 46;
      return {g, yours, a, text, w, h: 34, ax: q[0], ay: q[1], x: q[0], y: q[1] - Math.min(150, 26 + sp * 1.1) - 17};
    }).filter(Boolean);
    for (let it = 0; it < 24; it++) for (let i = 0; i < labs.length; i++) for (let j = i + 1; j < labs.length; j++) {
      const A = labs[i], B = labs[j], ox = (A.w + B.w) / 2 + 10 - Math.abs(A.x - B.x), oy = A.h + 8 - Math.abs(A.y - B.y);
      if (ox <= 0 || oy <= 0) continue;
      /* push along the smaller overlap; your label stays put and the lookalike moves */
      const wa = A.yours ? 0 : B.yours ? 1 : .5, wb = 1 - wa;
      if (oy < ox) { const s = A.y < B.y ? -1 : 1; A.y += s * oy * wa; B.y -= s * oy * wb; }
      else { const s = A.x < B.x ? -1 : 1; A.x += s * ox * wa; B.x -= s * ox * wb; }
    }
    h.lab = h.lab || {};
    for (const l of labs) {
      l.x = Math.max(680 + l.w / 2, Math.min(1560 - l.w / 2, l.x)); l.y = Math.max(120, Math.min(820, l.y));
      const o = h.lab[l.g], k = now > 1e8 || !o ? 1 : .14;
      if (o) { l.x = o.x + (l.x - o.x) * k; l.y = o.y + (l.y - o.y) * k; }
      h.lab[l.g] = {x: l.x, y: l.y};
    }
    labs.sort((p, q) => p.yours - q.yours).forEach(l => {
      /* a fine leader from the label down to the group's centre */
      c.globalAlpha = l.a * (l.yours ? .9 : .5); c.strokeStyle = l.yours ? '#ff5ca8' : '#ffffff'; c.lineWidth = 1.2;
      c.beginPath(); c.moveTo(l.x, l.y + l.h / 2); c.lineTo(l.ax, l.ay); c.stroke();
      if (!l.yours) { c.fillStyle = '#ffffff'; c.beginPath(); c.arc(l.ax, l.ay, 3, 0, 7); c.fill(); }
      c.globalAlpha = l.a;
      c.beginPath(); c.roundRect(l.x - l.w / 2, l.y - l.h / 2, l.w, l.h, l.h / 2);
      if (l.yours) { c.shadowColor = '#ff5ca8'; c.shadowBlur = 18; c.fillStyle = '#ff5ca8'; c.fill(); c.shadowBlur = 0; }
      else { c.fillStyle = '#16131ccc'; c.fill(); c.lineWidth = 1; c.strokeStyle = '#ffffff4d'; c.stroke(); }
      c.font = `${l.yours ? 700 : 600} 19px "Instrument Sans", sans-serif`;
      c.fillStyle = '#fff'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(l.text, l.x, l.y + 1); c.textBaseline = 'alphabetic';
    });
    c.globalAlpha = 1;
  }
});

/* =====================================================================
   The ladder: all nine rungs together, as the overview before the three rung slides
   ===================================================================== */
/* ---------- the ladder chart: one bar per rung, its score, and the change from the rung before ---------- */
const AX0 = .4, AX1 = 1, axp = v => ((Math.max(AX0, Math.min(AX1, v)) - AX0) / (AX1 - AX0) * 100).toFixed(2);
const TICKS = [.4, .5, .6, .7, .8, .9, 1];
const finite = x => Number.isFinite(x);
function barRow(n, s, prev, m, prevM, us, training){
  const ok = s && finite(s.ci_low) && finite(s.ci_high);
  const d = s && prev ? s.value - prev.value : null;
  const dm = m && prevM ? m.value - prevM.value : null;
  const dual = Boolean(s && m);
  return `<div class="lrow${us ? ' us' : ''}${dual ? ' dual' : ''}${s ? '' : ' empty'}" data-n="${n}">
    <span class="lrung">${n}</span>
    <span class="lname">${RUNG_TEXT[n][0]}<small>${trainedBy(n)}</small></span>
    <span class="ltrack">${TICKS.map(v => `<i class="lgrid" style="left:${axp(v)}%"></i>`).join('')}
      ${s ? `<i class="lbar" style="width:${axp(s.value)}%"></i><i class="ldot" style="left:${axp(s.value)}%"></i>
        ${ok ? `<i class="lci" style="left:${axp(s.ci_low)}%;width:${(axp(s.ci_high) - axp(s.ci_low)).toFixed(2)}%"></i>` : ''}
        ${m ? `<i class="lbar mv" style="width:${axp(m.value)}%"></i><i class="ldot mv" style="left:${axp(m.value)}%"></i>` : ''}`
      : `<span class="lnote">${training ? 'training now' : 'not run'}</span>`}</span>
    <span class="lval">${s ? `<b class="num" data-v="${s.value}">${s.value.toFixed(3)}</b>` : ''}${m ? `<b class="num mv" data-v="${m.value}">${m.value.toFixed(3)}</b>` : ''}</span>
    <span class="ldelta">${d == null ? '' : `<em class="${d >= 0 ? 'up' : 'down'}">${d >= 0 ? '+' : '−'}${Math.abs(d).toFixed(3)}</em>`}${m ? (dm == null ? '<em class="mv base">base</em>' : `<em class="mv ${dm >= 0 ? 'up' : 'down'}">${dm >= 0 ? '+' : '−'}${Math.abs(dm).toFixed(3)}</em>`) : ''}</span>
  </div>`;
}
/* The ladder, twice: a greyed-out map before rung 0 ("where we are going") and the full recap after rung 8. */
function ladderSlide(id, map){ def(id, {
  dim: .85,
  html: () => {
    const sc = n => score(n, 'sop_v1/val');
    const mv = n => score(n, 'core50_v1/moved');
    let prev = null, prevM = null; const rows = [];
    for (let n = 0; n <= 8; n++) {
      const s = sc(n), m = mv(n);
      rows.push(barRow(n, s, prev, m, prevM, isUs(trainedBy(n)), n >= 7));
      if (s) prev = s;
      if (m) prevM = m;
    }
    const measured = [...Array(9).keys()].filter(n => sc(n)).length;
    const best = [...Array(9).keys()].map(n => [n, sc(n)]).filter(x => x[1]).sort((a, b) => b[1].value - a[1].value)[0];
    const bestM = [...Array(9).keys()].map(n => [n, mv(n)]).filter(x => x[1]).sort((a, b) => b[1].value - a[1].value)[0];
    const m6 = mv(6), m7 = mv(7), m8 = mv(8);
    if (map) return `<div class="tilt"><div class="cap glass">
      <div class="kicker">The plan</div>
      <h2>Nine rungs, one technique each</h2>
      <p>Each rung changes one thing and is compared with the rung before, on the same products. The next nine slides take them one at a time.</p>
      <div class="tag"><i></i>Rungs 0–5: learn to tell catalogue products apart</div>
      <div class="tag live"><i></i>Rungs 6–8: also find an item after it has moved</div>
    </div></div>
    <div class="depth"><div class="chart glass lchart lmap">
      <h3>Where we are going</h3>
      <p class="sub">The scores fill in on each rung's slide; the full chart comes back at the end.</p>
      <div class="lrows">${rows.reverse().join('')}</div>
      <div class="laxis"><span></span><span></span><span class="ltrack">${TICKS.map(v => `<b style="left:${axp(v)}%">${v.toFixed(1)}</b>`).join('')}</span><span></span><span></span></div>
    </div></div>`;
    return `<div class="tilt"><div class="cap glass">
      <div class="kicker">Recap</div>
      <h2>The training ladder</h2>
      <p>All nine rungs together. Each adds one technique, scored on unseen SOP products and — for moved items — CORe50 rooms.</p>
      ${best ? `<div class="tag sure"><i></i>Best on SOP catalogue: rung ${best[0]}, ${best[1].value.toFixed(3)}</div>` : ''}
      ${bestM ? `<div class="tag live"><i></i>Best on moved items (CORe50): rung ${bestM[0]}, ${bestM[1].value.toFixed(3)}</div>` : ''}
      ${m6 && m7 && m8 ? `<div class="tag"><i></i>Why SOP dips in rungs 6–8: we optimised for moved items too (${m6.value.toFixed(3)} → ${m7.value.toFixed(3)} → ${m8.value.toFixed(3)}), trading a small catalogue dip for a huge real-room gain.</div>` : ''}
      <div class="note">${measured} of 9 rungs measured. Right badges show the change from the previous measured rung on that set.</div>
    </div></div>
    <div class="depth"><div class="chart glass lchart">
      <h3>Recall@1 · SOP validation &amp; CORe50 moved</h3>
      <p class="sub"><span class="pinkt">Pink: SOP products (5,896)</span> · <span class="livet">Blue: CORe50 moved items (2,965)</span> · White: pretrained.</p>
      <div class="lrows">${rows.reverse().join('')}</div>
      <div class="laxis"><span></span><span></span><span class="ltrack">${TICKS.map(v => `<b style="left:${axp(v)}%">${v.toFixed(1)}</b>`).join('')}</span><span></span><span></span></div>
    </div></div>`;
  },
  build(t, h){
    const bars = [...h.qa('.lrow')].reverse();
    if (map) {
      t.call(() => h.ro([['rungs', '0 to 8'], ['compared on', 'the same products'], ['metric', 'Recall@1, validation'], ['test sets', 'opened once, at the end']]), null, 0);
      h.capIn(t, h.q('.cap')); h.roShow(t, .6);
      t.fromTo(h.q('.chart'), {opacity: 0, y: 30, scale: .96, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 1.1}, .35)
       .set([...h.qa('.lval b'), ...h.qa('.ldelta em'), ...h.qa('.lci')], {opacity: 0}, 0)
       .fromTo(bars, {opacity: 0, x: -14}, {opacity: 1, x: 0, duration: .5, stagger: .08}, .7)
       .fromTo([...h.qa('.lbar'), ...h.qa('.ldot')], {opacity: 0}, {opacity: .22, duration: .6, stagger: .03}, 1.2);
      return;
    }
    t.call(() => h.ro([['metric', 'Recall@1'], ['searches', '5,896 SOP · 2,965 moved'], ['rungs measured', `${h.qa('.lrow:not(.empty)').length} of 9`], ['source', 'results/*.csv']]), null, 0);
    h.capIn(t, h.q('.cap')); h.roShow(t, .6);
    t.fromTo(h.q('.chart'), {opacity: 0, y: 30, scale: .96, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 1.1}, .35)
     .fromTo(bars, {opacity: 0, x: -14}, {opacity: 1, x: 0, duration: .5, stagger: .06}, .7)
     .set([...h.qa('.lbar'), ...h.qa('.ldot'), ...h.qa('.lci'), ...h.qa('.lval b'), ...h.qa('.ldelta em')], {opacity: 0}, 0);
    let at = 1.2;
    bars.forEach(row => {
      const sopBar = row.querySelector('.lbar:not(.mv)'); if (!sopBar) return;
      const sopDot = row.querySelector('.ldot:not(.mv)'), ci = row.querySelector('.lci');
      const sopNum = row.querySelector('.lval b:not(.mv)'), sopDl = row.querySelector('.ldelta em:not(.mv)');
      const mvBar = row.querySelector('.lbar.mv'), mvDot = row.querySelector('.ldot.mv');
      const mvNum = row.querySelector('.lval b.mv'), mvDl = row.querySelector('.ldelta em.mv');
      t.fromTo(sopBar, {opacity: 1, scaleX: 0}, {scaleX: 1, duration: .8, ease: 'power3.out'}, at)
       .fromTo(sopDot, {opacity: 0, scale: 0}, {opacity: 1, scale: 1, duration: .4, ease: 'back.out(2.4)'}, at + .6)
       .set(sopNum, {opacity: 1}, at)
       .call(() => h.sound('tick'), null, at + .6);
      h.countUp(t, sopNum, +sopNum.dataset.v, at, 3, .8);
      if (ci) t.fromTo(ci, {opacity: 0, scaleX: 0}, {opacity: 1, scaleX: 1, duration: .5}, at + .7);
      if (sopDl) t.fromTo(sopDl, {opacity: 0, y: 6}, {opacity: 1, y: 0, duration: .4}, at + .8);
      if (mvBar) {
        t.fromTo(mvBar, {opacity: 1, scaleX: 0}, {scaleX: 1, duration: .8, ease: 'power3.out'}, at + .1)
         .fromTo(mvDot, {opacity: 0, scale: 0}, {opacity: 1, scale: 1, duration: .4, ease: 'back.out(2.4)'}, at + .7)
         .set(mvNum, {opacity: 1}, at + .1);
        h.countUp(t, mvNum, +mvNum.dataset.v, at + .1, 3, .8);
        if (mvDl) t.fromTo(mvDl, {opacity: 0, y: 6}, {opacity: 1, y: 0, duration: .4}, at + .85);
      }
      at += .3;
    });
  }
});
}
ladderSlide('ladderMap', true);
ladderSlide('ladder', false);

})();
