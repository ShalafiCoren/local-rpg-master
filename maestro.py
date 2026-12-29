# -*- coding: utf-8 -*-
"""El máster: lo que se le pide al modelo y cómo se limpia lo que contesta.

DOS OFICIOS, DOS LLAMADAS. El ÁRBITRO lee lo que ha escrito quien juega y elige de una lista cerrada: a
qué se refiere, si hay que tirar y con qué. No cuenta nada. El NARRADOR recibe lo que YA ha pasado,
con los dados resueltos, y lo cuenta. Ninguno de los dos toca un número: el que narra no los ve.

EL NARRADOR NO SABE LOS SECRETOS. Si Bruna se calla algo, al modelo se le dice que se calla algo y
de qué tema, no el qué. Lo que no sabe no se le puede escapar.

Escribe en un hilo aparte y en flujo. La mesa no lo espera: quien juega puede seguir mientras cuenta.

    python maestro.py --prueba
"""

import json
import os
import re
import sys
import threading
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from castellano import habilidad as con_tilde, lista    # noqa: E402
from ficha import POR_HABILIDAD                        # noqa: E402
from heroes import GRUPO, HEROES                       # noqa: E402
from motor import SinMotor                             # noqa: E402

SISTEMA = u"""Eres el máster de una partida de rol de fantasía clásica. Cuentas lo que les pasa a cuatro aventureros, en español de España.

Cómo cuentas:
- En presente, con frases cortas y palabras corrientes. Un detalle que se huela, se oiga o se toque, y a otra cosa.
- Hablas de tú a quien juega, que lleva a {yo}. Lo que {yo} dice, piensa y decide es cosa de quien juega: nunca lo escribas.
- No repites lo que ya está contado ni vuelves a describir el sitio.
- Acabas en algo concreto. No preguntas qué hace.

Lo que no puedes hacer:
- Los dados, las heridas, los objetos, las puertas y quién cae los decide el juego, y te llegan en HECHOS. Los cuentas tal como son, sin añadir otros y sin decir números.
- No inventas objetos, salidas, enemigos, gente ni pistas que no estén escritos. Si algo no se sabe, queda en duda.

Los cuatro:
{grupo}

Cuando habla alguien, va en su propia línea y empieza por su nombre, así:
Durn: —Lo que dice.

La aventura: {sinopsis}"""

ARBITRO = {
    'hago': u"""Eres el árbitro de una partida de rol. No cuentas nada: lees lo que intenta un personaje y contestas un JSON.
- que: a cuál de las COSAS de la lista se refiere. «otra» si no es ninguna de ellas.
- quien: quién lo hace. Si no lo dice, {yo_id}.
- tirada: la habilidad que hace falta si puede salir mal y eso importa. «ninguna» si cualquiera lo haría sin riesgo, si solo espera o si solo mira por encima.
- dificultad: facil, normal o dificil. «imposible» si usa algo que no tienen, si no puede pasar en este sitio o si da por hecho que ya le ha salido.""",
    'habla': u"""Eres el árbitro de una partida de rol. No cuentas nada: lees lo que un personaje le dice a otro y contestas un JSON.
- tema: de cuál de los TEMAS está hablando o por cuál pregunta. «ninguno» si no es ninguno.
- tono: cómo lo dice.""",
    'pelea': u"""Eres el árbitro de una partida de rol, en mitad de una pelea. No cuentas nada: lees lo que intenta un personaje y contestas un JSON.
- que: cuál de las OPCIONES es, si es una de ellas. «otra» si es una ocurrencia distinta.
- blanco: a quién se lo hace. «nadie» si a nadie.
- efecto: qué busca conseguir si es una ocurrencia.
- tirada: la habilidad que hace falta.
- dificultad: facil, normal o dificil."""}

COMO_SALE = {
    'sin tirar': u'Lo hace sin más. No encuentra nada nuevo y no cambia nada importante.',
    'bien': u'LO CONSIGUE.',
    'mal': u'NO LO CONSIGUE. Nadie se hace daño y nada cambia de sitio, pero se nota: un ruido, un tropiezo, un mal rato.',
    'imposible': u'ESO NO PUEDE PASAR: no existe aquí, no lo tienen o no tiene sentido. Una frase seca, con algo de humor, y todo sigue como estaba.'}


def limpia(t):
    """Fuera las marcas y las rarezas que a veces pone un modelo."""
    t = re.sub(u'[*_#`~]+|[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]', '', t)
    return re.sub(r'[ \t]+', ' ', t.replace(u'“', u'«').replace(u'”', u'»').replace(u' - ', u' — '))


class Lineas(object):
    """Parte en líneas lo que llega a trozos y sabe quién habla en cada una.

    `mete()` devuelve lo que ya se puede enseñar: ('abre', quién), ('va', texto), ('cierra', quién,
    entero). Al principio de cada línea espera a saber si empieza por un nombre; el resto sale al vuelo.
    """

    def __init__(self, voces, callar=()):
        self.voces, self.callar = voces, callar             # {nombre: id}, y los que no pueden hablar
        self.nombres = sorted(list(voces) + list(callar) + [u'Máster', u'Narrador', u'HECHOS'], key=len, reverse=True)
        self.buf, self.quien, self.linea, self.muda = u'', None, u'', False

    def mete(self, t):
        r = []
        for p in re.split('(\n)', limpia(t)):
            if p == '\n':
                r += self._cierra()
            elif p:
                r += self._trozo(p)
        return r

    def fin(self):
        r = self._decide(True) if self.quien is None and self.buf.strip() else []
        return r + self._cierra()

    def _trozo(self, p):
        self.buf += p
        if self.quien is None:
            return self._decide(False)
        t, self.buf = self.buf, u''
        if self.quien and not self.linea:                        # la raya con la que empieza a hablar la pone la página
            t = re.sub(u'^[\\s—–\\-«"]+', '', t)
        self.linea += t
        return [] if self.muda or not t else [('va', t)]

    def _decide(self, ya):
        b = self.buf.lstrip(u' -—–>')
        for n in self.nombres:
            m = re.match(re.escape(n) + r'\s*(?:\([^)]{0,30}\)\s*)?:\s*', b, re.I)
            if m:
                self.quien = self.voces.get(n, '')
                self.muda = n in self.callar or n == u'HECHOS'
                self.buf = u''
                resto = b[m.end():].lstrip(u' ') if n in (u'Máster', u'Narrador') else re.sub(u'^[\\s—–\\-«"]+', '', b[m.end():])
                return self._abre(resto)
        corto = len(b) < 34 and any((n + u':').lower().startswith(b.lower()[:len(n) + 1]) or re.match(re.escape(n) + r'\s*(?:\(|$)', b, re.I) for n in self.nombres)
        if not ya and (not b or corto):
            return []
        self.quien, self.buf = '', u''
        return self._abre(b if not self.linea else self.buf)

    def _abre(self, t):
        self.linea = t
        return [] if self.muda else [('abre', self.quien)] + ([('va', t)] if t else [])

    def _cierra(self):
        if self.quien is None:
            r = self._decide(True) if self.buf.strip() else []
            if self.quien is None:
                self.buf = u''
                return []
        else:
            r = []
        q, t, muda = self.quien, self.linea.strip(), self.muda
        self.quien, self.linea, self.buf, self.muda = None, u'', u'', False
        if muda:
            return []
        if q:
            t = re.sub(u'[»"\\s]+$', '', t) if t.count(u'»') > t.count(u'«') or t.endswith('"') else t
        return r + [('cierra', q, t)]


class Maestro(object):

    def __init__(self, mesa, motor, candado, apuntes=None):
        self.mesa, self.motor, self.candado, self.apuntes = mesa, motor, candado, apuntes
        self.vive, self.hay, self.k, self.haciendo, self.turno = True, threading.Event(), 0, None, 0
        self.hilo = threading.Thread(target=self._bucle, daemon=True)

    def empieza(self):
        self.hilo.start()

    def para(self):
        """Se acabó. Lo que faltaba por cerrar se escribe ya, para que quede en la partida. Se llama con el candado puesto."""
        self.vive = False
        for c in [self.haciendo] + self.mesa.cuentos:
            self._remata(c)
        self.hay.set()

    def _remata(self, c):
        """El texto que cierra una pelea, una sola vez y detrás de lo que se haya contado del último golpe."""
        if c and c.get('remata'):
            t, c['remata'] = c['remata'], u''
            self.mesa.cuenta_escrito(t)

    def despierta(self):
        self.hay.set()

    def ocupado(self):
        return bool(self.haciendo or self.mesa.cuentos)

    # ==================================================================== lo que se le cuenta al modelo
    def sistema(self):
        m = self.mesa
        yo = m.nom(m.E['yo'])
        g = u'\n'.join(u'- %s, %s de %d años. %s%s' % (h['nombre'], h['oficio'].lower(), h['edad'], h['es'], u' La lleva quien juega.' if i == m.E['yo'] and h['ella']
                                                      else u' Lo lleva quien juega.' if i == m.E['yo'] else u'') for i, h in HEROES.items())
        return SISTEMA.format(yo=yo, grupo=g, sinopsis=m.av.SINOPSIS)

    def _sitio(self, sala=None):
        m = self.mesa
        d = m.av.SALAS.get(sala or m.sala_de(m.pos(m.E['yo'])) or '')
        return d['breve'] if d else m.av.ZONAS[m.E['zona']]['nombre'] + u'.'

    def _pistas(self):
        return [t for b, t in self.mesa.av.PISTAS.items() if self.mesa.E['si'].get(b)]

    def _cosas(self):
        return [c['n'] for c in self.mesa._a_la_vista()]

    def encargo(self, c):
        """(mensajes, tope de palabras, quién puede hablar) de un cuento."""
        m, E = self.mesa, self.mesa.E
        yo = m.nom(E['yo'])
        voces = dict((m.nom(i), i) for i in GRUPO if i != E['yo'])
        p, tope = [], 190
        if c['tipo'] == 'hago':
            q = m.nom(c['quien'])
            h = COMO_SALE[c['sale']]
            if c['sale'] == 'bien':
                ojo = next((t for si, t in m.av.OJO.get(c.get('sala') or '', ()) if m.vale(si)), None)
                h += u' Y al hacerlo se da cuenta de esto: %s' % ojo if ojo else u' Sale limpio. No aparece ningún objeto ni ninguna pista nueva.'
            if c['sale'] == 'mal' and c.get('por_poco'):
                h += u' Ha faltado muy poco.'
            p = [u'%s HACE: %s' % (yo.upper(), c['texto']), u'HECHOS: %s%s' % (u'Lo intenta %s. ' % q if c['quien'] != E['yo'] else u'', h),
                 u'Cuenta lo que pasa en dos frases, tres como mucho.']
        elif c['tipo'] == 'habla' and c.get('con'):
            g, d, e = c['con'], m.av.GENTE[c['con']], E['gente'][c['con']]
            n = m.dice(g)[0]
            corto = re.sub('^(El|La) ', '', n)
            voces = {n: g, corto: g, corto[:1].upper() + corto[1:]: g}
            calla, dichos = m.temas(g)
            p = [u'HABLA CON: %s, %s. %s' % (n, d['oficio'], d['es']), u'LO QUE CUENTA SI SE LO PREGUNTAN:\n- ' + u'\n- '.join(d['sabe'] + [s['t'] for s in dichos])]
            if calla:
                p.append(u'SE CALLA ALGO sobre %s. Tú tampoco sabes qué es. Si sale, se le nota que no quiere hablar, y no suelta nada.' % u'; '.join(s['tema'] for s in calla))
            p += [u'%s DICE: «%s»' % (yo.upper(), c['texto']),
                  u'Contesta %s, en su línea: una o dos frases, como habla esa persona, y solo con lo que sabe. Antes puedes poner una frase con un gesto suyo, en otra línea.' % n]
            tope = 150
        elif c['tipo'] == 'habla':
            q = c.get('quien') or self._le_toca()
            p = [u'%s DICE A LOS SUYOS: «%s»' % (yo.upper(), c['texto']), u'LO QUE SABE EL GRUPO:\n- ' + (u'\n- '.join(self._pistas()) or u'Todavía nada.'),
                 u'Contesta %s, en su línea, a su manera: una o dos frases cortas. Solo sabe lo que ha pasado delante de los cuatro. Nadie más habla y no pasa nada más.' % m.nom(q)]
            voces, tope = {m.nom(q): q}, 110
        elif c['tipo'] == 'comenta':
            q = c['quien']
            p = [u'ACABA DE PASAR: %s.' % c['de'], u'Habla solo %s, en una línea que empieza por «%s: —». Una frase corta para los demás, con su carácter. Sin repetir lo que ya se ha dicho y sin inventar datos.' % (m.nom(q), m.nom(q))]
            voces, tope = {m.nom(q): q}, 70
        elif c['tipo'] == 'pregunta':
            p = [u'QUIEN JUEGA TE PREGUNTA A TI, fuera de la historia: «%s»' % c['texto'], u'LO QUE EL GRUPO SABE:\n- ' + (u'\n- '.join(self._pistas()) or u'Todavía nada.'),
                 u'LO QUE SE VE Y SE PUEDE TOCAR: %s.' % (lista([minus(n) for n in self._cosas()]) or u'nada especial')]
            if m.P:
                p.append(u'EN LA PELEA: %s.' % u'; '.join(u'%s, %s' % (m.el(i), [u'caído', u'muy mal', u'tocado', u'entero'][v['vida']] if 'vida' in v else (u'%d de %d de vida' % (v['pg'], v['max'])))
                                                         for i, v in m.vista('jugador')['figs'].items() if 'vida' in v or 'pg' in v))
                p.append(u'EN SU TURNO PUEDE: moverse, hacer una acción (atacar, esquivar, correr, retirarse, ayudar, un conjuro) y una acción adicional si tiene alguna. También puede escribir cualquier ocurrencia.')
            p.append(u'Contéstale claro y de tú, en dos frases como mucho. Si es algo que todavía no saben, díselo así: que no lo saben. No inventes nada.')
            voces, tope = {}, 130
        elif c['tipo'] == 'ronda':
            p = [u'LO QUE HA PASADO EN LA PELEA, por orden:\n- ' + u'\n- '.join(c['hechos'][-16:]),
                 u'Cuéntalo en tres frases, cuatro como mucho, en ese orden y sin números. Junta lo que se parezca, y quédate con lo que se ve y se oye.' + (
                     u' Puede acabar uno de los compañeros con un grito corto, en su línea.' if self.turno % 2 == 0 and not c.get('ultima') else u' Nadie habla.')]
            tope = 210
            if self.turno % 2 or c.get('ultima'):
                voces = {}
        elif c['tipo'] == 'despedida':
            p = [u'LA AVENTURA HA ACABADO: «%s».' % c['final'], u'Es de madrugada y están en la puerta de la ermita. Cada uno de los tres compañeros dice una última frase corta, con su carácter y sobre lo que ha pasado esta noche. '
                 u'Tres líneas, una por compañero: %s. Nada más.' % lista([m.nom(i) for i in GRUPO if i != E['yo']])]
            tope = 170
        u = u'LO QUE HA PASADO HASTA AHORA:\n%s\n\n=====\nDÓNDE ESTÁIS: %s\n%s' % (m.transcrito(hasta=c.get('hasta')), self._sitio(c.get('sala')), u'\n'.join(p))
        return [{'role': 'system', 'content': self.sistema()}, {'role': 'user', 'content': u}], tope, voces

    def _le_toca(self):
        self.turno += 1
        g = [i for i in GRUPO if i != self.mesa.E['yo']]
        return g[self.turno % len(g)]

    # ==================================================================== el que cuenta
    def _bucle(self):
        while self.vive:
            self.hay.wait(1.)
            self.hay.clear()
            while self.vive:
                with self.candado:
                    c = self._coge()
                    self.haciendo = c
                if c is None:
                    break
                vez = self.mesa.vez
                try:
                    self._cuenta(c)
                except Exception as e:                     # un fallo del máster no puede parar la partida
                    self._apunta(c, 0, 0, 0, error=repr(e)[:200])
                    with self.candado:
                        self.mesa.emite(dict(t='piensa', on=0), estado=False)
                finally:
                    with self.candado:
                        if self.mesa.vez == vez:
                            self._remata(c)
                        self.haciendo = None

    def _coge(self):
        """El siguiente encargo. Los comentarios se saltan si hay algo más importante esperando, y dos rondas seguidas se cuentan juntas."""
        cs = self.mesa.cuentos
        while cs:
            c = cs.pop(0)
            if c['tipo'] == 'comenta' and any(x['tipo'] != 'despedida' for x in cs):
                continue
            while c['tipo'] == 'ronda' and not c.get('ultima') and cs and cs[0]['tipo'] == 'ronda':
                x = cs.pop(0)
                c = dict(x, hechos=c['hechos'] + x['hechos'])
            return c
        return None

    def _cuenta(self, c):
        m = self.mesa
        if self.motor.estado != 'listo':
            with self.candado:
                self._sin_modelo(c)
            return
        with self.candado:
            men, tope, voces = self.encargo(c)
            m.emite(dict(t='piensa', on=1, de=list(voces.values())[0] if c['tipo'] in ('habla', 'comenta') and voces else ''), estado=False)
            # si un compañero habla sin que le toque, la frase es suya, no del máster; en una pregunta de fuera de la historia, sobra
            los_otros = dict((m.nom(i), i) for i in GRUPO if i != m.E['yo'])
            sale = Lineas(voces, [m.nom(m.E['yo'])] + list(los_otros)) if c['tipo'] == 'pregunta' else Lineas(dict(los_otros, **voces), [m.nom(m.E['yo'])])
            vez = m.vez
        if c['tipo'] == 'ronda':
            self.turno += 1
        t0, primera, abierta, dicho = time.time(), 0, 0, 0
        entero = u''
        try:
            for t in self.motor.flujo(men, tope):
                if not self.vive or m.vez != vez:
                    break
                entero += t
                with self.candado:
                    if m.vez != vez:
                        break
                    for x in sale.mete(t):
                        primera = primera or time.time() - t0
                        abierta, dicho = self._enseña(x, abierta, dicho)
            if m.vez != vez:                                    # se ha vuelto atrás: esto ya no ha pasado
                with self.candado:
                    m.emite(dict(t='piensa', on=0), estado=False)
                return
            with self.candado:
                corta = not re.search(u'[.!?…»"]\\s*$', entero.strip())
                for x in sale.fin():
                    if x[0] == 'cierra' and corta:                  # se ha quedado sin sitio: se acaba en la última frase entera
                        y = re.sub(u'(?s)(.*[.!?…»]).*', r'\1', x[2])
                        x = ('cierra', x[1], y if len(y) > 12 else x[2].rstrip(u' ,;:') + u'…')
                    abierta, dicho = self._enseña(x, abierta, dicho)
        except SinMotor as e:
            with self.candado:
                for x in sale.fin():
                    abierta, dicho = self._enseña(x, abierta, dicho)
                if not dicho:
                    self._sin_modelo(c)
            self._apunta(c, primera, time.time() - t0, len(entero.split()), error=str(e)[:200])
        else:
            if not dicho:
                with self.candado:
                    self._sin_modelo(c)
            self._apunta(c, primera, time.time() - t0, len(entero.split()))
        with self.candado:
            m.emite(dict(t='piensa', on=0), estado=False)
            m.guarda()

    def _enseña(self, x, abierta, dicho):
        """Un trozo a la mesa. Devuelve (la línea abierta, cuántas van)."""
        m = self.mesa
        if x[0] == 'abre':
            self.k += 1
            m.emite(dict(t='va', k=self.k, q=x[1], x=u''), estado=False)
            return self.k, dicho
        if x[0] == 'va':
            m.emite(dict(t='va', k=abierta, x=x[1]), estado=False)
            return abierta, dicho
        t = x[2]
        if len(t) < 2:
            m.emite(dict(t='va', k=abierta, fuera=1), estado=False)
            return 0, dicho
        m.linea(dict(dict(q=x[1], d=t) if x[1] else dict(m=t), k=abierta))
        return 0, dicho + 1

    def _sin_modelo(self, c):
        """Sin máster la partida sigue: lo justo para que nadie se quede esperando."""
        m = self.mesa
        if c['tipo'] == 'habla' and c.get('con'):
            d, e = m.av.GENTE[c['con']], m.E['gente'][c['con']]
            n = e.get('sueltas', 0)
            e['sueltas'] = n + 1
            m.linea(dict(q=c['con'], d=d['sabe'][n % len(d['sabe'])]))
        elif c['tipo'] == 'hago':
            m.linea(dict(m=dict(bien=u'Te sale.', mal=u'No te sale, y se ha oído.', imposible=u'Eso aquí no puede ser.').get(c['sale'], u'Lo haces. Todo sigue como estaba.')))
        elif c['tipo'] in ('pregunta', 'habla'):
            m.linea(dict(s=u'El máster está dormido y no contesta. Lo demás de la partida funciona igual.'))

    def _apunta(self, c, primera, total, palabras, error=''):
        """Los tiempos, sin una palabra de lo que se ha dicho."""
        if self.apuntes:
            with open(self.apuntes, 'a', encoding='utf-8') as f:
                f.write(json.dumps(dict(cuando=time.strftime('%Y-%m-%d %H:%M:%S'), modelo=self.motor.modelo, tipo=c['tipo'], primera=round(primera, 2), total=round(total, 2),
                                        palabras=palabras, **(dict(error=error) if error else {})), ensure_ascii=False) + '\n')

    # ==================================================================== el que decide a qué se refiere
    def pregunta_al_arbitro(self, pide):
        """(mensajes, esquema) para el árbitro."""
        m = self.mesa
        yo = m.E['yo']
        tiradas = [con_tilde(h).lower() for h in POR_HABILIDAD]
        if pide['tipo'] == 'habla':
            temas = list(pide['temas'])
            u = u'%s habla con %s.\nTEMAS:\n%s\nninguno: cualquier otra cosa\n\nDICE: «%s»' % (m.nom(yo), pide['quien'], u'\n'.join(u'%s: %s' % x for x in pide['temas'].items()), pide['texto'])
            e = dict(tema=dict(enum=temas + ['ninguno']), tono=dict(enum=['preguntar', 'convencer', 'mentir', 'asustar', 'consolar', 'despedirse']))
        elif pide['tipo'] == 'hago':
            cosas = pide['cosas'] + pide['sitios']
            u = u'SITIO: %s\nTIENEN: %s\nQUIÉNES SON: %s\nCOSAS:\n%s\notra: ninguna de estas\n\nINTENTA: %s' % (
                self._sitio(pide.get('sala')), lista([x['n'] for x in m._bolsa()] + [u'sus armas', u'una antorcha', u'una cuerda']).lower(),
                u', '.join(u'%s (%s)' % (i, HEROES[i]['oficio'].lower()) for i in GRUPO), u'\n'.join(u'%s: %s' % (a, t) for a, t in cosas), pide['texto'])
            e = dict(que=dict(enum=[a for a, _ in cosas] + ['otra']), quien=dict(enum=[yo] + [i for i in GRUPO if i != yo]), tirada=dict(enum=['ninguna'] + tiradas), dificultad=dict(enum=['facil', 'normal', 'dificil', 'imposible']))
        else:
            u = u'OPCIONES:\n%s\notra: una ocurrencia distinta\n\nQUIÉN HAY:\n%s\nnadie\n\nINTENTA: %s' % (
                u'\n'.join(u'%s: %s. %s' % x for x in pide['opciones']), u'\n'.join(u'%s: %s' % x for x in pide['blancos']), pide['texto'])
            e = dict(que=dict(enum=[o[0] for o in pide['opciones']] + ['otra']), blanco=dict(enum=[b[0] for b in pide['blancos']] + ['nadie']), efecto=dict(enum=list(m.EFECTOS)),
                     tirada=dict(enum=tiradas), dificultad=dict(enum=['facil', 'normal', 'dificil']))
        return [{'role': 'system', 'content': ARBITRO[pide['tipo']].format(yo_id=yo)}, {'role': 'user', 'content': u}], dict(type='object', properties=e, required=list(e))

    def arbitra(self, pide):
        """Lo que decide el árbitro, o None si no hay. Se llama SIN el candado: tarda."""
        if self.motor.estado != 'listo':
            return None
        with self.candado:
            men, esq = self.pregunta_al_arbitro(pide)
        t0 = time.time()
        try:
            f = self.motor.elige(men, esq)
            self._apunta(dict(tipo='arbitro ' + pide['tipo']), 0, time.time() - t0, 0)
            return f
        except SinMotor as e:
            self._apunta(dict(tipo='arbitro ' + pide['tipo']), 0, time.time() - t0, 0, error=str(e)[:200])
            return None


def minus(t):
    return t[:1].lower() + t[1:]


def cronica(mesa):
    """La partida entera para leerla después. Sin dados: lo que pasó."""
    r = [u'# %s' % mesa.av.TITULO, u'', u'_%s_' % mesa.av.SUBTITULO, u'']
    nombres = tuple(h['nombre'] for h in HEROES.values()) + tuple(d['nombre'] for d in mesa.av.GENTE.values())
    minus_ = lambda t: t if t.startswith(nombres) else minus(t)
    for l in mesa.E['relato']:
        q = HEROES[l['q']]['nombre'] if l.get('q') in HEROES else mesa.av.GENTE[l['q']]['nombre'] if l.get('q') in mesa.av.GENTE else u''
        if l.get('m'):
            r += [l['m'], u'']
        elif l.get('t'):
            r += [u'> %s: %s' % (l['t'], minus_(l['d'])), u'']
        elif l.get('d'):
            r += [u'**%s:** —%s' % (q, l['d'].lstrip(u'—')), u'']
        elif l.get('h'):
            r += [u'_%s: %s_' % (q, l['h']), u'']
        elif l.get('p'):
            r += [u'_(%s piensa: %s)_' % (q, l['p']), u'']
        elif l.get('s'):
            r += [u'> ' + l['s'], u'']
    f = mesa.E.get('final')
    if f:
        r += [u'---', u'', u'**Final: %s.** %d de %d pistas, %d órdenes.' % (f['nombre'], f['pistas'], f['de'], f['ordenes']), u'']
    return u'\n'.join(r)


def prueba():
    from mesa import Mesa
    from motor import Falso
    bien = total = 0

    def mira(n, c, d=u''):
        nonlocal bien, total
        total += 1
        bien += bool(c)
        if not c:
            print(u'FALLA %s  %s' % (n, str(d)[:500]))

    def pasa(texto, trozo, voces=None, callar=(u'Kara',)):
        s, r = Lineas(voces or {u'Durn': 'durn', u'Sombra': 'sombra'}, callar), []
        for i in range(0, len(texto), trozo):
            r += s.mete(texto[i:i + trozo])
        return r + s.fin()
    # ---------------------------------------------------------------- partir lo que llega
    T = u'La puerta cede. Huele a **cera**.\nDurn: —Yo ahí no entro.\nKara: —Yo sí.\n\nSombra (en voz baja): —Pues alguien tendrá que ir.'
    for n in (1, 2, 5, 13, 400):
        r = pasa(T, n)
        c = [x[1:] for x in r if x[0] == 'cierra']
        mira(u'de %d en %d sale lo mismo' % (n, n), c == [('', u'La puerta cede. Huele a cera.'), ('durn', u'Yo ahí no entro.'), ('sombra', u'Pues alguien tendrá que ir.')], c)
        junto = {}
        for x in r:
            if x[0] == 'abre':
                junto[len(junto)] = u''
            elif x[0] == 'va':
                junto[len(junto) - 1] += x[1]
        mira(u'y lo que se ve llegar es lo que queda (%d)' % n, [t.strip() for t in junto.values()] == [t for _, t in c], junto)
    mira(u'quien juega no habla por boca del máster', not any(u'Yo sí' in str(x) for x in pasa(T, 3)))
    mira(u'una frase que empieza por un nombre no es un diálogo', [x[1:] for x in pasa(u'Durn levanta el hacha.', 2) if x[0] == 'cierra'] == [('', u'Durn levanta el hacha.')], pasa(u'Durn levanta el hacha.', 2))
    mira(u'nada, nada', pasa(u'\n\n', 1) == [])
    # ---------------------------------------------------------------- lo que se le pide
    m, cand = Mesa(yo='kara', semilla=3), threading.RLock()
    f = Falso(ritmo=0, enciende=0)
    f.enciende()
    time.sleep(.1)
    M = Maestro(m, f, cand)
    visto = []
    m.oye('jugador', visto.append)
    for t in (u'Bruna, ¿qué suena?',):
        m.habla(t)
    men, tope, voces = M.encargo(m.cuentos[-1])
    todo = json.dumps(men, ensure_ascii=False)
    mira(u'al modelo no se le cuenta el secreto de Bruna', u'Anselmo' not in todo and u'vivo dentro' not in todo and u'La abrió ella' not in todo, todo[-900:])
    mira(u'pero sí que se calla algo', u'SE CALLA ALGO' in todo)
    mira(u'solo puede hablar ella', set(voces.values()) == {'bruna'}, voces)
    mira(u'el sistema dice quién es cada uno', all(h['nombre'] in men[0]['content'] and str(h['edad']) in men[0]['content'] for h in HEROES.values()))
    m.cuentos = []
    m.resuelve(m.escribe('hago', u'Escucho.'), dict(que='otra', tirada='percepcion', dificultad='facil', quien='kara'))
    men, _, _ = M.encargo(m.cuentos[-1])
    mira(u'lo que ha salido va en los hechos', re.search(u'HECHOS: (NO )?LO CONSIGUE', men[1]['content']), men[1]['content'][-300:])
    ahora = men[1]['content'].split(u'=====')[1]
    mira(u'y sin un solo número de dado', not re.search(r'\d', re.sub(r'\d+ años', '', ahora)), ahora)
    # ---------------------------------------------------------------- contarlo
    M.empieza()
    M.despierta()
    t0 = time.time()
    while M.ocupado() and time.time() - t0 < 10:
        time.sleep(.02)
    van = [e for e in visto if e.get('t') == 'va']
    lin = [e['l'] for e in visto if e.get('t') == 'linea' and e['l'].get('k')]
    mira(u'sale en flujo', len(van) > 6, len(van))
    mira(u'y se queda escrito', lin and u'mentira' in lin[-1]['m'], lin)
    mira(u'cada línea en su sitio', lin and u''.join(e.get('x', u'') for e in van if e['k'] == lin[-1]['k']).strip() == lin[-1]['m'], lin)
    mira(u'avisa de que piensa y de que ha acabado', [e['on'] for e in visto if e.get('t') == 'piensa'][:2] == [1, 0])
    m.pide_cuento('comenta', quien='durn', de=u'algo')
    m.pide_cuento('hago', texto=u'x', quien='kara', sale='sin tirar')
    with cand:
        c = M._coge()
    mira(u'un comentario no hace esperar a lo importante', c['tipo'] == 'hago', c)
    m.cuentos = [dict(tipo='ronda', hechos=[u'a']), dict(tipo='ronda', hechos=[u'b']), dict(tipo='ronda', hechos=[u'c'])]
    c = M._coge()
    mira(u'las rondas atrasadas se cuentan juntas', c['hechos'] == [u'a', u'b', u'c'] and not m.cuentos, c)
    # ---------------------------------------------------------------- el último golpe se cuenta antes de cerrar la pelea
    def acaba(plazo=10):
        t0 = time.time()
        while M.ocupado() and time.time() - t0 < plazo:
            time.sleep(.02)
    m.cuentos, n = [], len(m.E['relato'])
    with cand:
        m.pide_cuento('ronda', hechos=[u'Kara lo deshace.'], ultima=1, remata=u'Queda el eco.')
        m.pide_cuento('ronda', hechos=[u'Otra cosa.'])
    M.despierta()
    acaba()
    ls = [l.get('m') for l in m.E['relato'][n:] if l.get('m')]
    mira(u'el cierre de la pelea va detrás del último golpe, y una sola vez', len(ls) == 3 and u'mentira' in ls[0] and ls[1] == u'Queda el eco.' and u'mentira' in ls[2], ls)
    # ---------------------------------------------------------------- volver atrás corta lo que se estaba contando
    f.ritmo, n = .05, len(visto)
    m.pide_cuento('hago', texto=u'x', quien='kara', sale='sin tirar')
    M.despierta()
    t0 = time.time()
    while not any(e.get('t') == 'va' for e in visto[n:]) and time.time() - t0 < 5:
        time.sleep(.01)
    with cand:
        m.vez += 1
        n = len(m.E['relato'])
    acaba()
    mira(u'al volver atrás, lo que se estaba contando se tira', len(m.E['relato']) == n, m.E['relato'][n:])
    f.ritmo = 0
    # ---------------------------------------------------------------- quién habla
    r = [x[1:] for x in pasa(u'Silencio.\nDurn: —Queda uno.', 3, voces=dict(Durn='durn')) if x[0] == 'cierra']
    mira(u'un compañero que habla sin que le toque lleva su nombre', r == [('', u'Silencio.'), ('durn', u'Queda uno.')], r)
    # ---------------------------------------------------------------- el árbitro
    a = m.escribe('hago', u'Quiero leer el libro_leer')
    men, esq = M.pregunta_al_arbitro(a)
    mira(u'el árbitro elige de una lista', 'libro_leer' in esq['properties']['que']['enum'] and 'otra' in esq['properties']['que']['enum'])
    mira(u'y no sabe lo que no se ha visto', u'norte' not in json.dumps(esq) and u'Tobías' not in json.dumps(men, ensure_ascii=False))
    fa = M.arbitra(a)
    mira(u'contesta con la forma pedida', fa and set(fa) == {'que', 'quien', 'tirada', 'dificultad'}, fa)
    # ---------------------------------------------------------------- cuando el modelo falla
    f.roto = True
    antes = len(m.E['relato'])
    mira(u'sin árbitro no se cae', M.arbitra(a) is None)
    m.habla(u'¿Qué suena?')
    M.despierta()
    t0 = time.time()
    while M.ocupado() and time.time() - t0 < 10:
        time.sleep(.02)
    mira(u'sin modelo, Bruna contesta lo que sabe', any(l.get('q') == 'bruna' and l.get('d') in m.av.GENTE['bruna']['sabe'] for l in m.E['relato'][antes:]), m.E['relato'][antes:])
    m.pide_cuento('ronda', hechos=[u'x'], ultima=1, remata=u'Se quedó a medias.')
    with cand:
        M.para()
    mira(u'al cerrar, lo que faltaba queda escrito', m.E['relato'][-1].get('m') == u'Se quedó a medias.', m.E['relato'][-1])
    m.linea(dict(t=u'Durn cura a Sombra', d=u'Sombra recupera 7', q='durn', bien=1))
    t = cronica(m)
    mira(u'un nombre no pierde su mayúscula', u'> Durn cura a Sombra: Sombra recupera 7' in t, t[-200:])
    mira(u'la crónica se lee sola', u'Valdehondo' in t and u'**Bruna:**' in t and 'None' not in t)
    print(u'%d de %d' % (bien, total))
    return bien == total


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(0 if prueba() else 1) if '--prueba' in sys.argv else print(__doc__)
