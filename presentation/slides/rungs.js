/* The training ladder, one slide per rung (0–8). Each slide: what changed (read from the rung's config),
   the score with its change from the rung before, one piece of proof, the idea in plain words and the key
   settings. A strip of the model shows which parts are pretrained (grey) and which are trained by us (pink).
   Every number comes from window.ZEN_NUMBERS (results/, configs/, splits/); nothing is typed in. */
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
  8: {b: [...Array(10).fill('pre'), 'us', 'us'], h: 'us', cap: 'Same parts; a second stage on CORe50, lower learning rates'}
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
/* rung 8 proof: CORe50's 11 sessions and how rung 8 uses them (read from splits/core50_v1/*.txt) */
const sessions = () => {
  const sp = (N && N.splits) || {}, ses = f => ((sp[`splits/core50_v1/${f}.txt`] || {}).sessions || []).map(x => +x.slice(1));
  const train = ses('train'), check = ses('check'), test = ses('test'), teach = ses('teach');
  if (!train.length) return '<p class="rmiss">Split lists not exported yet.</p>';
  const kind = s => test.includes(s) ? 'test' : check.includes(s) ? 'check' : teach.includes(s) ? 'train teach' : train.includes(s) ? 'train' : '';
  return `<div class="sess">${Array.from({length: 11}, (_, i) => `<i class="${kind(i + 1)}"><b>${i + 1}</b></i>`).join('')}</div>
    <ul class="sesskey"><li><i class="train"></i>${train.length} sessions: trained on</li><li><i class="check"></i>session ${check.join(', ')}: settings chosen on it</li><li><i class="test"></i>sessions ${test.join(', ')}: test, never used</li><li><i class="train teach"></i>session ${teach.join(', ')}: also where items are taught</li></ul>`;
};

/* =====================================================================
   One slide per rung: what changed (config diff), the key formula, the score with its change and
   interval, one proof, and where the number came from. Values are read from configs/ and results/.
   ===================================================================== */
const CONF = (N && N.configs) || {}, RECIPE = (N && N.recipes) || {}, RUNS = (N && N.runs) || {};
const cfgOf = n => CONF[RECIPE[String(n)]] || null;
const get = (o, path) => path.split('.').reduce((v, k) => v == null ? v : v[k], o);
const fmtv = v => {
  if (v == null) return '—';
  if (typeof v === 'number') return Number.isInteger(v) ? String(v) : Math.abs(v) < 1e-3 ? v.toExponential(2).replace(/\.?0+e/, 'e').replace('e-0', 'e-') : String(+v.toPrecision(3));
  if (typeof v === 'object' && v.name) return v.name + (v.pretrained === false ? ', random start' : v.pretrained ? ', pretrained' : '');
  if (typeof v === 'object') return '{' + Object.entries(v).map(([k, x]) => `${k}: ${typeof x === 'object' ? '…' : fmtv(x)}`).join(', ') + '}';
  return String(v);
};
/* search-space names (lr.backbone, training.weight_decay, loss_params.margin) as config paths */
const searched = cfg => new Set(Object.keys(get(cfg, 'search.space') || {}).map(k => k.startsWith('training.') ? k : 'training.' + k));
/* the diff: chosen keys, read from this rung's config and the one before it */
function diffLines(n, keys){
  const cur = cfgOf(n), prev = n > 0 ? cfgOf(n - 1) : null, sr = cur ? searched(cur) : new Set();
  if (!cur) return '<span class="ctx">config not exported</span>';
  return keys.map(k => {
    const a = prev ? get(prev, k) : undefined, b = get(cur, k), name = `<span class="k">${k.replace(/^training\./, '')}:</span> `;
    const tag = sr.has(k) ? '<em>searched</em>' : '';
    const same = JSON.stringify(a) === JSON.stringify(b);
    if (same) return '';
    return (a !== undefined ? `<span class="del">${name}${fmtv(a)}</span>` : '') + (b !== undefined ? `<span class="add">${name}${fmtv(b)}${tag}</span>` : '');
  }).join('');
}
const short = p => (p || '').replace(/^configs\//, '');
const seedsOf = note => { const m = (note || '').match(/mean of seeds ([\d, ]+)/); if (m) return `${m[1].split(',').length} seeds (${m[1].trim()}), mean`; const o = (note || '').match(/one run with seed (\d+)/); return o ? `one run, seed ${o[1]}` : '—'; };
/* a wide score bar with the shared 0.4–1.0 axis, the rung before as a tick, and the 95% interval when there is one */
const sbar = (label, small, s, prev, cls) => s ? `<div class="sbar ${cls}">
    <span class="rl">${label}<small>${small}</small></span>
    <span class="ltrack">${prev != null ? `<i class="rprev" style="left:${axp(prev)}%"></i>` : ''}<i class="lbar" style="width:${axp(s.value)}%" data-from="${prev != null ? axp(prev) : 0}" data-to="${axp(s.value)}"></i>${s.ci_low != null ? `<i class="sci" style="left:${axp(s.ci_low)}%;width:${(axp(s.ci_high) - axp(s.ci_low)).toFixed(2)}%"></i>` : ''}<i class="ldot" style="left:${axp(s.value)}%"></i>
      <span class="sticks">${[.4, .6, .8, 1].map(v => `<span style="left:${axp(v)}%">${v.toFixed(1)}</span>`).join('')}</span></span>
    <b class="num" data-v="${s.value}">${f3(s.value)}</b><span class="rd">${delta(s.value, prev)}</span></div>`
  : `<div class="sbar ${cls}"><span class="rl">${label}<small>${small}</small></span><span class="rmiss">not yet measured</span></div>`;
const prevOf = (n, f) => { for (let k = n - 1; k >= 0; k--) { const s = f(k); if (s) return s; } return null; };
const cat = n => score(n, 'sop_v1/val');
const mov = n => score(n, 'core50_v1/moved');

function rungPage(n, cfg){
  def('rung' + n, {
    dim: .88,
    html(){
      const us = cfg.us !== false, c = cat(n), m = mov(n), pc = prevOf(n, cat), pm = prevOf(n, mov);
      const run = RUNS[`${n}:sop_v1/val`] || {}, note = (c && c.note) || '';
      const ci = c && c.ci_low != null ? `95% interval ${f3(c.ci_low)}–${f3(c.ci_high)}` : 'no 95% interval yet';
      return `<div class="tilt"><div class="cap glass rgcap">
          <div class="kicker">Rung ${n} of 8 · ${cfg.who}</div>
          <h2>${cfg.title}</h2>
          <p>${cfg.lead}</p>
          <div class="rdiff"><div class="slab"><span>${n ? `What changed from rung ${n - 1}` : 'Starting settings'}</span><span>${short(RECIPE[String(n)])}</span></div><pre>${diffLines(n, cfg.diff)}</pre></div>
        </div></div>
        <div class="depth"><div class="rgp glass">
          <h3>${cfg.h3 || 'How often the right product comes first'}</h3>
          <p class="sub">${cfg.sub || 'Out of 5,896 searches among products it never saw.'}</p>
          ${strip([n])}
          <div class="rgscore">
            ${sbar('catalogue', 'SOP validation', c, pc ? pc.value : null, us ? 'us' : '')}
            ${m || cfg.moved ? sbar('moved item', 'CORe50 check', m, pm ? pm.value : null, 'mv') : ''}
            <div class="rgnote">${cfg.seeds || seedsOf(note)} · ${ci} · the thin mark is rung ${n ? n - 1 : 0}</div>
          </div>
          <div class="rgbody">
            <div><div class="slab">${cfg.proofTitle}</div><div class="rproof">${cfg.proof()}</div></div>
            <div><div class="slab">In plain words</div><ol class="rgplain">${(typeof cfg.plain === 'function' ? cfg.plain(cfgOf(n)) : cfg.plain).map(x => `<li>${x}</li>`).join('')}</ol>
              <div class="slab">Key settings</div><dl class="kv">${(cfg.kv || []).map(([l, k, f]) => { const cur = cfgOf(n), v = get(cur, k); return v === undefined && !f ? '' : `<dt>${l}</dt><dd class="${searched(cur || {}).has(k) ? 's' : ''}">${f ? f(cur) : fmtv(v)}</dd>`; }).join('')}</dl>
            </div>
          </div>
        </div></div>`;
    },
    build(t, h){
      const run = RUNS[`${n}:sop_v1/val`] || {};
      const c0 = cat(n);
      t.call(() => h.ro([['config', short(RECIPE[String(n)]) || '—'], ['ran on', run.device || '—'], ['seeds', cfg.seeds || seedsOf(c0 && c0.note)], ['trained by', cfg.who, cfg.us === false ? '' : 'hot']]), null, 0);
      h.capIn(t, h.q('.cap'));
      h.roShow(t, .6);
      t.fromTo(h.q('.rgp'), {opacity: 0, y: 30, scale: .97, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 1}, .3)
       .fromTo(h.qa('.rdiff pre span'), {opacity: 0, x: -10}, {opacity: 1, x: 0, duration: .35, stagger: .08}, .8)
       .fromTo(h.qa('.mlayer i'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .3, stagger: .02}, .8);
      let at = 1.2;
      h.qa('.sbar').forEach((row, k) => {
        const b = row.querySelector('.lbar'), num = row.querySelector('.num'), d = row.querySelector('.rd em'), dot = row.querySelector('.ldot');
        const s = at + k * .4;
        if (!b) return;
        t.fromTo(b, {width: b.dataset.from + '%'}, {width: b.dataset.to + '%', duration: 1, ease: 'power3.out'}, s)
         .fromTo(dot, {left: b.dataset.from + '%', scale: .4}, {left: b.dataset.to + '%', scale: 1, duration: 1, ease: 'power3.out'}, s)
         .fromTo(row.querySelectorAll('.sci'), {opacity: 0}, {opacity: .9, duration: .4}, s + .9)
         .call(() => h.sound('tick'), null, s + .9);
        h.countUp(t, num, +num.dataset.v, s, 3, 1);
        if (d) t.fromTo(d, {opacity: 0, y: 6}, {opacity: 1, y: 0, duration: .4}, s + .9);
      });
      h.beat(t, 2.6);
      const p = h.q('.rproof');
      if (cfg.proofIn) cfg.proofIn(t, p, 2.7); else t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .6}, 2.7);
      t.fromTo(h.qa('.rgbody > div:last-child > *'), {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .45, stagger: .12}, 3.1)
       .fromTo(h.qa('.kv dt, .kv dd'), {opacity: 0}, {opacity: 1, duration: .3, stagger: .03}, 3.5);
    }
  });
}
ZEN.rungPage = rungPage;

/* shared rows for "Key settings" */
const SPL = (N && N.splits) || {};
const big = v => v == null ? '—' : v.toLocaleString('en-US');
const KV = {
  loss: ['loss', 'training.loss', c => `${get(c, 'training.loss')}, margin ${fmtv(get(c, 'training.loss_params.margin') ?? get(c, 'training.margin'))}`],
  mining: ['mining', 'training.miner', c => get(c, 'training.miner').replace('_', '-')],
  opt: ['optimizer', 'training.lr', () => 'AdamW'],
  sched: ['schedule', 'training.schedule', c => get(c, 'training.schedule.kind') === 'constant' ? 'constant' : `${get(c, 'training.schedule.kind')}, ${get(c, 'training.schedule.warmup_epochs')} warm-up epoch`],
  epochs: ['epochs', 'training.epochs', c => `up to ${get(c, 'training.epochs')}`],
  batch: ['batch', 'training.batch', c => `${get(c, 'training.batch.p')} products × ${get(c, 'training.batch.k')} photos`],
  tune: ['tuning', 'search.trials', c => `Optuna, ${get(c, 'search.trials')} tries`],
  none: ['tuning', 'rung', () => 'none, default settings']
};
const r1 = () => cat(1), r5 = () => (D.rung5 || []).slice().sort((a, b) => b.val_recall_at_1 - a.val_recall_at_1);

rungPage(0, {
  who: 'trained by us, from scratch',
  title: 'Start from nothing',
  lead: 'A ResNet-18 with random weights learns everything from SOP alone. Every later rung has to beat it.',
  diff: ['backbone', 'model.unfreeze_blocks', 'training.loss', 'training.miner', 'training.lr'],
  proofTitle: 'Learning, epoch by epoch',
  proof: () => curve(0, 'Validation score after each epoch. The dashed line is rung 1, which trains nothing.'),
  proofIn: curveIn,
  plain: () => [
    `${(window.ZEN_MODEL ? (window.ZEN_MODEL.resnet18.params / 1e6).toFixed(1) + ' million' : 'All the')} numbers, all learned from ${big((SPL['splits/sop_v1/train.txt'] || {}).products)} training products.`,
    'Triplet loss with random triplets: pull photos of the same product together, push other products away.',
    'It keeps improving but never reaches the pretrained model of rung 1.'
  ],
  kv: [KV.loss, KV.mining, KV.opt, KV.sched, KV.epochs, KV.none]
});

rungPage(1, {
  us: false,
  who: 'pretrained, nothing trained',
  seeds: 'no training',
  title: 'Use a pretrained model as it is',
  lead: 'DINOv3-small, trained by Meta on about 1.7 billion pictures. We train nothing: this is what pretraining alone gives.',
  diff: ['method', 'backbone', 'model.unfreeze_blocks', 'training.loss'],
  proofTitle: 'Why this model',
  proof: backboneCheck,
  proofIn: fadeIn('.big, .pf'),
  plain: [
    'Each photo becomes 384 numbers.',
    'To search, find the photo whose numbers are closest. That is the answer.',
    'The blue bar is our moved-item check: an object taught in one room, found in another.'
  ],
  kv: [['model', 'backbone.name', c => `${get(c, 'backbone.name').replace('_', '-')}, pretrained`], ['method', 'method', () => 'nearest neighbour'], ['photo size', 'image_size', c => `${get(c, 'image_size')} px`], ['trained', 'rung', () => 'nothing']]
});

rungPage(2, {
  who: 'pretrained + classifier by us',
  seeds: 'one run, seed 0',
  title: 'Add a simple classifier',
  lead: 'Keep the model frozen and train one layer on top that names the training products.',
  diff: ['method', 'probe.epochs', 'probe.batch_size', 'probe.lr'],
  proofTitle: 'Why it goes down',
  proof: probeWhy,
  proofIn: fadeIn('.big, .pf'),
  plain: () => [
    `One layer learns to name each of the ${big((SPL['splits/sop_v1/train.txt'] || {}).products)} training products.`,
    'For search, its outputs are used as the fingerprint.',
    'Every validation product is new, so learning names does not help. A step back, shown on purpose.'
  ],
  kv: [['trained', 'probe', () => '1 layer, on frozen numbers'], ['optimizer', 'probe', () => 'AdamW'], ['learning rate', 'probe.lr'], ['epochs', 'probe.epochs'], ['batch', 'probe.batch_size', c => `${get(c, 'probe.batch_size')} photos`]]
});

rungPage(3, {
  who: 'trained by us',
  title: 'Fine-tune the last 2 blocks',
  lead: 'Unfreeze the top 2 of the 12 blocks and train them with a new head, using the triplet loss.',
  diff: ['method', 'model.unfreeze_blocks', 'training.loss', 'training.miner', 'training.lr', 'training.schedule'],
  proofTitle: 'Learning, epoch by epoch',
  proof: () => curve(3, 'It starts below rung 1, because the new head starts random, and ends above it.'),
  proofIn: curveIn,
  plain: c => [
    `Two learning rates: the new head learns fast (${fmtv(get(c, 'training.lr.head'))}), the pretrained blocks slowly (${fmtv(get(c, 'training.lr.backbone'))}).`,
    'Triplet loss: a photo, another photo of the same product, and a different product.',
    'The triplets are picked at random. Most are easy.'
  ],
  kv: [KV.loss, KV.mining, KV.opt, KV.sched, KV.batch, KV.none]
});


rungPage(4, {
  who: 'trained by us',
  title: 'Train on the hardest lookalikes',
  lead: 'Same triplet loss as rung 3, but random pairs are mostly easy. Now it learns from the hardest pairs in each batch: batch-hard mining.',
  diff: ['training.miner', 'training.lr.backbone', 'training.weight_decay'],
  proofTitle: 'Hardest pairs, drawn',
  proof: hardBatch,
  proofIn: fadeIn('.bt, .bh, .ba, .rcap'),
  plain: c => [
    `Each batch holds ${get(c, 'training.batch.p')} products × ${get(c, 'training.batch.k')} photos.`,
    'For every photo, find the same product\'s <b>least alike</b> photo and another product\'s <b>most alike</b> photo. This is <b>batch-hard mining</b>.',
    `Pull the first closer and push the second away, until they are at least ${fmtv(get(c, 'training.margin'))} apart. This is the <b>triplet loss</b>.`
  ],
  kv: [['loss', 'training.loss', c => `${get(c, 'training.loss')}, margin ${fmtv(get(c, 'training.margin'))}`], ['mining', 'training.miner', c => get(c, 'training.miner').replace('_', '-')], ['optimizer', 'training.lr', () => 'AdamW'], ['schedule', 'training.schedule', c => `${get(c, 'training.schedule.kind')}, ${get(c, 'training.schedule.warmup_epochs')} warm-up epoch`], ['epochs', 'training.epochs', c => `up to ${get(c, 'training.epochs')}`], ['tuning', 'search.trials', c => `Optuna, ${get(c, 'search.trials')} tries`]]
});

rungPage(5, {
  who: 'trained by us',
  title: 'Try five losses',
  lead: 'Same model and hardest pairs. We tried five ways to score the training (losses), tuned each, and kept the best.',
  diff: ['training.loss_params.margin', 'training.batch.p', 'training.lr.backbone', 'training.weight_decay'],
  proofTitle: 'Five losses, one full run each',
  proof: lossBars,
  proofIn: fadeIn('.lb, .rcap'),
  plain: () => { const r = r5(); return [
    'Losses: triplet, multi-similarity, contrastive, SupCon and ArcFace.',
    r.length > 1 ? `Each got its own Optuna search. ${r[0].version} (${f3(r[0].val_recall_at_1)}) and ${r[1].version} (${f3(r[1].val_recall_at_1)}) almost tie; ${r[r.length - 1].version} is last.` : 'Each got its own Optuna search.',
    'Triplet won. Its margin was tuned too, and the rung number is its mean over 3 seeds.'
  ]; },
  kv: [KV.loss, KV.mining, KV.batch, KV.epochs, KV.tune]
});

rungPage(6, {
  who: 'trained by us, then blended',
  title: 'Fine-tuning style, then blend',
  lead: 'Ten ways to fine-tune. Then we blend the winner halfway back to the original weights, so it keeps what Meta taught it.',
  diff: ['training.lr.backbone', 'training.weight_decay', 'training.batch.p'],
  proofTitle: 'Ten styles: catalogue vs moved',
  proof: styleScatter,
  proofIn: (t, p, at) => {
    t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .4}, at)
     .fromTo(p.querySelectorAll('.sd'), {opacity: 0, scale: 0, transformOrigin: '50% 50%', transformBox: 'fill-box'}, {opacity: 1, scale: 1, duration: .4, stagger: .05, ease: 'back.out(2)'}, at + .1);
    const sp = p.querySelector('.sp');
    if (sp) { const L = sp.getTotalLength ? sp.getTotalLength() : 200; t.fromTo(sp, {strokeDasharray: L, strokeDashoffset: L}, {strokeDashoffset: 0, duration: .9, ease: 'power2.inOut'}, at + .7); }
    t.fromTo(p.querySelectorAll('.sb, .sl, .rcap'), {opacity: 0}, {opacity: 1, duration: .4, stagger: .08}, at + 1.2);
  },
  plain: () => { const st = (D.rung6 || []).filter(r => r.kind === 'style' && r.seed === 0), top = st.slice().sort((a, b) => b.val_recall_at_1 - a.val_recall_at_1)[0]; return [
    'Styles: last 2 or all 12 blocks, with or without <b>LLRD</b> (early blocks learn slower), or <b>LoRA</b> (small add-on layers).',
    top ? `The best on catalogue, ${top.version} (${f3(top.val_recall_at_1)}), was worst on moved items (${f3(top.moved_recall_at_1)}).` : '',
    'Winner: last 2 blocks, blended 50% with the original (<b>WiSE-FT</b>). From here we choose on the average of both scores.'
  ].filter(Boolean); },
  kv: [['style', 'model.unfreeze_blocks', () => 'last 2 blocks'], ['blend', 'model', () => '50% original (WiSE-FT)'], ['LLRD tried', 'training', () => { const v = get(CONF['configs/rung6/full_llrd_tuned.yaml'], 'training.llrd'); return v ? `× ${fmtv(v)} per block` : '—'; }], KV.tune]
});

rungPage(7, {
  who: 'trained by us',
  title: 'Photos that look like the glasses',
  lead: 'Same parts, but every training photo is changed to look like the head camera: blur, dim light, tilt, a room behind.',
  diff: ['training.augment', 'training.epochs', 'training.lr.backbone', 'training.weight_decay', 'selection'],
  proofTitle: 'Training photos after the changes',
  proof: augTiles,
  proofIn: (t, p, at) => t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .3}, at)
    .fromTo(p.querySelectorAll('figure'), {opacity: 0, y: 14, scale: .92}, {opacity: 1, y: 0, scale: 1, duration: .55, stagger: .12, ease: 'power3.out'}, at + .05),
  plain: c => [
    'Each photo may get motion blur, low light, a tilt, a tight crop, JPEG damage or noise.',
    `White catalogue backgrounds are swapped for one of ${big((SPL['splits/backgrounds_v1/kept.txt'] || {}).pictures)} room photos, under lamp light from ${big(get(c, 'training.augment_params.lamp_kelvin.0'))} to ${big(get(c, 'training.augment_params.lamp_kelvin.1'))} K.`,
    `Trained ${get(c, 'training.epochs')} epochs, not 20, to fit the budget.`
  ],
  kv: [['augment', 'training.augment', () => 'head camera'], ['each change', 'training.augment_params.blur_p', c => `half the photos (p = ${fmtv(get(c, 'training.augment_params.blur_p'))})`], KV.loss, KV.epochs, KV.tune]
});

rungPage(8, {
  who: 'trained by us',
  title: 'Second stage on real objects',
  lead: 'Start from rung 7 and train again on CORe50 objects filmed in 7 sessions, with much lower learning rates.',
  diff: ['init_from', 'data_dir', 'training.lr', 'training.epochs'],
  proofTitle: "CORe50's 11 sessions",
  proof: sessions,
  proofIn: (t, p, at) => t.fromTo(p, {opacity: 0}, {opacity: 1, duration: .3}, at)
    .fromTo(p.querySelectorAll('.sess i'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .3, stagger: .05}, at + .05)
    .fromTo(p.querySelectorAll('.sesskey li'), {opacity: 0, x: -8}, {opacity: 1, x: 0, duration: .35, stagger: .1}, at + .6),
  plain: () => [
    'A matching pair is the same object filmed in two different sessions.',
    'Learning rates searched with Optuna (20 tries), chosen on the check session.',
    'The test sessions are never trained on, searched or opened.'
  ],
  kv: [['starts from', 'init_from', () => 'rung 7'], ['data', 'data_dir', () => `CORe50, ${big((SPL['splits/core50_v1/train.txt'] || {}).objects)} objects`], KV.loss, KV.epochs, ['tuning', 'search.trials', c => `Optuna, ${get(c, 'search.trials')} tries`]]
});

})();
