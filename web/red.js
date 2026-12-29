/* Hablar con el juego: escuchar lo que pasa y mandar órdenes.
   El servidor manda una foto y, a partir de ahí, solo lo que cambia. Lo que no está aquí no lo sabemos. */
const POR_CLAVE = new Set(['celdas', 'figs', 'cosas', 'luces', 'sitios', 'cartas']);

export function aplica(v, d) {                                       // igual que `aplica` en prueba_mesa.py
  const n = { ...v };
  for (const k in d) {
    const w = d[k];
    if (POR_CLAVE.has(k) && w && n[k] && typeof w === 'object') {
      const c = { ...n[k] };
      for (const q in w) if (w[q] === null) delete c[q]; else c[q] = w[q];
      n[k] = c;
    } else n[k] = w;
  }
  return n;
}

export async function pide(ruta, cuerpo) {
  try {
    const r = await fetch(ruta, cuerpo === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) });
    return await r.json();
  } catch { return { no: 'El juego no contesta. Puede que se haya cerrado: vuelve a abrirlo desde su icono.', cortado: 1 }; }
}
export const haz = o => pide('/api/haz', o);

export class Oido {
  /* Escucha y, si se corta, vuelve a llamar. `llega(aviso)` recibe cada cosa que pasa. */
  constructor(para, llega, estado) { this.para = para; this.llega = llega; this.estado = estado; this.abre(); }
  abre() {
    this.f = new EventSource('/api/eventos?para=' + this.para);
    this.f.onopen = () => this.estado(true);
    this.f.onmessage = e => this.llega(JSON.parse(e.data));
    this.f.onerror = () => this.estado(false);
  }
  cambia(para) { this.f.close(); this.para = para; this.abre(); }
}
