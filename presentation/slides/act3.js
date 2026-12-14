/* Act 3: evaluation and honesty. Slides: eval, privacy, honest, close.
   The evaluation chart reads only window.ZEN_NUMBERS: measured numbers only, never a guess. */
(() => {
'use strict';
const {def} = ZEN;
const N = window.ZEN_NUMBERS || null;

/* =====================================================================
   13 · Evaluation: trained by us vs pretrained, on each set that has a measured number.
   A test score is shown if it exists; otherwise the measured validation score, labelled as such
   (each test set is opened once, after the last rung is chosen). A set with no number is left out.
   ===================================================================== */
const SETS = [
  ['Stanford Online Products', 'Products never seen in training', /^sop_v\d+\/test$/i, 'sop_v1/val'],
  ['CORe50, the item has moved', 'Taught in one session, found in another', /^core50_v\d+\/test$/i, 'core50_v1/moved'],
  ['PODS', 'Household objects in clutter and new poses', /^pods_v\d+\/test$/i, null],
  ['Headset clips', 'Footage from the glasses themselves', /^headset_v\d+\/test$/i, null]
];
const AX = v => (Math.max(0, Math.min(1, (v - .4) / .6)) * 100).toFixed(2);
function setRow([name, what, testRe, valKey]){
  let ours = null, kind = 'test';
  for (let n = 8; n >= 3 && !ours; n--) { const s = ZEN.findTest(n, testRe); if (s) ours = Object.assign({rung: n}, s); }
  if (!ours && valKey) { kind = 'validation'; for (let n = 8; n >= 3 && !ours; n--) { const s = ZEN.score(n, valKey); if (s) ours = Object.assign({rung: n, test: valKey}, s); } }
  const pre = ours ? ZEN.score(1, ours.test) : null;
  return ours || pre ? {name, what, ours, pre, kind} : null;
}
const ebar = (label, sub, s, us) => `<div class="ebar${us ? ' us' : ''}"><span class="elbl">${label}<small>${sub}</small></span>
  <span class="ltrack">${[.4, .5, .6, .7, .8, .9, 1].map(v => `<i class="lgrid" style="left:${AX(v)}%"></i>`).join('')}<i class="lbar" style="width:${AX(s.value)}%"></i><i class="ldot" style="left:${AX(s.value)}%"></i></span>
  <b class="num" data-v="${s.value}">${s.value.toFixed(3)}</b></div>`;
def('eval', {
  dim: .85,
  html: () => {
    const rows = SETS.map(setRow).filter(Boolean);
    const anyVal = rows.some(r => r.kind === 'validation');
    return `<div class="tilt"><div class="cap glass">
      <h2>Evaluation</h2>
      <p>Recall@1, the model we trained against the pretrained start, on the same questions.</p>
      <div class="tag sure"><i></i>Each test set is opened once, after the last rung is chosen</div>
      <div class="note">Every number comes from <span class="mono">results/</span>. Pretrained: rung 1, frozen DINOv3.</div>
    </div></div>
    <div class="depth"><div class="chart glass echart">
      <h3>Trained by us vs pretrained</h3>
      <p class="sub">${anyVal ? 'Validation scores: the test sets are not opened yet.' : 'Final test scores.'} <span class="pinkt">Pink: trained by us</span>.</p>
      <div class="erows">${rows.map(r => `<div class="erow">
        <div class="ehead"><b>${r.name}</b><span>${r.what}</span><em class="kind">${r.kind}</em></div>
        ${r.pre ? ebar('Pretrained', 'rung 1', r.pre, false) : ''}
        ${ebar('Trained by us', `rung ${r.ours.rung}`, r.ours, true)}
        ${r.pre ? `<div class="egap"><em class="${r.ours.value >= r.pre.value ? 'up' : 'down'}">${r.ours.value >= r.pre.value ? '+' : '−'}${Math.abs(r.ours.value - r.pre.value).toFixed(3)}</em> from training</div>` : ''}
      </div>`).join('')}</div>
      <div class="laxis e"><span></span><span class="ltrack">${[.4, .5, .6, .7, .8, .9, 1].map(v => `<b style="left:${AX(v)}%">${v.toFixed(1)}</b>`).join('')}</span><span></span></div>
    </div></div>`;
  },
  build(t, h){
    const rows = h.qa('.erow');
    t.call(() => h.ro([['sets with a number', String(rows.length)], ['metric', 'Recall@1'], ['kind', h.q('.erow .kind') ? h.q('.erow .kind').textContent : '—'], ['source', 'results/*.csv']]), null, 0);
    h.capIn(t, h.q('.cap')); h.roShow(t, .6);
    t.fromTo(h.q('.chart'), {opacity: 0, y: 30, scale: .97}, {opacity: 1, y: 0, scale: 1, duration: 1}, .35)
     .set([...h.qa('.echart .lbar'), ...h.qa('.echart .ldot'), ...h.qa('.egap')], {opacity: 0}, 0);
    h.beat(t, 1.6);
    let at = 1.65;
    rows.forEach(row => {
      row.querySelectorAll('.ebar').forEach(b => {
        const num = b.querySelector('.num');
        t.fromTo(b.querySelector('.lbar'), {opacity: 1, scaleX: 0}, {scaleX: 1, duration: .9, ease: 'power3.out'}, at)
         .fromTo(b.querySelector('.ldot'), {opacity: 0, scale: 0}, {opacity: 1, scale: 1, duration: .4, ease: 'back.out(2.4)'}, at + .7)
         .call(() => h.sound('tick'), null, at + .7);
        h.countUp(t, num, +num.dataset.v, at, 3, .9);
        at += .45;
      });
      const gap = row.querySelector('.egap'); if (gap) t.fromTo(gap, {opacity: 0, y: 6}, {opacity: 1, y: 0, duration: .5}, at);
      at += .3;
    });
  }
});

/* =====================================================================
   14 · What leaves the laptop: the stream circles inside the laptop and never leaves;
   four things may cross to the cloud, each on its own route, and one switch turns them all off
   ===================================================================== */
const SCR = {x: 652, y: 150, w: 470, h: 330, r: 22};          /* the laptop screen */
const EDGE = 1362;                                            /* where the laptop's world ends */
const ROUTES = [
  ['Command audio', 'when you speak', 'Speech to text', 216],
  ['Command text', 'to pick a command', 'Language model', 292],
  ['One picture per "ask"', 'at most 1024 px, no metadata', 'Vision model', 368],
  ['Matching sightings', 'for a memory question', 'Language model', 444]
];
const STAYS = [['Live camera stream', 'never leaves'], ['Face fingerprints', 'never leave'], ['The memory database', 'never leaves as a whole']];
const LOCK = '<svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><rect x="4" y="9" width="12" height="8.5" rx="2"/><path d="M6.8 9V6.6a3.2 3.2 0 0 1 6.4 0V9"/></svg>';
/* a point on the screen's inner loop, u from 0 to 1, pushed in by d pixels */
function loopPoint(u, d){
  const x0 = SCR.x + d, y0 = SCR.y + d, w = SCR.w - 2 * d, hh = SCR.h - 2 * d, L = 2 * (w + hh);
  let k = ((u % 1) + 1) % 1 * L;
  if (k < w) return [x0 + k, y0]; k -= w;
  if (k < hh) return [x0 + w, y0 + k]; k -= hh;
  if (k < w) return [x0 + w - k, y0 + hh]; k -= w;
  return [x0, y0 + hh - k];
}
def('privacy', {
  dim: .7,
  html: () => `<div class="tilt"><div class="cap glass">
      <h2>What leaves the laptop</h2>
      <p>The camera stream, the face fingerprints and the memory database stay on the laptop. Four things may leave, and only when you speak or ask.</p>
      <div class="tag sure"><i></i>One switch turns the cloud off; everything we trained still works</div>
    </div></div>
    <div class="depth pv">
      <svg class="pvlines" viewBox="0 0 1600 900" aria-hidden="true">
        <rect class="scr" x="${SCR.x}" y="${SCR.y}" width="${SCR.w}" height="${SCR.h}" rx="${SCR.r}"/>
        <path class="base" d="M${SCR.x - 46} ${SCR.y + SCR.h + 22}H${SCR.x + SCR.w + 46}l-22 26H${SCR.x - 24}Z"/>
        <path class="hinge" d="M${SCR.x + 18} ${SCR.y + SCR.h + 22}V${SCR.y + SCR.h}M${SCR.x + SCR.w - 18} ${SCR.y + SCR.h + 22}V${SCR.y + SCR.h}"/>
        <path class="edge" d="M${EDGE} 138V560"/>
        <path class="cloud" transform="translate(1440 ${150 - 4}) scale(1.05)" d="M-46 22h86a22 22 0 0 0 2-44 32 32 0 0 0-61-10 24 24 0 0 0-27 54z"/>
        ${ROUTES.map(([, , , y], k) => `<path class="route" data-k="${k}" d="M${SCR.x + SCR.w} ${y}H${EDGE}"/>`).join('')}
      </svg>
      <canvas class="fx" width="1600" height="900"></canvas>
      <span class="pvlbl" style="left:${SCR.x + 26}px;top:${SCR.y + 24}px">This laptop</span>
      <span class="pvlbl cl" style="left:${EDGE + 22}px;top:180px">Cloud, on request</span>
      ${STAYS.map(([a, b], k) => `<div class="stay2" style="left:${SCR.x + 56}px;top:${SCR.y + 78 + k * 76}px"><i>${LOCK}</i><b>${a}</b><span>${b}</span></div>`).join('')}
      ${ROUTES.map(([a, b, to, y], k) => `<div class="out" data-k="${k}" style="left:${SCR.x + SCR.w + 22}px;top:${y - 44}px"><b>${a}</b><span>${b}</span></div>
        <div class="to" data-k="${k}" style="left:${EDGE + 22}px;top:${y - 11}px">${to}</div>`).join('')}
      <div class="csw" style="left:${SCR.x + SCR.w + 22}px;top:612px"><span class="sw"><i></i></span><b>Cloud</b><span class="v">on request</span></div>
      <div class="still" style="left:${SCR.x}px;top:612px"><svg viewBox="0 0 20 20" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 10.5l4 4 8-9"/></svg>Cloud off: everything we trained still works</div>
    </div>`,
  init(h){
    h.ctx = h.q('canvas').getContext('2d');
    h.P = {inside: 0, pk: {0: 0, 1: 0, 2: 0, 3: 0}, flow: 0, off: 0};
    let a = 5; const R = () => { a = (a * 16807) % 2147483647; return a / 2147483647; };
    h.parts = Array.from({length: 90}, () => ({u: R(), sp: .028 + R() * .03, d: 14 + R() * 16, ph: R() * 7, r: 1.4 + R() * 2.2, pink: R() < .18}));
    h.lens = {};
    for (const e of h.qa('.pvlines .scr, .pvlines .base, .pvlines .edge, .pvlines .cloud, .pvlines .route')) { const L = e.getTotalLength(); e.style.strokeDasharray = `${L} ${L}`; e.dataset.len = L; }
  },
  build(t, h){
    const draw = (e, at, d = 1) => t.fromTo(e, {strokeDashoffset: +e.dataset.len}, {strokeDashoffset: 0, duration: d, ease: 'power2.inOut'}, at);
    const P = h.P, routes = h.qa('.route'), outs = h.qa('.out'), tos = h.qa('.to');
    t.set(P, {inside: 0, flow: 0, off: 0}, 0).set(P.pk, {0: 0, 1: 0, 2: 0, 3: 0}, 0)
     .set([...outs, ...tos, h.q('.csw'), h.q('.still'), h.q('.pvlbl.cl')], {opacity: 0}, 0)
     .set([h.q('.edge'), h.q('.cloud'), ...routes], {strokeDashoffset: (k, e) => +e.dataset.len}, 0)
     .call(() => { h.q('.csw').classList.remove('off'); h.q('.csw .v').textContent = 'on request'; h.root.classList.remove('cloudoff');
       h.ro([['stream', 'on the laptop', 'live'], ['faces', 'on the laptop'], ['memory', 'on the laptop'], ['sent', 'nothing']]); }, null, 0);
    h.capIn(t, h.q('.cap')); h.roShow(t, .6);
    draw(h.q('.scr'), .2, 1.2); draw(h.q('.base'), .7, .8);
    t.fromTo(h.q('.hinge'), {opacity: 0}, {opacity: 1, duration: .4}, 1.2)
     .fromTo(h.q('.pvlbl'), {opacity: 0}, {opacity: 1, duration: .5}, .8)
     .fromTo(h.qa('.stay2'), {opacity: 0, x: -10}, {opacity: 1, x: 0, duration: .6, stagger: .15}, 1)
     .to(P, {inside: 1, duration: 1.4, ease: 'power2.out'}, .9);
    /* beat 1: the edge of the laptop's world, then each allowed thing crosses on its own route */
    h.beat(t, 2.2);
    draw(h.q('.edge'), 2.22, .7); draw(h.q('.cloud'), 2.4, .9);
    t.fromTo(h.q('.pvlbl.cl'), {opacity: 0}, {opacity: 1, duration: .5}, 2.6);
    routes.forEach((r, k) => {
      const at = 2.75 + k * .5;
      draw(r, at, .5);
      t.fromTo(outs[k], {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .5}, at)
       .fromTo(P.pk, {[k]: 0}, {[k]: 1, duration: .8, ease: 'power1.inOut'}, at + .2)
       .fromTo(tos[k], {opacity: 0, x: -6}, {opacity: 1, x: 0, duration: .4}, at + .9)
       .call(() => h.sound('tick'), null, at + .95);
    });
    t.call(() => h.ro([['stream', 'on the laptop', 'live'], ['faces', 'on the laptop'], ['memory', 'on the laptop'], ['sent', 'only on request', 'hot']]), null, 3.4)
     .to(P, {flow: 1, duration: .6}, 4.7)
     .fromTo(h.q('.csw'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .5}, 4.6);
    /* beat 2: flip the switch off; nothing crosses, and the laptop keeps working */
    h.beat(t, 5.4);
    t.call(() => { h.q('.csw').classList.add('off'); h.q('.csw .v').textContent = 'off'; h.root.classList.add('cloudoff'); h.sound('lock');
      h.ro([['stream', 'on the laptop', 'live'], ['faces', 'on the laptop'], ['memory', 'on the laptop'], ['cloud', 'off', 'hot']]); }, null, 5.45)
     .to(P, {flow: 0, off: 1, duration: .5}, 5.45)
     .to([...routes, ...tos], {opacity: .2, duration: .6}, 5.5)
     .to(outs, {opacity: .45, duration: .6}, 5.5)
     .fromTo(h.q('.still'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .6}, 5.8);
  },
  draw(h, now){
    const c = h.ctx, P = h.P, tt = (h.reduce ? 0 : now) / 1000; c.clearRect(0, 0, 1600, 900);
    /* the stream: circles inside the screen, close to its edge, and never crosses it */
    if (P.inside > .001) for (const p of h.parts) {
      const u = p.u + tt * p.sp, [x, y] = loopPoint(u, p.d + Math.sin(tt * 1.3 + p.ph) * 4);
      c.globalAlpha = P.inside * (.35 + .35 * Math.sin(u * 40 + p.ph) ** 2);
      c.fillStyle = p.pink ? '#ff8cc4' : '#ffffff'; c.beginPath(); c.arc(x, y, p.r, 0, 7); c.fill();
    }
    /* what crosses: one glowing packet per route (the first trip on the beat, then a quiet repeat) */
    ROUTES.forEach(([, , , y], k) => {
      const x0 = SCR.x + SCR.w, x1 = EDGE;
      const trips = [];
      if (P.pk[k] > 0 && P.pk[k] < 1) trips.push(P.pk[k]);
      if (P.flow > .001) trips.push((tt * .22 + k * .27) % 1);
      for (const u of trips) {
        const x = x0 + (x1 - x0) * u, a = P.pk[k] < 1 && P.pk[k] > 0 ? 1 : P.flow * Math.sin(u * Math.PI);
        const g = c.createLinearGradient(x - 60, 0, x, 0); g.addColorStop(0, 'rgba(159,220,255,0)'); g.addColorStop(1, 'rgba(159,220,255,.75)');
        c.globalAlpha = a; c.fillStyle = g; c.fillRect(x - 60, y - 1.5, 60, 3);
        c.fillStyle = '#e8f7ff'; c.shadowColor = '#9fdcff'; c.shadowBlur = 14; c.beginPath(); c.arc(x, y, 5, 0, 7); c.fill(); c.shadowBlur = 0;
      }
    });
    c.globalAlpha = 1;
  }
});

/* =====================================================================
   15 · Honesty: what is ours, what is pretrained, what is cloud, where it fails
   ===================================================================== */
def('honest', {
  dim: .85,
  html: () => {
    const r1 = ZEN.score(1, 'sop_v1/val'), r2 = ZEN.score(2, 'sop_v1/val');
    const dip = r1 && r2 && r2.value < r1.value ? '<li><b>Rung 2 scored below rung 1</b> on new products: a probe only knows its training products.</li>' : '';
    return `<div class="tilt"><div class="cap glass">
      <h2>What we trained, and where it fails</h2>
      <p>Every model, table and screen says which parts are ours and which are pretrained.</p>
      <div class="tag sure"><i></i>A wrong label is worse than no label</div>
    </div></div>
    <div class="depth"><div class="cols">
      <div class="col glass us"><h4><i></i>Trained by us</h4><ul>
        <li><b>The fingerprint model</b>: DINOv3-small fine-tuned on SOP (rungs 3 to 7), then on CORe50 objects (rung 8)</li>
        <li>Each rung's settings searched with Optuna on validation data only</li>
        <li>Rung 0: a ResNet-18 trained from scratch, to show what pretraining is worth</li></ul></div>
      <div class="col glass"><h4><i></i>Pretrained, not ours</h4><ul>
        <li><b>DINOv3-small</b>, our starting point</li>
        <li><b>YOLO-World</b> finds the objects</li>
        <li><b>YuNet + SFace</b> find and match faces</li></ul></div>
      <div class="col glass cloud"><h4><i></i>Cloud, only on request</h4><ul>
        <li>Speech to text for commands (the laptop does it offline)</li>
        <li>A language model picks the command; simple rules are the backup</li>
        <li>A vision model answers "ask": one picture each time</li></ul></div>
      <div class="col glass fail"><h4><i></i>Where it fails</h4><ul>
        ${dip}<li><b>Moved items are the hard case</b>: that is why rungs 7 and 8 exist</li>
        <li>Below the threshold it says <b>"not sure"</b> instead of guessing</li>
        <li><b>"Last seen"</b> is never "it is there now"</li></ul></div>
    </div></div>`;
  },
  build(t, h){
    t.call(() => h.ro([['ours', 'fingerprint model', 'hot'], ['pretrained', 'labelled'], ['cloud', 'on request'], ['unsure', '"not sure"']]), null, 0);
    h.capIn(t, h.q('.cap')); h.roShow(t, .6);
    t.fromTo(h.qa('.col'), {opacity: 0, y: 28, scale: .97}, {opacity: 1, y: 0, scale: 1, duration: .95, stagger: .12}, .35)
     .fromTo(h.qa('.col li'), {opacity: 0, x: -10}, {opacity: 1, x: 0, duration: .5, stagger: .05}, .9);
  }
});

/* =====================================================================
   16 · Close: the bottles once more, and the line
   ===================================================================== */
def('close', {
  dim: .35,
  html: () => { const B = ZEN.BOTTLES, b = B.box; return `<div class="depth">${ZEN.photoView(B.src, B.w, B.h, `
      <rect class="yours-o" style="stroke-width:8" x="${b[0] - 6}" y="${b[1] - 8}" width="${b[2] - b[0] + 12}" height="${b[3] - b[1] + 16}" rx="26"/>
      <g class="pill" transform="translate(${(b[0] + b[2]) / 2 + 8} ${b[1] - 56})"><g class="pill-in" transform="scale(1.6)"><rect x="-72" y="-24" width="144" height="48" rx="24"/><path class="check" d="M-50 1l7 7 13-15"/><text x="8" y="8" text-anchor="middle">yours</text></g></g>`, 'left:540px;top:86px;width:520px;height:390px', 'Headset view')}
    <div class="title" style="top:512px"><h1 style="font-size:96px">It knows <span class="pinkt">your</span> things.</h1>
      <p>Ask it anything. It remembers what you saw and tells your item from its lookalikes.</p>
      <div class="meta">Zen Glasses · CAI3002 · Team lead · Data · Screens · Questions welcome</div></div></div>`; },
  init(h){ const o = h.q('.yours-o'); h.oLen = o.getTotalLength(); o.style.strokeDasharray = `${h.oLen} ${h.oLen}`; },
  build(t, h){
    t.set(h.q('.yours-o'), {strokeDashoffset: h.oLen}, 0).set(h.q('.pill'), {opacity: 0}, 0);
    h.glassIn(t, h.q('.view'), .1);
    t.call(() => h.sound('lock'), null, 1.1)
     .to(h.q('.yours-o'), {strokeDashoffset: 0, duration: 1, ease: 'power3.out'}, 1.1)
     .set(h.q('.pill'), {opacity: 1}, 1.4)
     .fromTo(h.q('.pill-in'), {opacity: 0, scale: .7, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1.6, duration: .7, ease: 'back.out(2.2)'}, 1.4)
     .fromTo(h.q('.title'), {opacity: 0, y: 30, filter: 'blur(14px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: 1.2}, 1.5);
  }
});
})();
