/* Zen Glasses deck engine.
   - A fixed 1600 x 900 stage, scaled to fit the window.
   - Each slide is registered by slides/*.js with ZEN.def(id, {html, build, draw, dim}).
     build(t, h) fills a GSAP timeline; h.beat(at) adds a stop, so "next" plays the slide in beats.
   - Order, titles, speakers and notes come from content/slides.js (window.ZEN_SLIDES).
   - Keys: next/back, S presenter window, N notes, O overview, F fullscreen, R replay,
     L live (demo slides), B bright room, M sound (off at start), Esc closes overlays.
   - index.html?print lays out every slide's final frame, one per page, for the PDF backup.
   - index.html?presenter is the presenter window; it talks to the deck with postMessage. */
(() => {
'use strict';
const DEFS = {};
const ZEN = window.ZEN = {def: (id, d) => { DEFS[id] = d; }};
const params = new URLSearchParams(location.search);
const MODE = params.has('print') ? 'print' : params.has('presenter') ? 'presenter' : 'deck';
const reduce = MODE === 'print' || matchMedia('(prefers-reduced-motion: reduce)').matches;
const W = 1600, H = 900;
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };

/* ---------- one stage: room, dim, slides, readout, the light sweep between slides ---------- */
function makeStage(host){
  const stage = el('div', 'stage');
  stage.innerHTML = `<div class="room" aria-hidden="true"><div class="layer photo"></div><div class="vignette"></div><div class="grain"></div></div>
    <div class="dim" aria-hidden="true"></div>
    <div class="slides"></div>
    <div class="readout" aria-hidden="true"></div>
    <div class="sweep" aria-hidden="true"></div>`;
  host.appendChild(stage);
  /* no status strip on screen: the mode is kept for the presenter window, the clock lives there too */
  return {stage, dim: stage.querySelector('.dim'), slides: stage.querySelector('.slides'), readout: stage.querySelector('.readout'),
    sweep: stage.querySelector('.sweep'), mode: el('span', null, 'replay')};
}

/* ---------- helpers handed to each slide's build(t, h) ---------- */
function helpers(S, root, def){
  const h = {
    root, def, S, reduce, W, H,
    q: s => root.querySelector(s),
    qa: s => [...root.querySelectorAll(s)],
    pauses: [],
    state: {},
    beat(t, at){ t.addPause(at, () => ZEN._tell && ZEN._tell()); h.pauses.push(at); },
    ro(rows){ S.readout.innerHTML = rows.map(([l, v, c]) => `<div><span>${l}</span><b class="${c || ''}">${v}</b></div>`).join(''); },
    roShow(t, at = .2){ t.fromTo(S.readout, {opacity: 0, y: 16}, {opacity: 1, y: 0, duration: .8}, at); },
    capIn(t, target, at = .15){ t.fromTo(target, {opacity: 0, y: 24, scale: .97, filter: 'blur(10px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 1.1}, at); },
    glassIn(t, target, at, dy = 30){ t.fromTo(target, {opacity: 0, y: dy, scale: .96, filter: 'blur(12px)'}, {opacity: 1, y: 0, scale: 1, filter: 'blur(0px)', duration: 1.05}, at); },
    seg(segEl, i, now){
      const s = segEl.querySelectorAll('span'), k = segEl.querySelector('.knob');
      segEl.dataset.i = i;
      s.forEach((x, j) => x.classList.toggle('on', j === i));
      gsap.to(k, {x: s[i].offsetLeft - 5, width: s[i].offsetWidth, backgroundColor: i ? '#ff5ca8' : '#ffffff38', duration: now || reduce ? 0 : .55, ease: 'expo.out'});
    },
    sound: name => sound(name),
    countUp(t, target, to, at, digits = 3, dur = .9){
      const o = {v: 0};
      t.fromTo(o, {v: 0}, {v: to, duration: dur, ease: 'power2.out', onUpdate(){ target.textContent = o.v.toFixed(digits); }, onComplete(){ target.textContent = to.toFixed(digits); }}, at);
    },
    type(t, target, text, at, dur){
      const o = {n: 0};
      t.fromTo(o, {n: 0}, {n: text.length, duration: dur || text.length * .055, ease: 'none', onUpdate(){ target.textContent = text.slice(0, Math.round(o.n)); }}, at);
    },
    wave(t, bars, at, dur){
      t.to(bars, {scaleY: () => .25 + Math.random() * .85, duration: .14, ease: 'none', repeat: Math.max(1, Math.round(dur / .14)), yoyo: true, stagger: {each: .03, from: 'random'}}, at)
       .to(bars, {scaleY: .15, duration: .3}, at + dur);
    }
  };
  return h;
}

/* ---------- sound: short tones from WebAudio, off until M ---------- */
let audio = null, soundOn = false;
function sound(name){
  if (!soundOn || MODE !== 'deck') return;
  try {
    audio = audio || new AudioContext();
    const now = audio.currentTime, tones = {tick: [[880, .05, .04]], lock: [[660, .0, .1], [990, .09, .16]], whoosh: [[220, 0, .25]], soft: [[520, 0, .08]]}[name] || [[600, 0, .06]];
    for (const [f, at, len] of tones) {
      const o = audio.createOscillator(), g = audio.createGain();
      o.type = 'sine'; o.frequency.value = f;
      g.gain.setValueAtTime(0, now + at); g.gain.linearRampToValueAtTime(.08, now + at + .01); g.gain.exponentialRampToValueAtTime(.0001, now + at + len);
      o.connect(g).connect(audio.destination); o.start(now + at); o.stop(now + at + len + .05);
    }
  } catch (e) { /* sound is optional */ }
}

/* ---------- build a slide's DOM into a stage ---------- */
function mountSlide(S, info, i){
  const def = DEFS[info.id];
  const sec = el('section', 'slide');
  sec.id = 's-' + info.id;
  sec.setAttribute('aria-label', info.title);
  sec.innerHTML = def ? def.html(info) : `<div class="tilt"><div class="cap glass"><h2>${info.title}</h2><p>This slide is not built yet.</p></div></div>`;
  /* every title block opens with its act, unless a replay badge already leads it */
  const cap = sec.querySelector('.cap');
  if (cap && !cap.querySelector('.kicker, .badge')) cap.insertAdjacentHTML('afterbegin', `<span class="kicker">${info.act}</span>`);
  S.slides.appendChild(sec);
  const h = helpers(S, sec, def || {});
  h.index = i; h.info = info;
  if (def && def.init) def.init(h);
  return h;
}

/* ---------- PRINT: every slide's final frame, one stage per page ---------- */
function runPrint(){
  document.body.classList.add('print');
  const vp = document.getElementById('viewport');
  /* ?print&pages=6-9 prints only those slides (1-based), so screenshots can be taken in chunks */
  const [p0, p1] = (params.get('pages') || '').split('-').map(Number);
  const keep = i => !p0 || (i + 1 >= p0 && i + 1 <= (p1 || p0));
  let first = true;
  ZEN_SLIDES.forEach((info, i) => {
    if (!keep(i)) return;
    const page = el('div', 'pstage'); vp.appendChild(page);
    const S = makeStage(page), h = mountSlide(S, info, i);
    h.root.classList.add('on'); gsap.set(h.root, {opacity: 1});
    gsap.set(S.dim, {opacity: (h.def.dim ?? .3)});
    const t = gsap.timeline({paused: true, defaults: {ease: 'expo.out'}});
    if (h.def.build) h.def.build(t, h);
    t.progress(1);
    if (window.ZEN3 && ZEN3.ok) {
      if (first) ZEN3.attach(S.stage, {print: true});
      first = false;
      const shot = ZEN3.still(h);
      if (shot) {
        const back = el('img', 'gl back'); back.alt = ''; back.src = shot.back; S.stage.insertBefore(back, S.slides);
        if (shot.front) { const front = el('img', 'gl front'); front.alt = ''; front.src = shot.front; S.slides.after(front); }
      }
    }
    if (h.def.draw) h.def.draw(h, 1e9);
  });
  document.fonts.ready.then(() => { document.body.dataset.ready = '1'; });
}

/* ---------- DECK and PRESENTER ---------- */
function runDeck(){
  const vp = document.getElementById('viewport');
  const S = makeStage(vp);
  const H_ = ZEN_SLIDES.map((info, i) => mountSlide(S, info, i));
  const GL = window.ZEN3 && ZEN3.ok;
  if (GL) ZEN3.attach(S.stage);
  let cur = -1, tl = null, startedAt = 0, liveOn = false;
  const isPresenter = MODE === 'presenter';
  const peer = isPresenter ? window.opener : null;
  let presenterWin = null;

  function fit(){
    const box = isPresenter ? document.getElementById('pv-stage').getBoundingClientRect() : {left: 0, top: 0, width: innerWidth, height: innerHeight};
    const k = Math.min(box.width / W, box.height / H);
    S.stage.style.transform = `translate(${box.left + (box.width - W * k) / 2}px, ${box.top + (box.height - H * k) / 2}px) scale(${k})`;
  }
  addEventListener('resize', fit);

  /* no pointer parallax: only the title slide drifts, slowly and on its own */
  const sway = ZEN.sway = {x: 0, y: 0};
  gsap.ticker.add(() => {
    const now = performance.now();
    if (!reduce) {
      const on = cur === 0, tx = on ? .14 * Math.sin(now / 3600) : 0, ty = on ? .07 * Math.sin(now / 2700) : 0;
      sway.x += (tx - sway.x) * .03; sway.y += (ty - sway.y) * .03;
      const m = Math.hypot(sway.x, sway.y);
      S.stage.style.setProperty('--px', sway.x.toFixed(4)); S.stage.style.setProperty('--py', sway.y.toFixed(4));
      S.stage.style.setProperty('--tilt', m < 1e-4 ? '0 1 0 0deg' : `${(-sway.y / m).toFixed(3)} ${(sway.x / m).toFixed(3)} 0 ${(m * 6).toFixed(2)}deg`);
    }
    const h = H_[cur];
    if (h && h.def.draw) h.def.draw(h, now, sway);
  });

  function beatIndex(){ if (!tl) return 0; const tm = tl.time(); return H_[cur].pauses.filter(p => p <= tm + 1e-3).length; }
  function tell(){
    const msg = {zen: 'state', cur, beat: beatIndex(), beats: H_[cur] ? H_[cur].pauses.length : 0, startedAt, mode: S.mode.textContent};
    if (presenterWin && !presenterWin.closed) presenterWin.postMessage(msg, '*');
  }

  function go(n, opt = {}){
    n = Math.max(0, Math.min(ZEN_SLIDES.length - 1, n));
    if (n === cur && !opt.replay && !opt.end && !opt.beat) return;
    if (liveOn) live(false, true);
    const prev = cur >= 0 && n !== cur ? H_[cur] : null, h = H_[n];
    if (tl) tl.kill();
    /* the transition: the old slide slides away and softens, a band of light crosses the glass,
       the new slide settles in from the side it comes from (forward from the right, back from the left) */
    const dir = prev ? (n > H_.indexOf(prev) ? 1 : -1) : 0;
    if (prev) {
      gsap.killTweensOf(prev.root);
      gsap.to(prev.root, {opacity: 0, x: -dir * 70, filter: 'blur(8px)', duration: reduce ? 0 : .55, ease: 'power2.in', onComplete: () => { prev.root.classList.remove('on'); gsap.set(prev.root, {x: 0, filter: 'none'}); }});
      if (prev.def.leave) prev.def.leave(prev);
      if (!reduce) gsap.fromTo(S.sweep, {xPercent: dir > 0 ? -110 : 110, opacity: 1}, {xPercent: dir > 0 ? 110 : -110, duration: 1.25, ease: 'power2.inOut', onComplete: () => gsap.set(S.sweep, {opacity: 0})});
    }
    H_.forEach(x => { if (x !== h && x !== prev) { x.root.classList.remove('on'); gsap.set(x.root, {opacity: 0}); } });
    gsap.killTweensOf(h.root);
    h.root.classList.add('on');
    if (prev && !reduce) gsap.fromTo(h.root, {opacity: 0, x: dir * 90}, {opacity: 1, x: 0, filter: 'none', duration: 1.15, delay: .3, ease: 'expo.out'});
    else gsap.set(h.root, {opacity: 1, x: 0, filter: 'none'});
    cur = n;
    S.mode.textContent = 'replay'; S.mode.classList.remove('live');
    gsap.to(S.dim, {opacity: h.def.dim ?? .3, duration: reduce ? 0 : 1.2, ease: 'power2.inOut'});
    gsap.set(S.readout, {opacity: 0});
    h.pauses = []; h.state = {};
    const t = tl = gsap.timeline({defaults: {ease: 'expo.out'}, delay: prev && !reduce ? .35 : 0, onUpdate: tellSoon, onComplete: tell});
    if (h.def.build) h.def.build(t, h);
    if (GL) ZEN3.show(h, !prev);
    if (opt.end) { t.progress(1); t.pause(); }
    else if (opt.beat) { const p = h.pauses[opt.beat - 1]; t.seek(p ?? t.duration(), false); t.pause(); }
    else if (reduce) { const p = h.pauses[0]; t.seek(p ?? t.duration(), false); t.pause(); }
    if (notes.classList.contains('on')) showNotes();
    const recs = (window.ZEN_CONFIG && ZEN_CONFIG.recordings) || [];
    if (ZEN_SLIDES[n].demo && recs.includes(ZEN_SLIDES[n].id) && !opt.end && !opt.noRecording) recording();
    sound('soft');
    try { history.replaceState(null, '', location.pathname + location.search + '#' + (n + 1)); } catch (e) { /* file:// may refuse */ }
    tell();
  }
  let tellT = 0;
  function tellSoon(){ const now = performance.now(); if (now - tellT > 250) { tellT = now; tell(); } }

  function next(){
    if (!startedAt) startedAt = Date.now();
    if (!tl) return go(0);
    const h = H_[cur], tm = tl.time(), np = h.pauses.find(p => p > tm + 1e-3);
    if (tl.isActive()) { tl.pause(); tl.seek(np ?? tl.duration(), false); tell(); return; }
    if (np !== undefined || tm < tl.duration() - 1e-3) {
      if (reduce) { tl.seek(np ?? tl.duration(), false); tl.pause(); tell(); return; }
      tl.play(); sound('tick'); tell(); return;
    }
    go(cur + 1);
  }
  function back(){ go(cur - 1, {end: true}); }

  /* ---------- notes, overview, toast ---------- */
  const notes = el('aside', 'notes'); document.body.appendChild(notes);
  const showNotes = () => { const info = ZEN_SLIDES[cur]; notes.innerHTML = `<h5>${cur + 1} · ${info.title} · ${info.speaker}</h5>${info.notes}`; };
  const overview = el('nav', 'overview'); overview.setAttribute('aria-label', 'All slides'); document.body.appendChild(overview);
  function buildOverview(){
    let html = '', act = '';
    ZEN_SLIDES.forEach((s, i) => {
      if (s.act !== act) { act = s.act; html += `<h6>${act}</h6>`; }
      html += `<button type="button" data-i="${i}" aria-current="${i === cur}"><span class="n">${String(i + 1).padStart(2, '0')}${s.demo ? ' · demo' : ''}</span><span class="t">${s.title}</span><span class="w">${s.speaker} · about ${s.minutes} min</span></button>`;
    });
    overview.innerHTML = html;
  }
  overview.addEventListener('click', e => { const b = e.target.closest('button'); if (b) { overview.classList.remove('on'); go(+b.dataset.i); } });
  const toastEl = el('div', 'toast glass'); S.stage.appendChild(toastEl);
  function toast(text){ toastEl.textContent = text; gsap.killTweensOf(toastEl); gsap.fromTo(toastEl, {opacity: 0, y: 10}, {opacity: 1, y: 0, duration: .3}); gsap.to(toastEl, {opacity: 0, duration: .4, delay: 2.2}); }

  /* ---------- live mode: dive into the lens, show /audience; fall back quietly ----------
     Only addresses on this laptop are allowed. A "Back to deck" button stays visible, because a click
     inside the live page takes the keyboard away from the deck. */
  const liveEl = el('div', 'livemode');
  liveEl.innerHTML = '<div class="lens"></div><div class="msg glass"></div><button type="button" class="back glass">Back to deck · L</button>';
  S.stage.appendChild(liveEl);
  const lens = liveEl.querySelector('.lens'), lmsg = liveEl.querySelector('.msg');
  liveEl.querySelector('.back').addEventListener('click', e => { e.stopPropagation(); live(false); });
  let liveTry = 0;
  const LOCAL = /^(localhost|127\.0\.0\.1|\[::1\])$/;
  function openLens(){
    liveEl.classList.add('on'); lens.innerHTML = ''; gsap.set(lmsg, {opacity: 0});
    gsap.fromTo(lens, {clipPath: 'circle(0% at 50% 50%)'}, {clipPath: 'circle(75% at 50% 50%)', duration: reduce ? 0 : 1.1, ease: 'power3.inOut'});
    sound('whoosh');
  }
  /* plays media/<slide id>.mp4 in the lens; if there is none, closes the lens and replays the slide */
  function recording(why){
    liveOn = true; const my = ++liveTry, id = ZEN_SLIDES[cur].id;
    if (!liveEl.classList.contains('on')) openLens();
    const vid = el('video'); vid.muted = true; vid.playsInline = true; vid.autoplay = true;
    let done = false;
    const noVideo = () => {
      if (done || my !== liveTry) return; done = true;
      live(false);
      if (why) { toast(`${why} · showing the replay`); go(cur, {replay: true, noRecording: true}); }
    };
    vid.addEventListener('loadeddata', () => {
      if (done || my !== liveTry) return; done = true;
      lens.innerHTML = ''; lens.appendChild(vid);
      lmsg.textContent = 'Recording of the real app (not live)'; gsap.to(lmsg, {opacity: 1, duration: .4});
      S.mode.textContent = 'recording'; S.mode.classList.add('live'); tell();
    });
    vid.addEventListener('error', noVideo);
    setTimeout(noVideo, 1500);
    vid.src = `media/${id}.mp4`;
  }
  function live(on, quiet){
    if (on && !(ZEN_SLIDES[cur].demo)) { toast('Live view is for the demo slides'); return; }
    if (!on) {
      liveOn = false; liveTry++;
      gsap.to(lens, {clipPath: 'circle(0% at 50% 50%)', duration: quiet || reduce ? 0 : .7, ease: 'power3.in', onComplete: () => { lens.innerHTML = ''; liveEl.classList.remove('on'); }});
      gsap.set(lmsg, {opacity: 0});
      S.mode.textContent = 'replay'; S.mode.classList.remove('live');
      window.focus(); tell(); return;
    }
    let url;
    try { url = new URL((window.ZEN_CONFIG && ZEN_CONFIG.liveUrl) || 'https://localhost:8000/audience'); } catch (e) { url = null; }
    if (!url || !/^https?:$/.test(url.protocol) || !LOCAL.test(url.hostname)) { toast('The live address in config.js must be on this laptop'); return; }
    liveOn = true; const my = ++liveTry;
    openLens();
    S.mode.textContent = 'connecting'; S.mode.classList.add('live'); tell();
    const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), 4000);
    fetch(url.href, {mode: 'no-cors', cache: 'no-store', signal: ctl.signal}).then(() => {
      clearTimeout(timer);
      if (my !== liveTry) return;
      const f = el('iframe'); f.src = url.href; f.title = 'Live audience view'; f.referrerPolicy = 'no-referrer';
      lens.appendChild(f);
      S.mode.textContent = 'live';
      lmsg.textContent = 'Live · if this shows an error, press L for the replay'; gsap.fromTo(lmsg, {opacity: 1}, {opacity: 0, duration: .6, delay: 3});
      tell();
    }).catch(() => { clearTimeout(timer); if (my === liveTry) recording('Live view not reachable'); });
  }

  /* ---------- keys ---------- */
  function key(k, e){
    if (overview.classList.contains('on') && k !== 'o' && k !== 'escape') return;
    switch (k) {
      case 'arrowright': case ' ': case 'pagedown': case 'enter': next(); break;
      case 'arrowleft': case 'pageup': case 'backspace': back(); break;
      case 'home': go(0); break;
      case 'end': go(ZEN_SLIDES.length - 1, {end: true}); break;
      case 'r': go(cur, {replay: true}); break;
      case 'n': showNotes(); notes.classList.toggle('on'); break;
      case 'o': buildOverview(); overview.classList.toggle('on'); if (overview.classList.contains('on')) overview.querySelector('[aria-current=true]')?.focus(); break;
      case 'f': if (!document.fullscreenElement) { const r = document.documentElement.requestFullscreen?.(); if (r) r.catch(() => toast('Press F in the deck window')); } else document.exitFullscreen?.(); break;
      case 'b': document.body.classList.toggle('bright'); toast(document.body.classList.contains('bright') ? 'Bright room on' : 'Bright room off'); break;
      case 'm': soundOn = !soundOn; toast(soundOn ? 'Sound on' : 'Sound off'); sound('soft'); break;
      case 'l': live(!liveOn); break;
      case 's': openPresenter(); break;
      case 'escape': overview.classList.remove('on'); notes.classList.remove('on'); if (liveOn) live(false); break;
      default: return false;
    }
    if (e) e.preventDefault();
    return true;
  }
  function openPresenter(){
    if (presenterWin && !presenterWin.closed) { presenterWin.focus(); return; }
    presenterWin = window.open(location.pathname + '?presenter', 'zen-presenter', 'width=1280,height=800');
    if (!presenterWin) toast('Allow pop-ups to open the presenter window');
  }

  ZEN.go = go; ZEN.next = next; ZEN._tell = tell;
  if (isPresenter) { runPresenterUI(S, H_, {go, fit}); return; }

  addEventListener('keydown', e => { if (e.metaKey || e.ctrlKey || e.altKey) return; key(e.key.toLowerCase(), e); });
  addEventListener('message', e => {
    const d = e.data; if (!d || !d.zen) return;
    if (d.zen === 'key' && e.source && e.source === presenterWin && typeof d.key === 'string') key(d.key);
    else if (d.zen === 'hello' && e.source && (!presenterWin || presenterWin.closed || e.source === presenterWin)) { presenterWin = e.source; tell(); }
  });
  /* tap or click the right two thirds for next, the left third for back */
  S.stage.addEventListener('click', e => { if (liveOn) return; (e.clientX < innerWidth / 3 ? back : next)(); });
  fit();
  const start = Math.max(1, parseInt(location.hash.slice(1), 10) || 1) - 1;
  document.fonts.ready.then(() => go(start));
}

/* ---------- presenter window ---------- */
function runPresenterUI(S, H_, api){
  document.body.classList.add('presenter');
  document.title = 'Presenter · Zen Glasses';
  const ui = el('div', 'pv');
  ui.innerHTML = `<div id="pv-stage"></div><div class="pv-side">
      <div class="pv-row"><span class="pv-clock" id="pv-timer">00:00</span><span class="pv-now" id="pv-now"></span></div>
      <div class="pv-who" id="pv-who"></div><h2 id="pv-title"></h2><div class="pv-beats" id="pv-beats"></div>
      <div class="pv-notes" id="pv-notes"></div>
      <div class="pv-next"><span>Next</span><b id="pv-next"></b></div>
      <div class="pv-keys">→ next · ← back · R replay · L live · B bright · M sound · F fullscreen (deck window)</div></div>`;
  document.body.appendChild(ui);
  const style = el('style', null, `.pv{position:fixed;inset:0;display:grid;grid-template-columns:62% 38%;background:none;pointer-events:none;color:#ecedef;font-family:var(--sans)}
    #pv-stage{position:relative;margin:24px}
    .presenter #viewport{z-index:1;pointer-events:none}
    .pv-side{position:relative;z-index:2;pointer-events:auto;padding:28px 30px;display:flex;flex-direction:column;gap:14px;overflow:auto;background:#0b0c10}
    .pv-row{display:flex;justify-content:space-between;align-items:baseline}.pv-clock{font:600 54px/1 var(--mono)}.pv-now{font:500 20px/1 var(--mono);color:#a3a7b0}
    .pv-who{font:600 15px/1 var(--mono);letter-spacing:.06em;text-transform:uppercase;color:var(--pink)}
    .pv h2{margin:0;font:700 34px/1.1 var(--sans)}.pv-beats{font:500 16px/1 var(--mono);color:#a3a7b0}
    .pv-notes{font:400 21px/1.5 var(--sans);color:#e9e9ee}.pv-next{margin-top:auto;padding-top:14px;border-top:1px solid #2a2d33;display:flex;flex-direction:column;gap:6px}
    .pv-next span{font:600 13px/1 var(--mono);text-transform:uppercase;letter-spacing:.06em;color:#a3a7b0}.pv-next b{font:600 22px/1.2 var(--sans)}
    .pv-keys{font:400 14px/1.4 var(--sans);color:#a3a7b0}`);
  document.head.appendChild(style);
  const $ = id => document.getElementById(id);
  let startedAt = 0, shown = -1;
  api.fit(); addEventListener('resize', api.fit);
  addEventListener('message', e => {
    const d = e.data; if (!d || d.zen !== 'state' || e.source !== window.opener) return;
    startedAt = d.startedAt;
    if (d.cur !== shown) { shown = d.cur; api.go(d.cur, {end: true}); }
    const info = ZEN_SLIDES[d.cur], nx = ZEN_SLIDES[d.cur + 1];
    $('pv-who').textContent = `${String(d.cur + 1).padStart(2, '0')} / ${ZEN_SLIDES.length} · ${info.speaker} · about ${info.minutes} min · ${d.mode}`;
    $('pv-title').textContent = info.title;
    $('pv-beats').textContent = d.beats ? `beat ${Math.min(d.beat + 1, d.beats + 1)} of ${d.beats + 1}` : '';
    $('pv-notes').innerHTML = info.notes;
    $('pv-next').textContent = nx ? nx.title : 'End of the talk';
  });
  addEventListener('keydown', e => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (window.opener) { window.opener.postMessage({zen: 'key', key: e.key.toLowerCase()}, '*'); e.preventDefault(); }
  });
  setInterval(() => {
    const s = startedAt ? Math.floor((Date.now() - startedAt) / 1000) : 0;
    $('pv-timer').textContent = `${String(s / 60 | 0).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
    $('pv-now').textContent = new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
  }, 500);
  if (window.opener) window.opener.postMessage({zen: 'hello'}, '*');
  else $('pv-notes').textContent = 'Open this window from the deck with S.';
}

addEventListener('DOMContentLoaded', () => {
  if (!window.gsap) { document.body.textContent = 'GSAP did not load: check presentation/vendor/.'; return; }
  if (MODE === 'print') runPrint(); else runDeck();
});
})();
