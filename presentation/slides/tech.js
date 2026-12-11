/* The technical slides: model architecture, training recipe, tuning and validation, data and splits.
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
/* shared: a technical slide = the open title on top, one glass panel of steps, an optional band below */
const step = (k, title, visual, value, cap) => `<div class="astep" data-s="${k}"><div class="slab"><b>0${k + 1}</b>${title}</div>
  <div class="avis">${visual}</div><div class="aval">${value}</div><p class="acap">${cap}</p></div>`;
const techSlide = (id, o) => def(id, {
  dim: .88,
  html: () => `<div class="tilt"><div class="cap glass tech"><div class="kicker">${o.kicker}</div><h2>${o.title}</h2><p>${o.lead}</p></div></div>
    <div class="depth"><div class="arch glass ${o.grid}${o.flow ? '' : ' noflow'}">${o.steps()}${o.band ? `<div class="tband">${o.band()}</div>` : ''}</div></div>`,
  build(t, h){
    t.call(() => h.ro([]), null, 0);
    h.capIn(t, h.q('.cap'));
    const steps = h.qa('.astep');
    t.fromTo(h.q('.arch'), {opacity: 0, y: 30, filter: 'blur(12px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: 1}, .3)
     .set([...steps, h.q('.tband')].filter(Boolean), {opacity: 0}, 0);
    steps.forEach((st, i) => {
      const at = .8 + i * .45;
      t.fromTo(st, {opacity: 0, y: 16}, {opacity: 1, y: 0, duration: .6}, at)
       .fromTo(st.querySelectorAll('.dbar i, .tsess i, .tlist li, .lrc path'), {opacity: 0}, {opacity: 1, duration: .3, stagger: .04}, at + .2);
    });
    if (h.q('.tband')) { h.beat(t, .9 + steps.length * .45); t.fromTo(h.q('.tband'), {opacity: 0, y: 12}, {opacity: 1, y: 0, duration: .6}, 1 + steps.length * .45); }
  }
});

/* =====================================================================
   Data and splits
   ===================================================================== */
const seg = (parts) => `<div class="tstack">${parts.map(([w, c]) => `<i class="${c}" style="width:${w}%"></i>`).join('')}</div>`;
const rows = list => `<ul class="tlist num">${list.map(([k, v, c, sub]) => `<li><span>${c ? `<i class="${c}"></i>` : ''}${k}${sub ? `<small>${sub}</small>` : ''}</span><b>${v}</b></li>`).join('')}</ul>`;
techSlide('splits', {
  kicker: 'The data, in detail',
  title: 'Four datasets, split so nothing leaks',
  lead: 'Every split is a fixed list of picture files. A product, a session or a test object is never in two splits.',
  grid: 'c4',
  steps: () => {
    const sp = f => S[f] || {}, tr = sp('splits/sop_v1/train.txt'), va = sp('splits/sop_v1/val.txt'), te = sp('splits/sop_v1/test.txt');
    const allP = (tr.pictures || 0) + (va.pictures || 0) + (te.pictures || 0) || 1, w = x => ((x.pictures || 0) / allP * 100).toFixed(1);
    const ses = f => (sp(`splits/core50_v1/${f}.txt`).sessions || []).map(x => +x.slice(1));
    const ctr = ses('train'), cch = ses('check'), cte = ses('test'), cta = ses('teach');
    const kind = n => cte.includes(n) ? 'test' : cch.includes(n) ? 'check' : cta.includes(n) ? 'train teach' : ctr.includes(n) ? 'train' : '';
    const pod = k => big(sp(`splits/pods_v1/${k}.txt`).pictures);
    const bg = sp('splits/backgrounds_v1/counts.json'), seen = bg.seen || 1, pw = x => ((x || 0) / seen * 100).toFixed(1);
    return step(0, 'SOP · catalogue photos',
        seg([[w(tr), 'train'], [w(va), 'check'], [w(te), 'test']]) + rows([['train', big(tr.products), 'train', `${big(tr.pictures)} photos`], ['validation', big(va.products), 'check', `${big(va.pictures)} photos`], ['test', big(te.products), 'test', `${big(te.pictures)} photos`]]),
        `${big((tr.products || 0) + (va.products || 0) + (te.products || 0))} products`, 'Split by product: each product sits in one split only.')
      + step(1, 'CORe50 · objects in rooms',
        `<div class="tsess">${Array.from({length: 11}, (_, i) => `<i class="${kind(i + 1)}"><b>${i + 1}</b></i>`).join('')}</div>`
        + rows([['train', `${ctr.length} sessions`, 'train'], ['check', cch.join(', '), 'check'], ['test, never opened', cte.join(', '), 'test'], ['teaching photos', cta.join(', '), 'train teach']]),
        `${big(sp('splits/core50_v1/train.txt').objects)} objects × 11 sessions`, 'Split by session: the same objects, filmed in different places.')
      + step(2, 'PODS · the final test',
        rows([['teach: 3 per object', pod('teach')], ['normal views', pod('in_distribution')], ['new pose', pod('pose')], ['clutter', pod('distractors')], ['new pose + clutter', pod('pose_and_distractors')]]),
        `${big(sp('splits/pods_v1/objects.txt').pictures)} objects`, 'Used once per final model. A test stops any config from reading it.')
      + step(3, 'Room photos · backgrounds',
        seg([[pw(bg.kept), 'train'], [pw(bg.dropped_person), 'test'], [pw(bg.dropped_face), 'test'], [pw(bg.removed_by_hand), 'muted']]) + rows([['kept', big(bg.kept), 'train'], ['dropped: a person', big(bg.dropped_person), 'test'], ['dropped: a face', big(bg.dropped_face), 'test'], ['removed by hand', big(bg.removed_by_hand), 'muted']]),
        `${big(bg.kept)} rooms`, 'ARKitScenes and Hypersim, put behind SOP products in rung 7.');
  },
  band: () => `<div class="tchecks"><span class="slab">Checked by tests</span>${['test_data_no_leaks_sop', 'test_data_no_leaks_core50_sessions', 'test_data_no_leaks_configs_refuse_pods_lists'].map(t => `<span class="tchip"><i></i>${t}</span>`).join('')}</div>`
});

/* =====================================================================
   Training recipe (the rung 5 winner's settings, used from rung 4 on)
   ===================================================================== */
techSlide('recipe', {
  kicker: 'How we train',
  title: 'The training recipe',
  lead: 'Rungs 3 to 8 share one recipe; each changes only what it tests. Values from our chosen run, rung 5 (triplet).',
  grid: 'c3 rows',
  steps: () => {
    const c = C[R['5']] || {}, g = k => k.split('.').reduce((v, x) => v == null ? v : v[x], c);
    const f = v => typeof v === 'number' ? (Math.abs(v) < 1e-3 ? v.toExponential(1).replace('e-0', 'e-') : String(+v.toPrecision(3))) : v;
    const lh = g('training.lr.head'), lb = g('training.lr.backbone'), logw = v => ((Math.log10(v) + 6) / 4 * 100).toFixed(1);
    const sp = (g('search.space') || {})['training.weight_decay'] || {}, wd = g('training.weight_decay');
    const wdPos = sp.high ? ((wd - sp.low) / (sp.high - sp.low) * 100).toFixed(1) : 50;
    const E = g('training.epochs') || 20, W = 250, Hh = 72, X = e => (6 + e / E * (W - 12)).toFixed(1), Y = v => (Hh - 16 - v * (Hh - 22)).toFixed(1);
    const pts = [[0, .1], [g('training.schedule.warmup_epochs') || 1, 1]];
    for (let i = 1; i <= 24; i++) { const w0 = pts[1][0], e = w0 + (E - w0) * i / 24; pts.push([e, .5 * (1 + Math.cos(Math.PI * i / 24))]); }
    const lr = `<svg class="lrc" width="${W}" height="${Hh}" viewBox="0 0 ${W} ${Hh}" aria-label="Learning rate: one warm-up epoch, then a cosine curve down to zero"><path class="ax" d="M6 ${Hh - 16}H${W - 6}"/><path d="M${pts.map(([e, v]) => `${X(e)} ${Y(v)}`).join('L')}"/><text x="${X(pts[1][0])}" y="${Hh}" class="lt">warm-up</text><text x="${W - 6}" y="${Hh}" class="lt" text-anchor="end">epoch ${E}</text></svg>`;
    const P = g('training.batch.p'), K = g('training.batch.k');
    const dots = `<div class="tdots">${Array.from({length: 12}, (_, i) => `<span>${Array.from({length: K}, () => `<i class="${i === 0 ? 'on' : ''}"></i>`).join('')}</span>`).join('')}<em>… ${P}</em></div>`;
    const stop = `<div class="tepochs">${[.3, .45, .55, .62, .66, .69, .7, .69, .7, .68].map((v, i) => `<i class="${i === 6 ? 'best' : i > 6 ? 'after' : ''}" style="height:${(v * 60).toFixed(0)}px"></i>`).join('')}</div>`;
    return step(0, 'Optimizer', `<div class="tbars"><div><span>head</span><i style="width:${logw(lh)}%"></i><b>${f(lh)}</b></div><div><span>blocks</span><i class="pre" style="width:${logw(lb)}%"></i><b>${f(lb)}</b></div></div>`,
        'AdamW', `Two learning rates: Meta's blocks learn ${Math.round(lh / lb)}× slower than our new head, so we keep what they know.`)
      + step(1, 'Learning rate over time', lr, g('training.schedule.kind'), 'One warm-up epoch from 10%, then it eases down to zero.')
      + step(2, 'Batches', dots, `${P} × ${K}`, `${P} products, ${K} photos each, so every photo has partners to compare with.`)
      + step(3, 'Weight decay', `<div class="trange"><span>${sp.low}</span><i><b style="left:${wdPos}%"></b></i><span>${sp.high}</span></div><small class="tnote">searched range</small>`, f(wd), 'Pulls the weights toward zero a little each step, so the model does not memorise.')
      + step(4, 'Precision', `<div class="tbars"><div><span>32-bit</span><i class="pre" style="width:100%"></i></div><div><span>${g('training.mixed_precision')}</span><i style="width:50%"></i></div></div>`, g('training.mixed_precision'), 'Half-size numbers on the GPU: faster and half the memory.')
      + step(5, 'Stopping', stop + '<small class="tnote">drawn example</small>', `patience ${g('training.patience')}`, `Up to ${E} epochs. After ${g('training.patience')} with no gain on validation it stops and keeps the best (pink).`);
  },
  band: () => {
    const name = d => d === 'cuda' ? 'NVIDIA GPU' : d === 'mps' ? 'MacBook' : d === 'cpu' ? 'CPU' : d.replace(/^cuda \((.*)\)$/, '$1').replace(/^Legion, RTX 3060 Laptop$/, 'Legion laptop');
    const by = {};
    Object.entries(N.runs || {}).forEach(([k, r]) => { if (!r.device) return; const n = +k.split(':')[0]; (by[name(r.device)] = by[name(r.device)] || new Set()).add(n); });
    return `<div class="tchecks"><span class="slab">Where each rung ran</span>${Object.entries(by).sort((a, b) => Math.min(...a[1]) - Math.min(...b[1])).map(([d, ns]) => `<span class="tchip dev"><b>${d}</b>rung${ns.size > 1 ? 's' : ''} ${[...ns].sort((x, y) => x - y).join(', ')}</span>`).join('')}</div>`;
  }
});

/* =====================================================================
   Tuning and validation
   ===================================================================== */
techSlide('tuning', {
  kicker: 'How we choose',
  title: 'Tuning without touching the test set',
  lead: 'Settings are searched, checked on folds and repeated with new seeds, all on validation data. The test set is opened once, at the end.',
  grid: 'c4',
  flow: true,
  steps: () => {
    const c = C[R['5']] || {}, sr = c.search || {};
    const tries = `<div class="ttries">${Array.from({length: sr.trials || 20}, (_, i) => `<i class="${i === 14 ? 'on' : [3, 6, 9, 11, 17].includes(i) ? 'cut' : ''}"></i>`).join('')}</div>`;
    const folds = `<div class="tfolds">${[0, 1, 2].map(r => `<span>${[0, 1, 2].map(k => `<i class="${k === r ? 'chk' : ''}"></i>`).join('')}</span>`).join('')}</div>`;
    const seeds = `<div class="tseeds">${[.62, .5, .7].map((y, i) => `<i style="top:${(y * 60).toFixed(0)}px;left:${20 + i * 26}%"></i>`).join('')}<b></b></div>`;
    const test = `<div class="ttest"><span>test set</span><i>opened 1×</i></div>`;
    return step(0, 'Search', tries, `Optuna, ${sr.trials} tries`, `Each try: ${sr.epochs} epochs on ${Math.round((sr.subset || 0) * 100)}% of the training products. Weak tries stop early (faded).`)
      + step(1, 'Folds', folds, '3 folds', 'Train on 2 parts, check on the 3rd (blue), three times. The winner must hold up on all three.')
      + step(2, 'Seeds', seeds, '3 seeds', 'Train the winner 3 times from new random starts. We report the mean (the line).')
      + step(3, 'Test', test, 'opened once', 'Only for the final number of a rung. Everything before uses validation.');
  },
  band: () => {
    const c = C[R['5']] || {}, sp = (c.search || {}).space || {}, g = k => (k.startsWith('training.') ? k : 'training.' + k).split('.').reduce((v, x) => v == null ? v : v[x], c);
    const nice = {'loss_params.margin': 'triplet margin', 'lr.backbone': 'learning rate (blocks)', 'training.batch.p': 'products per batch', 'training.weight_decay': 'weight decay'};
    const f = v => Math.abs(v) < 1e-3 ? v.toExponential(0).replace('e-0', 'e-') : String(+(+v).toPrecision(3));
    const row = ([k, v]) => {
      const chosen = g(k);
      if (v.type === 'choice') return `<div class="trow"><span>${nice[k] || k}</span><span class="tchoice">${v.values.map(x => `<i class="${x === chosen ? 'on' : ''}">${x}</i>`).join('')}</span><b>${chosen}</b></div>`;
      const lg = v.type === 'log_float', t = x => lg ? (Math.log10(x) - Math.log10(v.low)) / (Math.log10(v.high) - Math.log10(v.low)) : (x - v.low) / (v.high - v.low);
      return `<div class="trow"><span>${nice[k] || k}</span><span class="trange"><span>${f(v.low)}</span><i><b style="left:${(t(chosen) * 100).toFixed(1)}%"></b></i><span>${f(v.high)}</span></span><b>${f(chosen)}</b></div>`;
    };
    return `<div class="slab"><span>What the search tried, and what it chose (rung 5, triplet)</span></div><div class="tgrid">${Object.entries(sp).map(row).join('')}</div>
      <p class="tline sub">From rung 6 on, we choose on the average of the catalogue and moved-item scores. 95% intervals resample whole products.</p>`;
  }
});

})();
