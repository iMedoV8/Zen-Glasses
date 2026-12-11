/* Zen Glasses deck: the shared 3-D layer (Three.js r159, saved in vendor/three-r159.min.js).
   - One WebGL canvas sits behind every slide: soft light and drifting dust (the "room" in 3-D),
     plus one 3-D piece per slide that has one (registered with ZEN3.piece(id, make)).
   - A piece reads the numbers its slide's GSAP timeline animates (h.g), so beats, replay,
     skipping and print all land on the same frame as the HTML.
   - No WebGL, or ?nogl in the address: ZEN3.ok stays false and every slide keeps its 2-D drawing.
   - Slow laptop: the pixel ratio drops first, then the dust thins out. */
(() => {
'use strict';
const T = window.THREE;
const PIECES = {};
const ZEN3 = window.ZEN3 = {ok: false, piece: (id, make, opt = {}) => { PIECES[id] = {make, front: !!opt.front}; }, has: id => !!PIECES[id]};
const params = new URLSearchParams(location.search);
const canGL = () => { try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')); } catch (e) { return false; } };
if (!T || params.has('nogl') || !canGL()) return;
ZEN3.ok = true;
document.documentElement.classList.add('gl');

const W = 1600, H = 900;
let R = null, stageEl = null, bg = null, print = false;
const live = [];               /* pieces being shown or fading out */
const Q = {pr: Math.min(window.devicePixelRatio || 1, 1.75), acc: 0, n: 0, low: false};

/* ---------- kit: small shared tools for the pieces ---------- */
const kit = ZEN3.kit = {
  T, W, H,
  /* a rounded rectangle as a flat shape, centred on 0,0 */
  rrect(w, h, r){
    const s = new T.Shape(), x = -w / 2, y = -h / 2; r = Math.min(r, w / 2, h / 2);
    s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r);
    s.lineTo(x + w, y + h - r); s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    s.lineTo(x + r, y + h); s.quadraticCurveTo(x, y + h, x, y + h - r);
    s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y);
    return s;
  },
  /* a pill from x0 to x1 (flat shape), used by the bar charts */
  pill(x0, x1, h){
    const s = new T.Shape(), r = h / 2;
    s.moveTo(x0 + r, -r); s.lineTo(x1 - r, -r); s.absarc(x1 - r, 0, r, -Math.PI / 2, Math.PI / 2, false);
    s.lineTo(x0 + r, r); s.absarc(x0 + r, 0, r, Math.PI / 2, Math.PI * 1.5, false);
    return s;
  },
  /* a soft round glow, drawn once into a canvas */
  glow(inner = '#ffffff', mid = 'rgba(255,255,255,.35)', size = 128){
    const c = document.createElement('canvas'); c.width = c.height = size;
    const g = c.getContext('2d'), r = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    r.addColorStop(0, inner); r.addColorStop(.35, mid); r.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = r; g.fillRect(0, 0, size, size);
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return t;
  },
  /* where an element sits on the 1600 x 900 stage, whatever the window size */
  rect(el, st){
    const s = (st || stageEl).getBoundingClientRect(), k = s.width / W || 1, r = el.getBoundingClientRect();
    return {x: (r.left - s.left) / k, y: (r.top - s.top) / k, w: r.width / k, h: r.height / k};
  },
  /* fade a whole piece: every material keeps its own opacity times a */
  fade(root, a){
    root.traverse(o => {
      const ms = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : [];
      for (const m of ms) {
        if (m.userData.o0 == null) { m.userData.o0 = m.opacity; m.userData.t0 = m.transparent; }
        m.opacity = m.userData.o0 * a; m.transparent = m.userData.t0 || a < .999;
      }
    });
    root.visible = a > .002;
  },
  ease: x => x < 0 ? 0 : x > 1 ? 1 : x * x * (3 - 2 * x),
  clamp: (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)),
  get low(){ return Q.low; },
  env: null,
  print: () => print
};

/* a studio light box, baked once into a reflection map: soft top light, pink on one side, cool on the other */
function makeEnv(){
  const sc = new T.Scene();
  const room = new T.Mesh(new T.BoxGeometry(20, 12, 20), new T.MeshBasicMaterial({color: 0x15131b, side: T.BackSide}));
  sc.add(room);
  /* soft-edged light panels, so reflections fall off gently instead of ending in a hard line */
  const soft = kit.glow('rgba(255,255,255,1)', 'rgba(255,255,255,.55)', 128);
  const panel = (w, h, color, x, y, z, ry = 0, rx = 0) => {
    const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({color, map: soft, transparent: true, side: T.DoubleSide}));
    m.position.set(x, y, z); m.rotation.set(rx, ry, 0); sc.add(m);
  };
  panel(14, 5, 0xfff4ea, 0, 5.8, 0, 0, Math.PI / 2);            /* long top light */
  panel(3, 7, 0xff7cbc, -9.8, 0, -2, Math.PI / 2);              /* pink wall light */
  panel(3, 7, 0x9fdcff, 9.8, .5, 1, -Math.PI / 2);              /* cool wall light */
  panel(8, 4, 0xffffff, 0, 1, -9.8);                            /* soft back window */
  panel(16, 5, 0x9a94a4, 0, 5, 9.8);                            /* soft light behind the viewer: a sheen on front glass */
  const pm = new T.PMREMGenerator(R);
  const tex = pm.fromScene(sc, .04).texture;
  pm.dispose();
  return tex;
}

/* ---------- the shared background: light blooms and drifting dust ---------- */
function makeBackground(){
  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(42, W / H, .1, 100);
  camera.position.set(0, 0, 10);
  const dustTex = kit.glow('rgba(255,255,255,1)', 'rgba(255,240,230,.25)', 64);
  const N = 520, pos = new Float32Array(N * 3), seed = new Float32Array(N);
  let a = 11; const rnd = () => { a = (a * 16807) % 2147483647; return a / 2147483647; };
  for (let i = 0; i < N; i++) {
    pos[i * 3] = (rnd() - .5) * 30; pos[i * 3 + 1] = (rnd() - .5) * 17; pos[i * 3 + 2] = -14 + rnd() * 18; seed[i] = rnd();
  }
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.BufferAttribute(pos, 3));
  const dust = new T.Points(g, new T.PointsMaterial({size: .07, map: dustTex, transparent: true, opacity: .5, depthWrite: false, color: 0xfff1e6}));
  scene.add(dust);
  const blooms = [
    [kit.glow('rgba(255,92,168,.55)', 'rgba(255,92,168,.14)'), 13, -7, 3.2, -9],
    [kit.glow('rgba(255,214,170,.5)', 'rgba(255,214,170,.12)'), 16, 6.5, -1.5, -11],
    [kit.glow('rgba(159,220,255,.45)', 'rgba(159,220,255,.1)'), 12, 9, 4.5, -12]
  ].map(([map, s, x, y, z]) => {
    const m = new T.Mesh(new T.PlaneGeometry(s, s), new T.MeshBasicMaterial({map, transparent: true, opacity: .32, depthWrite: false}));
    m.position.set(x, y, z); m.userData.home = m.position.clone(); scene.add(m); return m;
  });
  const cam = {x: 0, y: 0, tx: 0, ty: 0, dive: 0};
  let act = null;
  return {
    scene, camera,
    go(i, info, instant){
      /* each slide looks at the room from a slightly different spot; a new act dives through the glass */
      cam.tx = Math.sin(i * 1.7) * 1.1; cam.ty = Math.cos(i * 1.3) * .5;
      if (instant || print) { cam.x = cam.tx; cam.y = cam.ty; }
      if (act !== null && info.act !== act && !instant && !print) gsap.fromTo(cam, {dive: 0}, {dive: 1, duration: 1.4, ease: 'power2.inOut'});
      act = info.act;
    },
    update(now, sway){
      const t = now / 1000;
      cam.x += (cam.tx - cam.x) * .03; cam.y += (cam.ty - cam.y) * .03;
      const d = Math.sin(cam.dive * Math.PI);
      camera.position.set(cam.x + sway.x * 1.4, cam.y - sway.y * .8, 10 - d * 7);
      camera.lookAt(cam.x * .4, cam.y * .4, -6);
      dust.rotation.y = t * .012; dust.position.y = Math.sin(t * .2) * .25;
      dust.material.size = (Q.low ? .06 : .07) * (1 + d * 1.6);
      blooms.forEach((b, k) => { b.position.x = b.userData.home.x + Math.sin(t * .07 + k * 2) * 1.2; b.position.y = b.userData.home.y + Math.cos(t * .05 + k) * .8; });
    },
    thin(){ g.setDrawRange(0, N / 2); }
  };
}

/* ---------- attach to the deck's stage ----------
   Two canvases: "back" sits behind the slides (the room, the headset, the point clouds);
   "front" sits over them, for pieces that live on a glass panel (the chart bars), because
   a frosted panel would blur anything drawn behind it. Each has its own renderer and light map. */
function renderer(canvas){
  const r = new T.WebGLRenderer({canvas, antialias: true, alpha: true, preserveDrawingBuffer: print, powerPreference: 'high-performance'});
  r.setPixelRatio(print ? 1 : Q.pr); r.setSize(W, H, false);
  r.outputColorSpace = T.SRGBColorSpace; r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = 1.0;
  r.autoClear = false; r.localClippingEnabled = true; r.setClearColor(0x000000, 0);
  return r;
}
let RF = null, envB = null, envF = null, frontDirty = false;
ZEN3.attach = (el, opts = {}) => {
  stageEl = el; print = !!opts.print;
  const back = document.createElement('canvas'), front = document.createElement('canvas');
  back.className = 'gl back'; front.className = 'gl front';
  back.setAttribute('aria-hidden', 'true'); front.setAttribute('aria-hidden', 'true');
  if (!print) { el.insertBefore(back, el.querySelector('.slides')); el.querySelector('.slides').after(front); }
  R = renderer(back); envB = kit.env = makeEnv();
  RF = renderer(front); { const keep = R; R = RF; envF = makeEnv(); R = keep; }
  bg = makeBackground();
  if (!print) gsap.ticker.add(frame);
};

function pieceFor(h){
  if (h._gl === undefined) {
    const P = PIECES[h.info.id];
    kit.env = P && P.front ? envF : envB;
    h._gl = P ? P.make(h) : null;
    if (h._gl) { h._gl.front = !!P.front; h._gl.alpha = 0; }
    kit.env = envB;
  }
  return h._gl;
}

/* called by deck.js when a slide comes on: fade the old piece out, the new one in */
ZEN3.show = (h, instant) => {
  if (!R) return;
  bg.go(h.index, h.info, instant);
  for (const p of live) if (p.h !== h) gsap.to(p, {alpha: 0, duration: instant ? 0 : .6, ease: 'power2.in', overwrite: true});
  const p = pieceFor(h);
  if (!p) return;
  p.h = h;
  if (!live.includes(p)) live.push(p);
  if (p.enter) p.enter();
  gsap.to(p, {alpha: 1, duration: instant ? 0 : .9, delay: instant ? 0 : .25, ease: 'power2.out', overwrite: true});
};

let lastA = new WeakMap();
function draw(now, sway){
  R.clear();
  bg.update(now, sway);
  R.render(bg.scene, bg.camera);
  let anyFront = false;
  for (let i = live.length - 1; i >= 0; i--) {
    const p = live[i];
    if (p.alpha <= .002 && p.h && !p.h.root.classList.contains('on') && !print) { kit.fade(p.scene, 0); live.splice(i, 1); continue; }
    if (lastA.get(p) !== p.alpha) { kit.fade(p.scene, p.alpha); lastA.set(p, p.alpha); }
    if (p.alpha <= .002) continue;
    p.update(now, sway, p.alpha);
    const r = p.front ? RF : R;
    if (p.front && !anyFront) { RF.clear(); anyFront = true; }
    r.clearDepth();
    r.render(p.scene, p.camera);
  }
  if (anyFront) frontDirty = true;
  else if (frontDirty) { RF.clear(); frontDirty = false; }
}

function frame(time, dt){
  const sway = (window.ZEN && ZEN.sway) || {x: 0, y: 0};
  /* quality step-down: watch the frame time for ~2 seconds at a time */
  Q.acc += dt; Q.n++;
  if (Q.n >= 120) {
    const avg = Q.acc / Q.n; Q.acc = 0; Q.n = 0;
    if (avg > 24 && Q.pr > 1) { Q.pr = 1; for (const r of [R, RF]) { r.setPixelRatio(1); r.setSize(W, H, false); } }
    else if (avg > 24 && !Q.low) { Q.low = true; bg.thin(); }
  }
  draw(performance.now(), sway);
}

/* print: draw one slide's final frame and hand back pictures of both layers */
ZEN3.still = h => {
  if (!R) return null;
  bg.go(h.index, h.info, true);
  live.length = 0; lastA = new WeakMap(); RF.clear(); frontDirty = false;
  const p = pieceFor(h);
  if (p) { p.h = h; p.alpha = 1; if (p.enter) p.enter(); live.push(p); }
  draw(1e5, {x: 0, y: 0});
  const out = {back: R.domElement.toDataURL('image/png'), front: p && p.front ? RF.domElement.toDataURL('image/png') : null};
  live.length = 0;
  return out;
};
})();
