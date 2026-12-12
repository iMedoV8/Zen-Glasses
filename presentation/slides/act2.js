/* Act 2: the demo. Six re-enactments of the real app, each labelled "Replay" on screen.
   Press L on any of them to dive into the live /audience page (deck.js falls back if it is not reachable).
   The scenes are real stock photos in presentation/photos/. Photos of people live in presentation/media/photos/,
   which git ignores (no face in the repository); without them, the people scenes fall back to drawn avatars. */
(() => {
'use strict';
const {def} = ZEN;
const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
const voice = style => `<div class="voice glass" style="${style}"><span class="mic">${MIC}</span><span class="wave">${'<i></i>'.repeat(22)}</span><span class="said"></span></div>`;
const badge = '<span class="badge"><i></i>Replay · a scripted example, not live</span>';
const cap = (title, text, extra = '') => `<div class="tilt"><div class="cap glass">${badge}<h2>${title}</h2><p>${text}</p>${extra}</div></div>`;
const view = (inner, style, label = 'Headset view') => `<div class="view glass" style="${style}"><svg viewBox="0 0 860 470" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${inner}</svg><span class="lbl">${label}</span></div>`;
/* plays "the wearer speaks": the pill appears, the wave moves, the words are typed */
function speak(t, h, text, at, sel = '.voice'){
  const v = h.q(sel), said = v.querySelector('.said');
  t.call(() => { said.textContent = ''; }, null, at)
   .fromTo(v, {opacity: 0, scale: .9, filter: 'blur(8px)'}, {opacity: 1, scale: 1, filter: 'blur(0px)', duration: .7}, at);
  h.wave(t, [...v.querySelectorAll('.wave i')], at + .25, 1.5);
  h.type(t, said, text, at + .35, 1.2);
  return at + 1.8;
}
const room = `<defs><linearGradient id="a2wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3542"/><stop offset="1" stop-color="#26232c"/></linearGradient></defs>
  <rect width="860" height="470" fill="url(#a2wall)"/><rect y="330" width="860" height="140" fill="#1c1a20"/><rect y="328" width="860" height="3" fill="#ffffff14"/>
  <rect x="640" y="40" width="160" height="200" rx="6" fill="#ffffff0d" stroke="#ffffff1f"/><path d="M720 40V240M640 140H800" stroke="#ffffff1f"/>`;
const desk = `<rect x="60" y="300" width="740" height="18" rx="4" fill="#5a4436"/><rect x="60" y="318" width="740" height="10" fill="#00000040"/>`;
/* a person with no face: head and shoulders only */
const avatar = (x, y, s, coat) => `<g transform="translate(${x} ${y}) scale(${s})"><path d="M-70 120Q-70 40 0 40Q70 40 70 120Z" fill="${coat}"/><circle cx="0" cy="-6" r="40" fill="#cdbcab"/><path d="M-40 -14Q-36 -52 0 -52Q36 -52 40 -14Q30 -34 0 -36Q-30 -34-40 -14Z" fill="#3b2f2a"/></g>`;

/* =====================================================================
   7 · Which one is mine?
   ===================================================================== */
/* photos/bottles.jpg (1320 x 991): nine drinking bottles in a row, each a different colour.
   Each bottle's box was measured on the photo; the red one (second from the left) is yours. */
const BB = [[107, 239, 186, 858], [186, 215, 264, 871], [257, 195, 343, 888], [338, 153, 442, 908], [441, 116, 545, 927], [545, 74, 668, 949], [664, 25, 825, 974]], YOURS = 1;
ZEN.BOTTLES = {src: 'photos/bottles.jpg', w: 1320, h: 991, box: BB[YOURS]};
def('mine', {
  dim: .6, demo: true,
  html: () => cap('Which one is mine?', 'Nine bottles on one shelf. The pretrained model knows they are bottles. Only the model we trained knows which one is yours.',
    '<div class="tag sure"><i></i>What does the work: our trained model</div><div class="status"></div>') +
    `<div class="depth">${ZEN.photoView(ZEN.BOTTLES.src, 1320, 991, `
      ${BB.map((b, i) => `<g class="mk" data-i="${i}"><path class="brk" style="stroke-width:4" d="${ZEN.bracket(b[0] + 4, b[1] + 4, b[2] - 4, b[3] - 4, 22)}"/>
        <g class="kind" transform="translate(${(b[0] + b[2]) / 2} ${Math.round(b[1] + (b[3] - b[1]) * .56)})"><rect x="-44" y="-19" width="88" height="34" rx="8"/><text y="5" text-anchor="middle">bottle</text></g></g>`).join('')}
      <rect class="yours-o" style="stroke-width:6" x="${BB[YOURS][0] - 6}" y="${BB[YOURS][1] - 8}" width="${BB[YOURS][2] - BB[YOURS][0] + 12}" height="${BB[YOURS][3] - BB[YOURS][1] + 16}" rx="26"/>
      <g class="pill" transform="translate(${(BB[YOURS][0] + BB[YOURS][2]) / 2 + 8} ${BB[YOURS][1] - 52})"><g class="pill-in" transform="scale(1.45)"><rect x="-72" y="-24" width="144" height="48" rx="24"/><path class="check" d="M-50 1l7 7 13-15"/><text x="8" y="8" text-anchor="middle">yours</text></g></g>`,
      'left:648px;top:112px;width:872px;height:654px')}
      <div class="seg2 inview"><i class="knob"></i><span>Pretrained only</span><span>Trained by us</span></div></div>`,
  init(h){ const o = h.q('.yours-o'); h.oLen = o.getTotalLength(); o.style.strokeDasharray = `${h.oLen} ${h.oLen}`; },
  build(t, h){
    const st = (text, sure) => { const s = h.q('.status'); s.textContent = text; s.classList.toggle('sure', !!sure); };
    const kinds = h.qa('.mk'), mine = h.q(`.mk[data-i="${YOURS}"]`);
    t.call(() => { h.seg(h.q('.seg2'), 0, true); st('Pretrained only'); h.ro([['objects', String(BB.length)], ['kind', 'bottle'], ['model', 'pretrained only'], ['state', 'looking', 'live']]); }, null, 0)
     .set([h.q('.pill'), ...kinds], {opacity: 0}, 0).set(h.q('.yours-o'), {strokeDashoffset: h.oLen}, 0);
    h.capIn(t, h.q('.cap')); h.glassIn(t, h.q('.view'), .3); h.roShow(t, .6);
    t.fromTo(h.q('.seg2'), {opacity: 0, y: -8}, {opacity: 1, y: 0, duration: .6}, .9)
     .fromTo(kinds, {opacity: 0, scale: .92, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .45, stagger: .09}, 1.1)
     .call(() => { st(`Pretrained only: ${BB.length} bottles, and every one is just "bottle"`); h.ro([['objects', String(BB.length)], ['kind', 'bottle'], ['model', 'pretrained only'], ['yours', 'unknown', 'live']]); }, null, 1.8);
    h.beat(t, 2.6);
    t.call(() => { h.seg(h.q('.seg2'), 1); st('Trained by us, after you taught it: only your bottle', true); h.sound('lock'); h.ro([['objects', String(BB.length)], ['kind', 'bottle'], ['model', 'trained by us', 'hot'], ['yours', 'found', 'hot']]); }, null, 2.65)
     .to(kinds.filter(k => k !== mine), {opacity: .38, duration: .5}, 2.7)
     .to(mine, {opacity: 0, duration: .3}, 2.7)
     .to(h.q('.yours-o'), {strokeDashoffset: 0, duration: 1, ease: 'power3.out'}, 2.75)
     .set(h.q('.pill'), {opacity: 1}, 3.05)
     .fromTo(h.q('.pill-in'), {opacity: 0, scale: .6, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1.45, duration: .7, ease: 'back.out(2.2)'}, 3.05);
  }
});

/* =====================================================================
   8 · Meet the TA, then the person reminder
   ===================================================================== */
const P1 = [300, 250], P2 = [620, 270];
/* media/photos/people.jpg (872 x 430, not in git): the seated man is "the TA", the standing man stays "unknown" */
const TA = [462, 128, 566, 250], OTHER = [238, 8, 372, 168];
/* the outer group is what the timeline moves; the inner one holds the place, so a tween never wipes the position */
const chip = (cls, x, y, text) => `<g class="namechip ${cls}"><g transform="translate(${x} ${y})"><rect x="-80" y="-22" width="160" height="44" rx="12"/><text text-anchor="middle" y="8">${text}</text></g></g>`;
def('people', {
  dim: .6, demo: true,
  html: () => cap('Meet the TA', 'A face is learned only when you name it. Everyone else stays "unknown".',
    '<div class="tag"><i></i>Faces use ready-made models, not trained by us</div>') +
    `<div class="depth"><div class="view glass" style="left:648px;top:112px;width:872px;height:430px">
      <svg class="g-draw" viewBox="0 0 860 470" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${room}${avatar(P1[0], P1[1], 1.25, '#5d6f8a')}${avatar(P2[0], P2[1], 1.05, '#6b5a4e')}
        <path class="facebox fb1" d="${ZEN.bracket(P1[0] - 66, P1[1] - 86, P1[0] + 66, P1[1] + 50, 16)}"/>
        <path class="facebox fb2" d="${ZEN.bracket(P2[0] - 56, P2[1] - 74, P2[0] + 56, P2[1] + 42, 14)}"/>
        ${chip('nc1', P1[0], P1[1] - 112, 'unknown')}${chip('nc1b us', P1[0], P1[1] - 112, 'the TA')}${chip('nc2', P2[0], P2[1] - 98, 'unknown')}</svg>
      <div class="ph g-photo" style="background-image:url(media/photos/people.jpg)"></div>
      <svg class="g-photo" viewBox="0 0 872 430" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <path class="facebox fb1" style="stroke-width:3.5" d="${ZEN.bracket(TA[0], TA[1], TA[2], TA[3], 18)}"/>
        <path class="facebox fb2" style="stroke-width:3.5" d="${ZEN.bracket(OTHER[0], OTHER[1], OTHER[2], OTHER[3], 20)}"/>
        ${chip('nc1', (TA[0] + TA[2]) / 2, TA[1] - 30, 'unknown')}${chip('nc1b us', (TA[0] + TA[2]) / 2, TA[1] - 30, 'the TA')}${chip('nc2', OTHER[0] - 100, OTHER[1] + 130, 'unknown')}</svg>
      <span class="lbl">Headset view</span></div>
      ${voice('left:648px;top:562px')}
      <div class="card glass rem" style="left:648px;top:668px;width:872px"><div class="when">Person reminder</div><h3>Ask the TA about the report</h3><div class="fine">Shown the next time the TA is seen. Saved on the laptop.</div></div></div>`,
  /* show the real photo only when it is on this laptop (it is not in git) */
  init(h){ const im = new Image(); im.onload = () => { h.root.dataset.photo = '1'; }; im.onerror = () => { h.root.dataset.photo = '0'; }; im.src = 'media/photos/people.jpg'; },
  build(t, h){
    t.call(() => h.ro([['faces', '2'], ['known', 'none'], ['heard', '…'], ['reminder', '…']]), null, 0)
     .set([h.q('.voice'), h.q('.rem'), ...h.qa('.nc1b')], {opacity: 0}, 0).set(h.qa('.fb1'), {stroke: '#ffffffb3'}, 0);
    h.capIn(t, h.q('.cap')); h.glassIn(t, h.q('.view'), .3); h.roShow(t, .6);
    t.fromTo([...h.qa('.fb1'), ...h.qa('.fb2')], {opacity: 0, scale: 1.3, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .6, stagger: .15}, 1)
     .fromTo([...h.qa('.nc1'), ...h.qa('.nc2')], {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .5, stagger: .15}, 1.3);
    h.beat(t, 2);
    const end = speak(t, h, 'This is the TA.', 2.02);
    t.call(() => { h.ro([['faces', '2'], ['known', 'the TA', 'hot'], ['heard', 'this is the TA'], ['other face', 'unknown']]); h.sound('lock'); }, null, end)
     .to(h.qa('.nc1'), {opacity: 0, duration: .25}, end).fromTo(h.qa('.nc1b'), {opacity: 0, scale: .6, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .6, ease: 'back.out(2)'}, end + .1)
     .to(h.qa('.fb1'), {stroke: '#ff5ca8', duration: .4}, end);
    h.beat(t, end + 1);
    const e2 = speak(t, h, 'Remind me to ask the TA about the report.', end + 1.02);
    t.call(() => { h.ro([['faces', '2'], ['known', 'the TA', 'hot'], ['heard', 'remind me to ask…'], ['reminder', 'saved', 'hot']]); h.sound('soft'); }, null, e2 + .2)
     .fromTo(h.q('.rem'), {opacity: 0, y: 26, scale: .95, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: .9}, e2 + .2);
  }
});

/* =====================================================================
   9 · Teach a new item: about 10 pictures, no retraining
   ===================================================================== */
/* each saved picture is a different crop of the real photo, like the angles the wearer turns it through */
const thumb = i => `<div class="thumb" style="background:url(photos/bottle-hand.jpg) ${[20, 45, 70, 30, 55, 80, 35, 60, 50][i]}% ${[40, 45, 50, 55, 42, 48, 52, 46, 50][i]}%/${[230, 260, 290, 250, 280, 240, 270, 300, 255][i]}% auto no-repeat;transform:rotate(${(i % 5 - 2) * 4}deg)"></div>`;
def('teach', {
  dim: .6, demo: true,
  html: () => cap('Teach a new item', 'Say its name and turn it in your hand. About 10 pictures become saved fingerprints.',
    '<div class="tag sure"><i></i>No retraining: the model was trained to make fingerprints</div>') +
    `<div class="depth">${ZEN.photoView('photos/bottle-hand.jpg', 520, 430, `<path class="lockbk scan" style="stroke-width:3.5" d="${ZEN.bracket(62, 122, 508, 292, 26)}"/>`, 'left:648px;top:112px;width:520px;height:430px')}
      <div class="glass card cnt" style="left:1192px;top:112px;width:328px;height:430px;display:flex;flex-direction:column;justify-content:space-between">
        <div><div class="when">Pictures taken</div><div class="count"><span class="n">0</span><span style="color:var(--muted);font-size:30px"> / about 10</span></div></div>
        <div class="thumbs" style="position:static;grid-template-columns:repeat(3,76px);gap:9px">${Array.from({length: 9}, (_, i) => thumb(i)).join('')}</div>
      </div>
      ${voice('left:648px;top:562px')}
      <div class="card glass done" style="left:648px;top:668px;width:872px"><div class="when">Learned</div><h3>My water bottle</h3><div class="fine">Recognised from now on. Nothing was retrained.</div></div></div>`,
  build(t, h){
    const n = h.q('.count .n'), th = h.qa('.thumb');
    t.call(() => { n.textContent = '0'; h.ro([['heard', 'listening', 'live'], ['item', '…'], ['pictures', '0'], ['training', 'none']]); }, null, 0)
     .set([h.q('.voice'), h.q('.done'), ...th, h.q('.scan')], {opacity: 0}, 0);
    h.capIn(t, h.q('.cap')); h.glassIn(t, h.q('.view'), .3); h.glassIn(t, h.q('.cnt'), .45); h.roShow(t, .6);
    h.beat(t, 1.3);
    const end = speak(t, h, 'This is my water bottle.', 1.32);
    t.call(() => h.ro([['heard', 'this is my…'], ['item', 'water bottle', 'hot'], ['pictures', 'taking', 'live'], ['training', 'none']]), null, end)
     .fromTo(h.q('.scan'), {opacity: 0, scale: 1.3, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .5}, end)
     .to(h.q('.scan'), {opacity: .4, duration: .25, repeat: 7, yoyo: true}, end + .5);
    th.forEach((x, i) => t.fromTo(x, {opacity: 0, scale: .6}, {opacity: 1, scale: 1, duration: .35, ease: 'back.out(2)'}, end + .3 + i * .28));
    const o = {v: 0};
    t.fromTo(o, {v: 0}, {v: 10, duration: 2.8, ease: 'none', onUpdate(){ n.textContent = Math.round(o.v); }}, end + .3);
    t.call(() => { h.ro([['heard', 'this is my…'], ['item', 'water bottle', 'hot'], ['pictures', 'about 10', 'hot'], ['training', 'none']]); h.sound('lock'); }, null, end + 3.2)
     .fromTo(h.q('.done'), {opacity: 0, y: 26, scale: .95, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: .9}, end + 3.2);
  }
});

/* =====================================================================
   10 · Where are my keys?
   ===================================================================== */
def('keys', {
  dim: .6, demo: true,
  html: () => cap('Where are my keys?', 'Asked out loud, answered from today\'s sightings, with the snapshot.',
    '<div class="tag sure"><i></i>"Last seen", never "it is there now"</div>') +
    `<div class="depth">${voice('left:648px;top:120px')}
      <div class="card glass answer" style="left:648px;top:250px;width:872px;display:grid;grid-template-columns:400px minmax(0,1fr);gap:30px">
        <div style="position:relative;border-radius:20px;overflow:hidden;aspect-ratio:4/3;box-shadow:0 16px 32px -16px #0009"><div class="ph" style="position:absolute;inset:0;background:url(photos/keys.jpg) center/cover"></div>
          <svg viewBox="0 0 400 300" aria-hidden="true" style="position:absolute;inset:0;display:block"><path class="snapbk" d="${ZEN.bracket(172, 26, 380, 296, 18)}" fill="none" stroke="#ff5ca8" stroke-width="3.5" stroke-linecap="round"/>
          <rect x="10" y="266" width="150" height="26" rx="8" fill="#0000008c"/><text x="20" y="284" font-family="JetBrains Mono, monospace" font-size="15" font-weight="600" fill="#fff">14:28 · snapshot</text></svg></div>
        <div><div class="when">Last seen at 14:28</div><h3>In the front door lock</h3><div class="fine">From the sightings log on the laptop. The keys may have moved since then.</div></div>
      </div>
      <div class="card glass day" style="left:648px;top:662px;width:872px;padding:20px 40px 34px">
        <div style="font:600 15px/1 var(--sans);color:var(--muted);margin-bottom:46px">Keys, sightings today</div>
        <div class="track" style="position:relative;height:2px;background:#ffffff59;transform-origin:left">
          ${[[12, 'desk', '08:12'], [46, 'kitchen', '11:40'], [82, 'front door', '14:28']].map(([x, p, tm], i) => `<i class="sight${i === 2 ? ' last' : ''}" style="position:absolute;top:50%;left:${x}%;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;background:${i === 2 ? 'var(--pink)' : '#fff'};${i === 2 ? 'box-shadow:0 0 0 6px #ff5ca840' : ''}"><span style="position:absolute;bottom:22px;left:50%;transform:translateX(-50%);font:400 14px/1 var(--sans);color:var(--muted);white-space:nowrap">${p}</span><b style="position:absolute;top:22px;left:50%;transform:translateX(-50%);font:600 14px/1 var(--mono);white-space:nowrap">${tm}</b></i>`).join('')}
        </div></div></div>`,
  build(t, h){
    t.call(() => h.ro([['heard', 'listening', 'live'], ['command', '…'], ['item', '…'], ['answer', '…']]), null, 0)
     .set([h.q('.answer'), h.q('.day'), h.q('.voice')], {opacity: 0}, 0);
    h.capIn(t, h.q('.cap')); h.roShow(t, .5);
    h.beat(t, 1.1);
    const end = speak(t, h, 'Where are my keys?', 1.12);
    t.call(() => h.ro([['heard', 'where are my keys'], ['command', 'where is it'], ['item', 'keys'], ['answer', 'searching log', 'live']]), null, end - .2)
     .fromTo(h.q('.day'), {opacity: 0, y: 20, filter: 'blur(8px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: .8}, end)
     .fromTo(h.q('.track'), {scaleX: 0}, {scaleX: 1, duration: .8, ease: 'power3.out'}, end + .2)
     .fromTo(h.qa('.sight'), {opacity: 0, scale: 0}, {opacity: 1, scale: 1, duration: .45, stagger: .22, ease: 'back.out(2.5)'}, end + .6)
     .call(() => { h.ro([['heard', 'where are my keys'], ['command', 'where is it'], ['item', 'keys'], ['answer', 'last seen 14:28', 'hot']]); h.sound('lock'); }, null, end + 1.4)
     .fromTo(h.q('.answer'), {opacity: 0, y: 30, scale: .95, filter: 'blur(14px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 1}, end + 1.4)
     .fromTo(h.q('.snapbk'), {opacity: 0, scale: 1.4, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .6}, end + 2);
  }
});

/* =====================================================================
   11 · Ask about what I see: one picture to the cloud, on request
   ===================================================================== */
def('ask', {
  dim: .6, demo: true,
  html: () => cap('Ask about what I see', 'Only when you ask: one picture goes to a cloud model, and its answer comes back.',
    '<div class="tag"><i></i>The cloud model is pretrained, not ours</div>') +
    `<div class="depth">${ZEN.photoView('photos/sign.jpg', 620, 400, `<rect class="shot" x="266" y="50" width="274" height="296" rx="14" fill="none" stroke="#fff" stroke-width="3" stroke-dasharray="12 8"/>`, 'left:648px;top:112px;width:620px;height:400px')}
      <div class="glass card cloud" style="left:1300px;top:112px;width:220px;height:400px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:14px">
        <svg viewBox="0 0 120 80" width="120" height="80" aria-hidden="true"><path d="M30 70Q8 70 8 50Q8 31 28 29Q32 8 56 8Q78 8 86 27Q112 27 112 50Q112 70 90 70Z" fill="none" stroke="#9fdcff" stroke-width="4"/></svg>
        <b style="font:700 20px/1.2 var(--sans)">Cloud model</b><span class="fine" style="margin:0">pretrained · only on request</span>
        <span class="sent" style="font:600 14px/1.35 var(--mono);color:var(--live)">1 picture<br>at most 1024 px<br>no metadata</span></div>
      <div class="flypic" style="position:absolute;left:914px;top:162px;width:274px;height:296px;border-radius:14px;background:url(photos/sign.jpg) -266px -50px/620px 400px no-repeat;border:2px solid #fff;z-index:5"></div>
      ${voice('left:648px;top:540px')}
      <div class="card glass reply" style="left:648px;top:650px;width:872px"><div class="when" style="color:var(--live)">Answer · cloud model (pretrained)</div><h3>"It says: Caution, door opens outwards."</h3></div></div>`,
  build(t, h){
    t.call(() => h.ro([['heard', 'listening', 'live'], ['command', '…'], ['sent', 'nothing'], ['cloud', 'idle']]), null, 0)
     .set([h.q('.voice'), h.q('.reply'), h.q('.flypic'), h.q('.sent'), h.q('.shot')], {opacity: 0}, 0);
    h.capIn(t, h.q('.cap')); h.glassIn(t, h.q('.view'), .3); h.glassIn(t, h.q('.cloud'), .45); h.roShow(t, .6);
    h.beat(t, 1.3);
    const end = speak(t, h, 'What does this sign say?', 1.32);
    t.call(() => { h.ro([['heard', 'what does this sign say'], ['command', 'ask'], ['sent', '1 picture', 'hot'], ['cloud', 'asked', 'live']]); h.sound('whoosh'); }, null, end)
     .fromTo(h.q('.shot'), {opacity: 0, scale: 1.08, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .35}, end)
     .to(h.q('.shot'), {opacity: 0, duration: .2}, end + .6)
     .fromTo(h.q('.flypic'), {opacity: 1, x: 0, y: 0, scale: 1}, {x: 359, y: 2, scale: .2, opacity: .9, duration: 1, ease: 'power3.in'}, end + .6)
     .to(h.q('.flypic'), {opacity: 0, duration: .2}, end + 1.6)
     .fromTo(h.q('.sent'), {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .5}, end + 1.3)
     .call(() => { h.ro([['heard', 'what does this sign say'], ['command', 'ask'], ['sent', '1 picture', 'hot'], ['cloud', 'answered', 'hot']]); h.sound('soft'); }, null, end + 2.3)
     .fromTo(h.q('.reply'), {opacity: 0, y: 26, scale: .95, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: .9}, end + 2.3);
  }
});

/* =====================================================================
   12 · Forget: every trace removed, after a "yes"
   ===================================================================== */
const TRACES = ['Face fingerprints', 'Sightings', 'Snapshots', 'Reminders', 'The name itself'];
def('forget', {
  dim: .6, demo: true,
  html: () => cap('Forget', 'One sentence removes every trace of a person or an item. It asks for a "yes" first.',
    '<div class="tag sure"><i></i>A test proves nothing is left</div>') +
    `<div class="depth">${voice('left:648px;top:120px')}
      <div class="card glass ask2" style="left:648px;top:250px;width:420px"><div class="when">Check</div><h3>Forget the TA?</h3><div class="fine">Say "yes" to delete everything about the TA.</div><div class="chip us yes" style="margin-top:16px">Yes</div></div>
      <div class="card glass ledg" style="left:1100px;top:250px;width:420px"><div class="when">Removed from the laptop</div>
        <div class="ledger">${TRACES.map(x => `<span class="struck tr">${x}</span><b class="ok" style="color:var(--pink)">✓</b>`).join('')}</div></div>
      <div class="card glass gone" style="left:648px;top:640px;width:872px;display:flex;align-items:center;gap:24px">
        <div style="position:relative;width:96px;height:96px;flex:none;border-radius:50%;overflow:hidden"><svg viewBox="0 0 120 120" width="96" height="96" aria-hidden="true">${avatar(60, 54, .55, '#5d6f8a')}</svg>
          <div class="facecrop" style="background-image:url(media/photos/people.jpg);background-size:828px 408px;background-position:-439px -132px;filter:grayscale(1)"></div></div>
        <div><h3 style="margin:0">"The TA" is now <span class="pinkt">unknown</span> again</h3><div class="fine">Like any stranger: no fingerprint, no sighting, no snapshot.</div></div></div></div>`,
  build(t, h){
    const tr = h.qa('.tr'), ok = h.qa('.ok');
    t.call(() => { tr.forEach(x => x.style.setProperty('--strike', 0)); h.ro([['heard', 'listening', 'live'], ['command', '…'], ['who', '…'], ['deleted', '…']]); }, null, 0)
     .set([h.q('.voice'), h.q('.ask2'), h.q('.ledg'), h.q('.gone'), h.q('.yes'), ...ok], {opacity: 0}, 0);
    h.capIn(t, h.q('.cap')); h.roShow(t, .5);
    h.beat(t, 1.1);
    const end = speak(t, h, 'Forget the TA.', 1.12);
    t.call(() => h.ro([['heard', 'forget the TA'], ['command', 'forget'], ['who', 'the TA', 'hot'], ['deleted', 'waiting for yes', 'live']]), null, end)
     .fromTo(h.q('.ask2'), {opacity: 0, y: 26, filter: 'blur(12px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: .8}, end);
    h.beat(t, end + .9);
    const a = end + .92;
    t.fromTo(h.q('.yes'), {opacity: 0, scale: .6}, {opacity: 1, scale: 1, duration: .5, ease: 'back.out(2)'}, a)
     .call(() => h.ro([['heard', 'yes'], ['command', 'forget'], ['who', 'the TA', 'hot'], ['deleted', 'deleting', 'live']]), null, a + .2)
     .fromTo(h.q('.ledg'), {opacity: 0, y: 26, filter: 'blur(12px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: .8}, a + .4);
    tr.forEach((x, i) => {
      const o = {s: 0};
      t.fromTo(o, {s: 0}, {s: 1, duration: .45, ease: 'power2.inOut', onUpdate(){ x.style.setProperty('--strike', o.s); }}, a + 1 + i * .35)
       .fromTo(ok[i], {opacity: 0, scale: .4}, {opacity: 1, scale: 1, duration: .4, ease: 'back.out(2)'}, a + 1.3 + i * .35)
       .call(() => h.sound('tick'), null, a + 1.3 + i * .35);
    });
    t.call(() => h.ro([['heard', 'yes'], ['command', 'forget'], ['who', 'unknown'], ['deleted', 'every trace', 'hot']]), null, a + 3.2)
     .fromTo(h.q('.gone'), {opacity: 0, y: 26, filter: 'blur(12px)'}, {opacity: 1, y: 0, filter: 'blur(0px)', duration: .9}, a + 3.2);
  }
});
/* =====================================================================
   A day with the glasses: four moments in one headset frame, one per press of →
   (replaces the separate Meet the TA, Teach, Keys and Forget slides, which stay in the archive)
   ===================================================================== */
const MOMENTS = [
  ['09:10', 'Meet the TA', 'Faces: ready-made models, not ours', ''],
  ['11:30', 'Teach a new item', 'About 10 pictures, no retraining', 'us'],
  ['17:45', 'Where are my keys?', '"Last seen", never "it is there now"', ''],
  ['18:00', 'Forget', 'Asks for a "yes"; a test proves nothing is left', 'us']];
const SIGHT = [['08:12', 'desk'], ['11:40', 'kitchen'], ['14:28', 'front door']];
def('day', {
  dim: .6, demo: true,
  html: () => cap('A day with the glasses', 'Four moments from one day, played back.',
    `<ol class="days">${MOMENTS.map(([tm, b, s, c]) => `<li class="${c}"><i class="bar"></i><time>${tm}</time><b>${b}</b><small>${s}</small></li>`).join('')}</ol>`) +
    `<div class="depth"><div class="view glass dview" style="left:648px;top:112px;width:872px;height:430px">
      <div class="scn s-ta">
        <svg class="g-draw" viewBox="0 0 860 470" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${room}${avatar(P1[0], P1[1], 1.25, '#5d6f8a')}${avatar(P2[0], P2[1], 1.05, '#6b5a4e')}
          <path class="facebox fb1" d="${ZEN.bracket(P1[0] - 66, P1[1] - 86, P1[0] + 66, P1[1] + 50, 16)}"/>
          <path class="facebox fb2" d="${ZEN.bracket(P2[0] - 56, P2[1] - 74, P2[0] + 56, P2[1] + 42, 14)}"/>
          ${chip('nc1', P1[0], P1[1] - 112, 'unknown')}${chip('nc1b us', P1[0], P1[1] - 112, 'the TA')}${chip('nc2', P2[0], P2[1] - 98, 'unknown')}</svg>
        <div class="ph g-photo" style="background-image:url(media/photos/people.jpg)"></div>
        <svg class="g-photo" viewBox="0 0 872 430" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
          <path class="facebox fb1" style="stroke-width:3.5" d="${ZEN.bracket(TA[0], TA[1], TA[2], TA[3], 18)}"/>
          <path class="facebox fb2" style="stroke-width:3.5" d="${ZEN.bracket(OTHER[0], OTHER[1], OTHER[2], OTHER[3], 20)}"/>
          ${chip('nc1', (TA[0] + TA[2]) / 2, TA[1] - 30, 'unknown')}${chip('nc1b us', (TA[0] + TA[2]) / 2, TA[1] - 30, 'the TA')}${chip('nc2', OTHER[0] - 100, OTHER[1] + 130, 'unknown')}</svg>
      </div>
      <div class="scn s-teach">
        <div class="sphoto" style="width:520px"><div class="ph" style="background-image:url(photos/bottle-hand.jpg)"></div>
          <svg viewBox="0 0 520 430" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><path class="lockbk scan" style="stroke-width:3.5" d="${ZEN.bracket(62, 122, 508, 292, 26)}"/></svg></div>
        <div class="sside" style="left:520px"><div class="when">Pictures taken</div><div class="count"><span class="n">0</span><span class="of"> / about 10</span></div>
          <div class="thumbs">${Array.from({length: 9}, (_, i) => thumb(i)).join('')}</div></div>
      </div>
      <div class="scn s-keys">
        <div class="sphoto" style="width:573px"><div class="ph" style="background-image:url(photos/keys.jpg)"></div>
          <svg viewBox="0 0 400 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><path class="snapbk" d="${ZEN.bracket(172, 26, 380, 296, 18)}"/>
          <rect x="10" y="266" width="150" height="26" rx="8" fill="#0000008c"/><text x="20" y="284" class="snapt">14:28 · snapshot</text></svg></div>
        <div class="sside" style="left:573px"><div class="when">Keys, sightings today</div>
          <div class="ktrack"><i class="kline"></i>${SIGHT.map(([tm, p], i) => `<div class="ks${i === 2 ? ' last' : ''}" style="top:${i * 104}px"><i></i><b>${tm}</b><span>${p}</span></div>`).join('')}</div></div>
      </div>
      <span class="lbl">Headset view</span></div>
      ${voice('left:648px;top:562px')}
      <div class="card glass dcard c-rem" style="left:648px;top:668px;width:872px"><div class="when">Person reminder</div><h3>Ask the TA about the report</h3><div class="fine">Shown the next time the TA is seen. Saved on the laptop.</div></div>
      <div class="card glass dcard c-teach" style="left:648px;top:668px;width:872px"><div class="when">Learned</div><h3>My water bottle</h3><div class="fine">Recognised from now on. Nothing was retrained.</div></div>
      <div class="card glass dcard c-keys" style="left:648px;top:668px;width:872px"><div class="when">Last seen at 14:28</div><h3>In the front door lock</h3><div class="fine">From the sightings log on the laptop. The keys may have moved since then.</div></div>
      <div class="card glass dcard c-ask" style="left:648px;top:668px;width:872px"><div class="when">Check</div><h3>Forget the TA? <span class="chip us yes">Yes</span></h3><div class="fine">Say "yes" to delete everything about the TA.</div></div>
      <div class="card glass dcard c-gone" style="left:648px;top:668px;width:872px"><div class="when">Removed from the laptop</div>
        <div class="dledger">${TRACES.map(x => `<span class="struck tr">${x}</span>`).join('')}</div>
        <h3 class="gone">"The TA" is now <span class="pinkt">unknown</span> again</h3></div></div>`,
  init(h){ const im = new Image(); im.onload = () => { h.root.dataset.photo = '1'; }; im.onerror = () => { h.root.dataset.photo = '0'; }; im.src = 'media/photos/people.jpg'; },
  build(t, h){
    const li = h.qa('.days li'), sc = k => h.q('.s-' + k), cd = k => h.q('.c-' + k), tr = h.qa('.tr');
    const nc1 = h.qa('.nc1'), nc1b = h.qa('.nc1b'), fb1 = h.qa('.fb1'), th = h.qa('.thumb'), n = h.q('.count .n');
    const blurIn = {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: .9};
    const cardIn = (el, at) => t.fromTo(el, {opacity: 0, y: 26, scale: .96, filter: 'blur(12px)'}, blurIn, at);
    const cardOut = (el, at) => t.to(el, {opacity: 0, y: -14, filter: 'blur(8px)', duration: .45}, at);
    /* the list on the left: the current moment turns pink with a bar; the ones before stay lit */
    const focus = (i, at) => {
      li.forEach((x, j) => {
        t.to(x, {opacity: j === i ? 1 : j < i ? .62 : .32, duration: .5}, at)
         .to(x.querySelector('.bar'), {scaleY: j === i ? 1 : 0, duration: .5, ease: 'power3.out'}, at)
         .to(x.querySelector('b'), {color: j === i ? '#ff5ca8' : '#ffffff', duration: .5}, at);
      });
    };
    const swap = (from, to, at) => t.to(sc(from), {opacity: 0, scale: 1.03, filter: 'blur(10px)', duration: .55}, at)
      .fromTo(sc(to), {opacity: 0, scale: .97, filter: 'blur(10px)'}, {opacity: 1, scale: 1, filter: 'blur(0px)', duration: .7, immediateRender: false}, at + .25);
    const hush = at => t.to(h.q('.voice'), {opacity: 0, duration: .3}, at);

    t.call(() => { n.textContent = '0'; tr.forEach(x => x.style.setProperty('--strike', 0)); h.ro([['faces', '2'], ['known', 'none'], ['heard', 'listening', 'live'], ['memory', 'empty']]); }, null, 0)
     .set([h.q('.voice'), ...h.qa('.dcard'), sc('teach'), sc('keys'), ...nc1b, h.q('.yes'), h.q('.gone'), h.q('.scan'), ...th], {opacity: 0}, 0)
     .set(li, {opacity: .32}, 0).set(h.qa('.days .bar'), {scaleY: 0}, 0).set(fb1, {stroke: '#ffffffb3'}, 0)
     .set(sc('ta'), {opacity: 1, scale: 1, filter: 'blur(0px)'}, 0).set(h.qa('.days b'), {color: '#ffffff'}, 0);
    h.capIn(t, h.q('.cap')); h.glassIn(t, h.q('.dview'), .3); h.roShow(t, .6);
    t.fromTo(li, {x: -14}, {x: 0, duration: .6, stagger: .08}, .5)
     .fromTo([...fb1, ...h.qa('.fb2')], {opacity: 0, scale: 1.3, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .6, stagger: .1}, 1)
     .fromTo([...nc1, ...h.qa('.nc2')], {opacity: 0, y: 8}, {opacity: 1, y: 0, duration: .5, stagger: .1}, 1.2);

    /* 1 · Meet the TA, then the person reminder */
    h.beat(t, 1.8);
    let a = 1.82;
    focus(0, a);
    let e = speak(t, h, 'This is the TA.', a + .1);
    t.call(() => { h.ro([['faces', '2'], ['known', 'the TA', 'hot'], ['heard', 'this is the TA'], ['other face', 'unknown']]); h.sound('lock'); }, null, e)
     .to(nc1, {opacity: 0, duration: .25}, e).fromTo(nc1b, {opacity: 0, scale: .6, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .6, ease: 'back.out(2)'}, e + .1)
     .to(fb1, {stroke: '#ff5ca8', duration: .4}, e);
    e = speak(t, h, 'Remind me to ask the TA about the report.', e + .9);
    t.call(() => { h.ro([['faces', '2'], ['known', 'the TA', 'hot'], ['heard', 'remind me to ask…'], ['reminder', 'saved', 'hot']]); h.sound('soft'); }, null, e + .2);
    cardIn(cd('rem'), e + .2);

    /* 2 · Teach a new item */
    h.beat(t, e + 1.2);
    a = e + 1.22;
    focus(1, a); cardOut(cd('rem'), a); hush(a); swap('ta', 'teach', a);
    e = speak(t, h, 'This is my water bottle.', a + .7);
    t.call(() => h.ro([['heard', 'this is my…'], ['item', 'water bottle', 'hot'], ['pictures', 'taking', 'live'], ['training', 'none']]), null, e)
     .fromTo(h.q('.scan'), {opacity: 0, scale: 1.3, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .5}, e)
     .to(h.q('.scan'), {opacity: .4, duration: .25, repeat: 7, yoyo: true}, e + .5);
    th.forEach((x, i) => t.fromTo(x, {opacity: 0, scale: .6}, {opacity: 1, scale: 1, duration: .35, ease: 'back.out(2)'}, e + .3 + i * .28));
    const o = {v: 0};
    t.fromTo(o, {v: 0}, {v: 10, duration: 2.8, ease: 'none', onUpdate(){ n.textContent = Math.round(o.v); }}, e + .3);
    t.call(() => { h.ro([['heard', 'this is my…'], ['item', 'water bottle', 'hot'], ['pictures', 'about 10', 'hot'], ['training', 'none']]); h.sound('lock'); }, null, e + 3.2);
    cardIn(cd('teach'), e + 3.2);

    /* 3 · Where are my keys? */
    h.beat(t, e + 4.2);
    a = e + 4.22;
    focus(2, a); cardOut(cd('teach'), a); hush(a); swap('teach', 'keys', a);
    t.set(h.qa('.ks'), {opacity: 0}, a).set(h.q('.kline'), {scaleY: 0}, a).set(h.q('.snapbk'), {opacity: 0}, a);
    e = speak(t, h, 'Where are my keys?', a + .7);
    t.call(() => h.ro([['heard', 'where are my keys'], ['command', 'where is it'], ['item', 'keys'], ['answer', 'searching log', 'live']]), null, e - .2)
     .fromTo(h.q('.kline'), {scaleY: 0}, {scaleY: 1, duration: .8, ease: 'power3.out'}, e)
     .fromTo(h.qa('.ks'), {opacity: 0, x: -10}, {opacity: 1, x: 0, duration: .45, stagger: .22, ease: 'back.out(2)'}, e + .2)
     .fromTo(h.q('.snapbk'), {opacity: 0, scale: 1.4, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .6}, e + 1)
     .call(() => { h.ro([['heard', 'where are my keys'], ['command', 'where is it'], ['item', 'keys'], ['answer', 'last seen 14:28', 'hot']]); h.sound('lock'); }, null, e + 1.2);
    cardIn(cd('keys'), e + 1.2);

    /* 4 · Forget: it asks for a "yes", every trace goes, and the TA is a stranger again */
    h.beat(t, e + 2.2);
    a = e + 2.22;
    focus(3, a); cardOut(cd('keys'), a); hush(a); swap('keys', 'ta', a);
    e = speak(t, h, 'Forget the TA.', a + .7);
    t.call(() => h.ro([['heard', 'forget the TA'], ['command', 'forget'], ['who', 'the TA', 'hot'], ['deleted', 'waiting for yes', 'live']]), null, e);
    cardIn(cd('ask'), e);
    h.beat(t, e + 1);
    a = e + 1.02;
    e = speak(t, h, 'Yes.', a);
    t.fromTo(h.q('.yes'), {opacity: 0, scale: .6}, {opacity: 1, scale: 1, duration: .5, ease: 'back.out(2)'}, a + .5)
     .call(() => h.ro([['heard', 'yes'], ['command', 'forget'], ['who', 'the TA', 'hot'], ['deleted', 'deleting', 'live']]), null, a + .6);
    cardOut(cd('ask'), e); cardIn(cd('gone'), e + .2);
    tr.forEach((x, i) => {
      const s = {s: 0};
      t.fromTo(s, {s: 0}, {s: 1, duration: .4, ease: 'power2.inOut', onUpdate(){ x.style.setProperty('--strike', s.s); }}, e + .8 + i * .28)
       .call(() => h.sound('tick'), null, e + 1.1 + i * .28);
    });
    const g = e + 1 + tr.length * .28;
    t.to(nc1b, {opacity: 0, scale: .7, duration: .3}, g).fromTo(nc1, {opacity: 0, scale: .6, transformOrigin: '50% 50%'}, {opacity: 1, scale: 1, duration: .6, ease: 'back.out(2)'}, g + .15)
     .to(fb1, {stroke: '#ffffffb3', duration: .4}, g)
     .fromTo(h.q('.gone'), {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .6}, g + .2)
     .call(() => h.ro([['heard', 'yes'], ['command', 'forget'], ['who', 'unknown'], ['deleted', 'every trace', 'hot']]), null, g + .2);
  }
});
})();
