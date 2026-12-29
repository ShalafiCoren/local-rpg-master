# -*- coding: utf-8 -*-
"""La mesa: una partida en marcha. Quién está dónde, qué se puede hacer, qué pasa y qué ve cada uno.

Es la pieza que junta las demás. Las reglas están en `reglas`, `combate` y `pelea`; la historia, en
`aventura_campana`; el máster, en `maestro`; la página, en `web/`. Aquí se decide el orden.

TRES IDEAS QUE LA SOSTIENEN:

1. EL ESTADO ES UNO y cabe en un fichero. Lo que no está en las tablas de `Partida` va en `E`, un
   diccionario que se guarda entero. La partida viva está en memoria y se vuelca al disco después
   de cada orden: si se va la luz, se pierde lo que estabas haciendo, no la partida.
2. LO QUE NO SE VE NO SALE. `vista()` dice lo que le llega a cada uno, y es lo único que viaja. A la
   página se le manda lo que cambia respecto a lo último que tenía, así que no hay dos verdades.
3. EL MODELO NO DECIDE. Un `cuento` es un encargo para el máster: qué ha pasado, con los hechos ya
   resueltos. La mesa sigue sin esperarle.

    python mesa.py --juega [SEMILLA]     una partida entera sola, contada en la consola
"""

import json
import math
import os
import re
import sqlite3
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from castellano import caracteristica, di, habilidad as con_tilde, lista   # noqa: E402
from condiciones import penalizacion_d20                                   # noqa: E402
from espacio import TERRENOS                                               # noqa: E402
from heroes import GRUPO, HEROES, crea, sube                               # noqa: E402
from partida import Partida                                                # noqa: E402
from pelea import NoSePuede, POCION, Pelea                                 # noqa: E402
from reglas import tira_prueba                                             # noqa: E402

LETRA = {'#': 1, '.': 0, 'o': 5, '+': 8, "'": 9, 's': 10, '<': 0}
DE_LETRA = {1: '#', 5: 'o', 8: '+', 9: "'"}
DIFICIL = {'facil': u'fácil', 'normal': u'normal', 'dificil': u'difícil', 'muy dificil': u'muy difícil'}
CUANTOS_PUNTOS = 14


def minuscula(t):
    return t[:1].lower() + t[1:]


class Mesa(Pelea):

    def __init__(self, carpeta=None, yo='kara', modo='heroe', semilla=None, aventura=None):
        import aventura_campana
        self.av = aventura or aventura_campana
        self.carpeta, self.oyentes, self.cuentos, self.nev, self.co = carpeta, [], [], 0, None
        self.hay_master = lambda: False                     # lo cambia quien ponga un máster que cuente
        self.vez = 0                                        # sube al volver atrás: lo que se estaba contando ya no vale
        self.p = Partida(':memory:', semilla=semilla)
        self._acc = dict((a['id'], (a, c, z)) for z, cs in self.av.COSAS.items() for c in cs for a in c.get('acc', ()))
        self._visto = None
        self.E = dict(v=1, yo=yo, modo=modo, fase='explora', zona=self.av.EMPIEZA['zona'], si={}, oro=0, campanadas=0, descansos=0, figs={}, restos=[],
                      relato=[], n=0, intentos={}, recursos={}, gente={}, pelea=None, dados={}, orden=0, habla='')
        if carpeta and os.path.exists(os.path.join(carpeta, 'partida.sqlite3')):
            self._carga(os.path.join(carpeta, 'partida.sqlite3'))
        else:
            self._nueva()

    # ==================================================================== empezar, guardar y volver
    def _nueva(self):
        esp = self.p.espacio
        for z, d in self.av.ZONAS.items():
            filas = d['plano']
            esp.crea_zona(z, d['nombre'], len(filas[0]), len(filas), luz_ambiente='oscuridad')
            t = bytearray(LETRA[c] for f in filas for c in f)
            for c in self.av.COSAS.get(z, ()):
                for x, y in c.get('o', ()):
                    t[y * len(filas[0]) + x] = 2
            self.p.mundo.bd.execute('UPDATE zonas SET terreno = ? WHERE id = ?', (bytes(t), z))
            for k, (x, y, _, _r) in enumerate(d['luces']):
                esp.pon_foco('%s%d' % (z, k), z, x, y, 'antorcha')
        for i in GRUPO:
            h = HEROES[i]
            f = crea(i, self.av.NIVEL)
            self.p.mete_personaje(f)
            n, m = f.nombre, self.p.mochila(f.nombre)
            self.p.viste(n, h['armadura'], h['escudo'])
            for cosa, k in [(h['mano'], 1)] + list(h['lleva']):
                m.mete(cosa, k)
            self.p.equipa(n, h['mano'], u'mano principal')
            for cosa, k, kg in h['cosas']:
                m.mete(cosa, k, peso_lb=kg)
            for con in h.get('conjuros', ()):
                self.p.magia.aprende(n, con, nivel_personaje=f.nivel)
            if h.get('ca_mas'):
                self.p.efectos.pon(n, 'ca', 'sumar', h['ca_mas'], origen=u'Estilo de combate')
            for hab, k in h.get('hab_mas', {}).items():
                self.p.efectos.pon(n, 'habilidad.' + hab, 'sumar', k, origen=u'Taumaturgo')
            if h.get('armadura_de_mago'):                 # echada al amanecer: por eso empieza con uno gastado
                self.p.efectos.pon(n, 'ca', 'sumar', 3, origen=di('Mage Armor'))
                self.p.magia.gasta(n, 1)
            self.E['oro'] += h['oro']
            self.E['recursos'][i] = dict(h['recursos'], dados=f.nivel)
            self.E['figs'][i] = dict(nombre=n, g='', figura=h['figura'], color=h['color'], ella=h['ella'], mira=self.av.EMPIEZA['mira'])
        for g, d in self.av.GENTE.items():
            self.E['gente'][g] = dict(dichos=[], cerrado=0, saludado=0)
            self.E['figs'][g] = dict(nombre=d['nombre'], g=d.get('g', ''), figura=d['figura'], color=d['color'], gente=1, fantasma=d.get('fantasma', 0), mira=d['mira'], ella=int(g == 'bruna'))
            self.pon_en(g, d['x'], d['y'], d['zona'])
        for i, q in zip([self.E['yo']] + [j for j in GRUPO if j != self.E['yo']], self.av.EMPIEZA['sitio']):
            self.pon_en(i, *q)
        for t in self.av.INTRO:
            self.cuenta_escrito(t)
        self._entra(self.sala_de(self.pos(self.E['yo'])))
        self.apunta(u'El principio', clave=1)

    def _apuntes(self):
        """Lo que se guarda en la base antes de copiarla."""
        if self.P:
            self._apunta_pelea()
        self.p.mundo.escribe('mundo', 'mesa', json.dumps(self.E, ensure_ascii=False))
        self.p.guarda()

    def guarda(self, donde=None):
        """La partida entera a un fichero, de una vez: o está la de antes, o está la de ahora."""
        if not self.carpeta and not donde:
            return None
        self._apuntes()
        donde = donde or os.path.join(self.carpeta, 'partida.sqlite3')
        os.makedirs(os.path.dirname(donde), exist_ok=True)
        tmp = donde + '.tmp'
        b = sqlite3.connect(tmp)
        try:
            self.p.mundo.bd.backup(b)
        finally:
            b.close()
        os.replace(tmp, donde)
        return donde

    def _carga(self, ruta):
        b = sqlite3.connect(ruta)
        try:
            b.backup(self.p.mundo.bd)
        finally:
            b.close()
        semilla = self.p.dados
        for d in (self.p.fichas, self.p.mochilas, self.p.jugadores, self.p.condiciones.puestas, self.p.efectos.puestos, self.p.magia.sabidos,
                  self.p.magia.nivel, self.p.magia.usados, self.p.magia.concentrando):
            d.clear()
        self.p.carga()
        self.p.dados = semilla
        self.E = json.loads(self.p.mundo.lee('mundo', 'mesa'))
        self._visto = None
        if self.P:
            self._monta()

    def _indice(self):
        r = os.path.join(self.carpeta or '', 'puntos.json')
        return json.load(open(r, encoding='utf-8')) if self.carpeta and os.path.exists(r) else []

    def apunta(self, que, clave=0):
        """Un punto al que volver. Se guardan los importantes y los últimos; los demás se van pisando."""
        if not self.carpeta:
            return None
        ps = self._indice()
        n = max([p['n'] for p in ps] or [0]) + 1
        f = os.path.join(self.carpeta, 'puntos', '%04d.sqlite3' % n)
        self.guarda(f)
        s = self.av.SALAS.get(self.sala_de(self.pos(self.E['yo'])) or '', {})
        ps.append(dict(n=n, que=que, donde=s.get('nombre', u''), clave=int(bool(clave)), cuando=time.time(), orden=self.E['orden']))
        sobran = [p for p in ps if not p['clave']][:-CUANTOS_PUNTOS]
        for p in sobran:
            viejo = os.path.join(self.carpeta, 'puntos', '%04d.sqlite3' % p['n'])
            if os.path.exists(viejo):
                os.remove(viejo)
        ps = [p for p in ps if p not in sobran]
        r = os.path.join(self.carpeta, 'puntos.json')
        with open(r + '.tmp', 'w', encoding='utf-8') as g:
            json.dump(ps, g, ensure_ascii=False, indent=0)
        os.replace(r + '.tmp', r)
        return n

    def puntos(self):
        return list(reversed(self._indice()))

    def vuelve(self, n):
        """A un punto anterior. El de ahora se guarda antes, por si acaso."""
        f = os.path.join(self.carpeta or '', 'puntos', '%04d.sqlite3' % int(n))
        if not self.carpeta or not os.path.exists(f):
            raise NoSePuede(u'Ese punto ya no está.')
        self.apunta(u'Antes de volver atrás')
        self.cuentos, self.vez = [], self.vez + 1
        self._carga(f)
        self.guarda()
        for o in self.oyentes:
            o['ultima'] = None
        self.emite(dict(t='vuelta'))

    # ==================================================================== decir las cosas
    @property
    def figs(self):
        return self.E['figs']

    def nom(self, i):
        return self.figs[i]['nombre']

    def dice(self, i):
        """Cómo se le llama ahora. Hay nombres que no se saben desde el principio, y no salen antes."""
        f = self.figs[i]
        l = f.get('luego')
        if l and self.vale(l[0]):
            return l[1], ''
        return f['nombre'], f.get('g', '')

    def el(self, i, mayuscula=0):
        n, g = self.dice(i)
        n = re.sub('^(El|La) ', '', n) if g else n
        t = u'%s %s' % (g, minuscula(n)) if g else n
        return t[:1].upper() + t[1:] if mayuscula else t

    def al(self, i):
        t = self.el(i)
        return u'al ' + t[3:] if t.startswith(u'el ') else u'a ' + t

    def uno(self, i):
        n, g = self.dice(i)
        return u'%s %s' % ({'el': u'un', 'la': u'una'}[g], minuscula(re.sub('^(El|La) ', '', n))) if g else n

    def linea(self, l):
        """Una línea del relato. Todo lo que se cuenta pasa por aquí."""
        self.E['n'] += 1
        l = dict(l, n_=self.E['n'])
        if l.get('q') in self.figs and l['q'] not in HEROES:
            l['nq'] = self.dice(l['q'])[0]
        self.E['relato'].append(l)
        self.emite(dict(t='linea', l=l), estado=False)
        return l

    def cuenta_escrito(self, texto):
        """Un texto del máster que ya está escrito. Lo que dice alguien de la historia va en su línea."""
        self.p.mundo.anota(texto[:200], quien='', tipo='relato')
        return self.linea(dict(m=texto))

    def hecho(self, texto):
        if self.P:
            self.P['hechos'].append(texto)
        self.p.mundo.anota(texto[:300], tipo='hecho')

    def pide_cuento(self, tipo, **datos):
        """Un encargo para el máster. Lo recoge quien lleve el modelo; la mesa no espera."""
        self.cuentos.append(dict(datos, tipo=tipo, sala=self.sala_de(self.pos(self.E['yo'])), hasta=self.E['n']))

    def campanada(self, n=1):
        self.E['campanadas'] += n
        self.emite(dict(t='campana'))

    # ==================================================================== el tablero
    def pos(self, i):
        p = self.p.espacio.posicion_de(self.nom(i)) if i in self.figs else None
        return (p['x'], p['y']) if p else None

    def zona_de(self, i):
        p = self.p.espacio.posicion_de(self.nom(i))
        return p['zona'] if p else None

    def pon_en(self, i, x, y, zona=None):
        h = HEROES.get(i)
        self.p.espacio.pon(self.nom(i), zona or self.E['zona'], x, y, vision_oscuridad=h['ficha'].get('vision_oscuridad', 0) if h else 0)
        self._visto = None

    def quita_figura(self, i):
        self.p.espacio.quita(self.nom(i))
        self.figs.pop(i, None)
        self._visto = None

    @staticmethod
    def cerca(a, b):
        """La distancia en casillas. En diagonal cuenta igual que en recto, como en el documento."""
        return max(abs(a[0] - b[0]), abs(a[1] - b[1])) if a and b else 999

    @staticmethod
    def hacia(a, b):
        return int(round(math.degrees(math.atan2(b[0] - a[0], a[1] - b[1])))) % 360

    def se_ve(self, a, b):
        return self.p.espacio._hay_vision(self.E['zona'], a[0], a[1], b[0], b[1])

    def _z(self):
        return self.p.espacio._z(self.E['zona'])

    def _codigo(self, x, y, z=None):
        return self.p.espacio.terreno_en(self.E['zona'], x, y, z or self._z())

    def cerrada(self, x, y):
        """Si esa puerta no se abre andando, por qué. Una puerta corriente devuelve None."""
        return self.av.ZONAS[self.E['zona']].get('cerradas', {}).get((x, y))

    def _pisa(self, x, y, z, abre=False):
        c = self._codigo(x, y, z)
        return TERRENOS[c]['pasa'] or (abre and c == 8 and not self.cerrada(x, y))

    def vecinas(self, a, abre=True):
        """Las casillas a un paso. En diagonal no se cuela entre dos esquinas, ni se cruza así una puerta."""
        z, r = self._z(), []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                b = (a[0] + dx, a[1] + dy)
                if not (dx or dy) or not self._pisa(b[0], b[1], z, abre):
                    continue
                if dx and dy and (not self._pisa(a[0] + dx, a[1], z) or not self._pisa(a[0], a[1] + dy, z)
                                  or self._codigo(b[0], b[1], z) in (8, 9) or self._codigo(a[0], a[1], z) in (8, 9)):
                    continue
                r.append(b)
        return r

    def ocupadas(self, menos=()):
        return set(self.pos(j) for j in self.figs if j not in menos and self.zona_de(j) == self.E['zona'])

    def libre(self, x, y):
        return self._pisa(x, y, self._z()) and (x, y) not in self.ocupadas()

    def hueco(self, q):
        """La casilla libre más cercana a `q`, andando."""
        visto, cola = {tuple(q)}, [tuple(q)]
        while cola:
            for a in cola:
                if self.libre(*a):
                    return a
            sig = []
            for a in cola:
                for b in self.vecinas(a):
                    if b not in visto:
                        visto.add(b)
                        sig.append(b)
            cola = sig
        raise NoSePuede(u'No hay sitio.')

    def ruta(self, a, b, por_otros=None, solo=None):
        """El camino más corto, o None. `por_otros` es quien anda: no pasa por encima de sus rivales."""
        tapa = set(self.pos(j) for j in self.rivales(por_otros)) if por_otros and self.P else set()
        visto, cola = {a: None}, [a]
        while cola:
            sig = []
            for c in cola:
                if c == b:
                    r = []
                    while c is not None:
                        r.append(c)
                        c = visto[c]
                    return r[::-1]
                for d in self.vecinas(c, abre=not self.P):
                    if d not in visto and (d == b or d not in tapa) and (solo is None or d in solo):
                        visto[d] = c
                        sig.append(d)
            cola = sig
        return None

    def sala_de(self, q):
        for s, d in self.av.SALAS.items():
            if q and d['zona'] == self.E['zona'] and any(a <= q[0] <= c and b <= q[1] <= e for a, b, c, e in d['cajas']):
                return s
        return None

    # ==================================================================== lo que ve el grupo
    def _mira(self):
        """(lo que ve el grupo ahora, lo que conoce). Lo que ve uno lo saben los cuatro: van juntos y se hablan."""
        z = self._z()
        clave = (self.E['zona'], z['terreno'], tuple(self.pos(i) for i in GRUPO))
        if self._visto and self._visto[0] == clave:
            return self._visto[1:]
        esp, ve, sabe = self.p.espacio, set(), set()
        for i in GRUPO:
            n = self.nom(i)
            if self.zona_de(i) == self.E['zona']:
                ve |= esp.campo_de_vision(n, vision_oscuridad=HEROES[i]['ficha'].get('vision_oscuridad', 0))
            sabe |= esp.recuerda(n, self.E['zona'])
        sabe |= ve
        # la pared que rodea a un suelo que se ve, también se ve: la línea exacta se deja esquinas
        for x, y in list(sabe):
            if self._codigo(x, y, z) != 1:
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        q = (x + dx, y + dy)
                        if 0 <= q[0] < z['ancho'] and 0 <= q[1] < z['alto'] and self._codigo(q[0], q[1], z) in (1, 10):
                            sabe.add(q)
                            if (x, y) in ve:
                                ve.add(q)
        self._visto = (clave, ve, sabe)
        return ve, sabe

    def _casillas_de(self, cosa):
        c = next(c for c in self.av.COSAS[self.E['zona']] if c.get('id') == cosa)
        return [tuple(o) for o in c.get('o', ())] or [(int(round(c['x'])), int(round(c['y'])))]

    # ==================================================================== condiciones y bolsa
    def vale(self, pide):
        """Si se cumple una condición escrita en la aventura."""
        for p in (re.findall(r'!?tiene:.+?(?=$| !| p:| visto:| tiene:)|\S+', pide) if pide else ()):
            no, p = p.startswith('!'), p.lstrip('!')
            if p.startswith('tiene:'):
                si = bool(self.tiene(p[6:]))
            elif p == 'en_pelea':
                si = bool(self.P)
            elif p == 'dicho':
                si = bool(self.P and self.P['dicho'])
            elif p == 'anselmo_vigila':
                si = 'sotana' in self.figs
            else:
                si = bool(self.E['si'].get(p))
            if si == no:
                return False
        return True

    def pon_bandera(self, b):
        if not self.E['si'].get(b):
            self.E['si'][b] = 1
            if b in self.av.PISTAS:
                self.emite(dict(t='pista', que=self.av.PISTAS[b]))
            if b == 'anselmo_en_paz' and 'sotana' in self.figs:
                self.emite(dict(t='descansa', id='sotana'), estado=False)
                self.quita_figura('sotana')

    def tiene(self, cosa):
        """Cuántos llevan entre todos. La bolsa es de los cuatro: en la mesa nadie cuenta quién lleva la cuerda."""
        return sum(o['cantidad'] for i in GRUPO for o in self.p.mochila(self.nom(i)).objetos if o['nombre'] == cosa)

    def gasta(self, cosa, n=1):
        for i in GRUPO:
            m = self.p.mochila(self.nom(i))
            if any(o['nombre'] == cosa for o in m.objetos):
                m.saca(cosa, n)
                return
        raise NoSePuede(u'No os queda.')

    def bono(self, i, hab):
        return int(self.p.resumen_efectivo(self.nom(i))['habilidades'][hab])

    # ==================================================================== una tirada
    def tirada(self, i, hab, dif, ventaja=0, por=u''):
        """Una prueba de habilidad en la mesa: se ve el dado, si sale y, al pulsar, la cuenta."""
        h, cansa = HEROES[i], -int(penalizacion_d20(self.p.condiciones, self.nom(i)) or 0)
        porque = [por] if ventaja > 0 and por else []
        if hab in h.get('ventaja_en', ()):
            ventaja, porque = 1, porque + [u'es lo suyo']
        f = self.p.ficha_efectiva(self.nom(i))
        mas = self.p.resumen_efectivo(self.nom(i))['habilidades'][hab] - f.habilidad(hab)       # lo que le suma un rasgo o un objeto
        t = tira_prueba(f, hab, dif, ventaja=1 if ventaja > 0 else 0, dados=self.p.dados, suma=cansa + mas, suerte=bool(h.get('suerte')))
        t['modificador'] += mas
        g = t['grupos'][0]
        dados = [dict(lados=20, sale=n) for n in g['caidos']]
        for x in g['descartados']:
            next(d for d in dados if d['sale'] == x and not d.get('fuera'))['fuera'] = 1
        yo = i == self.E['yo']
        self.emite(dict(t='dado', q=i, dados=dados, bien=int(t['pasa']), que=con_tilde(hab), r=(u'Lo consigues' if t['pasa'] else u'No lo consigues') if yo else
                        (u'%s lo consigue' if t['pasa'] else u'%s no lo consigue') % self.nom(i)), estado=False)
        det = u'%d en el dado %+d de %s = %d. Era %s: hacía falta %d.' % (t['natural'], t['modificador'], con_tilde(hab).lower(), t['total'], DIFICIL.get(dif, dif), t['dificultad'])
        if len(dados) > 1:
            det += u' Tira dos y vale el mejor%s.' % (u', porque ' + lista(porque) if porque else u'')
        if cansa:
            det += u' El cansancio le quita %d.' % -cansa
        self.linea(dict(t=con_tilde(hab) + (u'' if yo else u' de %s' % self.nom(i)), d=u'Sale bien' if t['pasa'] else u'No sale', n=t['natural'], q=i, bien=int(t['pasa']), det=det))
        return t

    # ==================================================================== andar por ahí
    def _camina(self, destino):
        """El que lleva quien juega va hasta ahí casilla a casilla, y los demás detrás. Para si aparece algo."""
        yo = self.E['yo']
        ve, sabe = self._mira()
        if destino not in sabe:
            raise NoSePuede(u'Todavía no sabéis qué hay ahí.')
        if self._codigo(*destino) == 8 and self.cerrada(*destino):
            raise NoSePuede(self.cerrada(*destino))
        if not self._pisa(destino[0], destino[1], self._z(), abre=True):
            raise NoSePuede(u'Ahí no se puede estar.')
        r = self.ruta(self.pos(yo), destino, solo=sabe)
        if not r:
            raise NoSePuede(u'No hay por dónde llegar.')
        if len(r) > 1 and self._es_puerta(r[-1]):           # quien pulsa una puerta quiere pasar, no quedarse debajo
            c = (2 * r[-1][0] - r[-2][0], 2 * r[-1][1] - r[-2][1])
            if self._pisa(c[0], c[1], self._z()) and c not in self.ocupadas(GRUPO):
                r.append(c)
        return self._sigue_ruta(r)

    def _es_puerta(self, q):
        return self._codigo(*q) in (8, 9)

    def _sigue_ruta(self, r):
        """Devuelve True si llega hasta el final."""
        yo, hecho = self.E['yo'], [r[0]]
        if self._empieza_la_de(self.sala_de(r[0])):             # se ha vuelto a un punto en el que ya esperaba una pelea
            return False

        def anda():
            if len(hecho) > 1:
                self.emite(dict(t='mueve', mueve=[dict(id=yo, camino=[list(q) for q in hecho])]))
                del hecho[:-1]
        for k, (a, b) in enumerate(zip(r, r[1:])):
            pid = self._en_la_caja(b) or (self._pendiente(self.sala_de(b)) if self.sala_de(b) != self.sala_de(a) else None)
            if pid:                                            # el punto al que volver se guarda antes de pisar, no después
                self._antes_de_pelear(pid)
            if self._codigo(*b) == 8:
                self.p.espacio.pon_terreno(self.E['zona'], b[0], b[1], 9)
                anda()
                self.emite(dict(t='puerta', x=b[0], y=b[1]))
            antes = len(self._mira()[1])
            quien = [j for j in self.figs if j != yo and self.zona_de(j) == self.E['zona'] and self.pos(j) == b and j in GRUPO]
            self.p.espacio.quita(self.nom(yo)) if quien else None
            for j in quien:                                    # se cambia el sitio con quien esté en medio
                self.pon_en(j, *a)
            self.pon_en(yo, *b)
            self.figs[yo]['mira'] = self.hacia(a, b)
            hecho.append(b)
            for j in quien:
                self.emite(dict(t='mueve', mueve=[dict(id=j, camino=[list(b), list(a)])]))
            if len(self._mira()[1]) != antes:
                anda()
            s = self.sala_de(b)
            # debajo de una puerta no se ve la sala ni se ve a quien está: se cuenta un paso más adentro
            umbral = self._es_puerta(b) and k < len(r) - 2 and s and not self._pendiente(s)
            if s and not umbral and (s != self.sala_de(a) or self._es_puerta(a)) and (not self.E['si'].get('visto:sala:' + s) or self._pendiente(s)):
                anda()
                nueva = not self.E['si'].get('visto:sala:' + s)
                self.sigue_al_lider()
                if self._entra(s):
                    return False
                if not nueva:
                    continue
                if k < len(r) - 2:
                    return False                               # se para a mirar: lo que venga después lo decide él
            if self._salta(b, a):
                anda()
                return False
        anda()
        self.sigue_al_lider()
        return True

    def _entra(self, s):
        """La primera vez que se pisa un sitio, se cuenta. Devuelve True si empieza una pelea."""
        if not s:
            return False
        if self.E['si'].get('visto:sala:' + s):
            return self._empieza_la_de(s)
        d = self.av.SALAS[s]
        self.E['si']['visto:sala:' + s] = 1
        self.emite(dict(t='sala', id=s, nombre=d['nombre']))
        self.cuenta_escrito(d['texto'])
        for g, q in self.av.GENTE.items():
            if q['zona'] == d['zona'] and g in self.figs and self.sala_de((q['x'], q['y'])) == s and d['zona'] != self.av.EMPIEZA['zona']:
                self._saluda(g)
        if self.E['orden']:
            self.apunta(u'Al llegar: %s' % minuscula(d['nombre']), clave=1)
        return self._empieza_la_de(s)

    def _pendiente(self, s):
        """La pelea que espera al entrar en ese sitio y todavía no se ha ganado."""
        return next((pid for pid, p in self.av.PELEAS.items() if p.get('sala') == s and not p.get('caja') and not self.E['si'].get('ganada:' + pid)), None)

    def _empieza_la_de(self, s):
        pid = self._pendiente(s)
        if pid:
            # por el pasadizo no los esperan, si antes no se ha hecho ruido en la puerta
            self.empieza_pelea(pid, sorpresa=bool(self.E['si'].get('visto:sala:pasadizo')) and not self.E['si'].get('a_golpes') and self.pos(self.E['yo'])[0] <= 6)
        return bool(pid)

    def _salta(self, q, de=None):
        """Si al pisar `q` empieza una pelea de las que esperan en un sitio."""
        pid = self._en_la_caja(q)
        if pid:
            self.sigue_al_lider(colocar=True)
            self.empieza_pelea(pid)
        return bool(pid)

    def _en_la_caja(self, q):
        for pid, p in self.av.PELEAS.items():
            c = p.get('caja')
            if c and not self.E['si'].get('ganada:' + pid) and self.av.SALAS[p['sala']]['zona'] == self.E['zona'] and c[0] <= q[0] <= c[2] and c[1] <= q[1] <= c[3]:
                return pid
        return None

    def _antes_de_pelear(self, pid):
        if self.E.get('antes_de') != pid:
            self.apunta(u'Antes de pelear: %s' % minuscula(self.av.PELEAS[pid]['nombre']), clave=1)
            self.E['antes_de'] = pid

    def sigue_al_lider(self, colocar=False):
        """Los otros tres se ponen cerca, sin tapar puertas ni pasillos. `colocar`: en la misma sala y ya."""
        yo, van = self.E['yo'], []
        p, sala = self.pos(yo), self.sala_de(self.pos(yo))
        gente = [i for i in GRUPO if i != yo]
        ocupa = self.ocupadas(gente)
        # las casillas de alrededor, por pasos; se evitan las puertas
        visto, cola, sitios = {p: 0}, [p], []
        while cola and len(sitios) < 26:
            sig = []
            for a in cola:
                for b in self.vecinas(a, abre=False):
                    if b not in visto:
                        visto[b] = visto[a] + 1
                        sig.append(b)
                        if b not in ocupa and self._codigo(*b) == 0:
                            sitios.append(b)
            cola = sig
        for i in sorted(gente, key=lambda i: self.cerca(self.pos(i), p) if self.zona_de(i) == self.E['zona'] else 99):
            a = self.pos(i) if self.zona_de(i) == self.E['zona'] else None
            if a and a in visto and visto[a] <= (2 if colocar else 3) and a not in ocupa and (not colocar or self.sala_de(a) == sala) and self._codigo(*a) == 0:
                ocupa.add(a)
                continue
            valen = [q for q in sitios if q not in ocupa and (not colocar or self.sala_de(q) == sala)] or [q for q in sitios if q not in ocupa]
            if not valen:
                continue
            q = min(valen, key=lambda q: (max(0, visto[q] - 2) * 3 + (self.cerca(a, q) if a else 0) + (2 if self._estrecho(q) else 0) - (.5 if visto[q] == 2 else 0), q))
            r = self.ruta(a, q) if a else None
            van.append((i, r or [q]))
            ocupa.add(q)
        for i, r in van:
            self.p.espacio.quita(self.nom(i))
        for i, r in van:
            self.pon_en(i, *r[-1])
            self.figs[i]['mira'] = self.hacia(r[-2], r[-1]) if len(r) > 1 else self.hacia(r[-1], p)
        mueve = [dict(id=i, camino=[list(q) for q in r]) for i, r in van if len(r) > 1]
        if mueve:
            self.emite(dict(t='mueve', mueve=mueve, juntos=1))

    def _estrecho(self, q):
        z = self._z()
        return sum(1 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if self._pisa(q[0] + dx, q[1] + dy, z)) <= 2

    def va_a_zona(self, zona, sitio, mira=0):
        for i in GRUPO:
            self.p.espacio.quita(self.nom(i))
        self.E['zona'] = zona
        self._visto = None
        for i, q in zip([self.E['yo']] + [j for j in GRUPO if j != self.E['yo']], sitio):
            self.pon_en(i, *self.hueco(q))
            self.figs[i]['mira'] = mira
        self.emite(dict(t='zona', zona=zona))

    def _acerca(self, casillas, d=1):
        """Va hasta quedar a `d` de una de esas casillas. True si llega."""
        yo = self.E['yo']
        if any(self.cerca(self.pos(yo), q) <= d for q in casillas):
            return True
        sabe, a = self._mira()[1], self.pos(yo)
        ocupa = self.ocupadas([yo] + [j for j in GRUPO])
        mejor = None
        for q in sabe:
            if any(self.cerca(q, c) <= d for c in casillas) and self._pisa(q[0], q[1], self._z()) and q not in ocupa:
                r = self.ruta(a, q, solo=sabe)
                if r and (mejor is None or len(r) < len(mejor)):
                    mejor = r
        if not mejor:
            raise NoSePuede(u'No hay por dónde llegar.')
        return self._sigue_ruta(mejor)

    # ==================================================================== tocar las cosas
    def acciones_de(self, c):
        """Lo que se puede hacer ahora con una cosa, y con quién."""
        r = []
        for a in c.get('acc', ()):
            if not self.vale(a.get('si')) or a.get('una') and self.E['si'].get('visto:' + a['id']):
                continue
            q = self.quienes(a)
            if q:
                r.append((a, q))
        return r

    def quienes(self, a):
        """Quién lo puede intentar, del mejor al peor. Con `cabeza`, cada uno una sola vez."""
        ya = self.E['intentos'].get(a['id'], [])
        q = [a['solo']] if a.get('solo') else list(GRUPO)
        q = [i for i in q if not (a.get('cabeza') and i in ya)]
        if a.get('tira'):
            q.sort(key=lambda i: (-self.bono(i, a['tira'][0]) - (3 if a['tira'][0] in HEROES[i].get('ventaja_en', ()) else 0), i != self.E['yo']))
        elif self.E['yo'] in q:
            q = [self.E['yo']]
        return q

    def _accion(self, ident, quien=None):
        a, c, z = self._acc.get(ident, (None, None, None))
        if a is None or z != self.E['zona'] or ident not in [x['id'] for x, _ in self.acciones_de(c)]:
            raise NoSePuede(u'Eso ya no se puede hacer.')
        if self._empieza_la_de(self.sala_de(self.pos(self.E['yo']))):
            return
        q = self.quienes(a)
        if quien not in q:
            quien = self.E['yo'] if self.E['yo'] in q else q[0]
        cas = self._casillas_de(c['id'])
        if not any(k in self._mira()[1] for k in cas):
            raise NoSePuede(u'Todavía no habéis visto eso.')
        if not self._acerca(cas):
            return                                              # algo ha pasado por el camino
        self.figs[self.E['yo']]['mira'] = self.hacia(self.pos(self.E['yo']), cas[0])
        if a.get('pide') and not self.vale(a['pide']):
            return self._pasa_esto(a['no'], quien)
        self.E['si']['visto:' + a['id']] = 1
        bien = True
        if a.get('tira'):
            self.E['intentos'].setdefault(a['id'], []).append(quien)
            v = bool(a.get('ventaja')) and self.vale(a['ventaja'])
            bien = self.tirada(quien, a['tira'][0], a['tira'][1], ventaja=int(v), por=u'lleváis %s' % self._cosa(a['ventaja'][6:]) if v and a['ventaja'].startswith('tiene:') else u'')['pasa']
        r = a['bien'] if bien else a['mal']
        antes = self.E['intentos'][a['id']][:-1] if a.get('tira') else []
        if not bien and antes:                                  # el mismo párrafo no se lee dos veces
            r = dict(r, texto=u'Esta vez tampoco.' if quien in antes else u'Tú tampoco.' if quien == self.E['yo'] else u'%s tampoco.' % self.el(quien, 1))
        self._pasa_esto(r, quien)

    @staticmethod
    def _cosa(n):
        return u'la %s' % minuscula(n) if n.split()[0].endswith('a') else u'el %s' % minuscula(n)

    def _pasa_esto(self, r, quien):
        """Aplica un resultado de la aventura, en orden: se cuenta, se apunta, se coge, y lo gordo al final."""
        self.cuenta_escrito(r['texto'])
        for b in r.get('pon', ()):
            self.pon_bandera(b)
        for cosa, k in r.get('da', ()):
            self.p.mochila(self.nom(quien)).mete(cosa, k, peso_lb=1)
            if cosa == u'Amuleto de plata':
                self.p.efectos.pon(self.nom(self.E['yo']), 'ca', 'sumar', 1, origen=cosa)
        if r.get('oro'):
            self.E['oro'] += r['oro']
        if r.get('da') or r.get('oro'):
            cosas = [u'%s%s' % (n, u' ×%d' % k if k > 1 else u'') for n, k in r.get('da', ())]
            self.emite(dict(t='coge', cosas=([u'%d monedas de oro' % r['oro']] if r.get('oro') else []) + cosas))
        for x, y in r.get('abre', ()):
            self.p.espacio.pon_terreno(self.E['zona'], x, y, 9)
            self._visto = None
            self.emite(dict(t='puerta', x=x, y=y))
        if r.get('ruido'):
            self.campanada(r['ruido'])
        if r.get('va'):
            self.va_a_zona(*r['va'])
            if self.E['si'].get('acabada') and self.E['zona'] == self.av.EMPIEZA['zona']:
                return self._vuelta()
            self._entra(self.sala_de(self.pos(self.E['yo'])))
        if r.get('pelea'):
            return self.empieza_pelea(r['pelea'])
        self.emite(dict(t='nota'))
        if r.get('comenta'):
            q, de = r['comenta']
            self.pide_cuento('comenta', quien=q if q != self.E['yo'] else next(j for j in GRUPO if j != q), de=de)

    # ==================================================================== hablar
    def quien_escucha(self):
        """Con quién se puede hablar ahora, además de los compañeros: alguien a la vista y no muy lejos."""
        ve, p = self._mira()[0], self.pos(self.E['yo'])
        g = [i for i, f in self.figs.items() if f.get('gente') and self.zona_de(i) == self.E['zona'] and self.pos(i) in ve and self.cerca(p, self.pos(i)) <= 9]
        return min(g, key=lambda i: self.cerca(p, self.pos(i))) if g and not self.P else None

    def _saluda(self, g):
        e = self.E['gente'][g]
        if not e['saludado']:
            e['saludado'] = 1
            self.cuenta_escrito(self.av.GENTE[g]['saluda'])

    def temas(self, g):
        """Lo que todavía se calla, y lo que ya ha soltado."""
        d, e = self.av.GENTE[g], self.E['gente'][g]
        return [s for s in d['calla'] if s['id'] not in e['dichos']], [s for s in d['calla'] if s['id'] in e['dichos']]

    def habla(self, texto, tema=None, tono='preguntar', a=None):
        """Lo que dice quien juega. Si toca algo que el otro se calla, se tira; si no, contesta y ya."""
        g = None if a in GRUPO else self.quien_escucha()
        if not g:
            return self.pide_cuento('habla', con=None, texto=texto, quien=a)
        self.E['habla'] = g
        self.E['gente'][g]['saludado'] = 1
        s = next((s for s in self.temas(g)[0] if s['id'] == tema), None)
        if not s:
            return self.pide_cuento('habla', con=g, texto=texto)
        d, e = self.av.GENTE[g], self.E['gente'][g]
        hab = {'mentir': u'Engano', 'asustar': u'Intimidacion'}.get(tono, u'Persuasion')
        pruebas = [v for v in s.get('ventaja', ()) if self.vale(v)]
        dif = 'dificil' if tono in ('mentir', 'asustar') and d.get('fantasma') else s['dificultad']
        # se le da mejor a uno que a otro, pero la palabra es de quien la dice; con pruebas en la mano, más fácil
        if self.tirada(self.E['yo'], hab, dif, ventaja=1 if pruebas else 0, por=u'sabéis algo que no os ha contado')['pasa']:
            e['dichos'].append(s['id'])
            self.cuenta_escrito(s['bien'])
            for b in s.get('pon', ['p:' + s['id']]):
                self.pon_bandera(b)
            self.emite(dict(t='nota'))
            self.pide_cuento('comenta', quien=next(j for j in ('durn', 'kara', 'sombra', 'elio') if j != self.E['yo']), de=u'lo que acaba de contar %s' % self.nom(g) if g in self.figs else u'lo que acaban de oír')
            return None
        e['cerrado'] += 1
        if d.get('paciencia') and e['cerrado'] >= d['paciencia']:
            self.cuenta_escrito(d['pierde'])
            return self.empieza_pelea(d['pelea'])
        self.cuenta_escrito(d['niega'])
        return self.emite(dict(t='nota'))

    # ==================================================================== lo que se escribe
    def escribe(self, modo, texto):
        """Apunta lo que ha escrito quien juega. Devuelve lo que hay que preguntarle al árbitro, o None."""
        texto = re.sub(r'\s+', ' ', texto or '').strip()[:600]
        if not texto:
            raise NoSePuede(u'No has escrito nada.')
        yo = self.E['yo']
        if modo == 'pienso':
            self.linea(dict(q=yo, p=texto))
            return None
        if modo == 'master':
            self.linea(dict(q=yo, x=texto))
            self.pide_cuento('pregunta', texto=texto)
            return None
        if modo == 'digo':
            self.linea(dict(q=yo, d=texto))
            if self.P:
                r, n = self.av.RITO, self.P
                if n['id'] == r['pelea'] and self.vale(r['pide']) and not n['dicho'] and self.me_toca() and re.search(u'tob[ií]as|arce', texto, re.I):
                    return dict(tipo='directo', orden=dict(que='pelea', id='rito:nombre'))
                self.hecho(u'%s grita: «%s».' % (self.nom(yo), texto))
                return None
            g = self.quien_escucha()
            if g and self.temas(g)[0] and not self._a_un_companero(texto):
                d = self.av.GENTE[g]
                s = next((s for s in self.temas(g)[0] if texto.strip(u'—«» ') in (s['pregunta'], s.get('o'))), None)
                if s:
                    return dict(tipo='directo', orden=dict(que='habla', texto=texto, tema=s['id'], tono='preguntar'))
                return dict(tipo='habla', texto=texto, con=g, quien=self.nom(g), es=d['es'], temas=dict((s['id'], s['tema']) for s in self.temas(g)[0]))
            return dict(tipo='directo', orden=dict(que='habla', texto=texto, a=self._a_un_companero(texto)))
        self.linea(dict(q=yo, h=texto))
        if self.P:
            if not self.me_toca():
                raise NoSePuede(u'Espera a que te toque.')
            return dict(tipo='pelea', texto=texto, opciones=[(o['id'], o['t'], o['ayuda']) for o in self.opciones(yo) if o['si'] and o['blanco'] != 'casilla'],
                        blancos=[(e, self.el(e)) for e in self.rivales(yo)] + [(j, self.nom(j)) for j in GRUPO if j in self.figs])
        cosas = [(a['id'], a['t'] + u' (%s)' % minuscula(c['n']) if minuscula(c['n'])[3:] not in a['t'].lower() else a['t']) for c in self._a_la_vista() for a, _ in self.acciones_de(c)]
        return dict(tipo='hago', texto=texto, cosas=cosas, sitios=[(u'ir:%d' % k, t) for k, t in self._caminos()], sala=self.sala_de(self.pos(yo)))

    def _a_un_companero(self, texto):
        return next((i for i in GRUPO if i != self.E['yo'] and re.match(r'\W*%s\b' % self.nom(i), texto, re.I)), None)

    def _a_la_vista(self):
        sabe = self._mira()[1]
        return [c for c in self.av.COSAS[self.E['zona']] if c.get('n') and self.vale(c.get('si')) and any(q in sabe for q in self._casillas_de(c['id']))]

    def _caminos(self):
        return [(k, t) for k, (si, z, t, q) in enumerate(self.av.CAMINO) if z == self.E['zona'] and self.vale(si)]

    def resuelve(self, pide, f):
        """Lo que ha decidido el árbitro sobre algo escrito, ya hecho. Si no hay árbitro, `f` es None."""
        f, yo, texto = f or {}, self.E['yo'], pide['texto']
        if pide['tipo'] == 'habla':
            return self.habla(texto, f.get('tema') if f.get('tema') in pide['temas'] else None, f.get('tono') or 'preguntar')
        quien = f.get('quien') if f.get('quien') in GRUPO else yo
        if pide['tipo'] == 'pelea':
            if not self.me_toca():
                raise NoSePuede(u'Ya no es tu turno.')
            if f.get('que') in [o[0] for o in pide['opciones']]:
                return self._o_pelea(dict(id=f['que'], blanco=f.get('blanco')))
            self.improvisa(yo, texto, f.get('efecto') if f.get('efecto') in self.EFECTOS else 'nada', f.get('blanco') if f.get('blanco') in self.figs else None,
                           self._habilidad(f.get('tirada')) or u'Atletismo', self._dificultad(f))
            return self._tras_mi_jugada()
        que = f.get('que') or ''
        if que in self._acc:
            return self._accion(que, quien if f.get('quien') in GRUPO else None)
        if que.startswith('ir:') and que[3:].isdigit():
            return self._camina_a(int(que[3:]))
        if f.get('dificultad') == 'imposible':
            return self.pide_cuento('hago', texto=texto, quien=quien, sale='imposible')
        h = self._habilidad(f.get('tirada'))
        if not h:
            return self.pide_cuento('hago', texto=texto, quien=quien, sale='sin tirar')
        t = self.tirada(quien, h, self._dificultad(f))
        return self.pide_cuento('hago', texto=texto, quien=quien, sale='bien' if t['pasa'] else 'mal', con=con_tilde(h).lower(), por_poco=int(abs(t['margen']) <= 2))

    @staticmethod
    def _dificultad(f):
        return f.get('dificultad') if f.get('dificultad') in ('facil', 'normal', 'dificil') else 'normal'

    @staticmethod
    def _habilidad(h):
        from ficha import POR_HABILIDAD
        limpio = lambda t: re.sub(u'[^a-z]', '', (t or '').lower().translate(dict(zip(map(ord, u'áéíóúñ'), u'aeioun'))))
        return next((k for k in POR_HABILIDAD if limpio(k) == limpio(h)), None)

    def _camina_a(self, k):
        si, z, t, q = self.av.CAMINO[k]
        sabe, yo = self._mira()[1], self.pos(self.E['yo'])
        if q in sabe:
            return self._camina(q)
        # todavía no se ve: se va hacia allí hasta donde se conoce
        r = self.ruta(yo, q)
        if not r:
            raise NoSePuede(u'No hay por dónde llegar.')
        return self._sigue_ruta(r)

    # ==================================================================== órdenes
    def haz(self, o):
        """La única puerta. Hace una orden y guarda. Si no se puede, lo dice y no cambia nada."""
        que = o.get('que')
        f = getattr(self, '_o_%s' % que, None) if isinstance(que, str) and re.match('^[a-z]+$', que) else None
        if f is None:
            raise NoSePuede(u'No entiendo eso.')
        if self.E['fase'] == 'fin' and que not in ('elige', 'sigue'):
            raise NoSePuede(u'La aventura ya ha acabado.')
        self.E['orden'] += 1
        try:
            f(o)
        except NoSePuede:
            self.E['orden'] -= 1
            raise
        self._visto = None if self._visto is None else self._visto
        self.emite(dict(t='listo'))
        self.guarda()
        if self.E['orden'] % 4 == 0 and not self.P:
            self.apunta(u'Sobre la marcha')

    def _casilla(self, o):
        try:
            return int(o['x']), int(o['y'])
        except (KeyError, TypeError, ValueError):
            raise NoSePuede(u'No sé a dónde.')

    def _o_ve(self, o):
        q = self._casilla(o)
        if not self.P:
            return self._camina(q)
        if not self.me_toca():
            raise NoSePuede(u'Espera a que te toque.')
        self.anda(self.E['yo'], q)
        self._tras_mi_jugada()

    def _o_accion(self, o):
        if self.P:
            raise NoSePuede(u'Ahora no: hay pelea.')
        self._accion(o.get('id'), o.get('quien'))

    def _o_camino(self, o):
        if self.P or o.get('k') not in [k for k, _ in self._caminos()]:
            raise NoSePuede(u'Por ahí no se puede ahora.')
        self._camina_a(o['k'])

    def _o_pelea(self, o):
        if not self.me_toca():
            raise NoSePuede(u'Espera a que te toque.')
        b = o.get('blanco')
        b = tuple(b) if isinstance(b, list) else b
        self.usa(self.E['yo'], o.get('id'), b, junto=o.get('junto'))
        self._tras_mi_jugada()

    def _o_acaba(self, o):
        if not self.me_toca():
            raise NoSePuede(u'No es tu turno.')
        self._cierra(self.E['yo'])
        self._sigue()

    def _tras_mi_jugada(self):
        """¿Le queda algo que hacer? Si no, el turno pasa solo: un clic menos."""
        if self._acaba():
            return
        yo = self.E['yo']
        if self.en_pie(yo) and self.turno_de() == yo:
            T = self.P['turno']
            queda = [o for o in self.opciones(yo) if o['si']]
            if T['accion'] or T['mov'] and self.rivales(yo) or [o for o in queda if o['coste'] in ('adicional', 'gratis')]:
                self.emite(dict(t='sigue'))
                return
            self._cierra(yo)
        self._sigue()

    def _o_hablar(self, o):
        g = o.get('con')
        if g not in self.figs or not self.figs[g].get('gente') or self.P:
            raise NoSePuede(u'Ahora no.')
        if self.pos(g) not in self._mira()[0]:
            raise NoSePuede(u'No está a la vista.')
        if self._acerca([self.pos(g)], d=2):
            self._saluda(g)
            self.E['habla'] = g

    def _o_habla(self, o):
        self.habla(o.get('texto') or u'', o.get('tema'), o.get('tono') or 'preguntar', o.get('a'))

    def _o_usa(self, o):
        """Fuera de la pelea: una poción, o que Durn cure."""
        if self.P:
            raise NoSePuede(u'En la pelea, desde los botones de tu turno.')
        en, con = o.get('en'), o.get('id')
        if en not in GRUPO:
            raise NoSePuede(u'¿A quién?')
        n = self.nom(en)
        f = self.p.ficha(n)
        if f.pg >= f.pg_max:
            raise NoSePuede(u'%s está entero.' % n if not HEROES[en]['ella'] else u'%s está entera.' % n)
        if con == 'pocion':
            self.gasta(POCION)
            t, que = self.p.dados.tira('2d4', motivo=u'poción')['total'] + 2, u'%s bebe una poción' % n
        elif con == 'cura':
            if not self.p.magia.libres(u'Durn').get(1):
                raise NoSePuede(u'A Durn no le quedan conjuros para curar.')
            self.p.magia.gasta(u'Durn', 1)
            t, que = self.p.dados.tira('2d8', motivo=u'curar')['total'] + 6, (u'Durn le pone las manos encima a %s' % n if en != 'durn' else u'Durn se cura solo, refunfuñando')
        else:
            raise NoSePuede(u'Eso no cura.')
        antes, f.pg = f.pg, min(f.pg_max, f.pg + t)
        self.linea(dict(t=que, d=u'Recupera %d' % (f.pg - antes), q=en, bien=1, det=u'Tiene %d de %d.' % (f.pg, f.pg_max)))
        self.emite(dict(t='cura', id=en, n=f.pg - antes))

    def puede_descansar(self):
        s = self.sala_de(self.pos(self.E['yo']))
        return not self.P and self.E['fase'] == 'explora' and s and (self.av.SALAS[s].get('segura') or self.E['zona'] == self.av.EMPIEZA['zona']) and not (
            s == 'capilla' and 'sotana' in self.figs)

    def _o_descansa(self, o):
        """Un descanso corto: una hora. El primero sale gratis; los demás, una campanada."""
        if not self.puede_descansar():
            raise NoSePuede(u'Aquí no se puede descansar. En la capilla, o arriba.')
        self.E['descansos'] += 1
        self.cuenta_escrito(self.av.DESCANSO['primero' if self.E['descansos'] == 1 else 'otro'])
        partes = []
        for i in GRUPO:
            f, r = self.p.ficha(self.nom(i)), self.E['recursos'][i]
            antes = f.pg
            while r['dados'] > 0 and f.pg <= f.pg_max - HEROES[i]['dado_golpe'] // 2 - f.mod('con'):
                r['dados'] -= 1
                f.pg = min(f.pg_max, f.pg + self.p.dados.tira('1d%d' % HEROES[i]['dado_golpe'], motivo=u'descanso')['total'] + f.mod('con'))
            if f.pg > antes:
                partes.append(u'%s %d' % (self.nom(i), f.pg - antes))
            self._repon(i)
        self.linea(dict(t=u'Descansáis una hora', d=u'Recuperáis fuerzas' if partes else u'Estabais enteros', q=self.E['yo'], bien=1,
                        det=(u'Recuperan vida: %s.' % lista(partes)) if partes else u'Nadie necesitaba más.'))
        if self.E['descansos'] > 1:
            self.campanada(1)
        self.emite(dict(t='descanso'))
        self.apunta(u'Después de descansar', clave=1)

    def _repon(self, i, entero=False):
        """Lo que vuelve al descansar. `entero` es una noche."""
        r, h, n = self.E['recursos'][i], HEROES[i]['recursos'], self.nom(i)
        nivel = self.p.ficha(n).nivel
        for k in h:
            if k != 'arcana':
                r[k] = h[k] if entero or k == 'subita' else min(h[k], r[k] + 1)
        if entero:
            r['dados'] = nivel
            r.update((k, v) for k, v in h.items())
            self.p.magia.descanso_largo(n)
            if HEROES[i].get('armadura_de_mago'):
                self.p.magia.gasta(n, 1)
        elif r.get('arcana'):
            quedan = (nivel + 1) // 2
            for k in (2, 1, 1):
                if quedan >= k and self.p.magia.usados.get(n, {}).get(k):
                    self.p.magia.recupera(n, k)
                    quedan -= k
                    r['arcana'] = 0

    # ==================================================================== el final
    def _vuelta(self):
        """De vuelta con Bruna. Falta decidir qué se le cuenta."""
        self.E['fase'] = 'vuelta'
        self.cuenta_escrito(self.av.VUELTA['texto'])
        self.emite(dict(t='vuelta_a_casa'))
        self.apunta(u'De vuelta', clave=1)

    def _elecciones(self):
        return dict((k, t if self.vale(si) else no) for k, t, si, no in self.av.VUELTA['elige'])

    def _o_elige(self, o):
        elige = self._elecciones()
        if self.E['fase'] != 'vuelta' or o.get('id') not in elige:
            raise NoSePuede(u'Ahora no.')
        como = next(k for k in ('por_el_rito', 'por_la_fuerza') if self.E['si'].get(k))
        d = self.av.FINALES[(como, o['id'])]
        self.linea(dict(q=self.E['yo'], h=elige[o['id']] + u'.'))
        self.E['oro'] += self.av.VUELTA['oro']
        for t in d['texto']:
            self.cuenta_escrito(t)
        subidas = []
        for i in GRUPO:
            f = self.p.ficha(self.nom(i))
            c = sube(f, i)
            self.p.condiciones.quita(self.nom(i), 'Exhaustion')
            if i in ('durn', 'elio'):
                self.p.magia.pon_nivel(self.nom(i), f.nivel)
            self._repon(i, entero=True)
            subidas.append(dict(id=i, n=self.nom(i), nivel=c['nivel'], pg=c['pg'], que=u'%s %d' % (caracteristica(c['clave']), c['valor'])))
        self.E['fase'] = 'fin'
        self.E['final'] = dict(id=como + '/' + o['id'], nombre=d['nombre'], suben=subidas, oro=self.E['oro'], ordenes=self.E['orden'], caidas=self.E.get('caidas', 0),
                               pistas=len([b for b in self.av.PISTAS if self.E['si'].get(b)]), de=len(self.av.PISTAS))
        self.pide_cuento('despedida', final=d['nombre'], como=como, que=o['id'])
        self.emite(dict(t='fin'))
        self.apunta(u'El final', clave=1)

    # ==================================================================== lo que ve cada uno
    def sugiere(self):
        """Hasta cuatro cosas que se pueden hacer ya. Nadie se queda delante de un cuadro vacío."""
        if self.E['fase'] == 'vuelta':
            return [dict(t=t, o=dict(que='elige', id=k), fuerte=1) for k, t in self._elecciones().items()]
        if self.P or self.E['fase'] != 'explora':
            return []
        r, sabe, g = [], self._mira()[1], self.quien_escucha()
        if g and self.cerca(self.pos(self.E['yo']), self.pos(g)) <= 6:
            d, quedan = self.av.GENTE[g], self.temas(g)[0]
            dichas = [l.get('d') for l in self.E['relato'][-60:]]
            for s in quedan:
                t = s['pregunta'] if self.vale(s.get('si')) else s.get('o')
                if t and t not in dichas:
                    r.append(dict(t=u'—' + t, o=dict(que='texto', modo='digo', texto=t)))
            r += [dict(t=t, o=dict(que='texto', modo='digo', texto=t.strip(u'—'))) for t in d['suelta'] if t.strip(u'—') not in dichas][:max(0, 2 - len(r))]
        for si, z, ident, t in self.av.RUMBO:
            a, c, _ = self._acc[ident]
            if z == self.E['zona'] and self.vale(si) and any(q in sabe for q in self._casillas_de(c['id'])) and ident in [x['id'] for x, _q in self.acciones_de(c)]:
                r.append(dict(t=t, o=dict(que='accion', id=ident), fuerte=a.get('fuerte', 0)))
        r += [dict(t=t, o=dict(que='camino', k=k)) for k, t in self._caminos()]
        # lo que lleva la historia adelante va al final y siempre está; delante, lo que se puede mirar o preguntar antes
        fuerte, r = [x for x in r if x.get('fuerte')][:2], [x for x in r if not x.get('fuerte')]
        n, sigue = 4 - len(fuerte), [x for x in r if x['o']['que'] == 'camino'][:1]
        if sigue and sigue[0] not in r[:n]:                          # siempre hay a mano un sitio al que seguir
            r = r[:n - 1] + sigue
        return r[:n] + fuerte

    def carta(self, i, master=False):
        h, n = HEROES[i], self.nom(i)
        f, r = self.p.ficha(n), self.p.resumen_efectivo(n)
        hab = sorted(((con_tilde(k), v) for k, v in r['habilidades'].items() if k in f.competente_en), key=lambda x: -x[1])
        lib = self.p.magia.libres(n) if h.get('conjuros') else {}
        tot = self.p.magia.huecos(n) if h.get('conjuros') else {}
        return dict(id=i, n=n, f=h['figura'], armas=self._armas(n), oficio=h['oficio'], edad=h['edad'], nivel=f.nivel, ca=int(r['ca']), pg=f.pg, max=f.pg_max, color=h['color'], ella=h['ella'],
                    dice=h['dice'], juega=h['juega'], sabe=[u'%s %+d' % x for x in hab[:4]], estados=self.estados(i),
                    lleva=[(di(o['nombre']) if o['nombre'] in ('Longsword',) or di(o['nombre']) != o['nombre'] else o['nombre']) + (u' ×%d' % o['cantidad'] if o['cantidad'] > 1 else u'')
                           for o in self.p.mochila(n).objetos],
                    conjuros=[dict(n=di(c), nivel=self._nivel(c)) for c in h.get('conjuros', ())], huecos=[[k, lib.get(k, 0), tot[k]] for k in sorted(tot)])

    def _armas(self, n):
        """Con qué pega y cuánto quita, dicho sin fórmulas."""
        r = []
        for a in self.p.ataques_de_heroe(n):
            if a['id']:
                d, f = [(int(x or 1), int(y)) for x, y in re.findall(r'(\d*)d(\d+)', a['dano'])], sum(int(x) for x in re.findall(r'[+-]\d+(?!d)', a['dano']))
                r.append(dict(n=di(a['id'], 'armas'), d=u'de %d a %d' % (max(1, sum(x for x, _ in d) + f), sum(x * y for x, y in d) + f)))
        return r

    def vista(self, para='jugador'):
        """Lo que le llega a uno. Al jugador, solo lo que el grupo ha visto. Es la única puerta hacia fuera."""
        todo, E = para == 'master', self.E
        ve, sabe = self._mira()
        z, zd = self._z(), self.av.ZONAS[E['zona']]
        cel = {}
        for y in range(z['alto']):
            for x in range(z['ancho']):
                if todo or (x, y) in sabe:
                    c = self._codigo(x, y, z)
                    cel['%d,%d' % (x, y)] = ('s' if todo else '#') if c == 10 else DE_LETRA.get(c, ',' if c == 0 and any(a <= x <= m and b <= y <= n for a, b, m, n in zd.get('tierra', ())) else '.')
        en = lambda x, y: todo or (int(round(x)), int(round(y))) in sabe
        cosas, sala = {}, self.sala_de(self.pos(E['yo']))
        for k, c in enumerate(self.av.COSAS[E['zona']]):
            if not (en(c['x'], c['y']) or any(tuple(o) in sabe for o in c.get('o', ()))) or not self.vale(c.get('si')) and not (todo and c.get('n')):
                continue
            d = dict(t=c['t'], x=c['x'], y=c['y'], a=c['a'])
            if c.get('o'):
                d['o'] = [list(o) for o in c['o']]
            if c.get('solo2d'):
                d['solo2d'] = 1
            if c.get('abierto') == 1 or isinstance(c.get('abierto'), str) and E['si'].get(c['abierto']):
                d['abierto'] = 1
            if c.get('encima') and self.vale(c.get('encima_si')):
                d['encima'] = c['encima']
            if c.get('n'):
                d['n'], d['id'] = c['n'], c['id']
                if not self.P:
                    d['acc'] = [dict(id=a['id'], t=a['t'], fuerte=a.get('fuerte', 0), **(dict(
                        hab=con_tilde(a['tira'][0]), dif=DIFICIL[a['tira'][1]], quien=[[i, self.bono(i, a['tira'][0])] for i in q]) if a.get('tira') else {}))
                        for a, q in self.acciones_de(c)]
            cosas['c%d' % k] = d
        for k, r in enumerate(E['restos']):
            if r['zona'] == E['zona'] and en(r['x'], r['y']):
                cosas['r%d' % k] = dict((q, r[q]) for q in ('t', 'x', 'y', 'a'))
        figs = {}
        for i, f in self.figs.items():
            if self.zona_de(i) != E['zona'] or not (todo or self.pos(i) in ve):
                continue
            x, y = self.pos(i)
            d = dict(n=self.dice(i)[0], f=f['figura'], x=x, y=y, mira=f['mira'], estados=self.estados(i))
            for k in ('mal', 'gente', 'fantasma', 'jefe', 'color', 'ella'):
                if f.get(k):
                    d[k] = f[k]
            if f.get('escala', 1) != 1:
                d['escala'] = f['escala']
            if i in HEROES:
                fi = self.p.ficha(self.nom(i))
                d.update(pg=fi.pg, max=fi.pg_max, yo=int(i == E['yo']), caido=int(fi.pg <= 0))
            elif f.get('mal') and self.co:
                c = self.c(i)
                d['vida'] = 0 if c.pg <= 0 else 1 if c.pg <= c.ficha.pg_max * .34 else 2 if c.pg <= c.ficha.pg_max * .67 else 3
                if todo:
                    d.update(pg=c.pg, max=c.ficha.pg_max, ca=c.ca())
            figs[i] = d
        v = dict(titulo=self.av.TITULO, yo=E['yo'], modo=E['modo'], fase=E['fase'], zona=E['zona'], suelo=zd['suelo'], ancho=z['ancho'], alto=z['alto'], celdas=cel,
                 ve=sorted('%d,%d' % q for q in (set((x, y) for y in range(z['alto']) for x in range(z['ancho'])) if todo else ve)), figs=figs, cosas=cosas,
                 luces=dict((str(k), list(l)) for k, l in enumerate(zd['luces']) if en(l[0], l[1])),
                 sitios=dict((s, dict(n=d.get('corto', d['nombre']), r=list(d['rotulo']))) for s, d in self.av.SALAS.items() if d['zona'] == E['zona'] and (todo or E['si'].get('visto:sala:' + s))),
                 sala=self.av.SALAS[sala]['nombre'] if sala else u'', cartas=dict((i, self.carta(i)) for i in GRUPO), oro=E['oro'], campanadas=E['campanadas'],
                 bolsa=self._bolsa(), pistas=[t for b, t in self.av.PISTAS.items() if E['si'].get(b)], sugiere=self.sugiere(), descansar=int(bool(self.puede_descansar())),
                 curar=dict(pociones=self.tiene(POCION), durn=self.p.magia.libres(u'Durn').get(1, 0)), habla=self.quien_escucha() or u'', final=E.get('final'), turno=None, opciones=[], alcance=[])
        if self.P and 0 <= self.P['indice'] < len(self.P['orden']):
            P, i = self.P, self.turno_de()
            mio = self.me_toca()
            orden = [dict(id=j, f=self.figs[j]['figura'] if j in self.figs else '', n=self.dice(j)[0] if j in self.figs else u'', color=self.figs.get(j, {}).get('color'),
                          mal=int(bool(self.figs.get(j, {}).get('mal'))), caido=int(not self.en_pie(j))) for j in P['orden'] if j in self.figs and (todo or j in figs or j in GRUPO)]
            v['turno'] = dict(ronda=P['ronda'], de=i if todo or i in figs or i in GRUPO else '', mio=int(mio), orden=orden, nombre=self.av.PELEAS[P['id']]['nombre'], toques=P['toques'] if P['dicho'] else None)
            if mio:
                T = P['turno']
                v['turno'].update(mov=T['mov'], accion=T['accion'], adicional=T['adicional'])
                v['opciones'] = self.opciones(i)
                al, yo = self.alcance(i), self.pos(i)
                for q, (n, de) in al.items():
                    if q != yo:
                        cam = self.camino(al, q)
                        v['alcance'].append([q[0], q[1], n, int(any(self.quien_pega_al_irse(i, a, b) for a, b in zip(cam, cam[1:])))])
        if todo:
            v['master'] = self._secretos()
        return v

    def _bolsa(self):
        r = {}
        for i in GRUPO:
            for o in self.p.mochila(self.nom(i)).objetos:
                if o['nombre'] not in ([a for a, _ in HEROES[i]['lleva']] + [HEROES[i]['mano'], HEROES[i]['armadura'], 'Shield'] + [c[0] for c in HEROES[i]['cosas']]):
                    r[o['nombre']] = r.get(o['nombre'], 0) + o['cantidad']
        return [dict(n=n, k=k) for n, k in r.items()]

    def _secretos(self):
        """Lo que solo ve el máster: lo que falta por descubrir y lo que se callan."""
        cosas = [dict(n=c['n'], x=c['x'], y=c['y'], que=[dict(t=a['t'], dif=DIFICIL[a['tira'][1]] if a.get('tira') else u'', bien=a['bien']['texto'], mal=(a.get('mal') or {}).get('texto', u''))
                                                         for a in c['acc'] if not self.E['si'].get('visto:' + a['id'])]) for c in self.av.COSAS[self.E['zona']] if c.get('acc')]
        return dict(cosas=[c for c in cosas if c['que']], gente=[dict(n=d['nombre'], es=d['es'], calla=[s['t'] for s in self.temas(g)[0]]) for g, d in self.av.GENTE.items() if g in self.figs],
                    peleas=[dict(n=p['nombre'], quien=[self.av.MALOS[m[0]]['nombre'] for m in p['malos']]) for pid, p in self.av.PELEAS.items() if not self.E['si'].get('ganada:' + pid)],
                    pistas=[t for b, t in self.av.PISTAS.items() if not self.E['si'].get(b)])

    # ==================================================================== avisar
    def oye(self, para, f):
        """Alguien que mira la mesa. Recibe cada cosa que pasa y, con ella, lo que cambia en lo que ve."""
        o = dict(para=para, f=f, ultima=None)
        self.oyentes.append(o)
        return o

    def deja_de_oir(self, o):
        if o in self.oyentes:
            self.oyentes.remove(o)

    def foto(self, o):
        """Todo de golpe, para quien acaba de llegar."""
        o['ultima'] = self.vista(o['para'])
        return dict(vista=o['ultima'], relato=self.E['relato'][-400:], i=self.nev)

    def emite(self, ev, estado=True):
        self.nev += 1
        vistas = {}
        for o in list(self.oyentes):
            e = dict(self._filtra(ev, o['para']) or {}, i=self.nev)
            if estado and o['ultima'] is not None:
                p = o['para']
                if p not in vistas:
                    vistas[p] = self.vista(p)
                d = diferencia(o['ultima'], vistas[p])
                o['ultima'] = vistas[p]
                if d:
                    e['e'] = d
            elif estado and ev.get('t') == 'vuelta':
                e.update(self.foto(o))
            if len(e) > 1:
                o['f'](e)

    def _filtra(self, ev, para):
        """Quita de un aviso lo que el jugador no puede ver: un enemigo que anda a oscuras no avisa."""
        if para == 'master' or ev.get('t') != 'mueve':
            return ev
        ve, van = self._mira()[0], []
        for m in ev['mueve']:
            if m['id'] in GRUPO:
                van.append(m)
                continue
            cam = [q for q in m['camino'] if tuple(q) in ve]
            if cam:
                van.append(dict(m, camino=cam))
        return dict(ev, mueve=van) if van else None

    # ==================================================================== para el máster
    def transcrito(self, desde=0, hasta=None, tope=46):
        """El relato en texto corrido, para el modelo: sin números y sin lo que no viene a cuento."""
        ls = [l for l in self.E['relato'] if l['n_'] > desde and (hasta is None or l['n_'] <= hasta)]
        # el principio se mueve de veinte en veinte: así lo ya leído por el modelo se aprovecha
        ini = max(0, (len(ls) - tope + 19) // 20 * 20) if len(ls) > tope else 0
        r = []
        for l in ls[ini:]:
            q = self.nom(l['q']) if l.get('q') in self.figs else l.get('q', u'')
            if l.get('m'):
                r.append(l['m'])
            elif l.get('d') and not l.get('t'):
                r.append(u'%s: —%s' % (q, l['d']))
            elif l.get('h'):
                r.append(u'(%s: %s)' % (q, l['h']))
            elif l.get('p'):
                r.append(u'(%s piensa: %s Nadie lo oye.)' % (q, l['p']))
        return u'\n'.join(r)


def diferencia(a, b):
    """Lo que hay que cambiar en `a` para tener `b`. Los diccionarios de un nivel, por claves: None es quitar."""
    d = {}
    for k, v in b.items():
        x = a.get(k)
        if x == v:
            continue
        if isinstance(v, dict) and isinstance(x, dict) and k in ('celdas', 'figs', 'cosas', 'luces', 'sitios', 'cartas'):
            c = dict((q, w) for q, w in v.items() if x.get(q) != w)
            c.update((q, None) for q in x if q not in v)
            d[k] = c
        else:
            d[k] = v
    return d


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--juega' in sys.argv:
        from piloto import partida_sola
        partida_sola(int(sys.argv[sys.argv.index('--juega') + 1]) if len(sys.argv) > 2 else 1, contar=print)
    else:
        print(__doc__)
