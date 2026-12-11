/* Zen Glasses deck: the 3-D headset (title slide, and again on the close).
   A phone in a VR box, drawn as a simple Vision-style visor:
   an aluminium frame, a black glass front, a soft fabric seal and strap.
   The phone slides in from above with its screen towards us, turns to face the eyes,
   then the two lenses light up pink through the glass.
   The slide's timeline drives h.g = {on, strap, phone, glow}, each from 0 to 1. */
(() => {
'use strict';
if (!window.ZEN3 || !ZEN3.ok) return;
const {T, ease, clamp} = ZEN3.kit;
const kit = ZEN3.kit;
const BEND = .075;                                   /* the visor curves back towards the sides */
const bendZ = x => -BEND * x * x;
/* bend the flat extrusion into a curved visor. The flat front and back are cut into long thin
   triangles, so their normals are set from the curve itself: smooth light, no faceted glints */
const bend = geo => {
  const p = geo.attributes.position;
  geo.computeVertexNormals();                        /* flat first: the front and back faces point straight along z */
  const cap = []; let n = geo.attributes.normal;
  for (let i = 0; i < n.count; i++) { const nz = n.getZ(i); if (Math.abs(nz) > .999) cap.push([i, Math.sign(nz)]); }
  for (let i = 0; i < p.count; i++) p.setZ(i, p.getZ(i) + bendZ(p.getX(i)));
  geo.computeVertexNormals();
  n = geo.attributes.normal; const v = new T.Vector3();
  for (const [i, sg] of cap) { v.set(2 * BEND * p.getX(i) * sg, 0, sg).normalize(); n.setXYZ(i, v.x, v.y, v.z); }
  n.needsUpdate = true;
  return geo;
};

/* the visor outline: a soft rounded rectangle with an arch for the nose */
function visor(w, h, r, nose = .52){
  const s = new T.Shape(), x0 = -w / 2, x1 = w / 2, y0 = -h / 2, y1 = h / 2, nw = nose * 1.25;
  s.moveTo(x0 + r, y1); s.lineTo(x1 - r, y1); s.bezierCurveTo(x1 - r * .25, y1, x1, y1 - r * .25, x1, y1 - r);
  s.lineTo(x1, y0 + r); s.bezierCurveTo(x1, y0 + r * .2, x1 - r * .2, y0, x1 - r, y0);
  s.lineTo(nw, y0); s.bezierCurveTo(nw * .55, y0, nw * .42, y0 + nose, 0, y0 + nose);
  s.bezierCurveTo(-nw * .42, y0 + nose, -nw * .55, y0, -nw, y0);
  s.lineTo(x0 + r, y0); s.bezierCurveTo(x0 + r * .2, y0, x0, y0 + r * .2, x0, y0 + r);
  s.lineTo(x0, y1 - r); s.bezierCurveTo(x0, y1 - r * .25, x0 + r * .25, y1, x0 + r, y1);
  return s;
}
const extrude = (shape, depth, bt, bs, z) => {
  const g = new T.ExtrudeGeometry(shape, {depth, bevelEnabled: true, bevelThickness: bt, bevelSize: bs, bevelSegments: 8, curveSegments: 48});
  g.translate(0, 0, z); return bend(g);
};

/* the phone's screen: the app's stereo view, two round eyes of pink light */
function screenTexture(){
  const c = document.createElement('canvas'); c.width = 1024; c.height = 480;
  const g = c.getContext('2d');
  g.fillStyle = '#0a090e'; g.fillRect(0, 0, 1024, 480);
  for (const cx of [262, 762]) {
    const r = g.createRadialGradient(cx - 40, 200, 10, cx, 240, 205);
    r.addColorStop(0, '#ffe3f0'); r.addColorStop(.45, '#ff5ca8'); r.addColorStop(1, '#5b3bd6');
    g.fillStyle = r; g.beginPath(); g.arc(cx, 240, 196, 0, Math.PI * 2); g.fill();
    g.strokeStyle = 'rgba(255,255,255,.85)'; g.lineWidth = 5; g.lineCap = 'round';
    const b = 58, a = 22;                           /* a small lock-on bracket in each eye */
    g.beginPath();
    g.moveTo(cx - b, 240 - b + a); g.lineTo(cx - b, 240 - b); g.lineTo(cx - b + a, 240 - b);
    g.moveTo(cx + b - a, 240 - b); g.lineTo(cx + b, 240 - b); g.lineTo(cx + b, 240 - b + a);
    g.moveTo(cx + b, 240 + b - a); g.lineTo(cx + b, 240 + b); g.lineTo(cx + b - a, 240 + b);
    g.moveTo(cx - b + a, 240 + b); g.lineTo(cx - b, 240 + b); g.lineTo(cx - b, 240 + b - a);
    g.stroke();
  }
  g.fillStyle = 'rgba(255,255,255,.7)'; g.font = '600 26px "JetBrains Mono", monospace'; g.fillText('ZEN', 40, 52);
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; return t;
}

/* the strap: a soft ribbon around the back of the head */
function strap(){
  const curve = new T.CatmullRomCurve3([
    new T.Vector3(-1.86, -.02, -.5), new T.Vector3(-2.02, 0, -1.5), new T.Vector3(-1.55, 0, -2.75),
    new T.Vector3(0, 0, -3.35), new T.Vector3(1.55, 0, -2.75), new T.Vector3(2.02, 0, -1.5), new T.Vector3(1.86, -.02, -.5)
  ], false, 'centripetal');
  const N = 160, wHalf = .26, pos = [], idx = [];
  for (let i = 0; i <= N; i++) {
    const p = curve.getPointAt(i / N), sag = Math.sin(i / N * Math.PI) * .12;
    pos.push(p.x, p.y + wHalf - sag, p.z, p.x, p.y - wHalf - sag, p.z);
    if (i < N) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  }
  const g = new T.BufferGeometry();
  g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
  const m = new T.Mesh(g, new T.MeshStandardMaterial({color: 0x3b3843, roughness: .93, metalness: 0, side: T.DoubleSide}));
  m.userData.count = idx.length;
  return m;
}

ZEN3.headset = () => {
  const root = new T.Group(), body = new T.Group();
  root.add(body);
  const alu = new T.MeshPhysicalMaterial({color: 0xdcd9e2, metalness: .92, roughness: .26, clearcoat: .4, envMapIntensity: 1.25});
  const glass = new T.MeshPhysicalMaterial({color: 0x050508, metalness: 0, roughness: .1, clearcoat: 1, clearcoatRoughness: .06, envMapIntensity: 1.5, emissive: 0xff5ca8, emissiveIntensity: 0});
  const fabric = new T.MeshStandardMaterial({color: 0x2c2a31, roughness: .95, metalness: 0});
  const frame = new T.Mesh(extrude(visor(3.72, 1.78, .84), .52, .1, .085, -.26), alu);
  const front = new T.Mesh(extrude(visor(3.6, 1.66, .78, .48), .05, .11, .07, .3), glass);
  const seal = new T.Mesh(extrude(visor(3.36, 1.48, .7, .4), .42, .08, .06, -.92), fabric);
  body.add(seal, frame, front);
  /* side pods where the strap meets the frame */
  for (const sx of [-1, 1]) {
    const pod = new T.Mesh(new T.CapsuleGeometry(.11, .34, 8, 16), alu);
    pod.rotation.x = Math.PI / 2; pod.position.set(sx * 1.84, -.02, -.46 + bendZ(1.84)); body.add(pod);
  }
  const band = strap(); body.add(band);

  /* lens light, seen through the black glass */
  const glowTex = kit.glow('rgba(255,236,246,1)', 'rgba(255,92,168,.55)');
  const lenses = [-.84, .84].map(x => {
    const s = new T.Mesh(new T.PlaneGeometry(1.3, 1.3), new T.MeshBasicMaterial({map: glowTex, transparent: true, opacity: 0, depthWrite: false, blending: T.AdditiveBlending, toneMapped: false}));
    s.position.set(x, .06, .5 + bendZ(x)); s.userData.o = 1; body.add(s); return s;
  });
  /* a thin pink rim of light around the glass */
  const rimPts = visor(3.64, 1.7, .79, .49).getPoints(160).map(p => new T.Vector3(p.x, p.y, .47 + bendZ(p.x)));
  const rim = new T.LineLoop(new T.BufferGeometry().setFromPoints(rimPts), new T.LineBasicMaterial({color: 0xff8cc4, transparent: true, opacity: 0, toneMapped: false}));
  body.add(rim);

  /* the phone: dark body, the stereo screen on its face */
  const phone = new T.Group();
  const pbody = new T.Mesh(new T.ExtrudeGeometry(kit.rrect(3.08, 1.5, .2), {depth: .06, bevelEnabled: true, bevelThickness: .02, bevelSize: .02, bevelSegments: 3, curveSegments: 16}),
    new T.MeshPhysicalMaterial({color: 0x121117, metalness: .5, roughness: .3, clearcoat: .6}));
  pbody.geometry.translate(0, 0, -.05);
  const screen = new T.Mesh(new T.PlaneGeometry(2.94, 1.38), new T.MeshBasicMaterial({map: screenTexture(), toneMapped: false}));
  screen.position.z = .035;
  phone.add(pbody, screen);
  body.add(phone);

  /* a soft shadow under the headset */
  const sc = document.createElement('canvas'); sc.width = sc.height = 128;
  const sg = sc.getContext('2d'), rg = sg.createRadialGradient(64, 64, 0, 64, 64, 64);
  rg.addColorStop(0, 'rgba(0,0,0,.5)'); rg.addColorStop(1, 'rgba(0,0,0,0)'); sg.fillStyle = rg; sg.fillRect(0, 0, 128, 128);
  const shadow = new T.Mesh(new T.PlaneGeometry(5.4, 1.5), new T.MeshBasicMaterial({map: new T.CanvasTexture(sc), transparent: true, depthWrite: false}));
  shadow.position.set(0, -1.25, -1.6); shadow.scale.set(1, .35, 1); root.add(shadow);

  return {
    root,
    update(g, now, a = 1){
      const on = ease(g.on || 0), st = clamp(g.strap || 0), ph = g.phone || 0, gl = ease(g.glow || 0), t = now / 1000;
      /* arrive: from a turned, lower, smaller pose to the hero angle; then a slow turn once it glows */
      body.rotation.y = -1.05 + .78 * on + Math.sin(t * .32) * .26 * gl;
      body.rotation.x = .3 - .2 * on + Math.sin(t * .27 + 1) * .03 * gl;
      body.position.y = -.5 * (1 - on) + Math.sin(t * .6) * .04 * gl;
      root.scale.setScalar(.72 + .28 * on);
      shadow.material.opacity = .9 * on * a;
      band.geometry.setDrawRange(0, Math.round(band.userData.count * st / 6) * 6);
      band.visible = st > .01;
      /* the phone: drops in with its screen to us, turns to face the eyes, slides inside */
      const pe = ease(ph), turn = ease(clamp((ph - .3) / .45));
      phone.position.set(0, 3.4 * (1 - pe) + .02, .95 * (1 - pe) - .04);
      phone.rotation.y = Math.PI * turn;
      phone.rotation.x = -.25 * (1 - pe);
      phone.visible = ph < .995 || kit.print();
      /* light */
      for (const s of lenses) { s.material.opacity = gl * .78 * a; s.scale.setScalar(.85 + .15 * gl + Math.sin(t * 1.6) * .02 * gl); }
      rim.material.opacity = gl * .75 * a;
      glass.emissiveIntensity = gl * .018;
    }
  };
};

/* the title slide: the headset assembles above the name */
ZEN3.piece('title', h => {
  const scene = new T.Scene(); scene.environment = kit.env;
  const camera = new T.PerspectiveCamera(30, kit.W / kit.H, .1, 100);
  camera.position.set(0, .2, 12.5); camera.lookAt(0, .2, 0);
  scene.add(new T.HemisphereLight(0xffffff, 0x1d1824, .55));
  const key = new T.DirectionalLight(0xffffff, 1.7); key.position.set(-3, 5, 6); scene.add(key);
  const rimL = new T.DirectionalLight(0xff5ca8, 1.6); rimL.position.set(4, 1.5, -5); scene.add(rimL);
  const fill = new T.DirectionalLight(0x9fdcff, .55); fill.position.set(6, -1, 4); scene.add(fill);
  const hs = ZEN3.headset();
  hs.root.position.y = 1.26;
  scene.add(hs.root);
  return {
    scene, camera,
    update(now, sway, a){
      hs.root.position.x = sway.x * .25; hs.root.rotation.y = sway.x * .12;
      hs.update(h.g || {}, now, a);
    }
  };
});
})();
