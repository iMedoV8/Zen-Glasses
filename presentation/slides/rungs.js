/* The ladder, explained: three slides, each walking through three rungs (0–2, 3–5, 6–8).
   One template: on the right a strip of the model (12 pretrained blocks + head) that shows, rung by rung,
   which parts are pretrained (grey) and which are trained by us (pink); under it three rung columns with
   one plain sentence, a score bar that grows from the rung before, and a small piece of proof.
   Every number comes from window.ZEN_NUMBERS (results/*.csv); nothing is guessed. */
(() => {
'use strict';
const {def} = ZEN;
const N = window.ZEN_NUMBERS || null;
const D = (N && N.details) || {};
const score = (n, t) => ZEN.score(n, t);
const moved = n => ZEN.findTest(n, /moved/i, 'recall_at_1', /test/i);
const AX0 = .4, AX1 = 1, axp = v => ((Math.max(AX0, Math.min(AX1, v)) - AX0) / (AX1 - AX0) * 100).toFixed(2);
const f3 = v => v.toFixed(3);
const delta = (v, p) => p == null ? '' : `<em class="${v >= p ? 'up' : 'down'}">${v >= p ? '+' : '−'}${f3(Math.abs(v - p))}</em>`;

/* ---------- the model strip: which parts each rung trains ---------- */
const STRIP = {
  0: {b: Array(12).fill('us'), h: 'us', cap: 'A ResNet-18 from random weights: every part trained by us', arch: 'ResNet-18'},
  1: {b: Array(12).fill('pre'), h: 'off', cap: 'Pretrained DINOv3 used as it is: nothing trained'},
  2: {b: Array(12).fill('pre'), h: 'probe', cap: 'Frozen model, plus a small classifier trained by us'},
  3: {b: [...Array(10).fill('pre'), 'us', 'us'], h: 'us', cap: 'The last 2 blocks and the head are trained by us'},
  4: {b: [...Array(10).fill('pre'), 'us', 'us'], h: 'us', cap: 'Same parts; now trained on the hardest pairs'},
  5: {b: [...Array(10).fill('pre'), 'us', 'us'], h: 'us', cap: 'Same parts; five training objectives compared'},
  6: {b: [...Array(10).fill('pre'), 'mix', 'mix'], h: 'us', cap: 'Last 2 blocks + head trained, then blended 50% with the original'},
  7: {b: [...Array(10).fill('pre'), 'us', 'us'], h: 'us', cap: 'Same parts; trained on pictures that look like the glasses'},
  8: {b: [...Array(10).fill('pre'), 'us', 'us'], h: 'us', cap: 'Same parts; a second stage on CORe50, 10× smaller steps'}
};
const stripLayer = (n, i) => {
  const s = STRIP[n];
  return `<div class="mlayer" data-i="${i}">${s.b.map(c => `<i class="mb ${c}"></i>`).join('')}<i class="mh ${s.h}">${s.h === 'probe' ? 'probe' : s.h === 'off' ? '' : 'head'}</i></div>`;
};
const strip = ns => `<div class="mstrip">
  <span class="mio">photo</span><span class="marrow"></span>
  <div class="mstack">${ns.map(stripLayer).join('')}<div class="march">${ns.map((n, i) => `<span data-i="${i}">${STRIP[n].arch || 'DINOv3-small · 12 blocks'}</span>`).join('')}</div></div>
  <span class="marrow"></span><span class="mio">128 numbers</span>
  <span class="mkey"><i class="pre"></i>pretrained, kept<i class="us"></i>trained by us</span>
</div>
<div class="mcaps">${ns.map((n, i) => `<span data-i="${i}"><b>Rung ${n}</b>${STRIP[n].cap}</span>`).join('')}</div>`;

/* ---------- a score bar: grows from the rung before's score to this rung's ---------- */
const bar = (label, s, prev, cls = '') => s ? `<div class="rbar ${cls}">
    <span class="rl">${label}</span>
    <span class="ltrack">${prev != null ? `<i class="rprev" style="left:${axp(prev)}%"></i>` : ''}<i class="lbar" style="width:${axp(s.value)}%" data-from="${prev != null ? axp(prev) : 0}" data-to="${axp(s.value)}"></i><i class="ldot" style="left:${axp(s.value)}%"></i></span>
    <b class="num" data-v="${s.value}">${f3(s.value)}</b><span class="rd">${delta(s.value, prev)}</span></div>`
  : `<div class="rbar ${cls} none"><span class="rl">${label}</span><span class="rnow"><i></i>training now</span></div>`;

const column = (n, c) => `<div class="rcol${c.us ? ' us' : ''}" data-n="${n}">
  <div class="rhead"><span class="rnum">${n}</span><div><b>${c.name}</b><small>${c.who}</small></div></div>
  <p class="rwhat">${c.what}</p>
  <div class="rbars">${c.bars}</div>
  <div class="rproof">${c.proof || ''}</div>
</div>`;

/* the shared slide: head on the left, the chart with strip + three columns on the right */
function rungSlide(id, cfg){
  def(id, {
    dim: .85,
    html: () => `<div class="tilt"><div class="cap glass">
        <div class="kicker">${cfg.kicker}</div>
        <h2>${cfg.title}</h2>
        <p>${cfg.lead}</p>
        ${(cfg.tags || []).map(([t, sure]) => `<div class="tag${sure ? ' sure' : ''}"><i></i>${t}</div>`).join('')}
        ${cfg.note ? `<div class="note">${cfg.note}</div>` : ''}
      </div></div>
      <div class="depth"><div class="chart glass rchart${cfg.two ? ' two' : ''}">
        <h3>${cfg.h3}</h3>
        <p class="sub">${cfg.sub}</p>
        ${strip(cfg.rungs)}
        <div class="rcols">${cfg.rungs.map(n => column(n, cfg.cols[n])).join('')}</div>
        ${cfg.foot ? `<div class="rfoot">${cfg.foot}</div>` : ''}
      </div></div>`,
    build(t, h){
      t.call(() => h.ro(cfg.ro), null, 0);
      h.capIn(t, h.q('.cap')); h.roShow(t, .6);
      const cols = h.qa('.rcol'), layers = h.qa('.mlayer'), caps = h.qa('.mcaps span'), arch = h.qa('.march span');
      t.fromTo(h.q('.chart'), {opacity: 0, y: 30, scale: .96, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 1.1}, .35)
       .fromTo(h.q('.mstrip'), {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .7}, .8)
       .set([...cols, ...layers, ...caps, ...arch, h.q('.rfoot')].filter(Boolean), {opacity: 0}, 0)
       .fromTo(h.qa('.mlayer[data-i="0"] i'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .35, stagger: .025}, .95)
       .set([layers[0], caps[0], arch[0]], {opacity: 1}, .95);
      let at = 1.3;
      cols.forEach((col, i) => {
        if (i) {
          h.beat(t, at);
          at += .05;
          t.to([layers[i - 1], caps[i - 1], arch[i - 1]], {opacity: 0, duration: .35}, at)
           .to([layers[i], caps[i], arch[i]], {opacity: 1, duration: .5}, at + .15)
           .to(cols.slice(0, i), {opacity: .55, duration: .5}, at);
        }
        t.fromTo(col, {opacity: 0, y: 26}, {opacity: 1, y: 0, duration: .8, ease: 'power3.out'}, at + .1);
        col.querySelectorAll('.rbar').forEach((row, k) => {
          const b = row.querySelector('.lbar'), num = row.querySelector('.num'), d = row.querySelector('.rd em'), dot = row.querySelector('.ldot');
          const s = at + .45 + k * .35;
          if (b) {
            t.fromTo(b, {width: b.dataset.from + '%'}, {width: b.dataset.to + '%', duration: 1, ease: 'power3.out'}, s)
             .fromTo(dot, {left: b.dataset.from + '%', scale: .4}, {left: b.dataset.to + '%', scale: 1, duration: 1, ease: 'power3.out'}, s)
             .call(() => h.sound('tick'), null, s + .9);
            h.countUp(t, num, +num.dataset.v, s, 3, 1);
            if (d) t.fromTo(d, {opacity: 0, y: 6}, {opacity: 1, y: 0, duration: .4}, s + .9);
          }
        });
        const p = col.querySelector('.rproof');
        if (cfg.proofIn && cfg.proofIn[i]) cfg.proofIn[i](t, p, at + 1);
        else t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .6}, at + 1);
        at += 2.1;
      });
      if (h.q('.rfoot')) t.fromTo(h.q('.rfoot'), {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .6}, at - .6);
      t.to(cols, {opacity: 1, duration: .6}, at - .3);
    }
  });
}
ZEN.rungSlide = rungSlide;

/* =====================================================================
   Proof pieces for rungs 0–5
   ===================================================================== */
/* a learning curve: validation Recall@1 after each epoch (results/rungN_log.csv), with a dashed line at rung 1 */
function curve(n, label){
  const c = D.curves && D.curves[String(n)], ref = score(1, 'sop_v1/val');
  if (!c || !c.points.length) return '<p class="rmiss">Training log not exported yet.</p>';
  const P = c.points, W = 240, H = 130, e1 = P[P.length - 1][0] || 1;
  const vs = P.map(p => p[1]).concat(ref ? [ref.value] : []), y0 = Math.floor(Math.min(...vs) * 10) / 10, y1 = Math.max(...vs) + .04;
  const last = P[P.length - 1];
  const step = y1 - y0 > .4 ? .2 : .1, ticks = []; for (let v = Math.ceil(y0 / step) * step; v <= y1 + 1e-9; v += step) ticks.push(+v.toFixed(1));
  const X = e => (30 + e / e1 * (W - 40)).toFixed(1), Y = v => (H - 22 - (v - y0) / (y1 - y0) * (H - 32)).toFixed(1);
  return `<svg class="curve" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMinYMin meet" aria-label="${label}">
    ${ticks.map(v => `<line class="sg" x1="30" x2="${W - 6}" y1="${Y(v)}" y2="${Y(v)}"/><text class="st" x="24" y="${+Y(v) + 3.5}" text-anchor="end">${v.toFixed(1)}</text>`).join('')}
    ${ref ? `<line class="cref" x1="30" x2="${W - 6}" y1="${Y(ref.value)}" y2="${Y(ref.value)}"/><text class="cl" x="${W - 6}" y="${+Y(ref.value) + (last[1] > ref.value ? 13 : -5)}" text-anchor="end">rung 1, no training: ${f3(ref.value)}</text>` : ''}
    <path class="cp" d="M${P.map(([e, v]) => `${X(e)} ${Y(v)}`).join('L')}"/>
    <circle class="ce" cx="${X(last[0])}" cy="${Y(last[1])}" r="4.5"/>
    <text class="st" x="30" y="${H - 6}">epoch 0</text><text class="st" x="${W - 6}" y="${H - 6}" text-anchor="end">${last[0]}</text>
  </svg><p class="rcap">${label}</p>`;
}
const curveIn = (t, p, at) => {
  t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .3}, at);
  const cp = p.querySelector('.cp');
  if (cp) { const L = cp.getTotalLength ? cp.getTotalLength() : 300; t.fromTo(cp, {strokeDasharray: L, strokeDashoffset: L}, {strokeDashoffset: 0, duration: 1.2, ease: 'power2.inOut'}, at + .1); }
  t.fromTo(p.querySelectorAll('.ce, .cref, .cl, .rcap'), {opacity: 0}, {opacity: 1, duration: .4, stagger: .08}, at + 1.1);
};
const fadeIn = sel => (t, p, at) => t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .3}, at)
  .fromTo(p.querySelectorAll(sel), {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .45, stagger: .1, ease: 'power3.out'}, at + .05);

/* rung 1 proof: the backbone check against DINOv2 (results/ladder_summary.csv) */
function backboneCheck(){
  const r1 = N && N.rungs && N.rungs['1'], d = r1 && r1.differences && r1.differences['sop_v1/val'] && r1.differences['sop_v1/val'].recall_at_1_difference;
  const a = score(0, 'sop_v1/val'), b = score(1, 'sop_v1/val');
  return `${a && b ? `<div class="big"><b>+${f3(b.value - a.value)}</b><span>over rung 0, without training anything</span></div>` : ''}
    ${d ? `<div class="pf"><i></i><span>Why DINOv3: it beats DINOv2-small by <b>+${f3(d.value)}</b> (95% interval +${f3(d.ci_low)} to +${f3(d.ci_high)}), both used as they are.</span></div>` : ''}`;
}
/* rung 2 proof: why a classifier on top makes it worse */
function probeWhy(){
  const a = score(1, 'sop_v1/val'), b = score(2, 'sop_v1/val');
  return `${a && b ? `<div class="big drop"><b>−${f3(a.value - b.value)}</b><span>below rung 1: a step back, shown, not hidden</span></div>` : ''}
    <div class="pf"><i></i><span>It learns to name the <b>training</b> products. The products we test on are all new ones, so naming them does not help.</span></div>`;
}
/* rung 4 proof: a drawn diagram of batch-hard mining (not data) */
function hardBatch(){
  const tile = (x, y, c, hard) => `<g transform="translate(${x} ${y})"><rect class="bt ${c}${hard ? ' hard' : ''}" width="34" height="34" rx="7"/>${hard ? '<rect class="bh" x="-4" y="-4" width="42" height="42" rx="10"/>' : ''}</g>`;
  return `<svg class="hardb" width="240" height="134" viewBox="0 0 240 134" preserveAspectRatio="xMinYMin meet" aria-label="Drawn diagram of hardest-pair mining">
    <text class="st" x="0" y="11">your photo</text><text class="st" x="92" y="11">same product</text>
    ${tile(0, 22, 'me', false)}
    ${tile(92, 22, 'pos', false)}${tile(140, 22, 'pos', false)}${tile(188, 22, 'pos hardpos', true)}
    <text class="st" x="92" y="82">other products</text>
    ${tile(92, 94, 'neg', false)}${tile(140, 94, 'neg hardneg', true)}${tile(188, 94, 'neg', false)}
    <path class="ba" d="M38 39C70 39 160 30 186 37"/><path class="ba" d="M38 45C70 70 120 106 138 110"/>
  </svg><p class="rcap">Drawn diagram. Ringed: the same-product photo that looks least alike, and the other product that looks most alike.</p>`;
}
/* rung 5 proof: the five losses, one full run each (results/rung5_losses.csv) */
function lossBars(){
  const rows = (D.rung5 || []).slice().sort((a, b) => b.val_recall_at_1 - a.val_recall_at_1);
  if (!rows.length) return '<p class="rmiss">Loss table not exported yet.</p>';
  return `<div class="lossb">${rows.map((r, i) => `<div class="lb${i ? '' : ' win'}"><span>${r.version}</span><span class="ltrack"><i class="lbar" style="width:${axp(r.val_recall_at_1)}%"></i></span><b>${f3(r.val_recall_at_1)}</b></div>`).join('')}</div>
    <p class="rcap">One full run each, after tuning each loss. Triplet won; the rung's number is its mean over 3 seeds.</p>`;
}

const catOnly = n => { const c = k => score(k, 'sop_v1/val'); let p = null; for (let k = n - 1; k >= 0; k--) if (c(k)) { p = c(k).value; break; } return bar('score', c(n), p); };
const SUB = 'How often the right product comes first (5,896 searches, products it never saw). <span class="pinkt">Pink: trained by us.</span>';

/* =====================================================================
   Rungs 0–2 · where to start
   ===================================================================== */
rungSlide('rungs02', {
  kicker: 'Rungs 0–2',
  title: 'Where to start',
  lead: 'Start from a model that has already seen a lot of pictures. Training from nothing, or adding a simple classifier, does worse.',
  get tags(){
    const a = score(0, 'sop_v1/val'), b = score(1, 'sop_v1/val'), c = score(2, 'sop_v1/val');
    return [a && b ? [`Pretraining: +${f3(b.value - a.value)} before we train anything`, true] : null,
            b && c ? [`A classifier on top: −${f3(b.value - c.value)}`, false] : null].filter(Boolean);
  },
  note: 'Rung 0 is the only model trained from nothing. Every later rung starts from the pretrained DINOv3-small.',
  h3: 'Recall@1 on SOP validation products', sub: SUB,
  rungs: [0, 1, 2],
  get cols(){ return {
    0: {name: 'From scratch', who: 'trained by us, no pretraining', us: true,
        what: 'A ResNet-18 that starts from random numbers and learns only from SOP.', bars: catOnly(0), proof: curve(0, 'Rung 0 learning, epoch by epoch: it never reaches the untrained rung 1.')},
    1: {name: 'Pretrained, as it is', who: 'pretrained (DINOv3-small)', us: false,
        what: 'DINOv3-small used as it is: each photo becomes 384 numbers, and the nearest match wins.', bars: catOnly(1), proof: backboneCheck()},
    2: {name: 'Linear probe', who: 'pretrained + probe trained by us', us: true,
        what: 'Keep the model frozen and train a small classifier on top of its numbers.', bars: catOnly(2), proof: probeWhy()}
  }; },
  get ro(){ const b = score(1, 'sop_v1/val'); return [['metric', 'Recall@1, validation'], ['data', 'SOP, 5,896 searches'], ['best here', b ? `rung 1, ${f3(b.value)}` : '—'], ['lesson', 'start pretrained', 'hot']]; },
  proofIn: [curveIn, fadeIn('.big, .pf'), fadeIn('.big, .pf')]
});

/* =====================================================================
   Rungs 3–5 · teach it to compare
   ===================================================================== */
rungSlide('rungs35', {
  kicker: 'Rungs 3–5',
  title: 'Teach it to compare',
  lead: 'Now we train the top of the model ourselves. The biggest jump comes from training on the hardest lookalikes.',
  get tags(){
    const a = score(3, 'sop_v1/val'), b = score(4, 'sop_v1/val'), r = (D.rung5 || []).slice().sort((x, y) => y.val_recall_at_1 - x.val_recall_at_1);
    return [a && b ? [`Hardest pairs: +${f3(b.value - a.value)}, the biggest jump`, true] : null,
            r.length > 1 ? [`Five losses: ${r[0].version} and ${r[1].version} almost tie`, false] : null].filter(Boolean);
  },
  note: 'From here on, the last 2 of the 12 blocks and a small head are trained by us; the first 10 stay as Meta trained them.',
  h3: 'Recall@1 on SOP validation products', sub: SUB,
  rungs: [3, 4, 5],
  get cols(){ return {
    3: {name: 'Fine-tune the last 2 blocks', who: 'last 2 blocks + head by us', us: true,
        what: 'Train the top 2 blocks and a head with triplets: your photo, the same product, another product.', bars: catOnly(3), proof: curve(3, 'Rung 3, epoch by epoch: it starts below rung 1 (the head is new) and ends above it.')},
    4: {name: 'Train on the hardest lookalikes', who: 'last 2 blocks + head by us', us: true,
        what: 'In each batch, learn from the most confusing pairs instead of random ones.', bars: catOnly(4), proof: hardBatch()},
    5: {name: 'Best of five losses', who: 'last 2 blocks + head by us', us: true,
        what: 'Five ways to score training (losses), each tuned with Optuna. The best one is kept.', bars: catOnly(5), proof: lossBars()}
  }; },
  get ro(){ const a = score(3, 'sop_v1/val'), b = score(4, 'sop_v1/val'), c = score(5, 'sop_v1/val'); return [['metric', 'Recall@1, validation'], ['data', 'SOP, 5,896 searches'], ['best here', c ? `rung 5, ${f3(c.value)}` : '—'], ['biggest jump', a && b ? `hardest pairs, +${f3(b.value - a.value)}` : '—', 'hot']]; },
  proofIn: [curveIn, fadeIn('.bt, .bh, .ba, .rcap'), fadeIn('.lb, .rcap')]
});

/* =====================================================================
   Rungs 6–8 · make it work in a real room
   ===================================================================== */
/* rung 6 proof: the ten fine-tuning styles, catalogue (x) vs moved item (y), and the blend path */
function styleScatter(){
  const rows = (D.rung6 || []).filter(r => r.seed === 0);
  const styles = rows.filter(r => r.kind === 'style'), blends = rows.filter(r => r.kind === 'blend');
  if (!styles.length) return '<p class="rmiss">Style table not exported yet.</p>';
  const W = 240, H = 150, x0 = .845, x1 = .955, y0 = .3, y1 = .68;
  const X = v => (34 + (v - x0) / (x1 - x0) * (W - 44)).toFixed(1), Y = v => (H - 26 - (v - y0) / (y1 - y0) * (H - 38)).toFixed(1);
  const win = styles.find(r => r.version === 'last 2 blocks'), top = styles.slice().sort((a, b) => b.val_recall_at_1 - a.val_recall_at_1)[0];
  const alpha = r => +(r.version.match(/a = ([\d.]+)/) || [])[1];
  const path = win ? [win, ...blends.slice().sort((a, b) => alpha(b) - alpha(a))] : [];
  const chosen = blends.find(r => alpha(r) === .5);
  const lbl = (r, txt, dx, dy, anchor = 'start', cls = '') => `<text class="sl ${cls}" x="${+X(r.val_recall_at_1) + dx}" y="${+Y(r.moved_recall_at_1) + dy}" text-anchor="${anchor}">${txt}</text>`;
  return `<svg class="scatter" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMinYMin meet" aria-label="Ten fine-tuning styles: catalogue score against moved-item score">
    ${[.85, .9].map(v => `<line class="sg" x1="${X(v)}" x2="${X(v)}" y1="8" y2="${H - 26}"/><text class="st" x="${X(v)}" y="${H - 12}" text-anchor="middle">${v.toFixed(2)}</text>`).join('')}
    ${[.4, .5, .6].map(v => `<line class="sg" x1="34" x2="${W - 8}" y1="${Y(v)}" y2="${Y(v)}"/><text class="st" x="28" y="${+Y(v) + 4}" text-anchor="end">${v.toFixed(1)}</text>`).join('')}
    <text class="sa" x="${W - 8}" y="${H - 1}" text-anchor="end">catalogue →</text>
    <text class="sa" x="4" y="9">moved ↑</text>
    ${styles.map(r => `<circle class="sd${r === win ? ' win' : ''}" cx="${X(r.val_recall_at_1)}" cy="${Y(r.moved_recall_at_1)}" r="${r === win ? 5 : 4}"/>`).join('')}
    ${path.length > 1 ? `<path class="sp" d="M${path.map(r => `${X(r.val_recall_at_1)} ${Y(r.moved_recall_at_1)}`).join('L')}"/>` : ''}
    ${blends.map(r => `<circle class="sb${r === chosen ? ' on' : ''}" cx="${X(r.val_recall_at_1)}" cy="${Y(r.moved_recall_at_1)}" r="${r === chosen ? 6.5 : 3.5}"/>`).join('')}
    ${top ? lbl(top, top.version, 8, 4) : ''}
    ${win ? lbl(win, 'last 2', -8, 12, 'end') : ''}
    ${chosen ? lbl(chosen, '50% blend, chosen', -2, -11, 'middle', 'pk') : ''}
  </svg><p class="rcap">One dot per style, one run each. Pink: the winner blended back toward the original.</p>`;
}
/* rung 7 proof: real training pictures made by the rung 7 augmentation (git-ignored), or a drawn stand-in */
const TILES = [['1_tilt', 'tilt, crop, room'], ['2_blur', 'motion blur, noise'], ['3_room', 'new room, lamp'], ['4_lamp', 'new room, warm lamp']];
const augTiles = () => `<div class="r7tiles">${TILES.map(([f, l], i) => `<figure><img src="media/photos/rung7/${f}.jpg" alt="" onerror="this.closest('.r7tiles').classList.add('fb')"><span class="fbi f${i}" style="background-image:url(${ZEN.BOTTLES ? ZEN.BOTTLES.src : 'photos/bottles.jpg'})"></span><figcaption>${l}</figcaption></figure>`).join('')}</div>
  <p class="rcap"><span class="real">Real rung 7 training pictures.</span><span class="drawn">Stand-in drawn in the browser.</span></p>`;
/* rung 8 proof: CORe50's 11 sessions and how rung 8 uses them */
const sessions = () => {
  const kind = s => [3, 7, 10].includes(s) ? 'test' : s === 11 ? 'check' : 'train';
  return `<div class="sess">${Array.from({length: 11}, (_, i) => `<i class="${kind(i + 1)}"><b>${i + 1}</b></i>`).join('')}</div>
    <ul class="sesskey"><li><i class="train"></i>7 sessions: trained on</li><li><i class="check"></i>1 check session: settings chosen on it</li><li><i class="test"></i>3 test sessions: never used</li></ul>`;
};

rungSlide('rungs68', {
  kicker: 'Rungs 6–8',
  title: 'Make it work in a real room',
  get lead(){ return 'We gave up a little on catalogue photos to get much better at finding your item after it has moved.'; },
  get tags(){
    const m6 = moved(6), m7 = moved(7), m8 = moved(8);
    const c5 = score(5, 'sop_v1/val'), c6 = score(6, 'sop_v1/val'), c7 = score(7, 'sop_v1/val'), c8 = score(8, 'sop_v1/val');
    const cLast = c8 || c7;
    return [
      m6 && m7 ? [`Moved items: ${f3(m6.value)} → ${f3(m7.value)}${m8 ? ` → ${f3(m8.value)}` : ''}`, true] : null,
      c5 && cLast ? [`Catalogue: ${f3(c5.value)} → ${f3(cLast.value)}, the price we paid`, false] : null,
      m6 && m7 && m8 && c6 && c7 && c8
        ? [`Combined average: ${f3((c6.value + m6.value) / 2)} → ${f3((c7.value + m7.value) / 2)} → ${f3((c8.value + m8.value) / 2)}`, true]
        : (m6 && m7 && c6 && c7 ? [`Gap between the two: ${f3(c6.value - m6.value)} → ${f3(c7.value - m7.value)}`, false] : null)
    ].filter(Boolean);
  },
  note: 'Rungs 6 to 8 are chosen on the average of both scores, so a small catalogue dip is accepted on purpose. All scores are validation scores.',
  h3: 'Two questions, one model',
  sub: '<b>Catalogue</b>: SOP products it never saw. <span class="pinkt"><b>Moved</b>: a CORe50 item taught in one place, found in another</span>.',
  rungs: [6, 7, 8],
  two: true,
  get cols(){
    const c = n => score(n, 'sop_v1/val'), prevC = n => { for (let k = n - 1; k >= 0; k--) if (c(k)) return c(k).value; return null; };
    const two = n => !c(n) && !moved(n) ? '<div class="rbar none"><span class="rl">both scores</span><span class="rnow"><i></i>training now</span></div>'
      : bar('catalogue', c(n), prevC(n)) + bar('moved', moved(n), moved(n - 1) ? moved(n - 1).value : null, 'moved');
    return {
      6: {name: 'Fine-tuning style + blend', who: 'trained by us, then blended', us: true,
          what: 'Tried 10 ways to fine-tune, then mixed the winner 50/50 with the original weights.', bars: two(6), proof: styleScatter()},
      7: {name: 'Head-camera augmentation', who: 'trained by us', us: true,
          what: 'Trained on pictures made to look like the glasses: blur, dim lamps, tilt, a new room behind.', bars: two(7), proof: augTiles()},
      8: {name: 'Second stage on CORe50', who: 'trained by us', us: true,
          what: 'Train again on real objects filmed in 7 places, with 10× smaller steps.', bars: two(8), proof: sessions()}
    };
  },
  ro: [['catalogue', 'SOP, never seen'], ['moved', 'CORe50, new place', 'hot'], ['metric', 'Recall@1, validation'], ['chosen on', 'average of both']],
  proofIn: [
    (t, p, at) => {
      t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .4}, at)
       .fromTo(p.querySelectorAll('.sd'), {opacity: 0, scale: 0, transformOrigin: '50% 50%', transformBox: 'fill-box'}, {opacity: 1, scale: 1, duration: .4, stagger: .05, ease: 'back.out(2)'}, at + .1);
      const sp = p.querySelector('.sp');
      if (sp) { const L = sp.getTotalLength ? sp.getTotalLength() : 200; t.fromTo(sp, {strokeDasharray: L, strokeDashoffset: L}, {strokeDashoffset: 0, duration: .9, ease: 'power2.inOut'}, at + .7); }
      t.fromTo(p.querySelectorAll('.sb, .sl, .rcap'), {opacity: 0}, {opacity: 1, duration: .4, stagger: .08}, at + 1.2);
    },
    (t, p, at) => {
      t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .3}, at)
       .fromTo(p.querySelectorAll('figure'), {opacity: 0, y: 14, scale: .92}, {opacity: 1, y: 0, scale: 1, duration: .55, stagger: .12, ease: 'power3.out'}, at + .05)
       .fromTo(p.querySelector('.rcap'), {opacity: 0}, {opacity: 1, duration: .4}, at + .6);
    },
    (t, p, at) => {
      t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .3}, at)
       .fromTo(p.querySelectorAll('.sess i'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .3, stagger: .05}, at + .05)
       .fromTo(p.querySelectorAll('.sesskey li'), {opacity: 0, x: -8}, {opacity: 1, x: 0, duration: .35, stagger: .1}, at + .6);
    }
  ]
});
})();
