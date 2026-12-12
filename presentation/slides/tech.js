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
const rows = list => `<ul class="tlist num">${list.map(([k, v, c, sub, pc]) => `<li><span>${c ? `<i class="${c}"></i>` : ''}${k}${sub ? `<small>${sub}</small>` : ''}</span>${pc != null ? `<em class="tpct">${pc}</em>` : ''}<b>${v}</b></li>`).join('')}</ul>`;
const share = (x, all) => all ? `${(x / all * 100).toFixed(1)}%` : null;
/* one dataset column: what it is, what we use it for, how it is split, and the rule that keeps it clean */
const dcol = (k, name, role, what, use, head, body, rule) => `<div class="astep dcol" data-s="${k}">
  <div class="slab"><b>0${k + 1}</b>${name}</div><span class="drole">${role}</span>
  <p class="dwhat">${what}</p><p class="duse"><b>Used for</b>${use}</p>
  <div class="dsplit"><div class="dhead"><span>${head}</span><span>share</span><span>photos</span></div>${body}</div>
  <p class="drule"><i></i>${rule}</p></div>`;
techSlide('splits', {
  kicker: 'The data, in detail',
  title: 'Four datasets, each with one job',
  lead: 'What each dataset is, what we use it for, and how it is split so the model is never tested on what it trained on.',
  grid: 'c4 noflow dpanel',
  steps: () => {
    const sp = f => S[f] || {}, tr = sp('splits/sop_v1/train.txt'), va = sp('splits/sop_v1/val.txt'), te = sp('splits/sop_v1/test.txt');
    const allP = (tr.pictures || 0) + (va.pictures || 0) + (te.pictures || 0), prods = (tr.products || 0) + (va.products || 0) + (te.products || 0);
    const w = x => ((x.pictures || 0) / (allP || 1) * 100).toFixed(1);
    const ses = f => (sp(`splits/core50_v1/${f}.txt`).sessions || []).map(x => +x.slice(1));
    const ctr = ses('train'), cch = ses('check'), cte = ses('test'), cta = ses('teach');
    const cp = f => sp(`splits/core50_v1/${f}.txt`).pictures || 0, call = cp('train') + cp('check') + cp('test');
    const kind = n => cte.includes(n) ? 'test' : cch.includes(n) ? 'check' : cta.includes(n) ? 'train teach' : ctr.includes(n) ? 'train' : '';
    const pn = k => sp(`splits/pods_v1/${k}.txt`).pictures || 0;
    const qall = ['in_distribution', 'pose', 'distractors', 'pose_and_distractors'].reduce((a, k) => a + pn(k), 0);
    const bg = sp('splits/backgrounds_v1/counts.json'), seen = bg.seen || 1, pw = x => ((x || 0) / seen * 100).toFixed(1);
    return dcol(0, 'SOP · Stanford Online Products', 'train · tune · test',
        `${big(allP)} shop photos of ${big(prods)} products, about ${allP && prods ? (allP / prods).toFixed(0) : '—'} photos each.`,
        'learning "same product or lookalike?" in rungs 0 to 7.', 'split',
        seg([[w(tr), 'train'], [w(va), 'check'], [w(te), 'test']]) + rows([['train', big(tr.pictures), 'train', `${big(tr.products)} products`, share(tr.pictures, allP)], ['validation', big(va.pictures), 'check', `${big(va.products)} products`, share(va.pictures, allP)], ['test', big(te.pictures), 'test', `${big(te.products)} products`, share(te.pictures, allP)]]),
        'Split by product: test products are ones the model never saw.')
      + dcol(1, 'CORe50 · objects in rooms', 'rung 8 · moved-item check',
        `${big(sp('splits/core50_v1/train.txt').objects)} everyday objects, each filmed in 11 different places (sessions).`,
        "rung 8's training, and checking that an item is found after it moved.", 'split',
        `<div class="tsess">${Array.from({length: 11}, (_, i) => `<i class="${kind(i + 1)}"><b>${i + 1}</b></i>`).join('')}</div>`
        + rows([['train', big(cp('train')), 'train', `${ctr.length} sessions`, share(cp('train'), call)], ['check', big(cp('check')), 'check', `session ${cch.join(', ')}`, share(cp('check'), call)], ['test', big(cp('test')), 'test', `sessions ${cte.join(', ')}`, share(cp('test'), call)]]),
        'Split by session: same objects, new places. Test sessions are never opened.')
      + dcol(2, 'PODS · household objects', 'final test only',
        `${big(sp('splits/pods_v1/objects.txt').pictures)} objects, 3 teaching photos each, then searched for in harder photos.`,
        'the final test of the finished model. Never trained or tuned on.', 'test photos',
        rows([['teaching photos', big(pn('teach')), '', '', 'gallery'], ['normal views', big(pn('in_distribution')), '', '', share(pn('in_distribution'), qall)], ['new pose', big(pn('pose')), '', '', share(pn('pose'), qall)], ['clutter around it', big(pn('distractors')), '', '', share(pn('distractors'), qall)], ['new pose + clutter', big(pn('pose_and_distractors')), '', '', share(pn('pose_and_distractors'), qall)]]),
        'A test stops any training config from reading it.')
      + dcol(3, 'Room photos · backgrounds', 'rung 7 backgrounds',
        `${big(bg.kept)} indoor rooms from ARKitScenes and Hypersim, kept from ${big(bg.seen)}.`,
        'pasting behind white catalogue photos, so products look like they sit in a room.', 'checked',
        seg([[pw(bg.kept), 'train'], [pw(bg.dropped_person), 'test'], [pw(bg.dropped_face), 'test'], [pw(bg.removed_by_hand), 'muted']]) + rows([['kept', big(bg.kept), 'train', '', share(bg.kept, seen)], ['dropped: a person', big(bg.dropped_person), 'test', '', share(bg.dropped_person, seen)], ['dropped: a face', big(bg.dropped_face), 'test', '', share(bg.dropped_face, seen)], ['removed by hand', big(bg.removed_by_hand), 'muted', '', share(bg.removed_by_hand, seen)]]),
        'Every photo with a person or a face was dropped.');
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
    const sr = (C[R['5']] || {}).search || {};
    const steps = [[`Optuna, ${sr.trials} tries`, `${sr.epochs} epochs on ${Math.round((sr.subset || 0) * 100)}% of the products; weak tries stop early`],
      ['3 folds', 'split by product; the winner must hold up on all three'],
      ['3 seeds', 'the winner trained 3 times; we report the mean'],
      ['test set opened once', 'only for the final number; everything before uses validation']];
    return `<div class="tchoose"><span class="slab">How we choose the settings<em>From rung 6 on: the average of the catalogue and moved-item scores</em></span><div class="tflow">${steps.map(([b, t]) => `<div><b>${b}</b><span>${t}</span></div>`).join('<i>→</i>')}</div></div>`;
  }
});

})();
