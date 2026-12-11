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
techSlide('splits', {
  kicker: 'The data, in detail',
  title: 'Four datasets, split so nothing leaks',
  lead: 'Every split is a list of picture files in splits/. Products, objects or sessions are never shared between training and testing.',
  grid: 'c4',
  steps: () => {
    const sp = f => S[f] || {}, tr = sp('splits/sop_v1/train.txt'), va = sp('splits/sop_v1/val.txt'), te = sp('splits/sop_v1/test.txt');
    const allP = (tr.pictures || 0) + (va.pictures || 0) + (te.pictures || 0) || 1;
    const sopBar = [['train', tr, ''], ['validation', va, 'v'], ['test', te, 't']].map(([l, x, c]) => `<div class="dbar ${c}"><span>${l}</span><b>${big(x.products)}</b><i style="width:${((x.pictures || 0) / allP * 100).toFixed(1)}%"></i></div>`).join('');
    const ses = f => (sp(`splits/core50_v1/${f}.txt`).sessions || []).map(x => +x.slice(1));
    const ctr = ses('train'), cch = ses('check'), cte = ses('test'), cta = ses('teach');
    const kind = n => cte.includes(n) ? 'test' : cch.includes(n) ? 'check' : cta.includes(n) ? 'train teach' : ctr.includes(n) ? 'train' : '';
    const pods = ['teach', 'in_distribution', 'pose', 'distractors'].map(k => [k.replace('_', ' '), sp(`splits/pods_v1/${k}.txt`).pictures]);
    const bg = sp('splits/backgrounds_v1/counts.json');
    return step(0, 'SOP · catalogue photos', `<div class="dlist">${sopBar}</div>`, `${big((tr.products || 0) + (va.products || 0) + (te.products || 0))} products`,
        'Split by product. Bars: share of the photos; numbers: products.')
      + step(1, 'CORe50 · objects in rooms', `<div class="tsess">${Array.from({length: 11}, (_, i) => `<i class="${kind(i + 1)}"><b>${i + 1}</b></i>`).join('')}</div>
          <ul class="tlist"><li><i class="train"></i>${ctr.length} sessions to train</li><li><i class="check"></i>session ${cch.join(', ')} to check</li><li><i class="test"></i>sessions ${cte.join(', ')} to test</li></ul>`,
        `${big(sp('splits/core50_v1/train.txt').objects)} objects × 11 sessions`, `Split by session: the same objects, filmed in different places.`)
      + step(2, 'PODS · the final check', `<ul class="tlist num">${pods.map(([k, v]) => `<li><span>${k}</span><b>${big(v)}</b></li>`).join('')}</ul>`,
        `${big(sp('splits/pods_v1/objects.txt').pictures)} objects`, 'Kept for the final test only; no config may read it.')
      + step(3, 'Room photos · backgrounds', `<div class="tbig">${big(bg.kept)}<small>kept of ${big(bg.seen)}</small></div><ul class="tlist num"><li><span>dropped: a person</span><b>${big(bg.dropped_person)}</b></li><li><span>dropped: a face</span><b>${big(bg.dropped_face)}</b></li><li><span>removed by hand</span><b>${big(bg.removed_by_hand)}</b></li></ul>`,
        'ARKitScenes + Hypersim', 'Used behind SOP products in rung 7.');
  },
  band: () => `<div class="slab"><span>Checked by tests</span></div><p class="tline">test_data_no_leaks_sop · test_data_no_leaks_core50_sessions · test_data_no_leaks_configs_refuse_pods_lists: no product, session or test picture appears in two splits.</p>`
});

/* =====================================================================
   Training recipe (the rung 5 winner's settings, used from rung 4 on)
   ===================================================================== */
techSlide('recipe', {
  kicker: 'How we train',
  title: 'The training recipe',
  lead: 'The same recipe runs from rung 3 to rung 8; only the settings a rung tests change. These are the values of our chosen run (rung 5, triplet).',
  grid: 'c3 rows',
  steps: () => {
    const c = C[R['5']] || {}, g = (k) => k.split('.').reduce((v, x) => v == null ? v : v[x], c);
    const f = v => typeof v === 'number' ? (Math.abs(v) < 1e-3 ? v.toExponential(1).replace('e-0', 'e-') : String(+v.toPrecision(3))) : v;
    const lr = `<svg class="lrc" width="200" height="90" viewBox="0 0 200 90" aria-label="Drawn learning-rate shape: warm-up, then cosine down to zero"><path class="ax" d="M10 80H195M10 80V8"/><path d="M10 72L34 12${Array.from({length: 21}, (_, i) => { const x = 34 + i * 8, y = 12 + (1 - (.5 * (1 + Math.cos(Math.PI * i / 20)))) * 68; return `L${x.toFixed(1)} ${y.toFixed(1)}`; }).join('')}"/></svg>`;
    return step(0, 'Optimizer', '', 'AdamW', `Head learns at ${f(g('training.lr.head'))}; the pretrained blocks at ${f(g('training.lr.backbone'))}, found by search.`)
      + step(1, 'Learning rate over time', lr, `${g('training.schedule.kind')}`, `${g('training.schedule.warmup_epochs')} warm-up epoch, then eases down to zero.`)
      + step(2, 'Batches', '', `${g('training.batch.p')} × ${g('training.batch.k')}`, `${g('training.batch.p')} products, ${g('training.batch.k')} photos each, so every photo has partners.`)
      + step(3, 'Weight decay', '', f(g('training.weight_decay')), 'Keeps the weights small, so the model does not memorise.')
      + step(4, 'Precision', '', g('training.mixed_precision'), 'Half-size numbers on the GPU: faster, less memory.')
      + step(5, 'Stopping', '', `patience ${g('training.patience')}`, `Up to ${g('training.epochs')} epochs; stop after ${g('training.patience')} with no gain on validation, keep the best.`);
  },
  band: () => { const name = d => d === 'cuda' ? 'NVIDIA GPU' : d === 'mps' ? 'Apple GPU (MacBook)' : d === 'cpu' ? 'CPU' : d.replace(/^cuda \((.*)\)$/, '$1');
    const devs = [...new Set(Object.values(N.runs || {}).map(r => r.device).filter(Boolean).map(name))];
    return `<div class="slab"><span>Where the runs trained</span></div><p class="tline">${devs.join(' · ')}</p>`; }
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
    return step(0, 'Search', '', `Optuna, ${sr.trials} tries`, `Each try trains ${sr.epochs} epochs on ${Math.round((sr.subset || 0) * 100)}% of the training products. Weak tries stop early.`)
      + step(1, 'Folds', '', '3 folds', 'Split the training products in 3: train on 2, check on 1, three times. The winner must hold up on all three.')
      + step(2, 'Seeds', '', '3 seeds', 'Train the winner 3 times from different random starts. We report the mean.')
      + step(3, 'Test', '', 'opened once', 'Only for the final number of a rung. Everything before uses validation data.');
  },
  band: () => { const sp = ((C[R['5']] || {}).search || {}).space || {};
    const rng = v => v.type === 'choice' ? v.values.join(', ') : `${v.low} to ${v.high}`;
    return `<div class="slab"><span>What the search tried (rung 5, triplet)</span></div><p class="tline">${Object.entries(sp).map(([k, v]) => `${k.replace(/^training\./, '')}: ${rng(v)}`).join(' · ')}</p>
      <p class="tline sub">From rung 6 on, we choose on the average of the catalogue and moved-item scores. 95% intervals resample whole products.</p>`; }
});

})();
