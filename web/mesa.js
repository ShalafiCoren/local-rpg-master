/* La página: las cartas, el turno, el relato y lo que se escribe. El tablero es `tablero.js`.
   Lo que llega del servidor se pone en fila y se enseña de uno en uno: primero se mueve la figura, luego rueda el dado
   y después se cuenta. Nunca se enseña un resultado antes de que haya pasado en la mesa. */
import * as T from './tablero.js';
import { aplica, haz, Oido, pide } from './red.js';
import { habla, sonido, suena } from './sonido.js';

const $ = s => document.querySelector(s), crea = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h !== undefined) e.innerHTML = h; return e; };
const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])), espera = ms => new Promise(r => setTimeout(r, ms));
const lee = (k, d) => { try { return localStorage.getItem('rol.' + k) ?? d; } catch { return d; } }, apunta = (k, v) => { try { localStorage.setItem('rol.' + k, v); } catch { /* sin sitio */ } };
const FIG = { kara: 'kara', sombra: 'lira', durn: 'durn', elio: 'elio', bruna: 'bruna', sotana: 'sacristan' }, ES_HEROE = new Set(['kara', 'sombra', 'durn', 'elio']), ESTILOS = { kaykit: 'De juguete' };
let V = null, cola = [], enMarcha = false, deprisa = false, motor = { estado: 'apagado' }, modoApunta = null, guardado = null, para = lee('para', 'jugador'), estilo = lee('estilo', ''), oido, montada = null, vivas = new Map(), auto = false, reloj = 0, rapido = lee('ritmo') === 'rapido', pasando = null, frena = 0;
const mio = () => V && V.turno && V.turno.mio, cara = f => `caras/${estilo}/${f}.webp`, ficha = f => `caras/${estilo}/ficha_${f}.webp`;

/* ================================================================ lo que llega */
function llega(e) {
  if (e.t === 'motor') { const v = motor.voz; motor = e; pintaMotor(); pintaVoz(); if (e.voz === 'fallo' && v !== 'fallo') aviso('La voz no ha arrancado. El máster sigue por escrito.'); return; }
  if (e.t === 'voz') { habla.trozo(e.n, e.k, e.o); return; }
  if (e.t === 'portada') { cola = []; portada(); return; }
  if (e.t === 'foto' || (e.t === 'vuelta' && e.vista)) { cola = []; foto(e); return; }
  if (!V) return; cola.push(e); if (!enMarcha) procesa();
}
async function foto(e) {
  V = e.vista; $('#portada').hidden = true; document.title = V.titulo; await montar(); T.pon(V); $('#relato').textContent = ''; vivas.clear(); if (e.t === 'vuelta') habla.olvida(); e.relato.forEach(l => ponLinea(l, true)); $('#avisos').textContent = ''; cierraMenu(); dejaDeApuntar(); pintaTodo(); document.body.classList.remove('espera'); abajo(true); T.pintaAlcance(mio()); if (V.fase === 'fin') final(); alAcabar();
}
const montar = () => montada = montada || (async () => { if (!estilo) estilo = 'kaykit'; await T.inicia($('#centro'), $('#hueco'), { pulsa, pasa, norte: a => $('#norte svg').style.transform = `rotate(${a}rad)`, pintado }, estilo); })();
async function procesa() {
  enMarcha = true; document.body.classList.add('ocupada'); pasa(null); T.ritmo(rapido ? 1.8 : 1);
  while (cola.length) { const e = cola.shift(); try { await paso(e); } catch (x) { console.error('en', e.t, x); } }
  if (deprisa) frena = performance.now() + 450; enMarcha = deprisa = false; T.ritmo(1); document.body.classList.remove('ocupada'); alAcabar();
}
function pon(e) { if (!e.e) return; const d = e.e; V = aplica(V, d); T.cambia(V, d); pintaTodo(d); }
const pausa = ms => espera(deprisa ? ms / 6 : rapido ? ms / 1.8 : ms);
const nombre = id => V.figs[id] ? V.figs[id].n : V.cartas[id] ? V.cartas[id].n : '';

async function paso(e) {
  switch (e.t) {
    case 'mueve': {
      if (e.juntos) { pon(e); for (const m of e.mueve) T.mueve(m.id, m.camino, { ms: 135 }); return; }
      const antes = e.e && e.e.figs; if (antes) for (const m of e.mueve) if (!V.figs[m.id] && antes[m.id]) { const f = { ...antes[m.id], x: m.camino[0][0], y: m.camino[0][1] }; V = aplica(V, { figs: { [m.id]: f } }); T.cambia(V, { figs: 1 }); }   // estaba a oscuras y sale a la luz
      await Promise.all(e.mueve.map(m => T.mueve(m.id, m.camino, { ms: V.turno ? 165 : 135, empujon: e.empujon }))); return pon(e);
    }
    case 'dado': return dado(e);
    case 'golpe': if (e.casillas) return T.llamarada(e.id, e.casillas); return T.golpea(e.id, e.a, e);
    case 'herido': pon(e); flota(e.id, '−' + e.n, 'dano'); await T.herido(e.id, e.critico); return pausa(180);
    case 'cae': if (V.figs[e.id] && V.figs[e.id].mal) { await T.cae(e.id); pon(e); } else { suena('cae'); pon(e); flota(e.id, 'Cae', 'dano'); await pausa(500); } return;
    case 'caen': await Promise.all(e.ids.map(i => T.cae(i))); return;
    case 'cura': pon(e); suena('cura'); flota(e.id, '+' + e.n, 'cura'); await T.luz(e.id, '#9dffb0'); return;
    case 'levanta': pon(e); await T.luz(e.id, '#fff2c0'); return;
    case 'late': pon(e); flota(e.id, 'Respira', 'nota'); return pausa(260);
    case 'campana': pon(e); await T.suenaCampana(e.limpia); return;
    case 'aparece': pon(e); suena('cae'); return pausa(420);
    case 'bendice': pon(e); suena('cura'); await Promise.all(e.a.map(i => T.luz(i, '#ffe9a0', .8))); return;
    case 'expulsa': pon(e); suena('magia'); await T.luz(e.id, '#fff2c0', 2.4); return;
    case 'nombre': pon(e); suena('pista'); await T.luz(e.a, '#cfe8ff', 1.6); return;
    case 'guardia': pon(e); flota(e.id, 'En guardia', 'nota'); return pausa(260);
    case 'salta': await T.saltaA(e.id, e.a); return pon(e);
    case 'descansa': suena('cura'); await T.descansa(e.id); return pon(e);
    case 'pelea': cartel(e.nombre, 'pelea'); pon(e); T.encuadra(); suena('acero'); return pausa(1100);
    case 'turno': pon(e); T.encuadra(); if (e.id === V.yo) { suena('pista'); flota(e.id, 'Te toca', 'turno'); } return pausa(120);
    case 'gana': pon(e); cartel(e.cayeron.length ? 'Seguís en pie, casi todos' : 'Seguís en pie', 'gana'); T.encuadra(); return pausa(900);
    case 'caidos': cartel('Caéis los cuatro', 'pelea'); await pausa(1200); pon(e); return;
    case 'zona': $('#telon').classList.add('cae'); await espera(420); V = aplica(V, e.e || {}); T.pon(V); pintaTodo(); $('#telon').classList.remove('cae'); return espera(260);
    case 'sala': pon(e); capitulo(e.nombre); return;
    case 'puerta': pon(e); suena('puerta'); return pausa(260);
    case 'pista': pon(e); suena('pista'); aviso(e.que, 'Pista nueva'); $('#b-pistas').classList.remove('salta'); void $('#b-pistas').offsetWidth; $('#b-pistas').classList.add('salta'); return;
    case 'coge': pon(e); suena('moneda'); aviso(e.cosas.join(', '), 'A la bolsa'); return;
    case 'linea': pon(e); ponLinea(e.l); return;
    case 'va': return viva(e);
    case 'piensa': return piensa(e);
    case 'no': return void aviso(e.por);
    case 'fin': pon(e); return void final();
    default: return pon(e);
  }
}
async function dado(e) {
  const yo = e.q === V.yo, prueba = !!e.que; if (!yo && !prueba) {                       // lo de los demás, sin parar la mesa: el dado que se mira es el tuyo
    if (!e.dano && !e.bien) { suena('falla'); flota(e.a || e.q, e.r === 'El escudo lo para' ? 'Lo para el escudo' : 'Falla', 'nota'); return pausa(320); } if (e.critico && !e.dano) flota(e.a || e.q, '¡Crítico!', 'dano'); return;
  }
  const c = V.cartas[e.q] ? V.cartas[e.q].color : '#8a7a5a', donde = await T.tira(e.dados.map(d => ({ ...d, color: c })), e.dano ? 800 : 1150);
  veredicto(e.r, donde, e.cuenta, e.bien ? 'bien' : 'mal'); if (!e.bien) suena('falla'); await pausa(e.dano ? 700 : 950); veredicto();
}

/* ================================================================ lo que se pinta */
function pintaTodo(d) {
  if (!d || d.sala !== undefined || d.titulo) { $('#titulo').textContent = V.titulo; $('#sala').textContent = V.sala; }
  if (!d || d.cartas || d.turno !== undefined || d.figs || d.curar) pintaCartas(d);
  if (!d || d.turno !== undefined || d.figs) pintaOrden();
  if (!d || d.pistas) { $('#n-pistas').textContent = V.pistas.length; }
  if (!d || ['turno', 'opciones', 'sugiere', 'fase', 'descansar', 'curar', 'cartas', 'modo'].some(k => d[k] !== undefined)) pintaTurno();
  document.body.classList.toggle('pelea', !!V.turno); document.body.classList.toggle('es-master', !!V.master); if (V.master && (!d || d.master)) pintaSecretos();
}
function pintaOrden() {
  const t = V.turno, o = $('#orden'); if (!t) { o.innerHTML = ''; return; }
  o.innerHTML = `<li class="ronda">Ronda ${t.ronda}</li>` + t.orden.map(x => `<li class="ficha ${x.id === t.de ? 'toca' : ''} ${x.caido ? 'caido' : ''} ${x.mal ? 'mal' : ''}" style="--c:${esc(x.color || '#d3c7a8')};background-image:url(${ficha(x.f)})" title="${esc(x.n)}${x.id === t.de ? ': le toca' : ''}${x.caido ? ': en el suelo' : ''}"></li>`).join('');
}
function carta(id) {
  const c = V.cartas[id], e = crea('div', 'carta'); e.id = 'carta-' + id; e.style.setProperty('--c', c.color);
  e.innerHTML = `<div class="hoja"><button type="button" class="cara frente"><span class="dibujo"><span class="defensa"></span><span class="estados"></span></span><span class="pie"><b></b><span class="tu" hidden>Tú</span><span class="vida"><i></i><span></span></span></span></button><div class="cara dorso" inert></div></div>`;
  e.querySelector('.frente').onclick = () => gira(id, true); return e;
}
function gira(id, si) { const e = $('#carta-' + id); e.classList.toggle('vuelta', si); e.querySelector('.dorso').inert = !si; e.querySelector('.frente').inert = si; suena('hoja'); const f = e.querySelector(si ? '.dorso .cierra' : '.frente'); if (f) f.focus({ preventScroll: true }); }
function pintaCartas(d) {
  const orden = [V.yo, ...Object.keys(V.cartas).filter(i => i !== V.yo)], lados = [['.izq', 0, -1.4], ['.der', 1, 1.2], ['.izq', 2, 1.0], ['.der', 3, -1.1]];
  if (!$('#carta-' + orden[0]) || $('.izq .carta')?.id !== 'carta-' + V.yo) { for (const s of ['.izq', '.der']) $('.cartas' + s).textContent = ''; for (const [s, i, g] of lados) { const c = carta(orden[i]); c.style.setProperty('--giro', g + 'deg'); $('.cartas' + s).append(c); } d = null; }
  for (const id of orden) {
    const c = V.cartas[id], e = $('#carta-' + id); e.classList.toggle('toca', !!V.turno && V.turno.de === id); e.classList.toggle('caida', c.pg <= 0); if (d && !(d.cartas && d.cartas[id]) && !d.curar) continue;
    const f = e.querySelector('.frente'); f.setAttribute('aria-label', `${c.n}, ${c.oficio}. ${c.pg} de ${c.max} de vida. Pulsa para darle la vuelta.`); e.querySelector('.dibujo').style.backgroundImage = `url(${cara(c.f)})`; const q = e.querySelector('.defensa'); q.textContent = c.ca; q.title = `Defensa ${c.ca}: lo que hay que igualar para darle`;
    e.querySelector('.estados').innerHTML = c.estados.map(s => `<span>${esc(s)}</span>`).join(''); e.querySelector('.pie b').textContent = c.n; e.querySelector('.tu').hidden = id !== V.yo || V.modo !== 'heroe'; e.querySelector('.vida i').style.setProperty('--v', c.pg / c.max); e.querySelector('.vida span').textContent = `${c.pg} de ${c.max}`; dorso(e.querySelector('.dorso'), c, id);
  }
}
function dorso(e, c, id) {
  const cura = !V.turno && c.pg < c.max && V.modo === 'heroe';
  e.innerHTML = `<button type="button" class="cierra" aria-label="Darle la vuelta">Volver</button><h3>${esc(c.n)}</h3><p>${esc(c.oficio)}, ${c.edad} años. Nivel ${c.nivel}.</p><p class="juega">${esc(c.juega)}</p>
    <h4>Pega con</h4><ul>${c.armas.map(a => `<li>${esc(a.n)} <span>${esc(a.d)}</span></li>`).join('')}</ul>
    ${c.conjuros.length ? `<h4>Conjuros ${c.huecos.map(([n, l, t]) => `<span class="huecos" title="Conjuros de nivel ${n}: quedan ${l} de ${t}">${'<i class="lleno"></i>'.repeat(l)}${'<i></i>'.repeat(t - l)}</span>`).join('')}</h4><p class="lista">${c.conjuros.map(x => esc(x.n)).join(', ')}.</p>` : ''}
    <h4>Se le da bien</h4><p class="lista">${c.sabe.map(esc).join(', ')}.</p>`;
  if (cura) { const f = crea('div', 'curar'); if (V.curar.pociones) f.append(boton(`Beber una poción (${V.curar.pociones})`, () => manda({ que: 'usa', id: 'pocion', en: id }))); if (V.curar.durn) f.append(boton('Que Durn lo cure'.replace('lo', c.ella ? 'la' : 'lo'), () => manda({ que: 'usa', id: 'cura', en: id }))); if (f.childNodes.length) e.append(f); }
  e.querySelector('.cierra').onclick = () => gira(id, false);
}
const boton = (t, h, c = 'boton', x) => { const b = crea('button', c, esc(t)); b.type = 'button'; b.onclick = h; if (x) b.title = x; return b; };

/* ---------- abajo: lo que se puede hacer ahora ---------- */
const GRUPOS = ['rito', 'arma', 'conjuro', 'clase', 'cosa'];
function pintaTurno() {
  const s = $('#turno'); s.textContent = ''; const t = crea('div', 'dice-turno'), a = crea('div', 'hacer'); s.append(t, a); if (V.fase === 'fin') { t.innerHTML = '<b>Fin de la aventura</b>'; a.append(boton('Ver cómo ha acabado', final, 'boton fuerte')); return; }
  if (V.modo !== 'heroe') { t.innerHTML = `<b>${V.turno ? 'Están peleando' : 'Juegan ellos'}</b><span>${esc(V.sala)}</span>`; if (V.fase === 'vuelta') V.sugiere.forEach(x => a.append(boton(x.t, () => manda(x.o), 'boton fuerte'))); else { a.append(boton('Siguiente', () => manda({ que: 'sigue' }), 'boton fuerte')); const b = boton(auto ? 'Parar' : 'Que sigan solos', () => { auto = !auto; pintaTurno(); alAcabar(); }); b.setAttribute('aria-pressed', auto); a.append(b); } return; }
  if (modoApunta) { t.innerHTML = `<b>${esc(modoApunta.t)}</b><span>${modoApunta.blanco === 'casilla' ? 'Pulsa la casilla a la que quieres ir.' : modoApunta.blanco === 'aliado' ? '¿A quién? Pulsa a uno de los tuyos.' : '¿A quién? Pulsa a un enemigo.'}</span>`; if (modoApunta.blanco !== 'casilla') modoApunta.blancos.forEach(id => { const b = boton(V.figs[id] ? V.figs[id].n : nombre(id), () => { const o = modoApunta; dejaDeApuntar(); manda({ que: 'pelea', id: o.id, blanco: id }); }, 'boton fuerte'); b.onmouseenter = () => cono(modoApunta, id); a.append(b); }); a.append(boton('Dejarlo', dejaDeApuntar)); return; }
  if (V.turno) {
    const x = V.turno; if (!x.mio) { const n = nombre(x.de), yo = V.cartas[V.yo].pg <= 0; t.innerHTML = `<b>${n ? 'Juega ' + esc(n) : 'Se mueve algo'}</b><span>${yo ? 'Estás en el suelo. Los demás pueden levantarte.' : 'Pulsa en la mesa para ir más deprisa.'}</span>`; return; }
    t.innerHTML = `<b>Te toca, ${esc(V.cartas[V.yo].n)}</b><span class="queda"><i class="${x.mov ? 'si' : ''}">${x.mov === 1 ? '1 casilla' : x.mov + ' casillas'}</i><i class="${x.accion ? 'si' : ''}">${x.accion > 1 ? x.accion + ' acciones' : 'Acción'}</i><i class="${x.adicional ? 'si' : ''}">Acción adicional</i></span>`;
    const os = [...V.opciones].sort((p, r) => GRUPOS.indexOf(p.g) - GRUPOS.indexOf(r.g)), mas = os.filter(o => o.g === 'maniobra'), bs = os.filter(o => o.g !== 'maniobra');
    for (const o of bs) a.append(opcion(o)); if (mas.length) { const b = boton('Más', () => menu(b, 'Otras cosas que puedes hacer', mas.map(o => ({ t: o.t, sub: o.no || o.ayuda, no: !o.si, h: () => elige(o) }))), 'boton'); b.setAttribute('aria-haspopup', 'true'); a.append(b); }
    a.append(boton('Acabar turno', () => manda({ que: 'acaba' }), 'boton acaba')); return;
  }
  t.innerHTML = `<b>${V.fase === 'vuelta' ? 'Bruna espera una respuesta' : '¿Qué hacéis?'}</b><span>${V.fase === 'vuelta' ? '' : 'Pulsa en la mesa, elige aquí o escríbelo.'}</span>`; V.sugiere.forEach(x => a.append(boton(x.t, () => manda(x.o), 'boton' + (x.fuerte ? ' fuerte' : ''))));
  if (V.descansar && Object.values(V.cartas).some(c => c.pg < c.max * .8)) a.append(boton('Descansar una hora', () => manda({ que: 'descansa' }), 'boton', 'Recuperáis vida y fuerzas. El primer descanso no cuesta nada; los demás, una campanada.'));
}
function opcion(o) { const b = boton(o.t + (o.quedan !== undefined && o.quedan !== null ? ` ×${o.quedan}` : ''), () => elige(o), 'boton ' + (o.g === 'rito' ? 'fuerte' : o.g) + (o.coste === 'adicional' ? ' adicional' : ''), o.si ? o.ayuda + (o.coste === 'adicional' ? ' Gasta la acción adicional.' : o.coste === 'gratis' ? ' No gasta nada.' : '') : o.no); if (!o.si) { b.setAttribute('aria-disabled', 'true'); b.onclick = () => aviso(o.no); } return b; }
function elige(o) { cierraMenu(); if (o.blanco === 'nadie') return manda({ que: 'pelea', id: o.id }); modoApunta = o; T.marca(new Map(o.blancos.map(i => [i, 'blanco']))); if (o.blanco === 'casilla') T.pintaAlcance(false); pintaTurno(); }
function cono(o, id) { if (!o || !o.cono || !o.cono[id]) return; T.marca(new Map([...o.blancos.map(i => [i, 'blanco']), ...o.cono[id].map(i => [i, 'cuidado'])])); }
function dejaDeApuntar() { if (!modoApunta) return; modoApunta = null; T.marca(null); T.pintaAlcance(mio()); if (V) pintaTurno(); }

/* ================================================================ el relato */
const dadoSvg = (n, c) => `<svg viewBox="0 0 36 40" aria-hidden="true"><path d="M18 1 35 10.5v19L18 39 1 29.500v-19z" fill="${esc(c)}"/><path d="M18 1 28 26H8zM1 10.500 8 26l10 13 10-13 7-15.500M1 29.500 8 26M35 29.500 28 26" fill="none" stroke="#fff" stroke-opacity=".35"/>${n ? `<text class="sale" x="18" y="22.500">${esc(n)}</text>` : ''}</svg>`;
function quien(q, nq) { const c = V.cartas[q]; return `<span class="ficha" style="--c:${esc(c ? c.color : '#9a8a6a')};background-image:url(${ficha(FIG[q] || 'esqueleto')})" title="${esc(c ? c.n : nq || '')}"></span>`; }
function linea(l) {
  if (l.m !== undefined) return crea('p', '', esc(l.m).replace(/(^|[\s(])—(?=[^\s])/g, '$1—')); if (l.s) return crea('p', 'aviso', esc(l.s)); if (l.x) return crea('p', 'pregunta', `<span>Al máster:</span> ${esc(l.x)}`);
  if (l.t) { const d = crea('details', 'tirada ' + (l.bien ? 'bien' : 'mal')), c = V.cartas[l.q] ? V.cartas[l.q].color : '#6d6552'; d.innerHTML = `<summary title="Pulsa para ver la cuenta">${dadoSvg(l.n, c)}<span>${esc(l.t)}<strong>${esc(l.d)}</strong></span></summary><div class="cuenta">${esc(l.det)}</div>`; return d; }
  const e = crea('div', 'dice', quien(l.q, l.nq)), n = V.cartas[l.q] ? V.cartas[l.q].n : l.nq || ''; if (l.h) e.append(crea('p', 'hace', esc(l.h))); if (l.d) e.append(crea('p', '', `<b class="quien">${esc(n)}</b> —${esc(l.d)}`)); if (l.p) e.append(crea('p', 'piensa', '(' + esc(l.p) + ')')); return e;
}
let pegado = true; const relato = () => $('#relato'), abajo = ya => { const r = relato(); if (pegado || ya) r.scrollTop = r.scrollHeight; };
function ponLinea(l, deGolpe) { const v = l.k && vivas.get(l.k), e = linea(l); e.dataset.n = l.n_; if (v) { v.replaceWith(e); vivas.delete(l.k); } else relato().append(e); habla.vista(l.n_); if (!deGolpe) quitaPiensa(); abajo(deGolpe); }
function viva(e) { let v = vivas.get(e.k); if (e.fuera) { if (v) v.remove(); vivas.delete(e.k); return; } if (!v) { quitaPiensa(); v = linea(e.q ? { q: e.q, d: ' ' } : { m: '' }); v.classList.add('escribe'); relato().append(v); vivas.set(e.k, v); } const p = e.x && (v.tagName === 'P' ? v : v.querySelector('p')); if (p) p.append(e.x); abajo(); }
function capitulo(n) { relato().append(crea('h2', 'capitulo', esc(n))); abajo(); }
function quitaPiensa() { const p = $('#piensa'); if (p) p.remove(); }
function piensa(e) { quitaPiensa(); if (!e.on) return; const c = V.cartas[e.de], p = crea('p', '', esc(c ? c.n + ' va a decir algo' : e.de === 'arbitro' ? 'El máster lo está pensando' : e.de === 'bruna' ? 'Bruna se lo piensa' : 'El máster lo va a contar') + '<span class="puntos"></span>'); p.id = 'piensa'; relato().append(p); abajo(); }
function pintaMotor() {
  const m = $('#motor'); m.hidden = motor.estado === 'listo'; m.textContent = ''; if (motor.estado === 'encendiendo') m.textContent = 'El máster se está despertando. Mientras, puedes mirar y moverte.';
  else if (motor.estado === 'esperando') m.textContent = motor.por_que + ' Mientras, la partida funciona igual.';
  else if (motor.estado !== 'listo') { m.append(motor.por_que || 'El máster está dormido. La partida funciona, pero no contesta a lo que escribas.', ' ', boton('Despertarlo', () => pide('/api/despierta', {}), 'enlace')); }
}
function pintaVoz() { const b = $('#b-voz'), t = habla.si ? 'Callar' : 'Que hable'; b.hidden = !motor.voz || motor.voz === 'no hay' || motor.voz === 'fallo'; b.classList.toggle('callado', !habla.si); b.querySelector('span').textContent = t; b.title = habla.si ? 'El máster lee en voz alta lo que cuenta. Pulsa para callarlo.' : 'El máster está callado. Pulsa para que lea en voz alta lo que cuente.'; }
async function ponVoz(v) { habla.pon(v); pintaVoz(); const r = await pide('/api/voz', { si: v }); if (r.no) aviso(r.no); else if (v && motor.voz !== 'lista') aviso('La voz tarda unos segundos en arrancar. Leerá lo que cuente a partir de ahora.'); }

/* ---------- letreros ---------- */
function veredicto(t, donde, cuenta, c) { const v = $('#veredicto'); if (!t) { v.className = ''; return; } v.innerHTML = esc(t) + (cuenta ? `<small>${esc(cuenta)}</small>` : ''); v.style.left = donde[0] + 'px'; v.style.top = donde[1] + 'px'; v.className = 'se-ve ' + c; }
function flota(id, t, c) { if (!V.figs[id]) return; const [x, y] = T.punto({ id }), e = crea('span', c, esc(t)); e.style.left = x + 'px'; e.style.top = y + 'px'; $('#flota').append(e); setTimeout(() => e.remove(), 1500); }
function cartel(t, c) { const e = $('#cartel'); e.textContent = t; e.className = ''; void e.offsetWidth; e.className = 'se-ve ' + (c || ''); }
function aviso(t, titulo) { if (!t) return; const e = crea('div', 'aviso-suelto', (titulo ? `<b>${esc(titulo)}</b>` : '') + `<span>${esc(t)}</span>`), igual = [...$('#avisos').childNodes].find(x => x.innerHTML === e.innerHTML); if (igual) igual.replaceWith(e); else $('#avisos').append(e); while ($('#avisos').childNodes.length > 3) $('#avisos').firstChild.remove(); setTimeout(() => e.classList.add('se-va'), 3400 + t.length * 38); setTimeout(() => e.remove(), 3900 + t.length * 38); }
function letrero(t, donde) { const p = $('#pista'); if (!t) { p.classList.remove('se-ve'); return; } p.innerHTML = t; p.style.left = donde[0] + 'px'; p.style.top = donde[1] + 'px'; p.classList.add('se-ve'); }
const pintado = () => { if (pasando && $('#pista').classList.contains('se-ve')) { const d = T.punto(pasando); $('#pista').style.left = d[0] + 'px'; $('#pista').style.top = d[1] + 'px'; } };
const VIDA = ['caído', 'muy mal', 'tocado', 'entero'];
function pasa(c, donde) {
  pasando = c; if (!c || !V || enMarcha) return letrero(); let t = ''; const f = c.id && V.figs[c.id];
  if (f) { t = `<b>${esc(f.n)}</b>` + (f.mal && f.vida !== undefined ? ` ${VIDA[f.vida]}` : f.max ? ` ${f.pg} de ${f.max}` : '') + (f.estados.length ? `<br>${f.estados.map(esc).join(', ')}` : ''); if (modoApunta) { cono(modoApunta, c.id); if (!modoApunta.blancos.includes(c.id)) t += '<br>A ese no llegas'; } }
  else if (c.cosa && !V.turno) { const o = V.cosas[c.cosa]; t = `<b>${esc(o.n)}</b>`; } else if (V.turno && V.turno.mio && !modoApunta) { const a = V.alcance.find(o => o[0] === c.x && o[1] === c.y); if (a) t = `${a[2]} ${a[2] === 1 ? 'casilla' : 'casillas'}` + (a[3] ? '<br>Te pegan al irte' : ''); }
  letrero(t, donde);
}

/* ================================================================ pulsar en la mesa */
function pulsa(c, donde) {
  if (!V) return; if (!$('#menu').hidden) { cierraMenu(); return; } if (enMarcha) { deprisa = true; T.ritmo(5); T.salta(); return; } if (performance.now() < frena) return; if (V.modo !== 'heroe' || V.fase === 'fin' || V.fase === 'vuelta') return; const f = c.id && V.figs[c.id];
  if (modoApunta) { const o = modoApunta; if (o.blanco === 'casilla') { dejaDeApuntar(); return manda({ que: 'pelea', id: o.id, blanco: [c.x, c.y] }); } if (o.blancos.includes(c.id)) { dejaDeApuntar(); return manda({ que: 'pelea', id: o.id, blanco: c.id }); } return aviso(f ? 'Con eso no llegas a ' + (f.mal ? 'ese' : f.n) + '.' : 'Pulsa a quien quieras, o «Dejarlo».'); }
  if (V.turno) {
    if (!V.turno.mio) return aviso('Espera a que te toque.');
    if (f && c.id !== V.yo) { const os = V.opciones.filter(o => o.blancos.includes(c.id) && (o.blanco === 'enemigo' || o.blanco === 'aliado')); return menu(donde, f.n, os.length ? os.map(o => ({ t: o.t, sub: o.si ? (o.cono && o.cono[c.id] && o.cono[c.id].some(i => !V.figs[i].mal) ? 'Ojo: también le das a ' + o.cono[c.id].filter(i => !V.figs[i].mal).map(i => V.figs[i].n).join(' y ') : o.ayuda) : o.no, no: !o.si, h: () => manda({ que: 'pelea', id: o.id, blanco: c.id }) })) : [{ t: f.mal ? 'No llegas hasta él' : 'Ahora no necesita nada', no: 1 }]); }
    if (c.cosa && V.cosas[c.cosa].t === 'campana') { const o = V.opciones.find(x => x.id === 'rito:tocar'); if (o) return o.si ? manda({ que: 'pelea', id: o.id }) : aviso(o.no); }
    const a = V.alcance.find(o => o[0] === c.x && o[1] === c.y); if (!a) return aviso(V.turno.mov ? `Hasta ahí no llegas. Te ${V.turno.mov === 1 ? 'queda 1 casilla' : 'quedan ' + V.turno.mov + ' casillas'}.` : 'Ya no te quedan casillas este turno.');
    const ve = () => manda({ que: 've', x: c.x, y: c.y }), r = V.opciones.find(o => o.id === 'retirarse' && o.si); if (a[3]) return menu(donde, 'Si te vas de aquí, te pegan', [{ t: 'Ir igualmente', h: ve }, ...(r ? [{ t: 'Retirarse antes', sub: r.ayuda + (r.coste === 'accion' ? ' Gasta tu acción.' : ''), h: () => manda({ que: 'pelea', id: r.id }) }] : []), { t: 'Quedarme', h: () => {} }]); return ve();
  }
  if (f && f.gente) return menu(donde, f.n, [{ t: 'Acercarse a hablar', fuerte: 1, h: async () => { await manda({ que: 'hablar', con: c.id }); escribeA('digo', ''); } }]);
  if (f && ES_HEROE.has(c.id)) { if (c.id === V.yo) return gira(c.id, true); const x = V.cartas[c.id], cura = x.pg < x.max; return menu(donde, f.n, [{ t: 'Decirle algo', h: () => escribeA('digo', x.n + ', ') }, ...(cura && V.curar.pociones ? [{ t: 'Darle una poción', sub: `Quedan ${V.curar.pociones}`, h: () => manda({ que: 'usa', id: 'pocion', en: c.id }) }] : []), ...(cura && V.curar.durn ? [{ t: 'Que Durn cure', h: () => manda({ que: 'usa', id: 'cura', en: c.id }) }] : []), { t: 'Ver su carta', h: () => gira(c.id, true) }]); }
  if (c.cosa) { const o = V.cosas[c.cosa], as = o.acc || []; if (as.length) return menu(donde, o.n, as.map(a => ({ t: a.t, fuerte: a.fuerte, sub: a.hab ? `${a.hab}, ${a.dif}` : '', quien: a.quien, h: q => manda({ que: 'accion', id: a.id, quien: q }) }))); return aviso('Ahí ya no hay nada más que hacer.', o.n); }
  if (c.x !== undefined) manda({ que: 've', x: c.x, y: c.y });
}
function menu(donde, titulo, os) {
  const m = $('#menu'); m.textContent = ''; m.append(crea('h3', '', esc(titulo)));
  for (const o of os) {
    const f = crea('div', 'op'), b = crea('button', o.fuerte ? 'fuerte' : '', `<span>${esc(o.t)}</span>${o.sub ? `<small>${esc(o.sub)}</small>` : ''}`); b.type = 'button'; if (o.no) b.setAttribute('aria-disabled', 'true'); b.onclick = () => { if (o.no) return; cierraMenu(); o.h && o.h(o.quien ? o.quien[0][0] : undefined); }; f.append(b);
    if (o.quien) { const g = crea('div', 'gente'); o.quien.forEach(([q, n], i) => { const c = V.cartas[q], x = crea('button', i ? '' : 'mejor', `<span class="ficha" style="--c:${esc(c.color)};background-image:url(${ficha(c.f)})"></span><span>${n >= 0 ? '+' : '−'}${Math.abs(n)}</span>`); x.type = 'button'; x.title = `Que lo haga ${c.n}`; x.setAttribute('aria-label', `Que lo haga ${c.n}, ${n >= 0 ? 'más' : 'menos'} ${Math.abs(n)}`); x.onclick = () => { cierraMenu(); o.h(q); }; g.append(x); }); f.append(g); } m.append(f);
  }
  m.hidden = false; letrero(); const r = $('#mesa').getBoundingClientRect(); if (donde instanceof Element) { const b = donde.getBoundingClientRect(); donde = [b.left - r.left + b.width / 2, b.top - r.top]; m.dataset.arriba = 1; } else delete m.dataset.arriba;
  const w = m.offsetWidth, h = m.offsetHeight, x = Math.max(10, Math.min(r.width - w - 10, donde[0] - w / 2)), y = m.dataset.arriba ? donde[1] - h - 10 : donde[1] + 14 + h > r.height - 10 ? Math.max(10, donde[1] - h - 40) : donde[1] + 14; m.style.left = x + 'px'; m.style.top = Math.max(10, y) + 'px'; m.querySelector('button').focus({ preventScroll: true });
}
function cierraMenu() { $('#menu').hidden = true; }

/* ================================================================ mandar */
async function manda(o) { cierraMenu(); letrero(); dejaDeApuntar(); clearTimeout(reloj); const r = await haz(o); if (r.no) { aviso(r.no); if (V) alAcabar(); } return r; }
function alAcabar() {
  clearTimeout(reloj); if (!V) return; if (guardado && !enMarcha) { const g = guardado; guardado = null; const p = $('#guardado'); if (p) p.remove(); envia(g.modo, g.texto); return; }
  if (auto && V.modo !== 'heroe' && V.fase !== 'fin' && V.fase !== 'vuelta') reloj = setTimeout(() => { if (!enMarcha && !cola.length && auto) manda({ que: 'sigue' }); }, vivas.size || $('#piensa') ? 2500 : 1600);
}
async function envia(modo, texto) { pegado = true; abajo(); const r = await haz({ que: 'texto', modo, texto }); if (r.no) { aviso(r.no); $('#texto').value = texto; mideTexto(); } }
function escribeA(modo, t) { const i = $(`#modos input[value=${modo}]`); i.checked = true; i.onchange(); $('#texto').value = t; mideTexto(); $('#texto').focus(); }
function mideTexto() { const t = $('#texto'); t.style.height = 'auto'; t.style.height = Math.min(172, t.scrollHeight) + 'px'; }

/* ================================================================ los paneles */
function panel(titulo, dentro) { const p = $('#panel'); p.textContent = ''; const c = crea('header', '', `<h2>${esc(titulo)}</h2>`); c.append(boton('Cerrar', cierraPanel, 'enlace')); p.append(c, dentro); p.hidden = false; p.querySelector('button').focus({ preventScroll: true }); }
function cierraPanel() { $('#panel').hidden = true; }
const pistas = () => { const d = crea('div', 'cuerpo'); d.innerHTML = V.pistas.length ? `<ul class="pistas">${V.pistas.map(p => `<li>${esc(p)}</li>`).join('')}</ul>` : '<p>Todavía no sabéis nada. Preguntad, mirad y tocad.</p>'; panel('Lo que sabéis', d); };
const bolsa = () => { const d = crea('div', 'cuerpo'); d.innerHTML = `<p class="oro"><b>${V.oro}</b> monedas de oro</p><ul class="cosas">${V.bolsa.map(o => `<li>${esc(o.n)}${o.k > 1 ? ` <span>×${o.k}</span>` : ''}</li>`).join('') || '<li>Nada más, de momento.</li>'}</ul><p class="nota">La bolsa es de los cuatro. Las pociones se usan desde la carta de quien esté herido, o en tu turno.</p>${V.campanadas ? `<p class="nota">La campana ha sonado ${V.campanadas === 1 ? 'una vez' : V.campanadas + ' veces'} esta noche.</p>` : ''}`; panel('La bolsa', d); };
async function atras() {
  const ps = await pide('/api/puntos'), d = crea('div', 'cuerpo'); if (ps.no) return aviso(ps.no); d.append(crea('p', 'nota', 'La partida se guarda sola a cada paso. Puedes volver a cualquiera de estos momentos; lo que ha pasado después se deshace.')); const l = crea('ol', 'puntos'), ahora = Date.now() / 1000;
  for (const p of ps) { const li = crea('li', p.clave ? 'clave' : '', `<span><b>${esc(p.que)}</b><small>${esc(p.donde)}, ${hace(ahora - p.cuando)}</small></span>`); li.append(boton('Volver aquí', async () => { cierraPanel(); habla.calla(); const r = await pide('/api/vuelve', { n: p.n }); if (r.no) aviso(r.no); }, 'boton')); l.append(li); } d.append(l); panel('Volver atrás', d);
}
const hace = s => s < 60 ? 'hace un momento' : s < 3600 ? `hace ${Math.round(s / 60)} min` : s < 86400 ? `hace ${Math.round(s / 3600)} h` : `hace ${Math.round(s / 86400)} días`;
function ajustes() {
  const d = crea('div', 'cuerpo ajustes'), casilla = (t, si, h, nota) => { const l = crea('label', 'casilla', `<input type="checkbox" ${si ? 'checked' : ''}><span>${esc(t)}${nota ? `<small>${esc(nota)}</small>` : ''}</span>`); l.firstChild.onchange = e => h(e.target.checked); return l; };
  const es = crea('div', 'estilos'); es.setAttribute('role', 'radiogroup'); es.setAttribute('aria-label', 'Las figuras'); d.append(crea('h3', '', 'Las figuras'), es); for (const s of estilosHay) { const b = crea('button', '', `<span style="background-image:url(caras/${s}/kara.webp)"></span><span style="background-image:url(caras/${s}/durn.webp)"></span><b>${esc(ESTILOS[s] || s)}</b>`); b.type = 'button'; b.setAttribute('role', 'radio'); b.setAttribute('aria-checked', s === estilo); b.onclick = () => ponEstilo(s); es.append(b); }
  d.append(crea('h3', '', 'La mesa'), ...(motor.voz && motor.voz !== 'no hay' ? [casilla('El máster habla en voz alta', habla.si, ponVoz)] : []), casilla('Sonidos', sonido.si, v => sonido.pon(v)), casilla('Ir más deprisa', rapido, v => { rapido = v; apunta('ritmo', v ? 'rapido' : 'normal'); }, 'Las figuras y los dados tardan menos.'), casilla('Ver la mesa como el máster', para === 'master', v => { para = v ? 'master' : 'jugador'; apunta('para', para); cierraPanel(); oido.cambia(para); }, 'Todo a la vista, también lo que no habéis descubierto.'));
  const f = crea('div', 'filas'); f.append(boton('Ver la mesa entera', () => { cierraPanel(); T.verTodo(); }), boton('Leer lo que lleváis', cronica), boton('Dejar la partida', () => { cierraPanel(); habla.calla(); pide('/api/portada', {}); })); d.append(f);
  d.append(crea('p', 'creditos', 'Esta obra incluye material procedente del documento de referencia del sistema 5.2.1 (“SRD 5.2.1”) de Wizards of the Coast LLC, disponible en https://www.dndbeyond.com/srd. La licencia sobre el SRD 5.2.1 se concede de acuerdo con la licencia internacional de atribución/reconocimiento 4.0 de Creative Commons, disponible en https://creativecommons.org/licenses/by/4.0/legalcode. Piezas de la mazmorra y figuras: KayKit, de Kay Lousberg, dominio público (CC0). Letras: Alegreya, Alegreya Sans y Grenze Gotisch (SIL Open Font License 1.1). Mesa en 3D: three.js (MIT).')); panel('La mesa', d);
}
async function cronica() { const r = await fetch('/api/cronica'), t = await r.text(), d = crea('div', 'cuerpo cronica'); d.innerHTML = t.split(/\n\n+/).map(p => { p = esc(p.trim()); if (!p) return ''; if (p.startsWith('# ')) return `<h2>${p.slice(2)}</h2>`; if (p === '---') return '<hr>'; if (p.startsWith('&gt; ')) return `<p class="tir">${p.slice(5)}</p>`; return `<p>${p.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/^_(.+)_$/, '<i>$1</i>')}</p>`; }).join(''); const b = boton('Copiar', async () => { await navigator.clipboard.writeText(t); aviso('Copiado.'); }); d.prepend(b); panel('Lo que ha pasado', d); }
function pintaSecretos() { let s = $('#secretos'); if (!s) { s = crea('details', ''); s.id = 'secretos'; $('#mesa').append(s); } const m = V.master, si = s.open; s.innerHTML = `<summary>Lo que ellos no saben</summary><div>${m.peleas.length ? `<h3>Peleas que esperan</h3><ul>${m.peleas.map(p => `<li><b>${esc(p.n)}</b>: ${p.quien.map(esc).join(', ')}</li>`).join('')}</ul>` : ''}${m.gente.map(g => g.calla.length ? `<h3>${esc(g.n)} se calla</h3><ul>${g.calla.map(c => `<li>${esc(c)}</li>`).join('')}</ul>` : '').join('')}${m.cosas.length ? `<h3>Por descubrir aquí</h3><ul>${m.cosas.map(c => c.que.map(q => `<li><b>${esc(c.n)}</b>, ${esc(q.t.toLowerCase())}${q.dif ? ` (${esc(q.dif)})` : ''}: ${esc(q.bien)}</li>`).join('')).join('')}</ul>` : ''}${m.pistas.length ? `<h3>Pistas que faltan</h3><ul>${m.pistas.map(p => `<li>${esc(p)}</li>`).join('')}</ul>` : ''}</div>`; s.open = si; }
function final() {
  const f = V.final; if (!f) return; const d = crea('div', 'cuerpo final'); d.innerHTML = `<p class="nombre-final">${esc(f.nombre)}</p><ul class="cuentas"><li><b>${f.pistas}</b> de ${f.de} pistas</li><li><b>${f.oro}</b> monedas de oro</li><li>${f.caidas ? `Habéis caído <b>${f.caidas}</b> ${f.caidas === 1 ? 'vez' : 'veces'}` : 'No habéis caído ninguna vez'}</li></ul><h3>Suben a nivel ${f.suben[0].nivel}</h3><ul class="suben">${f.suben.map(s => `<li><span class="ficha" style="--c:${esc(V.cartas[s.id].color)};background-image:url(${ficha(V.cartas[s.id].f)})"></span><span><b>${esc(s.n)}</b> ${s.pg} de vida, ${esc(s.que)}</span></li>`).join('')}</ul>`;
  const b = crea('div', 'filas'); b.append(boton('Leer la crónica', cronica, 'boton fuerte'), boton('Volver al principio', () => { cierraPanel(); pide('/api/portada', {}); })); d.append(b); panel('Fin de la aventura', d);
}

/* ================================================================ la portada */
let estilosHay = ['kaykit'];
async function portada() {
  V = null; auto = false; habla.olvida(); cierraPanel(); cierraMenu(); const p = await pide('/api/portada'), s = $('#portada'); if (p.no) { aviso(p.no); return; } estilosHay = p.estilos; if (!estilosHay.includes(estilo)) estilo = estilosHay[0]; document.title = p.titulo; let yo = 'kara', modo = 'heroe';
  s.innerHTML = `<div class="tapa"><div class="texto"><h1>${esc(p.titulo)}</h1><p class="sub">${esc(p.subtitulo)}. Una aventura para una tarde.</p><p>${esc(p.sinopsis)}</p></div><h2>¿Quién eres?</h2><div class="elige" role="radiogroup" aria-label="Elige a uno de los cuatro"></div><div class="empieza"></div><div class="guardadas"></div></div>`; const e = s.querySelector('.elige');
  for (const h of p.heroes) { const b = crea('button', 'heroe', `<span class="dibujo" style="background-image:url(${cara(h.f)})"></span><span class="pie"><b>${esc(h.n)}</b><span>${esc(h.oficio)}, ${h.edad} años</span><q>${esc(h.dice)}</q><span class="juega">${esc(h.juega)}</span></span>`); b.type = 'button'; b.style.setProperty('--c', h.color); b.setAttribute('role', 'radio'); b.onclick = () => { yo = h.id; pinta(); }; b.dataset.id = h.id; e.append(b); }
  const pinta = () => { e.querySelectorAll('.heroe').forEach(b => { const si = b.dataset.id === yo; b.setAttribute('aria-checked', si); b.tabIndex = si ? 0 : -1; }); const n = p.heroes.find(h => h.id === yo).n, z = s.querySelector('.empieza'); z.textContent = ''; z.append(boton(modo === 'heroe' ? `Empezar con ${n}` : 'Empezar a mirar', async () => { suena('hoja'); s.classList.add('se-va'); const r = await pide('/api/nueva', { yo, modo }); s.classList.remove('se-va'); if (r.no) aviso(r.no); }, 'boton fuerte grande')); const l = crea('label', 'casilla', `<input type="checkbox" ${modo === 'observa' ? 'checked' : ''}><span>Solo mirar<small>Juegan los cuatro solos y tú lees.</small></span>`); l.firstChild.onchange = x => { modo = x.target.checked ? 'observa' : 'heroe'; pinta(); }; z.append(l); };
  e.onkeydown = x => { const i = p.heroes.findIndex(h => h.id === yo), d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[x.key]; if (!d) return; x.preventDefault(); yo = p.heroes[(i + d + 4) % 4].id; pinta(); e.querySelector('[aria-checked=true]').focus(); }; pinta();
  if (p.partidas.length) { const g = s.querySelector('.guardadas'); g.append(crea('h2', '', 'Tus partidas')); const l = crea('ul', ''); p.partidas.slice(0, 6).forEach((x, i) => { const h = p.heroes.find(q => q.id === x.yo), li = crea('li', '', `<span class="ficha" style="--c:${esc(h.color)};background-image:url(${ficha(h.f)})"></span><span><b>${esc(h.n)}</b> ${x.acabada ? `Acabada: ${esc(x.final)}` : esc(x.donde)}<small>${hace(Date.now() / 1000 - x.cuando)}</small></span>`); li.append(boton(x.acabada ? 'Volver a verla' : 'Seguir', () => pide('/api/abre', { id: x.id }).then(r => r.no && aviso(r.no)), 'boton' + (i || x.acabada ? '' : ' fuerte'))); l.append(li); }); g.append(l); }
  s.hidden = false; document.body.classList.remove('espera'); montar().catch(x => aviso('La mesa no se ha podido montar: ' + x.message));
}
async function ponEstilo(s) { estilo = s; apunta('estilo', s); document.querySelectorAll('.estilos button').forEach((b, i) => b.setAttribute('aria-checked', estilosHay[i] === s)); if (V) { pintaCartas(); pintaOrden(); } await T.ponEstilo(s); }

/* ================================================================ teclas y botones */
$('#escribe').onsubmit = e => { e.preventDefault(); const t = $('#texto').value.trim(); if (!t || !V) return; const m = $('#modos input:checked').value; $('#texto').value = ''; mideTexto(); if (V.modo !== 'heroe' && m !== 'master') return aviso('Hoy solo miras. Al máster sí le puedes preguntar.'); if (enMarcha) { guardado = { modo: m, texto: t }; const v = $('#guardado'); if (v) v.remove(); const p = crea('p', '', `Sale en cuanto acabe esto: «${esc(t)}» `); p.id = 'guardado'; p.append(boton('Quitarlo', () => { guardado = null; p.remove(); $('#texto').value = t; mideTexto(); }, 'enlace')); $('#escribe').prepend(p); return; } envia(m, t); };
$('#texto').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('#escribe').requestSubmit(); } }; $('#texto').oninput = mideTexto;
const PIDE = { hago: '¿Qué haces?', digo: '¿Qué dices?', pienso: '¿Qué piensas? No lo oye nadie.', master: 'Pregúntale algo al máster' }; document.querySelectorAll('#modos input').forEach(i => i.onchange = () => { $('#texto').placeholder = PIDE[i.value]; });
$('#relato').onscroll = () => { const r = relato(); pegado = r.scrollHeight - r.scrollTop - r.clientHeight < 60; r.classList.toggle('hay-antes', r.scrollTop > 12); };
$('#b-pistas').onclick = pistas; $('#b-bolsa').onclick = bolsa; $('#b-atras').onclick = atras; $('#b-mesa').onclick = ajustes; $('#norte').onclick = () => T.centra();
addEventListener('keydown', e => { if (e.key === 'Escape') { if (!$('#menu').hidden) cierraMenu(); else if (!$('#panel').hidden) cierraPanel(); else dejaDeApuntar(); } });
addEventListener('pointerdown', e => { if (!$('#menu').hidden && !$('#menu').contains(e.target) && !$('#centro').contains(e.target)) cierraMenu(); });
let cortado = 0; oido = new Oido(para, llega, ok => { clearTimeout(cortado); if (ok) $('#corte')?.remove(); else cortado = setTimeout(() => { if (!$('#corte')) { const c = crea('div', '', '<b>El juego se ha cerrado</b><span>La partida está guardada. Vuelve a abrirlo desde su icono y sigue donde estabas.</span>'); c.id = 'corte'; document.body.append(c); } }, 6000); });
habla.alHablar(si => $('#b-voz').classList.toggle('hablando', si)); $('#b-voz').onclick = () => ponVoz(!habla.si); if (habla.si) pide('/api/voz', { si: true });
window.Prueba = { get V() { return V; }, get libre() { return !enMarcha && !cola.length && T.libre(); }, get cola() { return cola.length; }, T, manda, get motor() { return motor; } };
