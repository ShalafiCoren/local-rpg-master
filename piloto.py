# -*- coding: utf-8 -*-
"""Alguien que juega solo, dando las mismas órdenes que daría una persona desde la página.

Sirve para dos cosas: probar la aventura entera cientos de veces sin nadie delante, y el modo
«solo mirar», en el que la mesa juega y él lee.

No hace trampas: mira la lista de lo que se puede hacer, que es la que ve la página, y elige.

    python piloto.py 40            cuarenta partidas y las cuentas de todas
    python piloto.py --cuenta 7    una, contada línea a línea
"""

import sys
import time

import ia
from heroes import GRUPO
from pelea import NoSePuede, POCION


class Piloto(object):
    """`estilo`: 'curioso' lo mira todo y busca el nombre; 'directo' va a lo que va y pega."""

    def __init__(self, mesa, estilo='curioso'):
        self.m, self.estilo, self.veces = mesa, estilo, {}

    def _una_vez(self, k, tope=1):
        self.veces[k] = self.veces.get(k, 0) + 1
        return self.veces[k] <= tope

    def orden(self):
        """La siguiente orden, o None si no hay nada que hacer."""
        m = self.m
        if m.E['fase'] == 'fin':
            return None
        if m.E['fase'] == 'vuelta':
            return dict(que='elige', id='verdad' if self.estilo == 'curioso' else 'silencio')
        return self._pelea() if m.P else self._explora()

    # ------------------------------------------------------------------ peleando
    def _pelea(self):
        m, yo = self.m, self.m.E['yo']
        if not m.me_toca():
            return None
        al = m.alcance(yo)
        js = [j for j in ia._jugadas(m, yo, al) if j[0] > .4]
        clave = (m.P['ronda'], 'p')
        if js and self._una_vez(clave, 8):
            v, q, ident, b = max(js, key=lambda j: (round(j[0], 3), -al[j[1]][0]))
            if q != m.pos(yo):
                return dict(que='ve', x=q[0], y=q[1])
            return dict(que='pelea', id=ident, blanco=b)
        if m.P['turno']['accion'] and m.P['turno']['mov'] and self._una_vez((m.P['ronda'], 'a')):
            rutas = [r for r in (m.ruta(m.pos(yo), m.pos(e), por_otros=yo) for e in m.rivales(yo)) if r]
            for q in reversed(min(rutas, key=len) if rutas else []):
                if q in al and q != m.pos(yo):
                    return dict(que='ve', x=q[0], y=q[1])
        return dict(que='acaba')

    # ------------------------------------------------------------------ explorando
    def _explora(self):
        m, curioso = self.m, self.estilo == 'curioso'
        fichas = [(i, m.p.ficha(m.nom(i))) for i in GRUPO]
        peor = min(fichas, key=lambda x: float(x[1].pg) / x[1].pg_max)
        mal = float(peor[1].pg) / peor[1].pg_max
        if m.puede_descansar() and self.veces.get('descansos', 0) < 2 and (mal < .6 or sum(f.pg for _, f in fichas) < .7 * sum(f.pg_max for _, f in fichas)) and any(
                m.E['recursos'][i]['dados'] for i in GRUPO):
            self.veces['descansos'] = self.veces.get('descansos', 0) + 1
            return dict(que='descansa')
        if mal < .45 and m.p.magia.libres(u'Durn').get(1, 0) > 1:
            return dict(que='usa', id='cura', en=peor[0])
        if mal < .35 and m.tiene(POCION) > 1:
            return dict(que='usa', id='pocion', en=peor[0])
        g = m.quien_escucha()
        if g and (curioso or g != 'bruna'):
            for s in m.temas(g)[0]:
                if m.vale(s.get('si')) and self._una_vez(('tema', s['id'], len(m.E['si']) // 3), 1) and self.veces.get(('t', s['id']), 0) < 3:
                    self.veces[('t', s['id'])] = self.veces.get(('t', s['id']), 0) + 1
                    return dict(que='habla', texto=s['pregunta'], tema=s['id'])
        sabe, van = m._mira()[1], []
        for c in m.av.COSAS[m.E['zona']]:
            if not c.get('n') or not m.vale(c.get('si')) or not any(q in sabe for q in m._casillas_de(c['id'])):
                continue
            for a, q in m.acciones_de(c):
                if a['id'].endswith(('leido', 'mirar2')) or self.veces.get(a['id'], 0) >= 4:
                    continue
                if a.get('pide') and not m.vale(a['pide']) or not a.get('tira') and not a.get('va') and m.E['si'].get('visto:' + a['id']):
                    continue
                van.append((9 if a.get('va') else 5 if a['id'].startswith('norte_') else 1, m.cerca(m.pos(m.E['yo']), m._casillas_de(c['id'])[0]), a['id'], q[0]))
        if not curioso:
            van = [v for v in van if v[2] in ('mano_abrir', 'norte_llave', 'norte_fuerza', 'trampilla_bajar', 'escalera_final', 'arcon_abrir', 'barril_mirar', 'altar_mirar')]
        if any(v[2] == 'norte_llave' for v in van):
            van = [v for v in van if v[2] not in ('norte_fuerza', 'norte_ganzua')]
        sitios = [(4, 0, 'camino', k) for k, t in m._caminos() if self.veces.get(('camino', k), 0) < 4]
        # la escalera, solo si no queda otra cosa que hacer y hay algo arriba
        todo = sorted([v for v in van if v[2] != 'escalera_subir'] + sitios) or sorted(van)
        if not todo:
            return None
        p, d, ident, q = todo[0]
        if ident == 'camino':
            self.veces[('camino', q)] = self.veces.get(('camino', q), 0) + 1
            return dict(que='camino', k=q)
        self.veces[ident] = self.veces.get(ident, 0) + 1
        return dict(que='accion', id=ident, quien=q)


def juega(m, estilo='curioso', tope=400, al_dar=None):
    """Lleva una mesa hasta el final. Devuelve cómo ha ido."""
    p, fallos, n = Piloto(m, estilo), 0, 0
    while n < tope:
        o = p.orden()
        if o is None:
            break
        n += 1
        try:
            m.haz(o)
        except NoSePuede as e:
            fallos += 1
            if al_dar:
                al_dar(u'      [no se puede: %s] %r' % (e, o))
            if fallos > 25:
                break
        if al_dar:
            al_dar(o)
    return dict(ordenes=n, fallos=fallos, acaba=m.E['fase'] == 'fin', final=(m.E.get('final') or {}).get('id'), caidas=m.E.get('caidas', 0))


def partida_sola(semilla=1, yo='kara', estilo='curioso', contar=None, carpeta=None):
    from mesa import Mesa
    m = Mesa(carpeta=carpeta, yo=yo, semilla=semilla)
    ya = [0]

    def di(o=None):
        for l in m.E['relato']:
            if l['n_'] > ya[0]:
                ya[0] = l['n_']
                q = m.nom(l['q']) if l.get('q') in m.figs else u''
                contar(u'  ' + l['m'] if l.get('m') else u'    · %s: %s   (%s)' % (l['t'], l['d'], l.get('det', u'')) if l.get('t') else
                       u'    ' + l['s'] if l.get('s') else u'  %s: %s' % (q, l.get('d') or l.get('h') or l.get('p') or l.get('x')))
        if o and not isinstance(o, dict):
            contar(o)
        elif o:
            contar(u'> %r' % o)
        for c in m.cuentos:
            contar(u'      [al máster: %s]' % {k: v for k, v in c.items() if k not in ('hasta',)})
        m.cuentos = []
    if contar:
        di()
    r = juega(m, estilo, al_dar=di if contar else None)
    r['mesa'] = m
    return r


def mide(cuantas=40, yo=None, estilo=None, desde=1):
    """Muchas partidas. Devuelve las cuentas que dicen si la aventura está equilibrada."""
    t0, r = time.time(), []
    for k in range(cuantas):
        x = partida_sola(desde + k, yo or GRUPO[k % 4], estilo or ('curioso', 'curioso', 'directo')[k % 3])
        x.pop('mesa')
        r.append(x)
    n = float(len(r))
    print('%d partidas en %.0f s' % (n, time.time() - t0))
    print('acaban: %.0f %%   caen alguna vez: %.0f %%   ordenes: %d de mediana   no se puede: %d' % (
        100 * sum(x['acaba'] for x in r) / n, 100 * sum(x['caidas'] > 0 for x in r) / n, sorted(x['ordenes'] for x in r)[len(r) // 2], sum(x['fallos'] for x in r)))
    fin = {}
    for x in r:
        fin[x['final']] = fin.get(x['final'], 0) + 1
    print('finales:', fin)
    for x in r:
        if not x['acaba']:
            print('NO ACABA', x)
    return r


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--cuenta' in sys.argv:
        k = sys.argv.index('--cuenta')
        r = partida_sola(int(sys.argv[k + 1]), yo=sys.argv[k + 2] if len(sys.argv) > k + 2 else 'kara', estilo=sys.argv[k + 3] if len(sys.argv) > k + 3 else 'curioso', contar=print)
        r.pop('mesa')
        print(r)
    else:
        mide(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
