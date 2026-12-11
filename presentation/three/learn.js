/* Zen Glasses deck: "Watch it learn" in 3-D.
   The real fingerprint points (data/fingerprints.js, CORe50 validation sessions only) as glowing
   points in depth, over a floor grid, with the same slow orbit and the same state-to-state morph
   the slide's timeline drives (h.L = {p, show, a}). The labels ("your item", "lookalike") stay as
   crisp 2-D drawing in slides/act1.js; this piece hands them its camera through h.gl3.proj. */
(() => {
'use strict';
if (!window.ZEN3 || !ZEN3.ok) return;
const {T} = ZEN3.kit;
const kit = ZEN3.kit;
const DOTS = [0xff5ca8, 0xffffff, 0xf1dcc4, 0xb9d3e4, 0xd7c4ff];
const SC = 300, TILT = .34, CX = 1072, CY = 430;

/* a round dot with a solid core and a soft edge */
function dotTexture(){
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const g = c.getContext('2d'), r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  r.addColorStop(0, 'rgba(255,255,255,1)'); r.addColorStop(.38, 'rgba(255,255,255,1)'); r.addColorStop(.5, 'rgba(255,255,255,.45)'); r.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = r; g.fillRect(0, 0, 64, 64);
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return t;
}

ZEN3.piece('learn', h => {
  const D = h.D, S = D.states.length;
  const scene = new T.Scene();
  /* the same lens as the 2-D drawing: 900 px away, 1.25 x focal scale, origin at (1072, 430) on the stage */
  const camera = new T.PerspectiveCamera(2 * Math.atan(450 / 1125) * 180 / Math.PI, kit.W / kit.H, 1, 6000);
  camera.position.set(0, 0, 900); camera.lookAt(0, 0, 0);
  const group = new T.Group(); group.rotation.order = 'XYZ'; scene.add(group);
  const grid = new T.GridHelper(640, 8, 0xffffff, 0xffffff);
  grid.material.transparent = true; grid.material.opacity = .08; grid.position.y = -300; group.add(grid);

  const tex = dotTexture();
  const byGroup = D.groups.map((_, g) => D.pts.filter(p => p.g === g));
  const clouds = byGroup.map((pts, g) => {
    const geo = new T.BufferGeometry();
    geo.setAttribute('position', new T.BufferAttribute(new Float32Array(pts.length * 3), 3));
    const yours = g === 0;
    const m = new T.PointsMaterial({size: yours ? 21 : 16, map: tex, color: DOTS[g % DOTS.length], transparent: true, opacity: yours ? 1 : .78, depthWrite: false, sizeAttenuation: true, toneMapped: false});
    const pts3 = new T.Points(geo, m); pts3.renderOrder = yours ? 2 : 1; group.add(pts3);
    return {pts, geo, m, base: m.opacity};
  });
  /* a faint halo around "your" points */
  const halo = new T.Points(clouds[0].geo, new T.PointsMaterial({size: 60, map: kit.glow('rgba(255,92,168,.55)', 'rgba(255,92,168,.12)', 64), transparent: true, opacity: .5, depthWrite: false, toneMapped: false}));
  group.add(halo);

  const v3 = new T.Vector3();
  h.gl3 = {
    /* stage position of a point given in the slide's own coordinates (x right, y down, z away) */
    proj(v){
      v3.set(v[0], -v[1], -v[2]).applyMatrix4(group.matrixWorld).project(camera);
      return [(v3.x + 1) / 2 * kit.W, (1 - v3.y) / 2 * kit.H, 1];
    }
  };
  return {
    scene, camera,
    update(now, sway, a){
      const L = h.L;
      camera.setViewOffset(kit.W, kit.H, -(CX - 800), -(CY - 450), kit.W, kit.H);
      group.rotation.set(TILT, -ZEN.learnAngle(L), 0);
      group.updateMatrixWorld(true);
      for (const c of clouds) {
        const arr = c.geo.attributes.position.array;
        c.pts.forEach((p, k) => {
          const v = ZEN.learnAt(p, L.p, S);
          arr[k * 3] = v[0] * SC;
          arr[k * 3 + 1] = -v[1] * SC;
          arr[k * 3 + 2] = -v[2] * SC;
        });
        c.geo.attributes.position.needsUpdate = true;
        c.m.opacity = c.base * L.show * a;
      }
      /* your item breathes softly, so the eye finds it first */
      halo.material.opacity = (.42 + .12 * Math.sin(now / 520)) * L.show * a;
      grid.material.opacity = .08 * L.show * a;
    }
  };
});
})();
