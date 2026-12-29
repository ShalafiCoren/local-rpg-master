/* Dados de verdad con el resultado ya decidido.
   El número lo dice el servidor. Aquí se calcula entera la caída antes de enseñarla, se mira qué cara queda arriba y se coloca
   el dado girado sobre sí mismo para que esa cara sea la del número. Como el giro es uno de los que dejan el cuerpo igual,
   la caída sigue siendo la misma y los números conservan su reparto: caras opuestas que suman 21 en el d20.
   No depende de nada: lo usan el mapa dibujado (lienzo 2D) y la mesa en 3D. */
(function (G) {
  'use strict';
  const mas = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], menos = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], por = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  const punto = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cruz = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const largo = a => Math.hypot(a[0], a[1], a[2]), uni = a => por(a, 1 / (largo(a) || 1));
  // cuaterniones [x, y, z, w], como three.js
  const qpor = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
  const qgira = (q, v) => { const t = por(cruz(q, v), 2), u = cruz(q, t); return [v[0] + q[3] * t[0] + u[0], v[1] + q[3] * t[1] + u[1], v[2] + q[3] * t[2] + u[2]]; };
  const quni = q => { const n = Math.hypot(q[0], q[1], q[2], q[3]); return [q[0] / n, q[1] / n, q[2] / n, q[3] / n]; };
  const qeje = (e, a) => { const s = Math.sin(a / 2); return [e[0] * s, e[1] * s, e[2] * s, Math.cos(a / 2)]; };
  const qentre = (a, b) => { const d = punto(a, b); if (d < -.99999) return qeje(uni(Math.abs(a[0]) < .9 ? cruz(a, [1, 0, 0]) : cruz(a, [0, 1, 0])), Math.PI); const c = cruz(a, b); return quni([c[0], c[1], c[2], 1 + d]); };
  const qmezcla = (a, b, t) => { let d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3], s = d < 0 ? -1 : 1; return quni([0, 1, 2, 3].map(i => a[i] * (1 - t) + b[i] * s * t)); };
  const qdebase = (x, y, z) => {                                     // la base (columnas) a cuaternión
    const m = [x[0], y[0], z[0], x[1], y[1], z[1], x[2], y[2], z[2]], t = m[0] + m[4] + m[8]; let s;
    if (t > 0) { s = .5 / Math.sqrt(t + 1); return quni([(m[7] - m[5]) * s, (m[2] - m[6]) * s, (m[3] - m[1]) * s, .25 / s]); }
    if (m[0] > m[4] && m[0] > m[8]) { s = 2 * Math.sqrt(1 + m[0] - m[4] - m[8]); return quni([.25 * s, (m[1] + m[3]) / s, (m[2] + m[6]) / s, (m[7] - m[5]) / s]); }
    if (m[4] > m[8]) { s = 2 * Math.sqrt(1 + m[4] - m[0] - m[8]); return quni([(m[1] + m[3]) / s, .25 * s, (m[5] + m[7]) / s, (m[2] - m[6]) / s]); }
    s = 2 * Math.sqrt(1 + m[8] - m[0] - m[4]); return quni([(m[2] + m[6]) / s, (m[5] + m[7]) / s, .25 * s, (m[3] - m[1]) / s]);
  };
  const azar = s => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

  function vertices(l) {
    const f = (1 + Math.sqrt(5)) / 2, v = [], s = [-1, 1];
    if (l === 4) return [[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]];
    if (l === 6) { for (const a of s) for (const b of s) for (const c of s) v.push([a, b, c]); return v; }
    if (l === 8) { for (const a of s) v.push([a, 0, 0], [0, a, 0], [0, 0, a]); return v; }
    if (l === 10) { const c = Math.cos(Math.PI / 5), h = (1 - c) / (1 + c); for (let i = 0; i < 10; i++) v.push([Math.cos(i * Math.PI / 5), i % 2 ? h : -h, Math.sin(i * Math.PI / 5)]); v.push([0, 1, 0], [0, -1, 0]); return v; }
    if (l === 12) { for (const a of s) for (const b of s) { v.push([0, a / f, b * f], [a / f, b * f, 0], [a * f, 0, b / f]); for (const c of s) v.push([a, b, c]); } return v; }
    if (l === 20) { for (const a of s) for (const b of s) v.push([0, a, b * f], [a, b * f, 0], [a * f, 0, b]); return v; }
    throw Error('no hay dado de ' + l);
  }
  // qué caras se tocan en un d20 de los que se venden
  const V20 = { 1: [7, 13, 19], 2: [12, 18, 20], 3: [16, 17, 19], 4: [11, 14, 18], 5: [13, 15, 18], 6: [9, 14, 16], 7: [1, 15, 17], 8: [10, 16, 20], 9: [6, 11, 19], 10: [8, 12, 17], 11: [4, 9, 13], 12: [2, 10, 15], 13: [1, 5, 11], 14: [4, 6, 20], 15: [5, 7, 12], 16: [3, 6, 8], 17: [3, 7, 10], 18: [2, 4, 5], 19: [1, 3, 9], 20: [2, 8, 14] };
  const hechos = {};
  function cuerpo(l) {
    if (hechos[l]) return hechos[l];
    let v = vertices(l); const R = Math.max(...v.map(largo)); v = v.map(p => por(p, 1 / R));
    const caras = [], vistas = new Set();
    for (let i = 0; i < v.length; i++) for (let j = i + 1; j < v.length; j++) for (let k = j + 1; k < v.length; k++) {
      let n = cruz(menos(v[j], v[i]), menos(v[k], v[i])); if (largo(n) < 1e-6) continue;
      n = uni(n); let d = punto(n, v[i]); if (d < 0) { n = por(n, -1); d = -d; }
      if (d < 1e-6 || v.some(p => punto(n, p) > d + 1e-6)) continue;
      const q = v.map((p, m) => m).filter(m => punto(n, v[m]) > d - 1e-6), c = q.join(); if (vistas.has(c)) continue; vistas.add(c);
      const o = por(q.reduce((a, m) => mas(a, v[m]), [0, 0, 0]), 1 / q.length), u = uni(menos(v[q[0]], o)), w = cruz(n, u);
      q.sort((a, b) => Math.atan2(punto(menos(v[a], o), w), punto(menos(v[a], o), u)) - Math.atan2(punto(menos(v[b], o), w), punto(menos(v[b], o), u)));
      caras.push({ n, d, v: q, c: o });
    }
    for (const c of caras) {                                         // hacia dónde mira la parte de arriba del número: a una punta, o a un lado en el cubo
      const p = c.v.map(m => v[m]);
      if (l === 6) c.arribas = p.map((a, i) => uni(menos(por(mas(a, p[(i + 1) % 4]), .5), c.c)));
      else if (l === 10) c.arribas = [uni(menos(p.find(a => Math.abs(a[1]) > .99), c.c))];
      else c.arribas = p.map(a => uni(menos(a, c.c)));
      c.arriba = c.arribas[0];
      if (l === 10) c.c = por(mas(c.c, por(menos(p.find(a => Math.abs(a[1]) > .99), c.c), -.1)), 1);
    }
    const opuesta = a => caras.findIndex(b => punto(b.n, a.n) < -.999);
    if (l === 20) {                                                  // se reparte buscando hasta que casan todos los vecinos
      const vec = caras.map((a, i) => caras.map((b, j) => j).filter(j => j !== i && a.v.filter(m => caras[j].v.includes(m)).length === 2)), pon = Array(20).fill(0), sitio = {};
      const orden = [1]; for (let i = 0; i < orden.length; i++) V20[orden[i]].forEach(n => orden.includes(n) || orden.push(n));
      const busca = i => {
        if (i === 20) return true; const n = orden[i], previos = V20[n].filter(m => m in sitio);
        const libres = previos.length ? vec[sitio[previos[0]]].filter(c => !pon[c]) : [0];
        for (const c of libres) { if (!previos.every(m => vec[c].includes(sitio[m]))) continue; pon[c] = n; sitio[n] = c; if (busca(i + 1)) return true; pon[c] = 0; delete sitio[n]; }
        return false;
      };
      busca(0); caras.forEach((c, i) => c.num = pon[i]);
    } else if (l !== 4) {
      const reparte = { 6: [1, 2, 3], 8: [1, 7, 5, 3], 10: [1, 7, 3, 9, 5], 12: [1, 5, 9, 3, 11, 7] }[l]; let k = 0;
      caras.forEach((c, i) => { if (!c.num) { c.num = reparte[k++]; caras[opuesta(c)].num = l + 1 - c.num; } });
    } else caras.forEach((c, i) => c.num = i + 1);
    const b = { lados: l, v, caras, inercia: { 4: .1333, 6: .2222, 8: .2, 10: .25, 12: .309, 20: .2894 }[l], dentro: Math.min(...caras.map(c => c.d)) };
    return hechos[l] = b;
  }

  // los giros que dejan el cuerpo igual y llevan la cara «de» a la cara «a»: uno por cada forma de apoyar el número
  function giros(b, de, a) {
    const A = b.caras[de], B = b.caras[a], q0 = qdebase(cruz(A.arriba, A.n), A.arriba, A.n), r = [];
    for (const u of B.arribas) {
      const q = qpor(qdebase(cruz(u, B.n), u, B.n), [-q0[0], -q0[1], -q0[2], q0[3]]);
      if (b.v.every(p => { const t = qgira(q, p); return b.v.some(o => largo(menos(o, t)) < 1e-4); })) r.push({ q, arriba: u });
    }
    return r;
  }

  const G_ = 78, H = 1 / 360;
  function cae(b, r) {                                               // la caída, sin enseñarla. Radio 1; el suelo en y = 0
    let p = [0, 3.4 + r() * 1.6, 0], v = [13 + r() * 5, 1 + r() * 3, 0], q = quni([r() - .5, r() - .5, r() - .5, r() - .5]), w = [(r() - .5) * 10, (r() - .5) * 12, -(12 + r() * 9)];
    const I = b.inercia, fot = []; let quieto = 0;
    for (let i = 0; i < 360 * 7; i++) {
      if (i % 6 === 0) fot.push({ p, q });
      v = [v[0], v[1] - G_ * H, v[2]];
      const cs = [];
      for (const x of b.v) { const o = qgira(q, x), y = p[1] + o[1]; if (y < .004) cs.push({ o, hondo: -y, n: 0, a: 0, b: 0 }); }
      for (const c of cs) { const vy = v[1] + w[2] * c.o[0] - w[0] * c.o[2]; c.bota = vy < -2.2 ? -.42 * vy : 0; }
      for (let k = 0; k < 10; k++) for (const c of cs) {
        const o = c.o, rn = [-o[2], 0, o[0]];                         // o × (0,1,0)
        let vy = v[1] + w[2] * o[0] - w[0] * o[2], dj = (c.bota + Math.min(3, Math.max(0, c.hondo - .004) * .15 / H) - vy) / (1 + (rn[0] * rn[0] + rn[2] * rn[2]) / I), j = Math.max(0, c.n + dj);
        dj = j - c.n; c.n = j; v = [v[0], v[1] + dj, v[2]]; w = mas(w, por(rn, dj / I));
        const tope = .55 * c.n;
        let vx = v[0] + w[1] * o[2] - w[2] * o[1], rt = [0, o[2], -o[1]]; dj = -vx / (1 + (rt[1] * rt[1] + rt[2] * rt[2]) / I); j = Math.max(-tope, Math.min(tope, c.a + dj)); dj = j - c.a; c.a = j; v = [v[0] + dj, v[1], v[2]]; w = mas(w, por(rt, dj / I));
        let vz = v[2] + w[0] * o[1] - w[1] * o[0]; rt = [o[1], -o[0], 0]; dj = -vz / (1 + (rt[0] * rt[0] + rt[1] * rt[1]) / I); j = Math.max(-tope, Math.min(tope, c.b + dj)); dj = j - c.b; c.b = j; v = [v[0], v[1], v[2] + dj]; w = mas(w, por(rt, dj / I));
      }
      const f = cs.length ? 1 - 1.7 * H : 1 - .15 * H; w = por(w, f); if (cs.length) v = [v[0] * (1 - .6 * H), v[1], v[2] * (1 - .6 * H)];
      p = mas(p, por(v, H)); q = quni([0, 1, 2, 3].map(m => q[m] + .5 * H * qpor([w[0], w[1], w[2], 0], q)[m]));
      quieto = largo(v) < .25 && largo(w) < .25 && cs.length > 2 ? quieto + 1 : 0;
      if (quieto > 30) { fot.push({ p, q }); break; }
    }
    return quieto > 30 ? fot : null;
  }

  /* tira({lados, sale, semilla, arriba:[x,z], viene:[x,z]}) -> {fot:[{p,q}…] a 60 por segundo, b}
     «arriba» es hacia dónde tiene que quedar la parte de arriba del número, y «viene» de qué lado llega. El dado acaba en (0, ·, 0). */
  function tira(o) {
    const b = cuerpo(o.lados), r = azar(o.semilla === undefined ? (Math.random() * 1e9) | 0 : o.semilla); let fot;
    do fot = cae(b, r); while (!fot);
    const fin = fot[fot.length - 1];
    // qué cara (o qué punta, en el d4) ha quedado arriba
    let mejor = -1, alto = -9;
    if (o.lados === 4) b.caras.forEach((c, i) => { const y = -qgira(fin.q, c.n)[1]; if (y > alto) { alto = y; mejor = i; } });
    else b.caras.forEach((c, i) => { const y = qgira(fin.q, c.n)[1]; if (y > alto) { alto = y; mejor = i; } });
    const quiere = b.caras.findIndex(c => c.num === o.sale); if (quiere < 0) throw Error('un dado de ' + o.lados + ' no puede sacar ' + o.sale);
    // un ápice de corrección para que la cara quede plana del todo, repartida en los últimos fotogramas
    const n = qgira(fin.q, b.caras[mejor].n), recto = qentre(n, o.lados === 4 ? [0, -1, 0] : [0, 1, 0]);
    const arriba = o.arriba || [0, -1], viene = o.viene || [0, 1], ini = fot[0].p; let elegido = null;
    for (const g of giros(b, quiere, mejor)) {                       // de las formas de dejarlo derecho, la que hace que venga de donde se le tira
      const u = qgira(qpor(recto, fin.q), g.arriba), giro = o.lados === 4 ? 0 : Math.atan2(u[0], u[2]) * -1 + Math.atan2(arriba[0], arriba[1]);
      const y = qeje([0, 1, 0], giro), d = qgira(y, uni([ini[0] - fin.p[0], 0, ini[2] - fin.p[2]])), nota = d[0] * viene[0] + d[2] * viene[1];
      if (!elegido || nota > elegido.nota) elegido = { nota, y, g };
    }
    const T = fot.length, sale = fot.map((f, i) => {
      const k = Math.max(0, (i - (T - 16)) / 15), q = k ? qpor(qmezcla([0, 0, 0, 1], recto, k), f.q) : f.q, d = qgira(elegido.y, [f.p[0] - fin.p[0], 0, f.p[2] - fin.p[2]]);
      return { p: [d[0], f.p[1] + (b.dentro - fin.p[1]) * k, d[2]], q: quni(qpor(elegido.y, qpor(q, elegido.g.q))) };
    });
    return { b, fot: sale, sale: o.sale };
  }
  // la cara de arriba de una postura: para comprobar que enseña lo que tiene que enseñar
  function arriba(b, q) { let m = null, a = -9; for (const c of b.caras) { const y = qgira(q, c.n)[1] * (b.lados === 4 ? -1 : 1); if (y > a) { a = y; m = c; } } return { num: m.num, recto: a, cara: m }; }
  // una postura quieta con ese número arriba
  function quieto(l, num, haciaArriba) { const b = cuerpo(l), c = b.caras.find(x => x.num === num), u = haciaArriba || [0, -1], A = [u[0], 0, u[1]], N = l === 4 ? [0, -1, 0] : [0, 1, 0], q0 = qdebase(cruz(c.arriba, c.n), c.arriba, c.n); return { p: [0, b.dentro, 0], q: qpor(qdebase(cruz(A, N), A, N), [-q0[0], -q0[1], -q0[2], q0[3]]) }; }

  G.Dados = { cuerpo, tira, arriba, quieto, azar, mate: { mas, menos, por, punto, cruz, largo, uni, qgira, qpor, qeje } };
})(typeof window !== 'undefined' ? window : globalThis);
