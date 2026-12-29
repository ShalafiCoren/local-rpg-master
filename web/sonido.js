/* Los sonidos de la mesa, hechos aquí mismo: no hay ficheros. Una campana, unos dados, un golpe, unos pasos. */
let ctx = null, sale = null, si = true, ruido = null;
const lee = k => { try { return localStorage.getItem(k); } catch { return null; } }, guarda = (k, v) => { try { localStorage.setItem(k, v); } catch { /* sin sitio donde guardar */ } };
si = lee('rol.sonido') !== 'no';

function listo() {
  if (!si) return false;
  if (!ctx) {
    try { ctx = new AudioContext(); } catch { return false; }
    sale = ctx.createGain(); sale.gain.value = .5; sale.connect(ctx.destination);
    ruido = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate); const d = ruido.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  }
  if (ctx.state === 'suspended') ctx.resume();
  return ctx.state !== 'closed';
}
function tono(f, dur, vol, cuando = 0, tipo = 'sine', baja = 0) {
  const t = ctx.currentTime + cuando, o = ctx.createOscillator(), g = ctx.createGain();
  o.type = tipo; o.frequency.setValueAtTime(f, t); if (baja) o.frequency.exponentialRampToValueAtTime(baja, t + dur);
  g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(vol, t + .006); g.gain.exponentialRampToValueAtTime(.0001, t + dur); o.connect(g).connect(sale); o.start(t); o.stop(t + dur + .05);
}
function soplo(dur, vol, f, q = 1, cuando = 0, tipo = 'bandpass', hasta = 0) {
  const t = ctx.currentTime + cuando, s = ctx.createBufferSource(), b = ctx.createBiquadFilter(), g = ctx.createGain();
  s.buffer = ruido; s.loop = true; b.type = tipo; b.frequency.setValueAtTime(f, t); if (hasta) b.frequency.exponentialRampToValueAtTime(hasta, t + dur); b.Q.value = q;
  g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(.0001, t + dur); s.connect(b).connect(g).connect(sale); s.start(t, Math.random()); s.stop(t + dur + .02);
}
const S = {
  campana(limpia) {                                                  // bronce grande: los parciales de una campana no son armónicos
    const f = limpia ? 146 : 110; for (const [m, v, d] of [[.5, .5, 7], [1, .55, 6], [1.19, .3, 4.5], [1.5, .22, 3.6], [2, .3, 3], [2.52, .12, 2], [3.01, .1, 1.4], [4.1, .05, .8]]) tono(f * m, limpia ? d * 1.2 : d, v * .5); soplo(.05, .25, 1800, .6);
  },
  dado(fuerza = 1) { soplo(.05, .30 * fuerza, 2400 + Math.random() * 1400, 3); tono(420 + Math.random() * 260, .05, .10 * fuerza, 0, 'triangle'); },
  paso() { soplo(.06, .07, 420 + Math.random() * 160, 1.2); },
  acero() { for (const f of [1870, 2790, 4130]) tono(f, .22, .035, 0, 'triangle'); soplo(.12, .22, 3200, .8); },
  golpe() { soplo(.13, .4, 260, .9); tono(120, .16, .3, 0, 'sine', 55); },
  falla() { soplo(.2, .13, 1500, .8, 0, 'bandpass', 500); },
  tiro() { soplo(.16, .2, 2600, 1.2, 0, 'bandpass', 700); },
  magia() { [523, 784, 1046, 1568].forEach((f, i) => tono(f, .55, .055, i * .045, 'sine')); soplo(.5, .05, 5000, .7, 0, 'highpass'); },
  fuego() { soplo(.7, .32, 700, .5, 0, 'lowpass', 180); },
  cura() { [392, 494, 587, 784].forEach((f, i) => tono(f, .9, .06, i * .07)); },
  cae() { tono(95, .32, .4, 0, 'sine', 42); soplo(.22, .28, 330, .7); for (let i = 0; i < 5; i++) soplo(.04, .12, 1800 + Math.random() * 900, 4, .1 + i * .07 + Math.random() * .03); },
  puerta() { tono(72, .7, .10, 0, 'sawtooth', 48); soplo(.6, .12, 300, 2, 0, 'bandpass', 190); soplo(.1, .3, 180, .8, .55); },
  moneda() { [2093, 2637, 3136].forEach((f, i) => tono(f, .35, .05, i * .06, 'triangle')); },
  pista() { tono(659, .5, .07); tono(988, .8, .06, .11); },
  hoja() { soplo(.18, .09, 3800, .6, 0, 'highpass'); },
};
export const suena = (n, ...a) => { if (S[n] && listo()) S[n](...a); };
export const sonido = { get si() { return si; }, pon(v) { si = v; guarda('rol.sonido', v ? 'si' : 'no'); if (v) suena('moneda'); } };
addEventListener('pointerdown', listo, { once: true });

/* La voz del máster: los trozos llegan sueltos y se dicen en orden, cada uno cuando su línea ya está en la mesa.
   `o` es la orden de la partida a la que responde. Si ya se ha hecho otra cosa, lo que quedaba por decir de la anterior se tira. */
let cola = [], diciendo = null, voz = lee('rol.voz') !== 'no', avisa = () => {}; const vistas = new Set();
function sigue() {
  if (diciendo || !voz) return; const i = cola.findIndex(x => vistas.has(x.n)); if (i < 0) return avisa(false); const x = cola.splice(i, 1)[0];
  const a = new Audio(`/api/voz/${x.n}/${x.k}?o=${x.o}`); diciendo = a; const fin = () => { if (diciendo === a) { diciendo = null; sigue(); } }; a.onended = a.onerror = fin; avisa(true); a.play().catch(fin);
}
export const habla = {
  get si() { return voz; }, pon(v) { voz = v; guarda('rol.voz', v ? 'si' : 'no'); if (!v) habla.calla(); }, alHablar(f) { avisa = f; },
  calla() { cola = []; if (diciendo) { const a = diciendo; diciendo = null; a.pause(); } avisa(false); }, olvida() { habla.calla(); vistas.clear(); },
  trozo(n, k, o = 0) { cola = cola.filter(x => x.o >= o); cola.push({ n, k, o }); cola.sort((a, b) => a.n - b.n || a.k - b.k); sigue(); }, vista(n) { vistas.add(n); if (vistas.size > 600) vistas.delete(vistas.values().next().value); sigue(); },
};
