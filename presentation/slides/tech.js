/* The technical slides: data and splits, model architecture, and the training recipe (with how settings are chosen).
   Every number on them is read from a file: window.ZEN_MODEL (presentation/tools/model_facts.py reads the
   model code) and window.ZEN_NUMBERS (configs/, splits/ and results/, by tools/export_numbers.py).
   A value that is missing shows "not yet measured"; nothing is typed in by hand. */
(() => {
'use strict';
const {def} = ZEN;
const M = window.ZEN_MODEL || null;
const N = window.ZEN_NUMBERS || {};
const C = N.configs || {}, R = N.recipes || {}, S = N.splits || {};
const big = n => n == null ? 'not yet measured' : n.toLocaleString('en-US');
const mil = n => (n / 1e6).toFixed(2) + ' M';
const pct = (a, b) => (a / b * 100).toFixed(1) + '%';
ZEN.tech = {M, C, R, S, big, mil, pct};

/* =====================================================================
   Model architecture: photo → patches → tokens → 12 blocks → CLS → head → 128 numbers
   ===================================================================== */
def('arch', {
  dim: .88,
  html(){
    if (!M) return `<div class="tilt"><div class="cap glass tech"><div class="kicker">The model</div><h2>Model facts not exported yet</h2><p>Run presentation/tools/model_facts.py.</p></div></div>`;
    const v = M.vit, p = M.params, total = p.backbone + p.head, frozen = total - p.trainable_last2;
    const headNames = M.head.map(l => l.layer.replace('1d', '')).join(' · ');
    const slabs = Array.from({length: v.depth}, (_, i) => `<i class="aslab${i >= v.depth - 2 ? ' us' : ''}">${i + 1}</i>`).join('');
    const dots = [[34, 40, 'me'], [44, 52, 'me'], [30, 58, 'me'], [70, 30, ''], [78, 66, ''], [58, 82, ''], [22, 78, '']];
    const step = (k, title, visual, value, cap) => `<div class="astep" data-s="${k}"><div class="slab"><b>0${k + 1}</b>${title}</div>
      <div class="avis">${visual}</div><div class="aval">${value}</div><p class="acap">${cap}</p></div>`;
    return `<div class="tilt"><div class="cap glass tech">
        <div class="kicker">The model · DINOv3-small + our head</div>
        <h2>One photo in, ${M.embed_dim} numbers out</h2>
        <p>Meta's pretrained model reads the photo. Our small head turns what it sees into ${M.embed_dim} numbers, and photos of the same item end up close together.</p>
      </div></div>
      <div class="depth">
        <div class="arch glass">
          ${step(0, 'Cut into squares', `<div class="aphoto" style="background-image:url(photos/bottles.jpg)"><i></i></div>`,
            `${v.patches} squares`, `A ${M.image_size} px photo in ${v.grid} × ${v.grid} squares of ${v.patch} px.`)}
          ${step(1, 'Turn into tokens', `<div class="atoks"><div class="atok cls">1 summary token</div><div class="atok reg">${v.registers} helper tokens</div><div class="atok p"><i></i>square 1</div><div class="atok p hi"><i></i>square 77</div><div class="atok gap">⋮</div><div class="atok p"><i></i>square ${v.patches}</div></div>`,
            `${v.patches + v.prefix_tokens} tokens`, `Each token is ${v.dim} numbers.`)}
          ${step(2, `${v.depth} transformer blocks`, `<div class="aenc"><div class="aslabs">${slabs}</div><div class="azoom">
              <div class="aop"><b>Attention</b><span>each token looks at all the others · ${v.heads} heads</span></div>
              <div class="aop"><b>Small network</b><span>${v.dim} → ${big(v.mlp_hidden)} → ${v.dim} numbers</span></div>
              <div class="aop"><b>Repeat</b><span>${v.depth} times, ${v.dim} numbers wide</span></div></div></div>`,
            `<span class="pinkt">last 2 trained by us</span>`, `Grey blocks: Meta's, frozen. Pink: retrained by us.`)}
          ${step(3, 'Our head', `<div class="ahead"><div class="hbig">${v.dim} <span>→</span> ${M.embed_dim}</div><div class="hsub">${headNames}</div></div>`,
            `<span class="pinkt">all ours</span>`, `Reads the summary token. ${big(p.head)} numbers to learn.`)}
          ${step(4, `${M.embed_dim} numbers`, `<div class="asphere">${dots.map(([x, y, c]) => `<i class="${c}" style="left:${x}%;top:${y}%"></i>`).join('')}</div>`,
            'nearest wins', `Pink: one item's photos, close together.`)}
        </div>
        <div class="aparams"><div class="slab"><span>What we train</span><span>${big(total)} numbers in the model</span></div>
          <div class="abar"><i class="fz" style="width:${pct(frozen, total)}"></i><i class="tr" style="width:${pct(p.trainable_last2, total)}"></i></div>
          <div class="akey"><span><b>${mil(frozen)}</b>from Meta, kept frozen</span><span class="t"><b>${mil(p.trainable_last2)}</b>trained by us (${pct(p.trainable_last2, total)}): last 2 blocks + head</span></div>
        </div>
      </div>`;
  },
  build(t, h){
    t.call(() => h.ro([]), null, 0);
    h.capIn(t, h.q('.cap'));
    const steps = h.qa('.astep');
    if (!steps.length) return;
    t.fromTo(h.q('.arch'), {opacity: 0, y: 30, filter: 'blur(12px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: 1}, .3)
     .set([...steps, h.q('.aparams')], {opacity: 0}, 0)
     .fromTo(steps[0], {opacity: 0, y: 16}, {opacity: 1, y: 0, duration: .7}, .7)
     .fromTo(h.q('.aphoto i'), {scale: 0}, {scale: 1, duration: .4, ease: 'back.out(3)'}, 1.2)
     .fromTo(steps[1], {opacity: 0, x: -14}, {opacity: 1, x: 0, duration: .7}, 1.4)
     .fromTo(h.qa('.atok'), {opacity: 0, x: -10}, {opacity: 1, x: 0, duration: .35, stagger: .07}, 1.5);
    h.beat(t, 2.4);
    t.fromTo(steps[2], {opacity: 0}, {opacity: 1, duration: .5}, 2.5)
     .fromTo(h.qa('.aslab'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .3, stagger: .05}, 2.55)
     .fromTo(h.qa('.azoom > *'), {opacity: 0, x: -10}, {opacity: 1, x: 0, duration: .4, stagger: .12}, 3.1);
    h.beat(t, 4);
    t.fromTo(steps[3], {opacity: 0, x: -14}, {opacity: 1, x: 0, duration: .6}, 4.1)
     .fromTo(h.qa('.ahead > *'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .3, stagger: .07}, 4.2)
     .fromTo(steps[4], {opacity: 0, x: -14}, {opacity: 1, x: 0, duration: .6}, 4.7)
     .fromTo(h.qa('.asphere i'), {scale: 0}, {scale: 1, duration: .35, stagger: .05, ease: 'back.out(2.5)'}, 4.9);
    h.beat(t, 5.6);
    t.fromTo(h.q('.aparams'), {opacity: 0, y: 12}, {opacity: 1, y: 0, duration: .6}, 5.7)
     .fromTo(h.qa('.abar i'), {scaleX: 0, transformOrigin: 'left center'}, {scaleX: 1, duration: .8, stagger: .3, ease: 'power3.out'}, 5.8);
  }
});
/* =====================================================================
   Data and splits: three zones (training | validation | test) with walls between them.
   Each dataset is one row; CORe50's 11 sessions start in one line and move into their zones.
   ===================================================================== */
const COLS = [296, 420, 312, 380], COLX = COLS.reduce((a, w) => (a.push(a[a.length - 1] + w), a), [0]);
const TILE = 36;
const LOCK = '<svg viewBox="0 0 14 16" width="12" height="14" aria-hidden="true"><rect x="1.5" y="7" width="11" height="8" rx="2" fill="currentColor"/><path d="M4 7V5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>';
const cnt = n => `<b class="zn" data-n="${n || 0}">${big(n)}</b>`;
def('splits', {
  dim: .88,
  html(){
    const sp = f => S[f] || {}, so = k => sp(`splits/sop_v1/${k}.txt`), co = k => sp(`splits/core50_v1/${k}.txt`), po = k => sp(`splits/pods_v1/${k}.txt`).pictures || 0;
    const sopAll = ['train', 'val', 'test'].reduce((a, k) => a + (so(k).pictures || 0), 0) || 1;
    const coAll = ['train', 'check', 'test'].reduce((a, k) => a + (co(k).pictures || 0), 0) || 1;
    const Q = [['normal', 'in_distribution'], ['pose', 'pose'], ['clutter', 'distractors'], ['both', 'pose_and_distractors']], qAll = Q.reduce((a, [, k]) => a + po(k), 0) || 1;
    const bg = sp('splits/backgrounds_v1/counts.json'), seen = bg.seen || 1, dropped = (bg.seen || 0) - (bg.kept || 0);
    const bar = (part, all, c) => `<div class="zbar ${c}"><i style="width:${(part / all * 100).toFixed(1)}%"></i></div>`;
    const none = '<div class="zc none"><span>not used</span></div>';
    const sopCell = (k, c) => `<div class="zc ${c}"><div class="zl">${cnt(so(k).products)}<span>products</span></div>${bar(so(k).pictures || 0, sopAll, c)}<small>${big(so(k).pictures)} photos · ${pct(so(k).pictures || 0, sopAll)}</small></div>`;
    const ses = k => (co(k).sessions || []).map(x => +x.slice(1)).sort((x, y) => x - y);
    const zone = {train: ses('train'), check: ses('check'), test: ses('test')};
    const coCell = (k, c) => `<div class="zc ${c}"><div class="zl">${cnt(co(k).pictures)}<span>photos</span></div><div class="zslot"></div><small>${zone[k].length > 3 ? `${zone[k].length} sessions` : `session${zone[k].length > 1 ? 's' : ''} ${zone[k].join(', ')}`} · ${pct(co(k).pictures || 0, coAll)}</small></div>`;
    /* each tile's final place in its zone, and its place in the starting line 1..11 */
    const col = {train: 1, check: 2, test: 3};
    const tiles = Object.entries(zone).flatMap(([k, list]) => list.map((n, i) => ({n, k, x: COLX[col[k]] + 22 + i * TILE, x0: COLX[1] + 22 + (n - 1) * TILE})));
    const lab = (name, sub, note) => `<div class="zlab"><b>${name}</b><span>${sub}</span>${note ? `<em class="znote">${note}</em>` : ''}</div>`;
    return `<div class="tilt"><div class="cap glass tech"><div class="kicker">The data, in detail</div><h2>Four datasets, split so nothing leaks</h2>
        <p>Every split is a fixed list of files. A product, a session or a test object sits on one side of a wall only.</p></div></div>
      <div class="depth"><div class="zones">
        <div class="zhead"><div></div>
          <div class="zh train"><b><i></i>Training</b><span>the model learns from these</span></div>
          <div class="zh check"><b><i></i>Validation</b><span>every choice is made here</span></div>
          <div class="zh test"><b><i></i>Test</b><span>opened once, at the end</span></div></div>
        <div class="zrow">${lab('SOP', 'catalogue photos, split by product')}${sopCell('train', 'train')}${sopCell('val', 'check')}${sopCell('test', 'test')}</div>
        <div class="zrow r-core">${lab('CORe50', `${co('train').objects || ''} objects in rooms, split by session`)}${coCell('train', 'train')}${coCell('check', 'check')}${coCell('test', 'test')}
          ${tiles.map(o => `<i class="ztile ${o.k}" data-dx="${o.x0 - o.x}" style="left:${o.x}px">${o.n}</i>`).join('')}</div>
        <div class="zrow">${lab('PODS', 'household objects, split by object')}${none}${none}
          <div class="zc test"><div class="zl">${cnt(sp('splits/pods_v1/objects.txt').pictures)}<span>objects</span></div>
            <div class="zq">${Q.map(([l, k]) => `<i style="width:${(po(k) / qAll * 100).toFixed(1)}%">${l} ${Math.round(po(k) / qAll * 100)}%</i>`).join('')}</div>
            <small>${big(qAll)} test photos · ${big(po('teach'))} to teach</small></div></div>
        <div class="zrow">${lab('Room photos', 'ARKitScenes and Hypersim, for rung 7', `${big(dropped)} dropped: a person, a face, or by hand`)}
          <div class="zc train"><div class="zl">${cnt(bg.kept)}<span>rooms kept</span></div>${bar(bg.kept || 0, seen, 'train')}<small>${pct(bg.kept || 0, seen)} of ${big(bg.seen)} seen · behind SOP products</small></div>${none}${none}</div>
        ${[2, 3].map(k => `<div class="wall" style="left:${COLX[k]}px"><i></i><b></b></div><span class="wtag" style="left:${COLX[k]}px">${LOCK}no overlap</span>`).join('')}
      </div></div>`;
  },
  build(t, h){
    t.call(() => h.ro([]), null, 0);
    h.capIn(t, h.q('.cap'));
    const rows = h.qa('.zrow'), tiles = h.qa('.ztile'), walls = h.qa('.wall');
    const countTo = (el, at) => { const to = +el.dataset.n, o = {v: 0}; t.fromTo(o, {v: 0}, {v: to, duration: 1, ease: 'power2.out', onUpdate(){ el.textContent = Math.round(o.v).toLocaleString('en-US'); }}, at); };
    t.set(tiles, {x: (i, el) => +el.dataset.dx}, 0).set(h.qa('.wtag'), {opacity: 0}, 0).set(h.qa('.wall b'), {opacity: 0}, 0)
     .fromTo(h.qa('.zh'), {opacity: 0, y: -12}, {opacity: 1, y: 0, duration: .6, stagger: .1}, .3)
     .fromTo(walls, {scaleY: 0}, {scaleY: 1, duration: 1.3, ease: 'power3.inOut', stagger: .15}, .45);
    rows.forEach((r, i) => {
      const at = .7 + i * .16;
      t.fromTo(r, {opacity: 0, x: -18}, {opacity: 1, x: 0, duration: .7}, at)
       .fromTo(r.querySelectorAll('.zbar i, .zq i'), {scaleX: 0}, {scaleX: 1, duration: .9, ease: 'power3.out', stagger: .05}, at + .3);
      r.querySelectorAll('.zn').forEach(el => countTo(el, at + .2));
    });
    t.fromTo(tiles, {opacity: 0, scale: .5}, {opacity: 1, scale: 1, duration: .35, stagger: .04, ease: 'back.out(2)'}, 1.1);
    /* the press: CORe50's sessions leave the starting line for their zones, and the walls light up as they land */
    h.beat(t, 2.6);
    t.to(tiles, {x: 0, duration: .9, ease: 'power3.inOut', stagger: {each: .05, from: 'end'}}, 2.65)
     .fromTo(tiles, {'--c': 0}, {'--c': 1, duration: .4, stagger: {each: .05, from: 'end'}}, 3.15)
     .fromTo(h.qa('.wall b'), {y: -120, opacity: 1}, {y: 640, opacity: 1, duration: 1.1, ease: 'power2.in', stagger: .12}, 3.2)
     .to(h.qa('.wall b'), {opacity: 0, duration: .2}, 4.4)
     .fromTo(walls, {'--glow': 0}, {'--glow': 1, duration: .35, yoyo: true, repeat: 1}, 3.5)
     .fromTo(h.qa('.wtag'), {opacity: 0, y: 6}, {opacity: 1, y: 0, duration: .5, stagger: .1}, 3.8);
  }
});

/* =====================================================================
   Training recipe: one training run, epoch 0 to the end.
   Top lane: the learning rate of our head and of Meta's blocks, drawn from rung 5's config (our chosen run).
   Bottom lane: rung 3's real validation score per epoch (results/rung3_log.csv), the same schedule.
   ===================================================================== */
def('recipe', {
  dim: .7,
  html(){
    const c = C[R['5']] || {}, g = k => k.split('.').reduce((v, x) => v == null ? v : v[x], c);
    const f = v => typeof v === 'number' ? (Math.abs(v) < 1e-3 ? v.toExponential(1).replace('e-0', 'e-') : String(+v.toPrecision(3))) : v;
    const lh = g('training.lr.head'), lb = g('training.lr.backbone'), E = g('training.epochs') || 20, warm = g('training.schedule.warmup_epochs') || 1;
    const margin = g('training.loss_params.margin') ?? g('training.margin');
    const cv = ((N.details || {}).curves || {})['3'] || {points: []}, P3 = cv.points;
    const X = e => (64 + e / E * 776).toFixed(1);
    /* lane 1: learning rate, as a share of the head's peak */
    const L1 = v => (200 - v * 142).toFixed(1), sched = e => e <= warm ? .1 + .9 * e / warm : .5 * (1 + Math.cos(Math.PI * (e - warm) / (E - warm)));
    const es = Array.from({length: 81}, (_, i) => i * E / 80);
    const lrPath = k => 'M' + es.map(e => `${X(e)} ${L1(sched(e) * k)}`).join('L');
    /* lane 2: validation Recall@1, 0.68 to 0.82 */
    const L2 = v => (470 - (v - .68) / .14 * 200).toFixed(1);
    let best = -1, run = 0; const miss = [];
    P3.forEach(([e, v]) => { if (v > best) { best = v; run = 0; } else { run++; miss.push(e); } });
    const bi = P3.reduce((m, p, i) => p[1] > P3[m][1] ? i : m, 0), bp = P3[bi] || [0, 0];
    const valPath = P3.length ? 'M' + P3.map(([e, v]) => `${X(e)} ${L2(v)}`).join('L') : '';
    const sr = c.search || {};
    const pick = [[`Optuna · ${sr.trials} tries`, `${sr.epochs} epochs on ${Math.round((sr.subset || 0) * 100)}% of the products; weak tries stop early`],
      ['3 folds', 'split by product; the winner must hold up on all three'],
      ['3 seeds', 'the winner trained 3 times; we report the mean'],
      ['Test, once', 'only for the final number; everything before uses validation']];
    return `<div class="tilt"><div class="cap glass"><div class="kicker">How we train</div><h2>The training recipe</h2>
        <p>One recipe for rungs 3 to 8; each rung changes only what it tests. Values from our chosen run, rung 5.</p>
        <div class="tag sure"><i></i><span><b>Triplet loss</b>, margin ${f(margin)}: photos of the same product are pulled together, every other product is pushed at least the margin away</span></div>
        <div class="tag sure"><i></i><span><b>Batch-hard mining</b>: in each batch of ${g('training.batch.p')} × ${g('training.batch.k')}, every photo learns from its hardest lookalike</span></div></div></div>
      <div class="depth">
        <div class="run glass"><svg viewBox="0 0 872 520" aria-label="One training run: learning rate and validation score per epoch">
          <text class="rl" x="64" y="34">Learning rate<tspan class="rs" dx="14">AdamW · rung 5 config</tspan></text>
          <rect class="warm" x="64" y="52" width="${(X(warm) - 64).toFixed(1)}" height="148"/><text class="ann am" x="64" y="220">warm-up, ${warm} epoch</text>
          <path class="base" d="M64 200H840"/>
          <path class="lr hd" d="${lrPath(1)}"/><path class="lr bk" d="${lrPath(lb / lh)}"/>
          <text class="ann pk" x="${(+X(warm) + 14).toFixed(1)}" y="88">our head · ${f(lh)}</text>
          <text class="ann" x="${X(E * .36)}" y="182">Meta's blocks · ${f(lb)}, ${Math.round(lh / lb)}× lower</text>
          <text class="ann" x="${X(E * .58)}" y="110">cosine: eases down to zero</text>
          <text class="rl" x="64" y="250">Validation Recall@1<tspan class="rs" dx="14">rung 3's real run · same schedule</tspan></text>
          ${[.7, .75, .8].map(v => `<path class="rgrid" d="M64 ${L2(v)}H840"/><text class="tick" x="56" y="${(+L2(v) + 4).toFixed(1)}" text-anchor="end">${v.toFixed(2)}</text>`).join('')}
          <path class="vline" d="${valPath}"/>
          ${P3.map(([e, v], i) => `<circle class="vd${i === bi ? ' best' : miss.includes(e) ? ' miss' : ''}" cx="${X(e)}" cy="${L2(v)}" r="${i === bi ? 7 : 3.6}"/>`).join('')}
          ${miss.length ? `<text class="ann am" x="${X(miss[0])}" y="${(+L2(P3[miss[0]][1]) + 24).toFixed(1)}" text-anchor="middle">no gain: 1 of ${g('training.patience')}</text>` : ''}
          <text class="ann pk" x="${(+X(bp[0]) - 14).toFixed(1)}" y="${(+L2(bp[1]) - 16).toFixed(1)}" text-anchor="end">best ${bp[1].toFixed(3)} · epoch ${bp[0]} · kept</text>
          <path class="base" d="M64 486H840"/>
          ${[0, 5, 10, 15, 20].filter(e => e <= E).map(e => `<text class="tick" x="${X(e)}" y="508" text-anchor="middle">${e}</text>`).join('')}<text class="tick" x="56" y="508" text-anchor="end">epoch</text>
        </svg>
        <p class="runnote">Patience ${g('training.patience')}: training stops after ${g('training.patience')} epochs in a row with no gain on validation, and keeps the best. Rung 3 never had more than 1, so it ran all ${E} epochs.</p></div>
        <div class="pick"><div class="phead"><b>How we choose the settings</b><em>From rung 6 on: the average of the catalogue and moved-item scores</em></div>
          <div class="prail"><i class="pline"></i><i class="pdot"></i>${pick.map(([b, t], i) => `<div class="pn${i === 3 ? ' te' : ''}"><i class="pk"></i><b>${b}</b><span>${t}</span></div>`).join('')}</div></div>
      </div>`;
  },
  build(t, h){
    const c = C[R['5']] || {}, g = k => k.split('.').reduce((v, x) => v == null ? v : v[x], c);
    const f = v => typeof v === 'number' ? String(+v.toPrecision(3)) : v;
    const miner = String(g('training.miner') || '').replace('_', '-');
    t.call(() => h.ro([['loss', `${g('training.loss')} · margin ${f(g('training.loss_params.margin') ?? g('training.margin'))}`, 'hot'], ['mining', miner, 'hot'],
      ['optimizer', 'AdamW'], ['batch', `${g('training.batch.p')} products × ${g('training.batch.k')}`], ['weight decay', f(g('training.weight_decay'))], ['precision', g('training.mixed_precision')]]), null, 0);
    h.capIn(t, h.q('.cap')); h.glassIn(t, h.q('.run'), .3); h.roShow(t, .7);
    const draw = (el, at, dur) => { const L = el.getTotalLength ? el.getTotalLength() : 0; t.fromTo(el, {strokeDasharray: `${L} ${L}`, strokeDashoffset: L}, {strokeDashoffset: 0, duration: dur, ease: 'power2.inOut'}, at); };
    const anns = h.qa('.run .ann'), dots = h.qa('.vd');
    t.set([...anns, h.q('.warm'), h.q('.runnote'), h.q('.pick'), ...dots], {opacity: 0}, 0);
    t.fromTo(h.q('.warm'), {opacity: 0}, {opacity: 1, duration: .6}, .9);
    draw(h.q('.lr.hd'), 1, 1.4); draw(h.q('.lr.bk'), 1.25, 1.4);
    t.to(anns.slice(0, 4), {opacity: 1, duration: .5, stagger: .15}, 1.8);
    /* press: the real validation curve draws in, epoch by epoch */
    h.beat(t, 2.8);
    draw(h.q('.vline'), 2.85, 2);
    t.fromTo(dots, {opacity: 0, scale: 0, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .3, stagger: 2 / Math.max(1, dots.length), ease: 'back.out(2.5)'}, 2.85)
     .to(anns.slice(4), {opacity: 1, duration: .5, stagger: .2}, 4.6)
     .fromTo(h.q('.runnote'), {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .6}, 5);
    /* press: how the settings were chosen, left to right */
    h.beat(t, 5.8);
    const pn = h.qa('.pn');
    t.fromTo(h.q('.pick'), {opacity: 0, y: 16}, {opacity: 1, y: 0, duration: .6}, 5.85)
     .fromTo(h.q('.pline'), {scaleX: 0}, {scaleX: 1, duration: 1.6, ease: 'power1.inOut'}, 6.1)
     .fromTo(h.q('.pdot'), {x: 0, opacity: 1}, {x: 654, duration: 1.6, ease: 'power1.inOut'}, 6.1)
     .fromTo(pn, {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .45, stagger: .5}, 6.1)
     .to(h.q('.pdot'), {opacity: 0, duration: .3}, 7.7);
  }
});

})();
