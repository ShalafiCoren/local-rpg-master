/* La mesa en 3D: piezas de mazmorra que se van poniendo según se descubre, miniaturas y una bandeja de dados.
   No sabe reglas. Le dicen qué hay (`pon`, `cambia`) y qué pasa (`mueve`, `golpea`, `tira`…), y avisa de lo que se pulsa.
   Los muros son bajos, como en las mazmorras de sobremesa: ninguno tapa una figura y no hay que esconderlos al girar.
   Solo se pinta cuando algo cambia. */
import * as THREE from './lib/three.module.js';
import { GLTFLoader } from './lib/loaders/GLTFLoader.js';
import { OrbitControls } from './lib/controls/OrbitControls.js';
import { RoomEnvironment } from './lib/environments/RoomEnvironment.js';
import { suena } from './sonido.js';

const L = 2, V3 = THREE.Vector3, R = Math.PI / 180, NUEVO = '#4fd8c4', PELIGRO = '#ff6a4d', TURNO = '#ffb340';
const azar = (a, b, c) => { let t = (a * 374761393 + b * 668265263 + (c || 0) * 2147483647 | 0); t = Math.imul(t ^ t >>> 13, 1274126177); return ((t ^ t >>> 16) >>> 0) / 4294967296; };
const suave = t => t * t * (3 - 2 * t), bota = t => { const n = 7.5625, d = 2.75; return t < 1 / d ? n * t * t : t < 2 / d ? n * (t -= 1.5 / d) * t + .75 : t < 2.5 / d ? n * (t -= 2.25 / d) * t + .9375 : n * (t -= 2.625 / d) * t + .984375; };
const VIVO = new THREE.Color(1, 1, 1), DORMIDO = new THREE.Color(.24, .29, .40), col = new THREE.Color(), mat = new THREE.Matrix4(), q = new THREE.Quaternion(), e3 = new THREE.Euler(), v1 = new V3(), v2 = new V3(), v3 = new V3();
const quieto_ = matchMedia('(prefers-reduced-motion: reduce)');

let V = null, avisa = {}, caja, hueco, ren, esc, escD, cam, camD, gira, W = 1, H = 1, listo = false, pide = 0, antes = 0, sombra = true, brillo, bandeja;
let geos = {}, figuras = {}, estilo = '', figs = new Map(), piezas = new Map(), lotes = {}, luces = new Map(), focos = [], rotulos = new Map(), dados = [], tareas = new Set(), foco = null, suyo = false, fuera = 0, sacada = 0, guardar = 0;
let zona, borde, riesgo, encima, camino, alcance = new Map(), ve = new Set(), marcados = new Map(), pasa = null, prisa = 1, saltaDado = null, ultimoSector = null;

const X = x => (x + .5 - V.ancho / 2) * L, Z = y => (y + .5 - V.alto / 2) * L, en = (x, y) => V.celdas[x + ',' + y], roca = (x, y) => en(x, y) === '#', suelo = (x, y) => { const c = en(x, y); return c !== undefined && c !== '#'; };

/* ================================================================ encender */
export async function inicia(donde, sitio, avisos, juego) {
  caja = donde; hueco = sitio; avisa = avisos;
  ren = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'low-power' }); caja.append(ren.domElement); ren.autoClear = false;
  ren.shadowMap.enabled = true; ren.shadowMap.type = THREE.PCFSoftShadowMap; ren.shadowMap.autoUpdate = false; ren.toneMapping = THREE.ACESFilmicToneMapping; ren.toneMappingExposure = 1.18;
  esc = new THREE.Scene(); escD = new THREE.Scene(); esc.background = new THREE.Color('#0f1116'); esc.fog = new THREE.Fog('#0f1116', 80, 170);
  cam = new THREE.PerspectiveCamera(30, 1, 1, 400); camD = new THREE.PerspectiveCamera(24, 1, 1, 400); ponAngulo();
  gira = new OrbitControls(cam, ren.domElement); gira.enableDamping = false; gira.minPolarAngle = .2; gira.maxPolarAngle = 1.18; gira.minDistance = 12; gira.maxDistance = 90; gira.zoomToCursor = true; gira.screenSpacePanning = false;
  gira.mouseButtons = { LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.PAN, RIGHT: THREE.MOUSE.PAN };
  gira.addEventListener('change', () => { despierta(); aguja(); }); gira.addEventListener('start', () => { suyo = true; }); ren.domElement.addEventListener('wheel', () => { suyo = true; }, { passive: true });
  const pm = new THREE.PMREMGenerator(ren); escD.environment = pm.fromScene(new RoomEnvironment(ren), .04).texture;
  const lampara = (s, i, pos, ang, tam, cerca, lejos, radio) => { const l = new THREE.SpotLight('#ffe2b8', i, 0, ang, 1, 2); l.position.set(...pos); l.castShadow = true; l.shadow.mapSize.set(tam, tam); l.shadow.camera.near = cerca; l.shadow.camera.far = lejos; l.shadow.bias = -.0006; l.shadow.normalBias = .03; l.shadow.radius = radio; s.add(l, l.target); return l; };
  const lp = lampara(esc, 4600, [-15, 42, 18], .92, 2048, 15, 85, 5); lp.target.position.set(0, 0, 1); lampara(escD, 1750, [-9, 26, -5], .8, 1024, 8, 60, 7);
  esc.add(new THREE.HemisphereLight('#a9bde6', '#4a2e1a', .95)); escD.add(new THREE.HemisphereLight('#b8c4e6', '#5a3a20', .5));
  for (let i = 0; i < 9; i++) { const p = new THREE.PointLight('#ff9a45', 0, 15, 1.7); esc.add(p); focos.push({ p, de: null }); }   // fijas: si cambiara el número de luces, la tarjeta se pararía a rehacer las sombras
  const tx = new THREE.TextureLoader().load('modelos/mesa.jpg', () => { sombra = true; despierta(); }); tx.colorSpace = THREE.SRGBColorSpace; tx.wrapS = tx.wrapT = THREE.RepeatWrapping; tx.repeat.set(5, 5); tx.anisotropy = 8;
  const tabla = new THREE.Mesh(new THREE.PlaneGeometry(210, 210), new THREE.MeshStandardMaterial({ map: tx, roughness: .6 })); tabla.material.color.setRGB(1.1, 1.06, 1.04); tabla.rotation.x = -Math.PI / 2; tabla.position.y = -.11; tabla.receiveShadow = true; esc.add(tabla);
  { const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'), r = g.createRadialGradient(64, 70, 0, 64, 64, 64); r.addColorStop(0, 'rgba(255,246,214,1)'); r.addColorStop(.09, 'rgba(255,214,130,1)'); r.addColorStop(.2, 'rgba(255,150,50,.55)'); r.addColorStop(.5, 'rgba(255,110,30,.13)'); r.addColorStop(1, 'rgba(255,90,20,0)'); g.fillStyle = r; g.fillRect(0, 0, 128, 128); brillo = new THREE.CanvasTexture(c); brillo.colorSpace = THREE.SRGBColorSpace; }
  const plano = (c, o) => { const m = new THREE.Mesh(new THREE.BufferGeometry(), new THREE.MeshBasicMaterial({ color: c, transparent: true, opacity: o, depthWrite: false, toneMapped: false })); m.visible = false; esc.add(m); return m; };
  zona = plano(NUEVO, .26); borde = plano(NUEVO, .95); riesgo = plano(PELIGRO, .2); encima = plano('#ffffff', .85); encima.geometry = new THREE.PlaneGeometry(1.8, 1.8); encima.rotation.x = -Math.PI / 2; encima.position.y = .1; camino = new THREE.Group(); esc.add(camino);
  haceBandeja();
  const [pz, mu] = await Promise.all([glb('modelos/piezas.glb'), glb('modelos/muros.glb'), ponEstilo(juego, true)]);
  for (const g of [pz, mu]) g.scene.traverse(o => { if (o.isMesh) { const k = (o.name || o.parent.name).replace(/tapa$/, '.tapa').replace(/_?\.+tapa$/, '.tapa'); apaga(o); geos[k] = o; } });
  await Promise.all(["800 40px 'Alegreya Sans'", "600 40px 'Grenze Gotisch'"].map(f => document.fonts.load(f)));
  ratones(); mide(); addEventListener('resize', mide); new ResizeObserver(mide).observe(hueco); listo = true;
  setInterval(() => { if (document.visibilityState === 'visible' && !pide && V && !quieto_.matches) despierta(); }, 95);
}
const apaga = o => { o.material.metalness = 0; o.material.roughness = .82; if (o.material.map) o.material.map.anisotropy = 4; };
const glb = r => new Promise((ok, mal) => new GLTFLoader().load(r, ok, undefined, mal));
export async function ponEstilo(cual, primera) {                     // cambiar de figuras es cambiar de fichero
  if (cual === estilo) return; let g; try { g = await glb(`modelos/figuras_${cual}.glb`); } catch { if (cual === 'kaykit') throw Error('faltan las figuras'); return ponEstilo('kaykit', primera); }
  const n = {}; for (const o of g.scene.children) { o.traverse(m => { if (m.isMesh) apaga(m); }); n[o.name] = o; } figuras = n; estilo = cual;
  if (!primera && V) { for (const F of figs.values()) quitaFigura(F); figs.clear(); pintaFiguras(true); sombra = true; despierta(); }
}
function ponAngulo() { const az = -.36, el = .82; cam.position.set(Math.sin(az) * Math.cos(el) * 40, Math.sin(el) * 40, Math.cos(az) * Math.cos(el) * 40).add(gira ? gira.target : v1.set(0, 0, 0)); }

/* ================================================================ lo que hay en la mesa */
const LADOS = [[0, -1, 0], [0, 1, Math.PI], [-1, 0, Math.PI / 2], [1, 0, -Math.PI / 2]];
const PON = { costillas: { y: .34, gx: .3 }, hueso_a: { y: .16 }, hueso_b: { y: .16 }, hueso_c: { y: .16 }, calavera: { e: .62 }, calavera_vela: { e: .66 }, barril: { e: .82 }, cajas: { e: .74 }, cofre_oro: { e: .86 }, arcon: { e: 1.25 }, altar: { ex: .95, ez: .8 }, ataud: { ex: .9, ey: .8, ez: .98 }, tumba: { e: .9 }, escombro: { e: .5 } };
const HECHOS = { campana, estandarte, cuerda, trampilla, nicho, sotana, puerta_sellada: sello };
const ALTO = { mesa: 1.0, altar: .62, costillas: .85 };
const LLAMA = { calavera_vela: .95, velas: .95, altar: 1.2, capilla: 1.95, farol: .55 };

function plano() {                                                   // todas las piezas que tocan ahora: {id: pieza}
  const r = new Map(), S = (id, t, x, y, z, g, cs, m) => r.set(id, { t, x, y, z, g, cs, ex: 1, ey: 1, ez: 1, gx: 0, gz: 0, ...m });
  for (const k in V.celdas) {
    const c = V.celdas[k]; if (c === '#') continue; const [x, y] = k.split(',').map(Number), a = azar(x, y, 1), cs = [[x, y]];
    S('s' + k, c === ',' ? 'tierra_' + 'abcd'[Math.floor(a * 4)] : V.suelo === 'madera' ? 'madera' : a < .1 ? 'losa_rota_a' : a < .19 ? 'losa_rota_b' : a < .25 ? 'losa_hierba_a' : a < .3 ? 'losa_hierba_b' : 'losa', X(x), 0, Z(y), V.suelo === 'madera' && c !== ',' ? 0 : Math.floor(azar(x, y, 2) * 4) * Math.PI / 2, cs);
    if (c === 'o') S('o' + k, 'pilar', X(x), 0, Z(y), 0, cs, { ex: .92, ey: .56, ez: .92 });
    LADOS.forEach(([dx, dy, g], i) => { if (roca(x + dx, y + dy)) S('m' + i + k, 'muro_bajo', X(x) + dx * 1.5 - Math.cos(g), 0, Z(y) + dy * 1.5 + Math.sin(g), g, cs); });
    if (c === '+' || c === "'" || c === 's') {
      const g = roca(x - 1, y) ? 0 : Math.PI / 2; S('p' + k, 'puerta', X(x), 0, Z(y), g, cs, { ex: .5, ey: .66, ez: .8 });
      if (c !== 's') S('h' + k, 'puerta.tapa', X(x) - .41 * Math.cos(g), 0, Z(y) + .41 * Math.sin(g), g, cs, { ex: .5, ey: .66, ez: .8, hoja: c === "'" ? 1 : 0 });
    }
  }
  const vistos = new Set(); for (const k in V.celdas) { const [x, y] = k.split(',').map(Number); for (const [a, b] of [[x, y], [x + 1, y], [x, y + 1], [x + 1, y + 1]]) vistos.add(a + ',' + b); }
  for (const k of vistos) {                                          // un pilar en cada esquina: tapa la junta de los dos muros
    const [x, y] = k.split(',').map(Number), c = [[x - 1, y - 1], [x, y - 1], [x - 1, y], [x, y]]; if (c.some(p => en(...p) === undefined)) continue;
    const s = c.map(p => roca(...p)), n = s.filter(Boolean).length; if (n !== 1 && n !== 3) continue;
    const i = n === 1 ? s.indexOf(true) : 3 - s.indexOf(false), d = [[-1, -1], [1, -1], [-1, 1], [1, 1]][i];
    S('e' + k, 'pilar_bajo', X(x) - 1 + d[0] * .5, 0, Z(y) - 1 + d[1] * .5, 0, c.filter((p, j) => !s[j]), { ex: .82, ey: 1.09, ez: .82 });
  }
  for (const id in V.cosas) {
    const o = V.cosas[id], cs = o.o && o.o.length ? o.o : [[Math.round(o.x), Math.round(o.y)]], g = -(o.a || 0) * R, p = PON[o.t] || {}, m = { ex: p.ex || p.e || 1, ey: p.ey || p.e || 1, ez: p.ez || p.e || 1, gx: p.gx || 0 };
    if (HECHOS[o.t]) { S('c' + id, '*' + o.t, X(o.x), 0, Z(o.y), g, cs, { o }); }
    else if (o.t === 'escalera') S('c' + id, 'escalera', X(o.x) - 1, 0, Z(Math.round(o.y)), Math.PI / 2, cs, { ex: .5, ey: .3, ez: .5 });
    else if (geos[o.t]) {
      S('c' + id, o.t, X(o.x), p.y || 0, Z(o.y), g, cs, m);
      if (o.t === 'ataud') S('t' + id, 'ataud.tapa', X(o.x) + (o.abierto ? 1.0 : 0), o.abierto ? -.05 : 0, Z(o.y) + (o.abierto ? .25 : 0), g + (o.abierto ? -.35 : 0), cs, { ...m, gz: o.abierto ? -.5 : 0 });
      if (o.t === 'cofre_oro') S('t' + id, 'cofre_oro.tapa', X(o.x) - .5 * Math.sin(g) * .86, .56 * .86, Z(o.y) - .5 * Math.cos(g) * .86, g, cs, { ...m, gx: o.abierto ? -1.5 : 0 });
    } else console.warn('no hay pieza', o.t);
    if (o.encima) S('b' + id, o.encima, X(o.x), (ALTO[o.t] || .8) + (o.encima === 'llave' ? .1 : .26), Z(o.y) + (o.t === 'altar' ? .25 : 0), g + .5, cs, o.encima === 'llave' ? { gx: -.5, ex: 1.1, ey: 1.1, ez: 1.1 } : { gx: -Math.PI / 2, ex: 1.2, ey: 1.2, ez: 1.2 });
  }
  for (const k in V.luces) {
    const [x, y, l] = V.luces[k], d = { n: [0, -1], s: [0, 1], o: [-1, 0], e: [1, 0] }[l], px = X(x) + d[0] * 1.5, pz = Z(y) + d[1] * 1.5;
    S('a' + k, 'poste', px, 0, pz, 0, [[x, y]], { ey: 1.12 }); S('l' + k, 'antorcha', px, 1.95, pz, 0, [[x, y]], { ex: 1.1, ey: 1.1, ez: 1.1 });
  }
  return r;
}

function lote(t) {                                                   // un lote por pieza: miles de triángulos y muy pocas órdenes a la tarjeta
  let l = lotes[t]; if (l && l.libres.length) return l;
  const cap = l ? l.cap * 2 : /^(losa|madera|tierra|muro)/.test(t) ? 64 : 8, g = geos[t], m = new THREE.InstancedMesh(g.geometry, l ? l.malla.material : g.material.clone(), cap);
  if (t === 'madera' && !l) m.material.color.set('#c4ae9e'); m.castShadow = !/^(losa|tierra|madera)/.test(t); m.receiveShadow = true; m.frustumCulled = false; m.instanceMatrix.setUsage(THREE.DynamicDrawUsage); mat.makeScale(0, 0, 0);
  for (let i = 0; i < cap; i++) { m.setMatrixAt(i, mat); m.setColorAt(i, DORMIDO); }
  const n = { malla: m, cap, libres: [], ps: l ? l.ps : [] }; if (l) { for (let i = 0; i < l.cap; i++) { l.malla.getMatrixAt(i, mat); m.setMatrixAt(i, mat); l.malla.getColorAt(i, col); m.setColorAt(i, col); } esc.remove(l.malla); l.malla.dispose(); }
  for (let i = cap - 1; i >= (l ? l.cap : 0); i--) n.libres.push(i); esc.add(m); return lotes[t] = n;
}
function mete(id, p) {
  Object.assign(p, { k: 0, luz: 0, t0: null, hoja0: p.hoja || 0 });
  if (p.t[0] === '*') { p.grupo = HECHOS[p.t.slice(1)](p); p.grupo.traverse(o => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; } }); p.grupo.position.set(p.x, 0, p.z); p.grupo.visible = false; esc.add(p.grupo); }
  else { if (!geos[p.t]) { console.warn('no hay pieza', p.t); return; } const l = lote(p.t); p.n = l.libres.pop(); }
  piezas.set(id, p);
}
function saca(id) { const p = piezas.get(id); if (p.grupo) { esc.remove(p.grupo); p.grupo.traverse(o => { if (o.isMesh && o.userData.mia) { o.geometry.dispose(); } }); } else { mat.makeScale(0, 0, 0); const l = lotes[p.t]; l.malla.setMatrixAt(p.n, mat); l.malla.instanceMatrix.needsUpdate = true; l.libres.push(p.n); } piezas.delete(id); }
const IGUAL = ['t', 'x', 'y', 'z', 'g', 'ex', 'ey', 'ez', 'gx', 'gz'];
function ponPiezas(deGolpe) {
  const n = plano();
  for (const [id, p] of [...piezas]) { const o = n.get(id); if (!o || p.t !== o.t || (p.grupo && JSON.stringify(p.o) !== JSON.stringify(o.o))) saca(id); }
  for (const [id, o] of n) { const p = piezas.get(id); if (!p) mete(id, o); else { let c = false; for (const k of IGUAL) if (p[k] !== o[k]) { p[k] = o[k]; c = true; } p.cs = o.cs; if (p.hoja !== o.hoja) p.hoja = o.hoja; if (c) coloca(p); } }
  if (deGolpe) for (const p of piezas.values()) { p.k = 1; p.t0 = 0; p.hoja0 = p.hoja || 0; p.luz = p.cs.some(c => ve.has(c[0] + ',' + c[1])) ? 1 : 0; coloca(p); tinte(p); }
  ponLuces(); ponRotulos(); sombra = true;
}
function coloca(p) {
  if (p.grupo) { p.grupo.visible = p.k > 0; p.grupo.position.y = (1 - bota(p.k)) * 8; return; }
  const cae = (1 - bota(p.k)) * 6, s = p.k > 0 ? 1 : 0; e3.set(p.gx, p.g + p.hoja0 * -1.9, p.gz, 'YXZ'); q.setFromEuler(e3); mat.compose(v1.set(p.x, p.y + cae, p.z), q, v2.set(p.ex * s, p.ey * s, p.ez * s)); const l = lotes[p.t].malla; l.setMatrixAt(p.n, mat); l.instanceMatrix.needsUpdate = true;
}
function tinte(p) { if (p.grupo) { p.grupo.traverse(o => { if (o.isMesh && o.material.color) { o.userData.c = o.userData.c || o.material.color.clone(); o.material.color.copy(o.userData.c).multiply(col.copy(DORMIDO).lerp(VIVO, p.luz)); } }); return; } const l = lotes[p.t].malla; l.setColorAt(p.n, col.copy(DORMIDO).lerp(VIVO, p.luz)); l.instanceColor.needsUpdate = true; }

/* ---------- lo que no viene en ningún paquete ---------- */
const M = (c, r = .8, m = 0, mas) => new THREE.MeshStandardMaterial({ color: c, roughness: r, metalness: m, ...mas });
const malla = (g, geo, m, x = 0, y = 0, z = 0) => { const o = new THREE.Mesh(geo, m); o.position.set(x, y, z); o.userData.mia = 1; g.add(o); return o; };
const bloque = (g, a, b, c, m, x, y, z) => malla(g, new THREE.BoxGeometry(a, b, c), m, x, y, z);
function campana() {
  const g = new THREE.Group(), b = M('#a8772c', .34, .85), m = M('#5d3b22', .85), p = [[0, 2.02], [.32, 2.0], [.5, 1.86], [.58, 1.6], [.64, 1.1], [.74, .62], [.95, .24], [1.12, .08], [1.12, 0], [1.0, 0], [.6, .6], [.5, 1.5], [0, 1.8]].map(a => new THREE.Vector2(a[0], a[1]));
  const c = new THREE.Group(); c.name = 'bronce'; c.position.y = 2.95; malla(c, new THREE.LatheGeometry(p, 40), b, 0, -2.2, 0); g.add(c); bloque(g, 5.1, .36, .4, m, 0, 3.05, 0);
  for (const s of [-1, 1]) { bloque(g, .4, 3.1, .4, m, s * 2.3, 1.55, 0); bloque(g, .3, 1.5, .3, m, s * 1.85, 2.5, 0).rotation.z = s * .75; bloque(g, .5, .25, 2, m, s * 2.3, .12, 0); } return g;
}
function estandarte(p) {                                             // con su pie, porque el muro es bajo
  const g = new THREE.Group(), m = M('#4a3020', .8), h = M('#8a6a30', .4, .6); for (const s of [-1, 1]) { bloque(g, .12, 3.0, .12, m, s * .82, 1.5, 0); bloque(g, .16, .1, .8, m, s * .82, .05, 0); malla(g, new THREE.SphereGeometry(.12, 10, 8), h, s * .82, 3.05, 0); } bloque(g, 1.8, .1, .1, m, 0, 2.9, 0);
  const o = new THREE.Mesh(geos.estandarte.geometry, geos.estandarte.material.clone()); o.scale.set(.92, .78, .92); o.position.set(0, .02, .04); g.add(o); const s = new THREE.Group(); s.add(g); g.position.z = -.62; return s;
}
function cuerda() { const g = new THREE.Group(), m = M('#b39a6a', .95); malla(g, new THREE.CylinderGeometry(.05, .05, 2.6, 8), m, 0, 3.0, 0); malla(g, new THREE.SphereGeometry(.12, 10, 8), m, 0, 2.6, 0).scale.y = 1.3; malla(g, new THREE.CylinderGeometry(.075, .035, .22, 8), m, 0, 1.62, 0); return g; }
function trampilla() {
  const g = new THREE.Group(), m = M('#6b4526', .8), h = M('#3a3b42', .45, .7); bloque(g, 1.86, .1, 1.86, h, 0, .05, 0); for (let i = 0; i < 5; i++) bloque(g, .32, .12, 1.7, i % 2 ? m : M('#5c3a1e', .85), -.68 + i * .34, .09, 0);
  for (const z of [-.5, .5]) bloque(g, 1.7, .05, .16, h, 0, .165, z); const a = malla(g, new THREE.TorusGeometry(.2, .04, 8, 20), h, .45, .21, 0); a.rotation.x = -Math.PI / 2 + .25; return g;
}
function nicho(p) {
  const g = new THREE.Group(), pi = M('#8d8f98', .85), n = M('#0b0a0c', 1); bloque(g, 1.5, .95, .05, n, 0, .62, -.52); bloque(g, 1.7, .14, .3, pi, 0, 1.12, -.42); bloque(g, 1.7, .14, .36, pi, 0, .12, -.4); for (const s of [-1, 1]) bloque(g, .14, .9, .3, pi, s * .78, .62, -.42);
  const c = new THREE.Mesh(geos.calavera.geometry, geos.calavera.material.clone()); c.scale.setScalar(.42); c.position.set(-.3, .2, -.38); g.add(c); const s = new THREE.Group(); s.add(g); s.rotation.y = p.g + Math.PI / 2; g.position.z = -.42; return s;
}
function sotana() { const g = new THREE.Group(), m = M('#2c3340', .95); const a = malla(g, new THREE.SphereGeometry(.7, 18, 10), m, 0, .02, 0); a.scale.set(1, .28, .8); const b = malla(g, new THREE.SphereGeometry(.42, 14, 8), M('#39414f', .95), .3, .12, .2); b.scale.set(1.2, .35, .7); b.rotation.y = .6; return g; }
function sello() { const g = new THREE.Group(), m = M('#9aa2ad', .35, .8); for (const [x, y, w, h] of [[0, .9, 1.25, .12], [0, 1.45, 1.25, .12], [-.42, 1.1, .12, 1.5], [.42, 1.1, .12, 1.5]]) for (const z of [-.42, .42]) bloque(g, w, h, .06, m, x, y, z); return g; }

/* ---------- la luz ---------- */
function ponLuces() {
  const n = new Map();
  for (const k in V.luces) { const [x, y, l] = V.luces[k], d = { n: [0, -1], s: [0, 1], o: [-1, 0], e: [1, 0] }[l]; n.set('l' + k, { x, y, px: X(x) + d[0] * 1.5, py: 2.62, pz: Z(y) + d[1] * 1.5, hx: X(x) + d[0] * .6, hz: Z(y) + d[1] * .6, f: 1 }); }
  for (const k in V.cosas) { const o = V.cosas[k]; if (LLAMA[o.t]) n.set('c' + k, { x: Math.round(o.x), y: Math.round(o.y), px: X(o.x), py: LLAMA[o.t], pz: Z(o.y), f: .42 }); }
  for (const [k, l] of [...luces]) if (!n.has(k)) { esc.remove(l.s); l.s.material.dispose(); if (l.foco) l.foco.de = null; luces.delete(k); }
  for (const [k, l] of n) if (!luces.has(k)) {
    l.s = new THREE.Sprite(new THREE.SpriteMaterial({ map: brillo, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0 })); l.s.position.set(l.px, l.py, l.pz); l.s.scale.setScalar(l.f === 1 ? 3 : 1.5); esc.add(l.s); l.n = 0; l.fase = azar(l.x, l.y, 9) * 9;
    if (l.f === 1) { l.foco = focos.find(f => !f.de) || null; if (l.foco) { l.foco.de = l; l.foco.p.position.set(l.hx, 2.9, l.hz); } } luces.set(k, l);
  }
}
function ponRotulos() {
  for (const [k, m] of [...rotulos]) if (!V.sitios[k]) { esc.remove(m); rotulos.delete(k); }
  for (const k in V.sitios) if (!rotulos.has(k)) {
    const c = document.createElement('canvas'), g = c.getContext('2d'), f = "600 92px 'Grenze Gotisch'"; g.font = f; c.width = Math.ceil(g.measureText(V.sitios[k].n).width) + 40; c.height = 120; g.font = f; g.textBaseline = 'middle'; g.fillStyle = '#f0e2c0'; g.shadowColor = '#000'; g.shadowBlur = 12; g.fillText(V.sitios[k].n, 20, 62);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; const e = 1.15 / 120, m = new THREE.Mesh(new THREE.PlaneGeometry(c.width * e, c.height * e), new THREE.MeshBasicMaterial({ map: t, transparent: true, opacity: .9, depthWrite: false, toneMapped: false })); m.rotation.x = -Math.PI / 2;
    const [x, y] = V.sitios[k].r; m.userData = { x, y, w: c.width * e }; m.renderOrder = 2; rotulos.set(k, m); esc.add(m);
  }
  ultimoSector = null; giraRotulos();
}
function giraRotulos() {                                             // los nombres se leen desde donde se mire
  const a = Math.atan2(cam.position.x - gira.target.x, cam.position.z - gira.target.z), s = Math.round(a / (Math.PI / 2)); if (s === ultimoSector) return; ultimoSector = s;
  for (const m of rotulos.values()) { m.rotation.z = s * Math.PI / 2; m.position.set(X(m.userData.x) + (s % 2 ? 0 : m.userData.w / 2 - 1), 1.36, Z(m.userData.y) + (s % 2 ? 0 : 0)); }
}

/* ================================================================ las figuras */
const colorDe = f => f.mal ? '#d3c7a8' : f.color || '#9a8a6a';
function haceFigura(id, f) {
  const g = new THREE.Group(), base = figuras[f.f] || figuras[{ bruna: 'lira', sacristan: 'elio', campanero: 'esqueleto_mago' }[f.f]] || figuras.esqueleto, m = base.clone(); m.position.set(0, 0, 0); m.rotation.set(0, 0, 0);
  m.traverse(o => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; o.material = o.material.clone(); if (f.fantasma) { o.material.transparent = true; o.material.opacity = .6; o.material.color.multiply(new THREE.Color('#7fb4d8')); o.material.emissive = new THREE.Color('#2f7ea8'); o.material.emissiveIntensity = .22; o.castShadow = false; } } });
  const alto = new THREE.Box3().setFromObject(m).max.y, s = (f.mal ? .95 : 1) * (f.escala || 1), cuerpo = new THREE.Group(); m.scale.multiplyScalar(s); cuerpo.add(m); cuerpo.position.y = .2; g.add(cuerpo);
  const c = colorDe(f), b = new THREE.Mesh(new THREE.CylinderGeometry(.82, .92, .2, 40), M('#17130f', .45)); b.position.y = .1; b.castShadow = b.receiveShadow = true; g.add(b);
  const aro = new THREE.Mesh(new THREE.TorusGeometry(.86, .055, 10, 48), M(c, .5, 0, { emissive: c, emissiveIntensity: .45 })); aro.rotation.x = -Math.PI / 2; aro.position.y = .19; g.add(aro);
  const toca = new THREE.Mesh(new THREE.RingGeometry(1.0, 1.2, 48), new THREE.MeshBasicMaterial({ color: TURNO, transparent: true, opacity: .95, depthWrite: false, toneMapped: false })); toca.rotation.x = -Math.PI / 2; toca.position.y = .09; toca.visible = false; g.add(toca);
  const t = new THREE.Mesh(new THREE.CylinderGeometry(.8, .85, alto * s + .2, 10), new THREE.MeshBasicMaterial({ visible: false })); t.position.y = alto * s / 2; t.userData.id = id; g.add(t);
  const lona = document.createElement('canvas'); lona.width = 160; lona.height = 28; const tx = new THREE.CanvasTexture(lona); tx.colorSpace = THREE.SRGBColorSpace; const barra = new THREE.Sprite(new THREE.SpriteMaterial({ map: tx, depthTest: false, depthWrite: false, transparent: true, toneMapped: false })); barra.scale.set(1.9, .332, 1); barra.position.y = alto * s + .75; barra.renderOrder = 20; barra.visible = false; g.add(barra);
  g.position.set(X(f.x), .05, Z(f.y)); cuerpo.rotation.y = (180 - (f.mira || 0)) * R; esc.add(g);
  return { id, g, m: cuerpo, aro, toca, barra, lona, tx, tocable: t, alto: alto * s + .2, k: 0, pinta: '', f: f.f, fuera: false, x: f.x, y: f.y };
}
function quitaFigura(F) { esc.remove(F.g); F.tx.dispose(); }
function pintaBarra(F, f) {
  const nivel = f.mal ? f.vida : f.max ? f.pg / f.max : null, clave = [nivel, f.caido, !!V.turno].join(); F.barra.visible = nivel !== null && nivel !== undefined && (!!V.turno || (!f.mal && nivel < 1)) && !(f.mal && f.vida === 0); if (F.pinta === clave) return; F.pinta = clave; if (nivel === null || nivel === undefined) return;
  const g = F.lona.getContext('2d'); g.clearRect(0, 0, 160, 28); g.fillStyle = '#0b0a09d0'; g.beginPath(); g.roundRect(0, 2, 160, 24, 12); g.fill();
  if (f.mal) for (let i = 0; i < 3; i++) { g.fillStyle = i < nivel ? ['#e5533d', '#e9a13b', '#e6dcc0'][nivel - 1] : '#ffffff22'; g.beginPath(); g.roundRect(8 + i * 49, 8, 45, 12, 6); g.fill(); }
  else { g.fillStyle = '#ffffff22'; g.beginPath(); g.roundRect(8, 8, 144, 12, 6); g.fill(); if (nivel > 0) { g.fillStyle = nivel > .5 ? '#d9463a' : '#ff5d45'; g.beginPath(); g.roundRect(8, 8, Math.max(10, 144 * nivel), 12, 6); g.fill(); } }
  F.tx.needsUpdate = true;
}
function pintaFiguras(deGolpe) {
  for (const [id, F] of [...figs]) if (!V.figs[id] && !F.yendose) { if (deGolpe) { quitaFigura(F); figs.delete(id); } else F.fuera = true; }
  for (const id in V.figs) {
    const f = V.figs[id]; let F = figs.get(id); if (F && F.f !== f.f) { quitaFigura(F); figs.delete(id); F = null; } if (!F) { F = haceFigura(id, f); figs.set(id, F); if (deGolpe) F.k = 1; }
    F.fuera = false; F.x = f.x; F.y = f.y; if (!F.mueve) { F.g.position.set(X(f.x), F.g.position.y, Z(f.y)); F.m.rotation.y = (180 - (f.mira || 0)) * R; } F.toca.visible = !!V.turno && V.turno.de === id; pintaBarra(F, f); const c = f.caido ? 1 : 0; if (F.caido !== c) { const era = F.caido; F.caido = c; tumba(F, c, era === undefined || deGolpe); }
  }
}
function tumba(F, si, ya) { const a = F.m.rotation.x, b = si ? -1.45 : 0, y0 = F.m.position.y, y1 = si ? .48 : .2; if (ya) { F.m.rotation.order = 'YXZ'; F.m.rotation.x = b; F.m.position.y = y1; return; } F.m.rotation.order = 'YXZ'; anima(si ? 520 : 420, k => { const s = si ? bota(k) : suave(k); F.m.rotation.x = a + (b - a) * s; F.m.position.y = y0 + (y1 - y0) * s; sombra = true; }); }

/* ---------- hasta dónde se llega ---------- */
export function pintaAlcance(si = true) {
  alcance = new Map(); const P = [], B = [], Q = [], y = .085, cuadro = (a, x0, z0, x1, z1) => a.push(x0, y, z0, x0, y, z1, x1, y, z1, x0, y, z0, x1, y, z1, x1, y, z0);
  if (si && V) for (const [x, y0, n, r] of V.alcance) alcance.set(x + ',' + y0, { x, y: y0, n, r });
  const yo = V && V.figs[V.yo]; for (const c of alcance.values()) { const x = X(c.x), z = Z(c.y), m = .92, w = .13; cuadro(c.r ? Q : P, x - m, z - m, x + m, z + m); for (const [dx, dy] of [[-1, 0], [1, 0], [0, -1], [0, 1]]) { const a = c.x + dx, b = c.y + dy; if (alcance.has(a + ',' + b) || !suelo(a, b) || (yo && yo.x === a && yo.y === b)) continue; dx ? cuadro(B, x + dx - (dx > 0 ? w : 0), z - 1, x + dx + (dx < 0 ? w : 0), z + 1) : cuadro(B, x - 1, z + dy - (dy > 0 ? w : 0), x + 1, z + dy + (dy < 0 ? w : 0)); } }
  for (const [o, a] of [[zona, P], [borde, B], [riesgo, Q]]) { o.geometry.dispose(); o.geometry = new THREE.BufferGeometry(); o.geometry.setAttribute('position', new THREE.Float32BufferAttribute(a, 3)); o.visible = a.length > 0; } despierta();
}
export function marca(m) {                                           // {id: 'blanco' | 'cuidado'}: a quién se puede apuntar y a quién le va a dar
  marcados = m || new Map(); for (const [id, F] of figs) { const c = marcados.get(id), t = !!V.turno && V.turno.de === id; F.toca.visible = !!c || t; F.toca.material.color.set(c === 'cuidado' ? PELIGRO : c ? '#ffffff' : TURNO); } despierta();
}

/* ================================================================ los dados */
const CACHE = {};
function dadoMalla(l, color) {
  const k = l + color; if (!CACHE[k]) {
    const b = Dados.cuerpo(l), n = Math.ceil(Math.sqrt(l)), T = 200, c = document.createElement('canvas'); c.width = c.height = n * T; const g = c.getContext('2d'); g.fillStyle = color; g.fillRect(0, 0, n * T, n * T);
    for (let i = 0; i < 500; i++) { g.fillStyle = `rgba(${azar(i, 1) < .5 ? '255,230,200' : '20,5,25'},${azar(i, 2) * .10})`; g.beginPath(); g.arc(azar(i, 3) * n * T, azar(i, 4) * n * T, azar(i, 5) * 60, 0, 7); g.fill(); }
    const pos = [], uv = [], nor = [], esca = { 4: .30, 6: .62, 8: .5, 10: .42, 12: .62, 20: .56 }[l];
    b.caras.forEach((f, i) => {
      const u = f.arriba, r = Dados.mate.cruz(u, f.n), cx = (i % n + .5) / n, cy = (Math.floor(i / n) + .5) / n, uvde = m => { const d = Dados.mate.menos(b.v[m], f.c); return [cx + Dados.mate.punto(d, r) * .42 / n, 1 - (cy - Dados.mate.punto(d, u) * .42 / n)]; };
      for (let j = 1; j < f.v.length - 1; j++) for (const m of [f.v[0], f.v[j], f.v[j + 1]]) { pos.push(...b.v[m]); nor.push(...f.n); uv.push(...uvde(m)); }
      g.save(); g.translate(cx * n * T, cy * n * T); g.strokeStyle = 'rgba(255,238,205,.5)'; g.lineWidth = 3; g.beginPath(); f.v.forEach((m, j) => { const w = uvde(m), x = (w[0] - cx) * n * T, y = (1 - w[1] - cy) * n * T; j ? g.lineTo(x, y) : g.moveTo(x, y); }); g.closePath(); g.stroke();
      g.fillStyle = '#ffeebf'; g.textAlign = 'center'; g.textBaseline = 'middle'; const z = T * .42 * esca; g.font = `800 ${z}px 'Alegreya Sans'`; g.fillText(f.num, 0, z * .07); if ((f.num === 6 || f.num === 9) && l > 6) g.fillRect(-z * .22, z * .40, z * .44, z * .08); g.restore();
    });
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    CACHE[k] = [geo, new THREE.MeshPhysicalMaterial({ map: t, roughness: .5, clearcoat: .35, clearcoatRoughness: .3, metalness: 0, envMapIntensity: .10 })];
  }
  const m = new THREE.Mesh(CACHE[k][0], CACHE[k][1].clone()); m.castShadow = true; return m;
}
function haceBandeja() {                                             // los dados caen siempre en su bandeja, no encima de las velas. Sale al tirar y luego se guarda: abajo a la derecha tapaba casillas
  bandeja = new THREE.Group(); const f = M('#26463f', .95, 0, { envMapIntensity: .15 }), a = M('#5b3a22', .5, 0, { envMapIntensity: .25 }); const s = new THREE.Mesh(new THREE.CylinderGeometry(2.75, 2.75, .1, 48), f); s.position.y = -.05; s.receiveShadow = true; bandeja.add(s);
  const o = new THREE.Mesh(new THREE.TorusGeometry(2.86, .2, 14, 64), a); o.rotation.x = -Math.PI / 2; o.position.y = .06; o.castShadow = o.receiveShadow = true; bandeja.add(o); escD.add(bandeja);
}
function ponCamD() {
  const c = hueco.getBoundingClientRect(), m = caja.getBoundingClientRect(), r = Math.max(24, Math.min(44, c.width * .054)), px = c.left - m.left + c.width - r * 3.1, py = c.top - m.top + c.height - r * 2.9;
  camD.r = r; camD.donde = [px, py]; camD.aspect = W / H; const lejos = H / 2 / Math.tan(camD.fov * Math.PI / 360) / r, el = 1.12; camD.position.set(0, Math.sin(el) * lejos, Math.cos(el) * lejos); camD.lookAt(0, 0, 0); camD.setViewOffset(W, H, W / 2 - px, H / 2 - py, W, H); camD.updateProjectionMatrix();
}
const SITIOS = [[], [[0, 0]], [[-1.12, 0], [1.12, 0]], [[-1.1, .6], [1.1, .6], [0, -1.05]], [[-1, -.9], [1, -.9], [-1, 1], [1, 1]]];
function posaDado(d, i) { const F = d.t.fot[Math.max(0, Math.min(d.t.fot.length - 1, i | 0))], s = d.e; d.m.position.set(d.x + F.p[0] * s, F.p[1] * s, d.z + F.p[2] * s); d.m.quaternion.set(...F.q); d.m.scale.setScalar(s); }
export async function tira(l, ms = 1150) {                           // dura lo que se le diga, aunque el PC vaya a tirones; un clic lo acaba
  clearTimeout(guardar); sacada = 1; for (const d of dados) bandeja.remove(d.m); const n = Math.min(l.length, 8), e = n <= 1 ? 1 : n === 2 ? .92 : n <= 4 ? .74 : .56;
  dados = l.slice(0, 8).map((o, i) => { const m = dadoMalla(o.lados, o.color || '#a8322c'); bandeja.add(m); const [x, z] = n <= 4 ? SITIOS[n][i] : [Math.cos(i / n * 6.28) * 1.7, Math.sin(i / n * 6.28) * 1.7]; const t = Dados.tira({ lados: o.lados, sale: o.sale, arriba: [0, -1], viene: [-.9, .35] }), rebotes = t.fot.map((f, j) => j > 1 && t.fot[j - 1].p[1] < t.fot[j - 2].p[1] - .02 && f.p[1] > t.fot[j - 1].p[1] ? j : 0).filter(Boolean).slice(0, 5); return { m, t, x, z, e, fuera: o.fuera, rebotes, oido: 0 }; });
  const dur = quieto_.matches ? 1 : ms / prisa;
  await new Promise(ok => {
    let t0 = 0; const fin = () => { saltaDado = null; dados.forEach(d => { posaDado(d, 1e6); if (d.fuera) d.m.material.color.setRGB(.32, .32, .36); }); ok(); }; saltaDado = () => { t0 = -1e9; };
    tareas.add(t => { t0 = t0 || t; const k = Math.min(1, (t - t0) / dur); for (const d of dados) { const j = k * (d.t.fot.length - 1); posaDado(d, j); while (d.oido < d.rebotes.length && d.rebotes[d.oido] <= j) { suena('dado', 1 - d.oido * .22); d.oido++; } } if (k >= 1) { fin(); return false; } return true; }); despierta(); setTimeout(() => { if (saltaDado) { t0 = -1e9; despierta(); } }, dur + 900);
  });
  guardar = setTimeout(() => { sacada = 0; despierta(); }, 1700 / prisa); const b = caja.getBoundingClientRect(), r = caja.offsetParent.getBoundingClientRect(), [px, py] = camD.donde; return [px + b.left - r.left, py - camD.r * 3.1 + b.top - r.top];
}
export const salta = () => { if (saltaDado) { saltaDado(); despierta(); return true; } return false; };
export const ritmo = n => { prisa = n; };

/* ================================================================ pintar */
function bucle(t) {
  pide = 0; if (!listo || !V) return; const dt = Math.min(80, t - (antes || t)); antes = t; let sigue = false; for (const f of [...tareas]) if (f(t, dt)) { sigue = true; sombra = true; } else { tareas.delete(f); sombra = true; }
  giraRotulos(); const k = 1 - Math.exp(-dt / 150), yo = foco || { x: V.ancho / 2, y: V.alto / 2 };
  for (const p of piezas.values()) {
    let toca = false; if (p.t0 === null) p.t0 = t + Math.min(900, Math.hypot(p.cs[0][0] - yo.x, p.cs[0][1] - yo.y) * 60) + azar(p.x * 7, p.z * 7, 3) * 80;
    if (p.k < 1) { const n = Math.min(1, Math.max(0, (t - p.t0) / 520)); if (n !== p.k) { p.k = n; toca = true; } sigue = true; sombra = true; }
    if (p.k > 0) {
      const l = p.cs.some(c => ve.has(c[0] + ',' + c[1])) ? 1 : 0; if (Math.abs(p.luz - l) > .004) { p.luz += (l - p.luz) * k; if (Math.abs(p.luz - l) < .008) p.luz = l; tinte(p); sigue = true; }
      if (p.hoja !== undefined && Math.abs(p.hoja0 - p.hoja) > .003) { p.hoja0 += (p.hoja - p.hoja0) * k * .7; if (Math.abs(p.hoja0 - p.hoja) < .006) p.hoja0 = p.hoja; toca = true; sigue = true; sombra = true; }
    }
    if (toca) coloca(p);
  }
  for (const l of luces.values()) { const a = ve.has(l.x + ',' + l.y) ? 1 : .0; if (Math.abs(l.n - a) > .004) { l.n += (a - l.n) * k * .6; if (Math.abs(l.n - a) < .006) l.n = a; sigue = true; } const f = (.86 + .09 * Math.sin(t / 173 + l.fase) + .06 * Math.sin(t / 71 + l.fase * 3)) * (1 - tiembla * .7); l.s.material.opacity = l.n * f; if (l.foco) l.foco.p.intensity = l.n * f * 58; }
  for (const [id, F] of [...figs]) { const a = F.fuera ? 0 : 1; if (Math.abs(F.k - a) > .004) { F.k += (a - F.k) * k * .8; if (Math.abs(F.k - a) < .012) F.k = a; sigue = true; sombra = true; } if (F.fuera && F.k === 0) { quitaFigura(F); figs.delete(id); continue; } F.g.visible = F.k > .01; if (!F.mueve) F.g.position.y = .05 + (F.fuera ? 0 : (1 - bota(F.k)) * 4); if (F.fuera) F.g.scale.setScalar(Math.max(.01, F.k)); else if (F.g.scale.x !== 1) F.g.scale.setScalar(1); }
  if (marcados.size) { const p = .55 + .45 * Math.sin(t / 190); for (const id of marcados.keys()) { const F = figs.get(id); if (F) F.toca.material.opacity = p; } sigue = true; }
  if (fuera !== sacada) { fuera += (sacada - fuera) * (1 - Math.exp(-dt / 70)); if (Math.abs(fuera - sacada) < .01) fuera = sacada; bandeja.scale.setScalar(Math.max(.001, fuera)); sigue = true; }
  ren.shadowMap.needsUpdate = sombra; sombra = false; ren.clear(); ren.render(esc, cam); if (fuera > 0 || sinEstrenar) { sinEstrenar = false; ren.clearDepth(); ren.shadowMap.needsUpdate = true; ren.render(escD, camD); } if (avisa.pintado) avisa.pintado();
  if (sigue) despierta(); else antes = 0;
}
export function despierta() { if (!pide) pide = requestAnimationFrame(bucle); }
const anima = (ms, f) => new Promise(ok => { let t0 = 0; const d = Math.max(1, ms / prisa); tareas.add(t => { t0 = t0 || t; const k = Math.min(1, (t - t0) / d); f(k); if (k >= 1) { ok(); return false; } return true; }); despierta(); setTimeout(() => { t0 = -1e9; despierta(); }, d + 1200); });
let tiembla = 0, sinEstrenar = true;                                 // la primera vez se pinta la bandeja escondida, para que la primera tirada no dé un tirón

/* ---------- la cámara ---------- */
export function encuadra(ya, todo) {                                 // lo que importa ahora, dentro del hueco que dejan las cartas
  if (!V) return; const h = hueco.getBoundingClientRect(), b = caja.getBoundingClientRect(); if (h.width < 40 || h.height < 40) return; const yo = V.figs[V.yo] || Object.values(V.figs)[0] || { x: V.ancho / 2, y: V.alto / 2 }, cs = new Set();
  if (todo) for (const k in V.celdas) { if (V.celdas[k] !== '#') cs.add(k); }
  else if (V.turno) { for (const f of Object.values(V.figs)) cs.add(f.x + ',' + f.y); for (const [x, y] of V.alcance) if (Math.abs(x - yo.x) < 5 && Math.abs(y - yo.y) < 5) cs.add(x + ',' + y); }
  else { for (const k of V.ve) { const [x, y] = k.split(',').map(Number); if (suelo(x, y) && Math.abs(x - yo.x) <= 7 && Math.abs(y - yo.y) <= 6) cs.add(k); } for (const f of Object.values(V.figs)) if (Math.abs(f.x - yo.x) < 8) cs.add(f.x + ',' + f.y); for (const k in V.cosas) { const o = V.cosas[k]; if (o.acc && o.acc.length && ve.has(Math.round(o.x) + ',' + Math.round(o.y)) && Math.abs(o.x - yo.x) < 8 && Math.abs(o.y - yo.y) < 7) cs.add(Math.round(o.x) + ',' + Math.round(o.y)); } }
  if (!cs.size) cs.add(yo.x + ',' + yo.y); const pts = []; for (const k of cs) { const [x, y] = k.split(',').map(Number); for (const [i, j, y0] of [[-1.3, -1.3, 0], [1.3, -1.3, 0], [-1.3, 1.3, 0], [1.3, 1.3, 0], [0, -.8, 2.9]]) pts.push(new V3(X(x) + i, y0, Z(y) + j)); }
  const dir = new V3().subVectors(cam.position, gira.target).normalize(), P0 = cam.position.clone(), T0 = gira.target.clone(), q0 = cam.quaternion.clone(), T = new V3(X(yo.x), 0, Z(yo.y)), P1 = new V3(), max = todo ? 90 : innerWidth < 900 ? 36 : innerWidth < 1400 ? 60 : 54; let dist = 38;
  for (let n = 0; n < 8; n++) {
    cam.position.copy(P1.copy(T).addScaledVector(dir, dist)); cam.lookAt(T); cam.updateMatrixWorld(true); let x0 = 9, x1 = -9, y0 = 9, y1 = -9; for (const p of pts) { v3.copy(p).project(cam); x0 = Math.min(x0, v3.x); x1 = Math.max(x1, v3.x); y0 = Math.min(y0, v3.y); y1 = Math.max(y1, v3.y); }
    const an = (x1 - x0) / 2 * W, al = (y1 - y0) / 2 * H, ox = ((x0 + x1) / 2 + 1) / 2 * W - (h.left - b.left + h.width / 2), oy = (1 - (y0 + y1) / 2) / 2 * H - (h.top - b.top + h.height / 2), m = 2 * dist * Math.tan(cam.fov * Math.PI / 360) / H;
    v3.set(-dir.x, 0, -dir.z).normalize(); T.x += (-v3.z * ox - v3.x * oy / Math.max(.4, dir.y)) * m; T.z += (v3.x * ox - v3.z * oy / Math.max(.4, dir.y)) * m; dist = Math.min(max, Math.max(20, dist * Math.max(an / (h.width - 10), al / (h.height - 16))));
  }
  if (!todo) {                                                       // si no cabe todo, el que manda es quien llevas
    P1.copy(T).addScaledVector(dir, dist); cam.position.copy(P1); cam.lookAt(T); cam.updateMatrixWorld(true); v3.set(X(yo.x), 1, Z(yo.y)).project(cam); const sx = (v3.x + 1) / 2 * W, sy = (1 - v3.y) / 2 * H, l = h.left - b.left, t = h.top - b.top, mx = h.width * .14, my = h.height * .14, m = 2 * dist * Math.tan(cam.fov * Math.PI / 360) / H;
    const dx = sx < l + mx ? sx - l - mx : sx > l + h.width - mx ? sx - l - h.width + mx : 0, dy = sy < t + my ? sy - t - my : sy > t + h.height - my ? sy - t - h.height + my : 0; v3.set(-dir.x, 0, -dir.z).normalize(); T.x += (-v3.z * dx - v3.x * dy / Math.max(.4, dir.y)) * m; T.z += (v3.x * dx - v3.z * dy / Math.max(.4, dir.y)) * m;
  }
  P1.copy(T).addScaledVector(dir, dist); cam.position.copy(P0); cam.quaternion.copy(q0); if (ya) { gira.target.copy(T); cam.position.copy(P1); gira.update(); despierta(); return; }
  if (T0.distanceTo(T) + Math.abs(P0.distanceTo(T0) - P1.distanceTo(T)) < 1.2) return; const mia = ++viaje; anima(700, k => { if (mia !== viaje) return; const s = suave(k); gira.target.lerpVectors(T0, T, s); cam.position.lerpVectors(P0, P1, s); gira.update(); });
}
let viaje = 0;
function acompaña() {                                                // si él ha movido la cámara, no se la quito: solo la llevo cuando quien lleva se sale
  if (!suyo) { encuadra(); return; } const F = figs.get(V.yo); if (!F) return; v3.copy(F.g.position).project(cam); const h = hueco.getBoundingClientRect(), b = caja.getBoundingClientRect(), x = (v3.x + 1) / 2 * W, y = (1 - v3.y) / 2 * H, l = h.left - b.left, t = h.top - b.top;
  if (x > l + 30 && x < l + h.width - 30 && y > t + 30 && y < t + h.height - 30) return; const T0 = gira.target.clone(), d = new V3(F.g.position.x - T0.x, 0, F.g.position.z - T0.z), P0 = cam.position.clone(), mia = ++viaje; anima(500, k => { if (mia !== viaje) return; const s = suave(k); gira.target.copy(T0).addScaledVector(d, s); cam.position.copy(P0).addScaledVector(d, s); gira.update(); });
}
export function centra() { suyo = false; ponAngulo(); gira.update(); encuadra(); aguja(); }
export function verTodo() { suyo = true; encuadra(false, true); }
function aguja() { if (avisa.norte) avisa.norte(Math.atan2(cam.position.x - gira.target.x, cam.position.z - gira.target.z)); }
function mide() {
  const b = caja.getBoundingClientRect(), h = hueco.getBoundingClientRect(); if (!b.width || !b.height) return; W = b.width; H = b.height; ren.setPixelRatio(Math.min(1.5, devicePixelRatio || 1)); ren.setSize(W, H, false); cam.aspect = W / H; cam.setViewOffset(W, H, W / 2 - (h.left - b.left + h.width / 2), H / 2 - (h.top - b.top + h.height / 2), W, H); cam.updateProjectionMatrix(); ponCamD(); if (V) encuadra(true); sombra = true; despierta();
}

/* ================================================================ lo que se pulsa */
function ratones() {
  const ray = new THREE.Raycaster(), pl = new THREE.Plane(new V3(0, 1, 0), -.05), pt = new THREE.Vector2(); let abajo = null, ult = '';
  const donde = e => {
    const b = ren.domElement.getBoundingClientRect(); pt.set((e.clientX - b.left) / b.width * 2 - 1, -(e.clientY - b.top) / b.height * 2 + 1); ray.setFromCamera(pt, cam);
    const f = ray.intersectObjects([...figs.values()].filter(F => F.g.visible && !F.fuera).map(F => F.tocable), false)[0]; if (f && V.figs[f.object.userData.id]) { const o = V.figs[f.object.userData.id]; return { x: o.x, y: o.y, id: f.object.userData.id }; }
    let c = null, cd = 1e9; for (const k in V.cosas) { const o = V.cosas[k]; if (!o.n) continue; const s = centro(k); if (!s) continue; const d = ray.ray.distanceToPoint(s); if (d < s.r && s.distanceTo(ray.ray.origin) < cd) { cd = s.distanceTo(ray.ray.origin); c = k; } }
    if (!ray.ray.intersectPlane(pl, v1)) return c ? { cosa: c } : null; return { x: Math.floor(v1.x / L + V.ancho / 2), y: Math.floor(v1.z / L + V.alto / 2), cosa: c };
  };
  ren.domElement.addEventListener('pointerdown', e => { abajo = [e.clientX, e.clientY]; });
  ren.domElement.addEventListener('pointermove', e => { if (e.buttons || !V) return; const c = donde(e), k = JSON.stringify(c); if (k === ult) return; ult = k; pasa = c; pintaEncima(c); avisa.pasa(c, c && punto(c)); });
  ren.domElement.addEventListener('pointerleave', () => { ult = ''; pasa = null; pintaEncima(null); avisa.pasa(null); });
  ren.domElement.addEventListener('click', e => { if (!V || (abajo && Math.hypot(e.clientX - abajo[0], e.clientY - abajo[1]) > 6)) return; const c = donde(e); if (c) avisa.pulsa(c, punto(c)); });
}
const CENTRO = new Map();
function centro(k) { const o = V.cosas[k], cs = o.o && o.o.length ? o.o : [[o.x, o.y]]; let s = CENTRO.get(k); if (!s) CENTRO.set(k, s = new V3()); s.set(cs.reduce((a, c) => a + X(c[0]), 0) / cs.length, o.t === 'campana' ? 1.6 : o.t === 'cuerda' ? 2.6 : o.t === 'estandarte' ? 1.6 : .6, cs.reduce((a, c) => a + Z(c[1]), 0) / cs.length); s.r = o.t === 'campana' ? 1.7 : o.t === 'ataud' ? 1.5 : 1.05; return s; }
function pintaEncima(c) {
  camino.clear(); const a = c && !c.id && alcance.get(c.x + ',' + c.y); encima.visible = !!(c && !c.id && !c.cosa && suelo(c.x, c.y) && (a || (!V.turno && V.fase === 'explora'))); if (encima.visible) { encima.position.set(X(c.x), .1, Z(c.y)); encima.material.color.set(a && a.r ? PELIGRO : NUEVO); }
  ren.domElement.style.cursor = c && (c.id || c.cosa || encima.visible) ? 'pointer' : 'grab';
  if (a) { const p = ruta(c.x, c.y); if (p) { const g = new THREE.CircleGeometry(.12, 14), m = new THREE.MeshBasicMaterial({ color: a.r ? PELIGRO : '#d6fff8', depthWrite: false, transparent: true, toneMapped: false }); for (let i = 1; i < p.length; i++) for (const t of [.5, 1]) { const o = new THREE.Mesh(g, m); o.rotation.x = -Math.PI / 2; o.position.set(X(p[i - 1][0] + (p[i][0] - p[i - 1][0]) * t), .12, Z(p[i - 1][1] + (p[i][1] - p[i - 1][1]) * t)); camino.add(o); } } } despierta();
}
function ruta(x, y) {                                                // el camino que haría, para enseñarlo: el que decide es el servidor
  const yo = V.figs[V.yo]; if (!yo) return null; const r = [[x, y]]; let n = alcance.get(x + ',' + y).n; while (n > 1) { let m = null; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const c = alcance.get((x + dx) + ',' + (y + dy)); if (c && c.n === n - 1 && (!m || (!dx || !dy))) m = c; } if (!m) return null; [x, y] = [m.x, m.y]; r.push([x, y]); n--; } r.push([yo.x, yo.y]); return r.reverse();
}
export function punto(c) {                                           // dónde cae eso en la pantalla, para ponerle un letrero
  const F = c.id && figs.get(c.id); if (F) v1.copy(F.g.position).setY(F.alto + .5); else if (c.cosa && V.cosas[c.cosa]) v1.copy(centro(c.cosa)).setY(centro(c.cosa).y + 1); else v1.set(X(c.x), .3, Z(c.y)); v1.project(cam);
  const b = caja.getBoundingClientRect(), r = caja.offsetParent.getBoundingClientRect(); return [(v1.x + 1) / 2 * W + b.left - r.left, (1 - v1.y) / 2 * H + b.top - r.top];
}

/* ================================================================ lo que le dicen */
export function pon(v) {                                             // una foto entera: al llegar, al cambiar de sitio o al volver atrás
  V = v; ve = new Set(v.ve); for (const id of [...piezas.keys()]) saca(id); for (const F of figs.values()) quitaFigura(F); figs.clear(); tareas.clear(); CENTRO.clear(); for (const [k, l] of [...luces]) { esc.remove(l.s); if (l.foco) { l.foco.de = null; l.foco.p.intensity = 0; } luces.delete(k); } for (const m of rotulos.values()) esc.remove(m); rotulos.clear(); encima.visible = false; camino.clear();
  ponPiezas(true); pintaFiguras(true); pintaAlcance(false); suyo = false; ponAngulo(); encuadra(true); aguja(); if (sinEstrenar) { const m = dadoMalla(20, '#a8322c'); bandeja.add(m); dados = [{ m, t: { fot: [Dados.quieto(20, 20)] }, x: 0, z: 0, e: 1 }]; posaDado(dados[0], 0); bandeja.scale.setScalar(.001); } sombra = true; despierta();
}
export function cambia(v, d) {                                       // solo lo que ha cambiado
  V = v; if (d.ve) ve = new Set(v.ve); const yo = v.figs[v.yo]; if (yo) foco = { x: yo.x, y: yo.y }; if (d.celdas || d.cosas || d.luces || d.sitios) { ponPiezas(false); }
  if (d.figs || d.turno) pintaFiguras(); if (d.alcance || d.turno || d.figs) pintaAlcance(!!v.turno && v.turno.mio); if (d.celdas || (d.figs && !v.turno)) acompaña(); despierta();
}
const encara = (F, a) => { let d = a - F.m.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d)); return [F.m.rotation.y, d]; };
export async function mueve(id, cam_, o = {}) {
  let F = figs.get(id); if (!F) { if (!V.figs[id]) return; F = figs.get(id); if (!F) return; } if (cam_.length < 2) return; F.mueve = 1; const paso = Math.min(o.ms || 170, 1700 / cam_.length);
  for (let i = 1; i < cam_.length; i++) { const a = cam_[i - 1], b = cam_[i], [r0, dr] = encara(F, Math.atan2(b[0] - a[0], b[1] - a[1])); if (i % 2) suena('paso'); await anima(paso, k => { const s = o.empujon ? suave(k) : k; F.g.position.set(X(a[0] + (b[0] - a[0]) * s), .05 + (o.empujon ? 0 : Math.sin(k * Math.PI) * .34), Z(a[1] + (b[1] - a[1]) * s)); if (!o.empujon) { F.m.rotation.y = r0 + dr * Math.min(1, k * 2.2); F.g.rotation.z = Math.sin(k * Math.PI) * .045; } }); }
  F.g.rotation.z = 0; F.g.position.y = .05; F.mueve = 0;
}
export async function golpea(id, a, o = {}) {
  const F = figs.get(id), G = figs.get(a); if (!F || !G) return; const dx = G.g.position.x - F.g.position.x, dz = G.g.position.z - F.g.position.z, d = Math.hypot(dx, dz) || 1, ux = dx / d, uz = dz / d, x0 = F.g.position.x, z0 = F.g.position.z, [r0, dr] = encara(F, Math.atan2(ux, uz)); F.mueve = 1; await anima(150, k => { F.m.rotation.y = r0 + dr * suave(k); });
  if (o.lejos) { suena(o.conjuro ? /Fire|Burning|Scorching/.test(o.conjuro) ? 'fuego' : 'magia' : 'tiro'); await Promise.all([anima(260, k => { F.m.rotation.x = -Math.sin(k * Math.PI) * .16; }), vuela(F, G, o)]); }
  else { await anima(300, k => { const s = Math.sin(k * Math.PI) * Math.min(.9, d * .4); F.g.position.set(x0 + ux * s, .05 + Math.sin(k * Math.PI) * .25, z0 + uz * s); F.m.rotation.x = Math.sin(k * Math.PI) * .3; }); if (!o.amago) suena('acero'); }
  F.m.rotation.x = 0; F.g.position.set(x0, .05, z0); F.mueve = 0;
}
const TONO = { 'Sacred Flame': '#ffe9a0', 'Guiding Bolt': '#fff0b0', 'Spiritual Weapon': '#ffe08a', 'Fire Bolt': '#ff8a2a', 'Scorching Ray': '#ff6a1a', 'Burning Hands': '#ff7a20', 'Ray of Frost': '#8fdcff', 'Magic Missile': '#c79bff', agua: '#9fe4ff' };
async function vuela(F, G, o) {                                      // una flecha, una llama o un frasco de una figura a otra
  const c = TONO[o.conjuro] || (o.conjuro ? '#ffffff' : null), n = o.veces || 1, a = F.g.position.clone().setY(1.7), b = G.g.position.clone().setY(1.4), t = Math.min(420, 160 + a.distanceTo(b) * 14);
  await Promise.all(Array.from({ length: n }, async (_, i) => {
    let m; if (c) { m = new THREE.Sprite(new THREE.SpriteMaterial({ map: brillo, color: c, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true })); m.scale.setScalar(o.conjuro === 'agua' ? 1.2 : 2.4); } else { m = new THREE.Mesh(new THREE.CylinderGeometry(.03, .03, 1, 6), M('#caa46a', .7)); m.quaternion.setFromUnitVectors(new V3(0, 1, 0), v1.subVectors(b, a).normalize()); }
    esc.add(m); m.position.copy(a); const l = (i - (n - 1) / 2) * 1.3; await anima(t + i * 90, k => { const s = Math.max(0, (k * (t + i * 90) - i * 90) / t); m.position.lerpVectors(a, b, s); m.position.y += Math.sin(s * Math.PI) * (o.conjuro === 'agua' ? 1.6 : .5); m.position.x += Math.sin(s * Math.PI) * l; }); esc.remove(m); if (m.geometry) m.geometry.dispose();
  }));
}
export async function llamarada(id, casillas) { suena('fuego'); const s = casillas.map(c => { const m = new THREE.Sprite(new THREE.SpriteMaterial({ map: brillo, color: '#ff8a2a', blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0 })); m.position.set(X(c[0]), .8, Z(c[1])); m.scale.setScalar(3.6); esc.add(m); const f = V.figs[id]; m.userData.d = f ? Math.hypot(c[0] - f.x, c[1] - f.y) : 0; return m; }); await anima(620, k => { for (const m of s) { const u = Math.max(0, Math.min(1, k * 1.8 - m.userData.d * .16)); m.material.opacity = Math.sin(u * Math.PI); m.position.y = .6 + u * .9; } }); s.forEach(m => esc.remove(m)); }
export async function herido(id, critico) { const F = figs.get(id); if (!F) return; suena('golpe'); const x = F.g.position.x; await anima(critico ? 420 : 260, k => { F.g.position.x = x + Math.sin(k * 30) * (1 - k) * (critico ? .34 : .2); }); F.g.position.x = x; }
export async function cae(id) { const F = figs.get(id); if (!F) return; suena('cae'); F.yendose = true; F.toca.visible = false; F.barra.visible = false; const l = azar(F.x, F.y) < .5 ? 1 : -1; F.m.rotation.order = 'YXZ'; await anima(430, k => { const b = bota(k); F.m.rotation.z = l * b * 1.5; F.m.position.y = .2 + b * .35; }); await anima(240, k => { F.g.scale.setScalar(1 - k * .98); }); quitaFigura(F); figs.delete(id); }
export async function descansa(id) { const F = figs.get(id); if (!F) return; F.yendose = true; F.toca.visible = F.barra.visible = false; F.g.traverse(o => { if (o.isMesh && o.material) o.material.transparent = true; }); await anima(1100, k => { F.g.position.y = .05 + k * .9; F.g.traverse(o => { if (o.isMesh && o.material && o !== F.tocable) o.material.opacity = 1 - k; }); }); quitaFigura(F); figs.delete(id); }
export async function luz(id, c = '#ffe9a0', grande = 1) { const F = figs.get(id); if (!F) return; const m = new THREE.Sprite(new THREE.SpriteMaterial({ map: brillo, color: c, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0 })); m.position.copy(F.g.position).setY(1.3); esc.add(m); await anima(620, k => { m.material.opacity = Math.sin(k * Math.PI) * .9; m.scale.setScalar((3 + k * 5) * grande); }); esc.remove(m); }
export async function saltaA(id, a) { const F = figs.get(id); if (!F) return; suena('magia'); await luz(id, '#cfd8ff'); F.g.position.set(X(a[0]), .05, Z(a[1])); await luz(id, '#cfd8ff'); }
export async function suenaCampana(limpia) {                         // se oye, tiembla la luz y se mueve el bronce si está a la vista
  suena('campana', limpia); const c = [...piezas.values()].find(p => p.t === '*campana'), b = c && c.grupo.getObjectByName('bronce'), P = cam.position.clone(); await anima(limpia ? 1300 : 900, k => { const f = (1 - k); tiembla = f; if (b) b.rotation.z = Math.sin(k * 14) * f * .32; if (!limpia && !suyo) cam.position.set(P.x + Math.sin(k * 60) * f * .12, P.y, P.z); }); tiembla = 0; if (!limpia && !suyo) cam.position.copy(P); if (b) b.rotation.z = 0;
}
export const datos = () => ({ triangulos: ren.info.render.triangles, ordenes: ren.info.render.calls, piezas: piezas.size, figuras: figs.size, distancia: cam.position.distanceTo(gira.target), tareas: tareas.size, estilo });
export const libre = () => tareas.size === 0;
