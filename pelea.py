# -*- coding: utf-8 -*-
"""La pelea sobre la mesa: turnos, pasos, golpes, conjuros y el rito que la puede parar.

Las cuentas las hace `combate.py`, que ya las tenía probadas: dados, defensa, daño, caer y
morirse. Aquí va lo que pasa en el tablero: hasta dónde se llega, quién pega al que se va, a
quién alcanza un cono, qué dura hasta el turno siguiente. `mesa.Mesa` hereda de `Pelea`.

UNA SOLA PUERTA PARA TODOS. Quien juega, los compañeros y los enemigos hacen lo mismo por el mismo
sitio: `usa()` y `anda()`, con las mismas comprobaciones. Si una regla no se puede saltar con un
clic, tampoco se la salta el juego cuando mueve a un esqueleto.

Lo que dura «hasta tu próximo turno» son MARCAS, una lista en el estado: qué, en quién, de quién,
hasta cuándo y cuántos usos le quedan. Se guarda con la partida como todo lo demás.
"""

import math
import re

from castellano import condicion, dano as tipo_en_claro, di, lista
from condiciones import penalizacion_d20, puede_actuar
from heroes import GRUPO, HEROES
from reglas import tira_prueba, tira_salvacion

CONJUROS = {
    'Sacred Flame': dict(coste='accion', blanco='enemigo', alcance=12, hace='salva', salva='des', dano='1d8', tipo='Radiant',
                         ayuda=u'Luz que baja del techo. No hay escudo que valga: o se aparta, o le da.'),
    'Guiding Bolt': dict(coste='accion', blanco='enemigo', alcance=24, hace='ataca', dano='4d6', tipo='Radiant', marca='guia',
                         ayuda=u'Un rayo de luz que pega fuerte y deja al enemigo marcado: al siguiente que le ataque le es más fácil.'),
    'Bless': dict(coste='accion', blanco='nadie', alcance=6, hace='bendice',
                  ayuda=u'Tres de los vuestros aciertan y aguantan mejor mientras Durn no pierda el hilo.'),
    'Healing Word': dict(coste='adicional', blanco='aliado', alcance=12, hace='cura', dados='2d4',
                         ayuda=u'Cura un poco y de lejos. Levanta a quien ha caído.'),
    'Cure Wounds': dict(coste='accion', blanco='aliado', alcance=1, hace='cura', dados='2d8', ayuda=u'Cura bastante, tocando.'),
    'Spiritual Weapon': dict(coste='adicional', blanco='enemigo', alcance=12, hace='arma', dano='1d8', tipo='Force',
                             ayuda=u'Un martillo de luz que pega cada turno mientras Durn no pierda el hilo.'),
    'Fire Bolt': dict(coste='accion', blanco='enemigo', alcance=24, hace='ataca', dano='1d10', tipo='Fire', ayuda=u'Fuego, y no se gasta.'),
    'Ray of Frost': dict(coste='accion', blanco='enemigo', alcance=12, hace='ataca', dano='1d8', tipo='Cold', marca='lento',
                         ayuda=u'Hielo, y no se gasta. Deja al enemigo más lento.'),
    'Magic Missile': dict(coste='accion', blanco='enemigo', alcance=24, hace='dardos', veces=3, dano='1d4+1', tipo='Force',
                          ayuda=u'Tres dardos que no fallan nunca.'),
    'Burning Hands': dict(coste='accion', blanco='enemigo', alcance=3, hace='cono', salva='des', dano='3d6', tipo='Fire',
                          ayuda=u'Una llamarada en abanico. Coge a todo el que esté delante, también a los tuyos.'),
    'Scorching Ray': dict(coste='accion', blanco='enemigo', alcance=24, hace='ataca', veces=3, dano='2d6', tipo='Fire',
                          ayuda=u'Tres rayos de fuego contra el mismo.'),
    'Misty Step': dict(coste='adicional', blanco='casilla', alcance=6, hace='salta', ayuda=u'Desapareces y sales a nueve metros.'),
}
# De más útil a menos: así salen los botones, y así elige el juego quién va bendecido
ORDEN_CONJUROS = ['Fire Bolt', 'Ray of Frost', 'Sacred Flame', 'Magic Missile', 'Burning Hands', 'Scorching Ray', 'Guiding Bolt',
                  'Healing Word', 'Cure Wounds', 'Bless', 'Spiritual Weapon', 'Misty Step']
BENDECIR = ['kara', 'sombra', 'elio', 'durn']
ESTADO = {'esquiva': u'En guardia', 'debilitado': u'Tocado', 'distraido': u'Distraído', 'guia': u'Marcado', 'lento': u'Lento', 'bendecido': u'Bendecido',
          'expulsado': u'Huye', 'quieto': u'Quieto', 'duda': u'Duda', 'escondida': u'Escondido', 'escudo': u'Escudo', 'punteria': u'Apunta'}
DE_ELLA = {u'Tocado': u'Tocada', u'Distraído': u'Distraída', u'Marcado': u'Marcada', u'Lento': u'Lenta', u'Bendecido': u'Bendecida',
           u'Quieto': u'Quieta', u'Escondido': u'Escondida'}
POCION, AGUA = u'Poción de curación', u'Agua bendita'


class NoSePuede(Exception):
    """Lo que se pide no se puede hacer ahora. El mensaje es para quien juega."""


def media(notacion):
    """Lo que sale de media en una tirada escrita: 2d6+3 son 10."""
    t = 0.
    for s, n, c, f in re.findall(r'([+-]?)(?:(\d*)d(\d+)|(\d+))', notacion or ''):
        t += (-1 if s == '-' else 1) * (int(f) if f else int(n or 1) * (int(c) + 1) / 2.)
    return t


class Alcance(dict):
    """Las casillas en las que se puede parar. `por` guarda también las que solo son de paso."""
    por = None


class Pelea(object):

    # ------------------------------------------------------------------ quién y dónde
    @property
    def P(self):
        return self.E.get('pelea')

    def c(self, i):
        return self.co.por_nombre[self.nom(i)]

    def bando(self, i):
        return 'malos' if self.figs[i].get('mal') else 'heroes'

    def en_pie(self, i):
        return i in self.figs and self.c(i).en_pie

    def puede(self, i):
        return self.en_pie(i) and puede_actuar(self.p.condiciones, self.nom(i)) and not self.marca(i, 'expulsado')

    def gente(self, bando=None):
        """Los que están en la pelea y en pie."""
        return [i for i in self.P['orden'] if self.en_pie(i) and (bando is None or self.bando(i) == bando)]

    def rivales(self, i):
        return self.gente('heroes' if self.bando(i) == 'malos' else 'malos')

    def suyos(self, i):
        return self.gente(self.bando(i))

    # ------------------------------------------------------------------ marcas
    def marca(self, en, que, sobre=None):
        for m in self.P['marcas']:
            if m['en'] == en and m['que'] == que and (sobre is None or m.get('sobre') == sobre):
                return m
        return None

    def pon_marca(self, que, en, de, hasta=None, **mas):
        self.P['marcas'] = [m for m in self.P['marcas'] if not (m['en'] == en and m['que'] == que and m.get('sobre') == mas.get('sobre'))]
        self.P['marcas'].append(dict(que=que, en=en, de=de, hasta=hasta, **mas))

    def quita_marca(self, en, *que):
        antes = len(self.P['marcas'])
        self.P['marcas'] = [m for m in self.P['marcas'] if not (m['en'] == en and m['que'] in que)]
        return len(self.P['marcas']) < antes

    def _caducan(self, cuando, i):
        self.P['marcas'] = [m for m in self.P['marcas'] if m['hasta'] != [cuando, i]]

    # ------------------------------------------------------------------ empezar
    def empieza_pelea(self, pid, sorpresa=False):
        """Coloca a los malos, tira la iniciativa y corre hasta que le toque a quien juega."""
        d = self.av.PELEAS[pid]
        self._antes_de_pelear(pid)
        self.E['antes_de'] = ''
        self.E['fase'] = 'pelea'
        self.E['pelea'] = dict(id=pid, orden=[], indice=-1, ronda=1, marcas=[], reaccion={}, bichos={}, hechos=[], toques=0, dicho=0,
                               n=0, turno={}, heridos={})
        if d.get('quita_gente'):
            self.quita_figura(d['quita_gente'])
        if d.get('ruido'):
            self.campanada(d['ruido'])
        if d.get('texto'):
            self.cuenta_escrito(d['texto'])
        for quien, x, y, mira in d['malos']:
            self._sale(quien, x, y, mira)
        self._monta()
        filas = []
        for i in list(GRUPO) + list(self.P['bichos']):
            c, h = self.c(i), HEROES.get(i, {})
            v = (1 if h.get('ventaja_iniciativa') else 0) - (1 if sorpresa and i not in HEROES else 0)
            t = self.p.dados.prueba(modificador=c.ficha.iniciativa() + self._cansancio(i), ventaja=v, motivo=u'iniciativa', suerte=bool(h.get('suerte')))
            filas.append((t['total'], c.ficha.iniciativa(), self.p.dados.azar.random(), i, t))
        filas.sort(reverse=True)
        self.P['orden'] = [f[3] for f in filas]
        self._monta()
        self.hecho(d.get('entrada') or u'Empieza la pelea. Enfrente hay %s.' % lista([self.uno(i) for i in self.P['bichos']]))
        if sorpresa:
            self.linea(dict(s=u'No os esperaban por ahí. Tardan en reaccionar.'))
            self.hecho(u'Los enemigos no los esperaban por ahí y tardan en reaccionar.')
        self.emite(dict(t='pelea', nombre=d['nombre']))
        self._sigue()

    def _sale(self, quien, x, y, mira=0):
        """Un enemigo nuevo en la mesa, en esa casilla o en la libre más cercana."""
        m, P = self.av.MALOS[quien], self.P
        P['n'] += 1
        i = '%s%d' % (quien, P['n'])
        # dos iguales no se distinguen en una frase: el segundo es el cojo, el tercero el tuerto
        usados, apodos = set(f['nombre'] for f in self.figs.values()), [u'', u' cojo', u' tuerto', u' manco', u' torcido', u' sin mandíbula', u' larguirucho', u' verdoso']
        nombre = next(m['nombre'] + a for a in apodos + [u' %d' % k for k in range(9, 99)] if m['nombre'] + a not in usados)
        self.figs[i] = dict(nombre=nombre, base=m['nombre'], g=m['g'], figura=m['figura'], mal=1, mira=mira, escala=m.get('escala', 1),
                            fantasma=m.get('fantasma', 0), jefe=int(self.av.PELEAS[P['id']].get('jefe') == quien))
        ficha = self.p.enemigo(m['srd'], apodo=nombre)[0]
        P['bichos'][i] = dict(srd=m['srd'], quien=quien, pg=m.get('pg', ficha.ficha.pg_max))
        self.pon_en(i, *self.hueco((x, y)))
        return i

    def _monta(self):
        """El combate de `combate.py`, a partir de lo guardado. Se llama al empezar y al cargar."""
        P, malos = self.P, []
        for i, b in P['bichos'].items():
            if i not in self.figs:                      # ya cayó
                continue
            c, _ = self.p.enemigo(b['srd'], apodo=self.nom(i))
            m = self.av.MALOS[b['quien']]
            if m.get('usa'):
                c.ataques = [a for a in c.ataques if a['id'] in m['usa']]
            for a in c.ataques:
                a['nombre'] = (m.get('llama') or {}).get(a['id'], m.get('arma') or di(a['id']).lower())
            c.ficha.pg_max = m.get('pg', c.ficha.pg_max)
            c.ficha.pg, c.muerto = b['pg'], b['pg'] <= 0
            malos.append(c)
        self.co = self.p.combate([HEROES[i]['nombre'] for i in GRUPO], malos)
        for i in GRUPO:
            c, h = self.c(i), P['heridos'].get(i)
            c.resiste = set(HEROES[i].get('resiste', ()))
            if h:
                c.exitos, c.fallos, c.estable, c.muerto = h
        if P['orden']:                                   # el turno lo lleva `P`, que también cuenta a los caídos
            self.co.orden = [self.nom(i) for i in P['orden'] if i in self.figs]
            self.co.indice, self.co.ronda = 0, P['ronda']
        return self.co

    def _apunta_pelea(self):
        """De lo que hay en memoria a lo que se guarda."""
        for i, b in self.P['bichos'].items():
            if i in self.figs and self.nom(i) in self.co.por_nombre:
                b['pg'] = self.c(i).ficha.pg
        for i in GRUPO:
            c = self.c(i)
            self.P['heridos'][i] = [c.exitos, c.fallos, c.estable, c.muerto]

    # ------------------------------------------------------------------ los turnos
    def turno_de(self):
        P = self.P
        return P['orden'][P['indice']] if P and 0 <= P['indice'] < len(P['orden']) else None

    def me_toca(self):
        return bool(self.P) and self.E['modo'] == 'heroe' and self.turno_de() == self.E['yo'] and self.en_pie(self.E['yo'])

    def _sigue(self):
        """Hace los turnos que no son de quien juega y para cuando le toca, o cuando se acaba."""
        import ia
        juegan = 0
        while juegan < 400:
            if self._acaba():
                return
            i = self._pasa()
            if i is None:                                    # a ese no le toca: está en el suelo, o ya no está
                continue
            juegan += 1
            if self.me_toca():
                self._cuenta_ronda()
                self.emite(dict(t='turno', id=i, ronda=self.P['ronda']))
                return
            ia.juega(self, i)
            if self.P and i in self.figs:
                self._cierra(i)
            # sin quien juega en la mesa —mirando, o con su personaje caído— se cuenta una vez por ronda
            if self.P and self.P['indice'] == len(self.P['orden']) - 1 and (self.E['modo'] != 'heroe' or not self.en_pie(self.E['yo'])):
                self._cuenta_ronda()
        raise RuntimeError('la pelea no acaba')

    def _pasa(self):
        """Al siguiente. Devuelve quién juega, o None si ese no puede."""
        P = self.P
        P['indice'] += 1
        if P['indice'] >= len(P['orden']):
            P['indice'], P['ronda'] = 0, P['ronda'] + 1
            self._refuerzo()
        self.co.ronda = P['ronda']
        i = self.turno_de()
        if i not in self.figs:
            return None
        self._caducan('inicio', i)
        P['reaccion'][i] = 1
        c = self.c(i)
        if c.inconsciente:
            if not c.estable and not c.muerto:
                self._se_muere(i)
            if not c.en_pie:
                return None
        if c.muerto:
            return None
        pasos = max(0, c.ficha.velocidad // 5 - (2 if self.marca(i, 'lento') else 0) - self.p.condiciones.nivel(self.nom(i)))
        P['turno'] = dict(mov=pasos, pasos=pasos, andado=0, accion=1, adicional=1, furtivo=0, hueco=0)
        if self.p.condiciones.puesta(self.nom(i), 'Prone'):
            self.p.condiciones.quita(self.nom(i), 'Prone')
            P['turno']['mov'] -= pasos // 2
            self.linea(dict(s=u'%s se levanta.' % self.el(i, 1)))
        return i

    def _cierra(self, i):
        self._caducan('fin', i)
        self.p.pasa_ronda(self.nom(i))
        self._sin_concentrarse()

    def _se_muere(self, i):
        """La salvación de muerte, al empezar el turno de quien está en el suelo."""
        c = self.c(i)
        antes = (c.exitos, c.fallos)
        registro = len(self.p.dados.registro)
        self.co.salva_muerte(self.nom(i))
        n = self.p.dados.registro[registro]['total'] if len(self.p.dados.registro) > registro else 0
        que = (u'abre los ojos' if c.en_pie else u'ya no puede más' if c.muerto else u'se queda estable' if c.estable
               else u'aguanta' if c.exitos > antes[0] else u'se apaga un poco más')
        self.linea(dict(t=u'%s, en el suelo' % self.el(i, 1), d=que[0].upper() + que[1:], n=n, q=i, bien=int(c.en_pie or c.estable or c.exitos > antes[0]),
                        det=u'Un 10 o más es bueno. Lleva %d a favor y %d en contra, y a tres se decide.' % (c.exitos, c.fallos)))
        self.emite(dict(t='levanta' if c.en_pie else 'late', id=i))
        if c.en_pie or c.muerto:
            self.hecho(u'%s, que estaba en el suelo, %s.' % (self.el(i, 1), que))

    def _refuerzo(self):
        d = self.av.PELEAS[self.P['id']].get('refuerzo')
        if not d or (self.P['ronda'] - 1) % d['cada'] or self.P['dicho'] or self.P.get('sacados', 0) >= d['maximo']:
            return
        vivos = [i for i in self.gente('malos') if not self.figs[i]['jefe']]
        if len(vivos) >= d['tope']:
            return
        for x, y in d['sitios'][(self.P['ronda'] // d['cada'] - 1) % len(d['sitios']):] + d['sitios']:
            if self.libre(x, y):
                self.emite(dict(t='campana'))
                i = self._sale(d['quien'], x, y, 0)
                self.P['sacados'] = self.P.get('sacados', 0) + 1
                self._apunta_pelea()
                self.P['orden'].append(i)
                self._monta()
                self.linea(dict(m=d['texto']))
                self.hecho(u'La campana suena y sale otro esqueleto de una tumba.')
                self.emite(dict(t='aparece', id=i))
                return

    def _cuenta_ronda(self):
        """Le pasa al máster lo que ha pasado desde la última vez, para que lo cuente de una."""
        h, self.P['hechos'] = self.P['hechos'], []
        if h:
            self.pide_cuento('ronda', hechos=h)

    # ------------------------------------------------------------------ acabar
    def _acaba(self):
        if not self.P:
            return True
        if not self.gente('heroes'):
            self._todos_caidos()
            return True
        malos = self.gente('malos')
        if malos and self.av.PELEAS[self.P['id']].get('jefe') and not any(self.figs[e]['jefe'] for e in malos):
            # los levantó él: sin él, se deshacen
            self.hecho(u'Al caer el que mandaba, %s.' % (u'el que quedaba se deshace solo' if len(malos) == 1 else u'los demás se deshacen solos'))
            self.emite(dict(t='caen', ids=malos), estado=False)
            for e in malos:
                x, y = self.pos(e)
                self.E['restos'].append(dict(zona=self.E['zona'], x=x, y=y, a=self.figs[e]['mira'], t='costillas'))
            malos = []
        if not malos:
            self._gana()
            return True
        return False

    def _recoge(self):
        """Fuera los malos y el que se cayó, arriba. Devuelve quién se levanta peor."""
        for i in [i for i, f in self.figs.items() if f.get('mal')]:
            self.quita_figura(i)
        mal = []
        for i in GRUPO:
            c = self.c(i)
            if c.ficha.pg <= 0:
                if c.muerto:
                    self.p.condiciones.pon(self.nom(i), 'Exhaustion', fuente=u'casi no lo cuenta',
                                           nivel=min(4, self.p.condiciones.nivel(self.nom(i)) + 1))
                    mal.append(i)
                c.ficha.pg = 1
                self.p.condiciones.quita(self.nom(i), 'Unconscious')
            self.p.magia.rompe(self.nom(i), u'acaba la pelea')
        self.E['pelea'], self.E['fase'], self.co = None, 'explora', None
        return mal

    def _gana(self, por_rito=False):
        pid, hechos = self.P['id'], self.P['hechos']
        d = self.av.PELEAS[pid]
        cayeron = [i for i in GRUPO if not self.en_pie(i)]
        mal = self._recoge()
        for f in (self.av.RITO['pon'] if por_rito else d.get('pon', ())):
            self.pon_bandera(f)
        self.pon_bandera('ganada:' + pid)
        luego = bool(hechos) and not por_rito and self.hay_master()     # el texto que cierra la pelea espera a que se cuente el último golpe
        if hechos and not por_rito:
            self.pide_cuento('ronda', hechos=hechos + [u'Se acabó la pelea. Han ganado los aventureros.'], ultima=1, remata=d['gana'] if luego else u'')
        self.emite(dict(t='gana', cayeron=cayeron))
        if not por_rito and not luego:
            self.cuenta_escrito(d['gana'])
        for i in cayeron:
            self.linea(dict(s=(u'%s se levanta con una herida mala. Le va a costar el resto de la noche.' if i in mal else
                               u'%s se pone en pie apoyándose en los demás. Le queda un hilo de vida.') % self.el(i, 1)))
        if d.get('comenta') and not por_rito:
            self.pide_cuento('comenta', quien=d['comenta'][0], de=d['comenta'][1])
        self.sigue_al_lider(colocar=True)
        self.apunta(u'Después de pelear: %s' % d['nombre'].lower(), clave=1)

    def _todos_caidos(self):
        """Nadie en pie. Se vuelve, y cuesta: la mitad del oro, un día y otra campanada."""
        self._cuenta_ronda()
        self._recoge()
        d = self.av.CAIDOS
        self.E['oro'] //= 2
        for i in GRUPO:
            n = self.nom(i)
            self.p.ficha(n).pg = self.p.ficha(n).pg_max
            self.p.condiciones.pon(n, 'Exhaustion', fuente=u'la noche anterior', nivel=max(1, self.p.condiciones.nivel(n)))
            self._repon(i, entero=True)
        self.campanada(1)
        self.va_a_zona(d['zona'], d['sitio'], 0)
        self.E['caidas'] = self.E.get('caidas', 0) + 1
        self.emite(dict(t='caidos'))
        self.cuenta_escrito(d['texto'])
        self.apunta(u'Después de caer', clave=1)

    # ------------------------------------------------------------------ moverse
    def alcance(self, i, pasos=None):
        """Hasta dónde llega: {casilla: (pasos, de dónde viene)}. Por los tuyos se pasa; por los otros, no."""
        pasos = self.P['turno']['mov'] if pasos is None else pasos
        tapa = set(self.pos(j) for j in self.rivales(i))
        ocupa = set(self.pos(j) for j in self.figs if j != i and self.pos(j))
        vuela = self.figs[i].get('fantasma')
        ini = self.pos(i)
        visto, cola = {ini: (0, None)}, [ini]
        while cola:
            sig = []
            for a in cola:
                n = visto[a][0]
                if n >= pasos:
                    continue
                for b in self.vecinas(a, abre=False):
                    if b not in visto and (b not in tapa or vuela):
                        visto[b] = (n + 1, a)
                        sig.append(b)
            cola = sig
        r = Alcance((k, v) for k, v in visto.items() if k == ini or k not in ocupa)
        r.por = visto
        return r

    @staticmethod
    def camino(alcance, a):
        r, por = [], getattr(alcance, 'por', None) or alcance
        while a is not None:
            r.append(a)
            a = por[a][1]
        return r[::-1]

    def quien_pega_al_irse(self, i, a, b):
        """Los que tienen a `i` a mano en `a` y dejan de tenerlo en `b`."""
        if self.marca(i, 'retirada'):
            return []
        return [e for e in self.rivales(i) if self.P['reaccion'].get(e, 1) and self.puede(e) and not self.marca(e, 'quieto')
                and self.cerca(self.pos(e), a) <= 1 < self.cerca(self.pos(e), b) and self._arma_de_mano(e)]

    def anda(self, i, destino):
        """Mueve a `i` casilla a casilla. El que se aparta de un enemigo se lleva un golpe."""
        al = self.alcance(i)
        if destino not in al:
            raise NoSePuede(u'Hasta ahí no llegas en este turno.' if i == self.E['yo'] else u'%s no llega hasta ahí.' % self.el(i, 1))
        cam, hecho = self.camino(al, destino), [self.pos(i)]
        for a, b in zip(cam, cam[1:]):
            for e in self.quien_pega_al_irse(i, a, b):
                if len(hecho) > 1:
                    self.emite(dict(t='mueve', mueve=[dict(id=i, camino=hecho)]))
                    hecho = [a]
                self.P['reaccion'][e] = 0
                self.linea(dict(s=u'%s le pega al irse.' % self.el(e, 1) if i != self.E['yo'] else u'%s te pega al irte.' % self.el(e, 1)))
                self._golpe(e, i, self._arma_de_mano(e))
                if not self.en_pie(i) or not self.P:
                    return False
            self.P['turno']['mov'] -= 1
            self.P['turno']['andado'] += 1
            self.pon_en(i, *b)
            self.figs[i]['mira'] = self.hacia(a, b)
            hecho.append(b)
        if len(hecho) > 1:
            self.emite(dict(t='mueve', mueve=[dict(id=i, camino=hecho)]))
        return True

    # ------------------------------------------------------------------ lo que suma y resta
    def _cansancio(self, i):
        return -int(penalizacion_d20(self.p.condiciones, self.nom(i)) or 0)

    def _suma(self, i):
        """Lo que se le añade a un d20 de ataque o de salvación: la bendición y el cansancio."""
        s, de = self._cansancio(i), []
        if s:
            de.append(u'%d de cansancio' % s)
        if self.P and self.marca(i, 'bendecido'):
            n = self.p.dados.tira('1d4', motivo=u'bendición')['total']
            s += n
            de.append(u'%d de la bendición' % n)
        return s, de

    def _pon_defensa(self, i):
        c = self.c(i)
        if i in HEROES:
            c.ca_extra = self.p.resumen_efectivo(self.nom(i))['ca'] - c.ficha.ca()
        c.ca_extra = (c.ca_extra if i in HEROES else 0) + (5 if self.marca(i, 'escudo') else 0)

    def _arma_de_mano(self, i):
        ar = [a for a in getattr(self.c(i), 'ataques', []) if not a['lejos']]
        return max(ar, key=lambda a: media(a['dano']) + a['bono']) if ar else (dict(
            id='', nombre=u'las manos', bono=self.c(i).ficha.mod('fue') + self.c(i).ficha.competencia(), dano='1d2', tipo='Bludgeoning', mas=[],
            lejos=False, alcance=[1], veces=1) if i in HEROES else None)

    def _sin_concentrarse(self):
        """Si quien sostiene un conjuro ha perdido el hilo, se acaba lo que sostenía."""
        for m in list(self.P['marcas']):
            if m.get('sostiene'):
                c = self.p.magia.concentra_en(self.nom(m['de']))
                if not c or c['conjuro'] != m['sostiene']:
                    self.P['marcas'].remove(m)
                    if not self.P.get('avisa_' + m['sostiene']):
                        self.P['avisa_' + m['sostiene']] = 1
                        self.linea(dict(s=u'%s pierde el hilo: se acaba %s.' % (self.el(m['de'], 1), di(m['sostiene']).lower())))

    # ------------------------------------------------------------------ un golpe
    def _golpe(self, a, b, arma, conjuro=False):
        """Un ataque de `a` a `b` con sus ventajas, su dado y su daño. Devuelve lo de `Combate.ataca`."""
        P, T, h = self.P, self.P['turno'], HEROES.get(a, {})
        d = self.cerca(self.pos(a), self.pos(b))
        de_lejos = arma['lejos'] or (bool(arma.get('arroja')) and d > arma['alcance'][0])
        si, no = [], []
        if de_lejos:
            al = arma['alcance'] if arma['lejos'] else arma['arroja']
            if len(al) > 1 and d > al[0]:
                no.append(u'está lejos')
            if any(self.cerca(self.pos(a), self.pos(e)) <= 1 and self.puede(e) for e in self.rivales(a)):
                no.append(u'tiene a un enemigo encima')
        if self.marca(b, 'esquiva') and self.puede(b):
            no.append(u'está en guardia')
        for que, por in (('debilitado', u'viene del golpe de antes'), ('duda', u'duda')):
            if self.marca(a, que):
                no.append(por)
        for que, por in (('distraido', u'está distraído'), ('guia', u'brilla')):
            if self.marca(b, que):
                si.append(por)
        for que, por in (('punteria', u'ha apuntado'), ('escondida', u'no la ven venir' if h.get('ella') else u'no lo ven venir')):
            if self.marca(a, que):
                si.append(por)
        if self.marca(a, 'molesta', sobre=b):
            si.append(u'le tiene cogida la medida')
        self.quita_marca(a, 'debilitado', 'punteria', 'escondida')
        self.quita_marca(b, 'distraido', 'guia')
        self.P['marcas'] = [m for m in P['marcas'] if not (m['que'] == 'molesta' and m['en'] == a and m.get('sobre') == b)]
        self._pon_defensa(b)
        suma, de_suma = self._suma(a)

        def ademas(r):
            mas = [tuple(x) for x in arma.get('mas', ())]
            if h.get('furtivo') and arma.get('sutil') and not T.get('furtivo') and r['como'] != 'desventaja' and (
                    r['como'] == 'ventaja' or any(self.cerca(self.pos(j), self.pos(b)) <= 1 and self.puede(j) for j in self.suyos(a) if j != a)):
                T['furtivo'] = 1
                mas.append((h['furtivo'], arma['tipo'], u'ataque furtivo'))
            return mas

        def para(r):
            if b == 'elio' and P['reaccion'].get(b, 1) and self.puede(b) and self.p.magia.libres(self.nom(b)).get(1):
                falta = r['tirada']['total'] - r['ca_objetivo']
                if 0 <= falta < 5:
                    P['reaccion'][b] = 0
                    self.p.magia.gasta(self.nom(b), 1)
                    self.pon_marca('escudo', b, b, ['inicio', b])
                    return 5
            return 0
        r = self.co.ataca(self.nom(a), self.nom(b), ventaja=1 if si else 0, desventaja=bool(no), pies=d * 5, con=dict(
            bono=arma['bono'], dano=arma['dano'], tipo=arma['tipo'], suma=suma, suerte=bool(h.get('suerte')), critico_desde=h.get('critico_desde', 20),
            mas=ademas, reaccion=para))
        self.figs[a]['mira'] = self.hacia(self.pos(a), self.pos(b))
        self._cuenta_golpe(a, b, arma, r, si, no, de_suma, de_lejos, conjuro)
        if r['toca']:
            if arma['id'] in h.get('dominios', ()) and self.en_pie(b):
                que = {'Sap': 'debilitado', 'Vex': 'molesta', 'Slow': 'lento'}.get(arma.get('dominio'))
                if que == 'molesta':
                    self.pon_marca(que, a, a, ['fin', a], sobre=b)
                elif que:
                    self.pon_marca(que, b, a, ['inicio', a])
        self._tras_dano(b, r['dano'], a, critico=r['critico'])
        return r

    def _cuenta_golpe(self, a, b, arma, r, si, no, de_suma, de_lejos, conjuro):
        """La línea, los dados y el dato para el máster. Con números lo que lee quien juega; sin ellos, lo que lee el modelo."""
        yo, natural, tirada = a == self.E['yo'], r['natural'], r['tirada']
        if tirada is None:
            self.linea(dict(s=u'%s no tiene por dónde darle %s.' % (self.el(a, 1), self.al(b))))
            return
        caidos = tirada['grupos'][0]['caidos']
        dados = [dict(lados=20, sale=n) for n in caidos]
        for x in tirada['grupos'][0]['descartados']:
            next(z for z in dados if z['sale'] == x and not z.get('fuera'))['fuera'] = 1
        self.emite(dict(t='golpe', id=a, a=b, lejos=int(de_lejos), conjuro=arma['id'] if conjuro else ''), estado=False)
        r_corto = (u'¡Crítico!' if r['critico'] else u'El escudo lo para' if r.get('parado') else (u'Le das' if yo else u'Le da') if r['toca']
                   else u'Pifia' if natural == 1 else (u'Fallas' if yo else u'Falla'))
        self.emite(dict(t='dado', q=a, a=b, dados=dados, bien=int(r['toca']), r=r_corto, critico=int(r['critico'])), estado=False)
        det = [u'%s en el dado %+d = %d.' % (natural, tirada['total'] - natural, tirada['total'])]
        if len(caidos) > 1:
            det.append(u'Tira dos dados y vale el %s, porque %s.' % ((u'mejor', lista(si)) if r['como'] == 'ventaja' else (u'peor', lista(no) or u'está a la desventaja')))
        if de_suma:
            det.append(u'Cuenta %s.' % lista(de_suma))
        det.append((u'Su defensa es %d.' if b != self.E['yo'] else u'Tu defensa es %d.') % r['ca_objetivo'])
        if r['toca']:
            td = r['tirada_dano']
            trozos = [u'%s%s' % (u' + '.join(str(n) for g in td['grupos'] for n in g['caidos']), (u' %+d' % td['fijo']) if td['fijo'] else u'')]
            det.append(u'Daño %s: %s.' % (tipo_en_claro(arma['tipo']), trozos[0]))
            for m in r['mas']:
                det.append(u'Más %d %s%s.' % (m['dano'], tipo_en_claro(m['tipo']), (u' del ' + m['por']) if m['por'] else u''))
            if r.get('entra'):
                det.append({u'inmune': u'A eso es inmune.', u'resiste': u'Lo aguanta bien: la mitad.', u'vulnerable': u'Le duele el doble.'}[r['entra']])
            dd = [dict(lados=g['caras'], sale=n) for t in [td] + [m['tirada'] for m in r['mas']] for g in t['grupos'] for n in g['caidos']]
            cuenta = u' + '.join(str(d['sale']) for d in dd) + (u' %s %d' % (u'+' if td['fijo'] > 0 else u'−', abs(td['fijo'])) if td['fijo'] else u'')
            self.emite(dict(t='dado', q=a, a=b, dados=dd[:8], bien=1, r=u'%d de daño' % r['dano'], dano=1, cuenta=cuenta if len(dd) + bool(td['fijo']) > 1 else u''), estado=False)
        quien = u'Atacas' if yo else u'%s ataca' % self.el(a, 1)
        self.linea(dict(t=u'%s %s' % (quien, self.al(b) if b != self.E['yo'] else u'a %s' % self.nom(b)), q=a, n=natural, bien=int(r['toca']),
                        d=(r_corto + (u', y le quita%s %d' % (u's' if yo else u'', r['dano']) if r['dano'] else u'') if r['toca'] else r_corto),
                        det=u' '.join(det)))
        queda = self.c(b)
        con = u'su ' + di(arma['id'], 'armas').lower() if a in HEROES and not conjuro else arma['nombre']     # esto lo lee el modelo: en castellano
        if r['toca']:
            n = queda.ficha.pg_max
            fin = (u' y %s' % self._acaba_con(b)) if not queda.en_pie else (u'. Sigue en pie, muy mal' if queda.pg <= n * .34 else u'. Sigue en pie')
            self.hecho(u'%s le da%s %s con %s%s.' % (self.el(a, 1), u' de lleno' if r['critico'] or r['dano'] >= n * .5 else u'', self.al(b), con, fin))
        else:
            self.hecho(u'%s falla contra %s con %s%s.' % (self.el(a, 1), self.el(b), con,
                                                         u': el escudo de Elio lo para' if r.get('parado') else u' y casi se cae' if natural == 1 else u''))

    def _acaba_con(self, b):
        return u'lo deshace' if self.figs[b].get('mal') else (u'cae al suelo' if not self.c(b).muerto else u'cae y no se mueve')

    def _tras_dano(self, b, n, a='', critico=False):
        """Lo que pasa después de perder vida: caer, despertar del susto, perder el hilo."""
        if n > 0:
            self.quita_marca(b, 'expulsado')
            if self.quita_marca(b, 'quieto') and self.P['dicho']:
                self.linea(dict(s=u'%s vuelve a agarrar la cuerda. Ya no os oye.' % self.el(b, 1)))
                self.hecho(u'Al recibir el golpe, %s deja de escuchar y vuelve a pelear.' % self.el(b))
            self.emite(dict(t='herido', id=b, n=n, critico=int(critico)))
        if b not in self.figs:
            return
        c = self.c(b)
        if not c.en_pie:
            if self.figs[b].get('mal'):
                x, y = self.pos(b)
                self.E['restos'].append(dict(zona=self.E['zona'], x=x, y=y, a=self.figs[b]['mira'], t='sotana' if self.figs[b].get('fantasma') else 'costillas'))
                self._apunta_pelea()
                self.P['bichos'][b]['pg'] = 0
                self.quita_figura(b)
                self.emite(dict(t='cae', id=b))
            elif n > 0:
                self.quita_marca(b, 'esquiva', 'punteria', 'escondida')
                self.emite(dict(t='cae', id=b))
                self.linea(dict(s=(u'Caes. ' if b == self.E['yo'] else u'%s cae. ' % self.el(b, 1)) + (u'No se mueve.' if c.muerto and b != self.E['yo'] else
                                  u'Respiras, y nada más.' if b == self.E['yo'] else u'Todavía respira.')))
        self._sin_concentrarse()

    def _dana(self, a, b, tirada, tipo, parte=1.):
        """Daño que no viene de un golpe: una salvación fallada, un dardo, un frasco."""
        n, palabra = self.co.segun_tipo(self.nom(b), int(tirada['total'] * parte), tipo)
        self.co.dana(self.nom(b), n, de_quien=self.nom(a))
        return n, palabra

    def _salva(self, i, car, cd):
        suma, de = self._suma(i)
        t = tira_salvacion(self.c(i).ficha, car, cd, dados=self.p.dados, suma=suma, ventaja=1 if car == 'des' and self.marca(i, 'esquiva') else 0,
                           suerte=bool(HEROES.get(i, {}).get('suerte')))
        return t

    # ------------------------------------------------------------------ lo que puede hacer
    def cd(self, i):
        f = self.c(i).ficha
        return 8 + f.competencia() + f.mod(HEROES[i]['aptitud'])

    def cono(self, a, b, largo=3):
        """Las casillas de un abanico de `a` hacia `b`: tan ancho como largo, y sin atravesar paredes."""
        (x0, y0), (x1, y1) = self.pos(a), self.pos(b)
        lon = math.hypot(x1 - x0, y1 - y0) or 1
        ux, uy = (x1 - x0) / lon, (y1 - y0) / lon
        r = []
        for y in range(y0 - largo, y0 + largo + 1):
            for x in range(x0 - largo, x0 + largo + 1):
                dx, dy = x - x0, y - y0
                p, l = dx * ux + dy * uy, abs(dx * uy - dy * ux)
                if (dx or dy) and .4 < p <= largo + .3 and l <= p / 2 + .3 and self.se_ve((x0, y0), (x, y)):
                    r.append((x, y))
        return r

    def en_cono(self, a, b, largo=3):
        c = set(self.cono(a, b, largo))
        return [i for i in self.gente() if self.pos(i) in c]

    def opciones(self, i=None):
        """Todo lo que puede hacer en su turno, con lo que cuesta, a quién y, si no se puede, por qué."""
        i = i or self.turno_de()
        P, T, h, yo, f = self.P, self.P['turno'], HEROES.get(i, {}), self.pos(i), self.c(i).ficha
        malos, mios = self.rivales(i), [j for j in GRUPO if j in self.figs] if i in HEROES else []
        r = []
        al = self.alcance(i)

        def pon(ident, t, coste, blanco, blancos=(), ayuda=u'', no=u'', **k):
            if not no and not T.get(coste, 1):
                no = u'Ya has usado tu acción.' if coste == 'accion' else u'Ya has usado tu acción adicional.'
            if not no and blanco in ('enemigo', 'aliado') and not blancos:
                no = u'No tienes a nadie a mano.' if blanco == 'aliado' else u'Desde aquí no llegas a nadie.'
            r.append(dict(id=ident, t=t, coste=coste, blanco=blanco, blancos=list(blancos), ayuda=ayuda, si=int(not no), no=no, **k))
        a_mano = lambda e, d=1: any(self.cerca(k, self.pos(e)) <= d for k in al)
        for a in getattr(self.c(i), 'ataques', []):
            n = di(a['id'], 'armas') if i in HEROES else a['nombre']
            if a['lejos']:
                b = [e for e in malos if self.cerca(yo, self.pos(e)) <= a['alcance'][-1] and self.se_ve(yo, self.pos(e))]
            else:
                b = [e for e in malos if a_mano(e, a['alcance'][0]) or a.get('arroja') and self.cerca(yo, self.pos(e)) <= a['arroja'][-1] and self.se_ve(yo, self.pos(e))]
            pon('arma:' + a['id'], n, 'accion', 'enemigo', b, g='arma', lejos=int(a['lejos']),
                ayuda=(u'De lejos, hasta %d casillas.' % a['alcance'][0] if a['lejos'] else u'De cerca, o lanzada hasta %d casillas.' % a['arroja'][0] if a.get('arroja') else
                       u'De cerca. Si hace falta, te acercas.') + (
                    u' Le quitas %s.' % a['dano'].replace('d', u'd') if i in HEROES else u''), veces=a['veces'])
        if i not in HEROES:
            return r
        n = self.nom(i)
        libres = self.p.magia.libres(n)
        for con in [c for c in ORDEN_CONJUROS if c in h.get('conjuros', ())]:
            k, nivel = CONJUROS[con], self._nivel(con)
            no = u'' if not nivel or libres.get(nivel) else u'No te quedan conjuros de ese nivel.'
            if nivel and T.get('hueco') and not no:
                no = u'Solo uno de los que se gastan por turno.'
            if k['blanco'] == 'enemigo':
                b = [e for e in malos if self.cerca(yo, self.pos(e)) <= k['alcance'] and self.se_ve(yo, self.pos(e))]
            elif k['blanco'] == 'aliado':
                b = [j for j in mios if not self.c(j).muerto and self.c(j).pg < self.c(j).ficha.pg_max and (
                    self.cerca(yo, self.pos(j)) <= k['alcance'] and self.se_ve(yo, self.pos(j)) if k['alcance'] > 1 else j == i or a_mano(j))]
            else:
                b = []
            if con == 'Spiritual Weapon' and self.marca(i, 'arma_espiritual'):
                nivel, no = 0, u''
            if con == 'Bless' and self.marca(i, 'bendecido') or con == 'Bless' and any(self.marca(j, 'bendecido') for j in mios):
                no = no or u'Ya estáis bendecidos.'
            pon('conjuro:' + con, di(con, 'conjuros'), k['coste'], k['blanco'], b, k['ayuda'], no, g='conjuro', nivel=nivel, quedan=libres.get(nivel, 0) if nivel else None,
                cono=dict((e, self.en_cono(i, e)) for e in b) if k['hace'] == 'cono' else None)
        R = self.E['recursos'][i]
        if 'aliento' in R:
            pon('aliento', u'Tomar aliento', 'adicional', 'nadie', ayuda=u'Recuperas vida: 1d10 + %d.' % f.nivel, g='clase', quedan=R['aliento'],
                no=u'Ya no te queda.' if not R['aliento'] else u'No tienes ni un rasguño.' if f.pg >= f.pg_max else u'')
        if 'subita' in R:
            pon('subita', u'Acción súbita', 'gratis', 'nadie', ayuda=u'Otra acción, ahora mismo.', g='clase', quedan=R['subita'],
                no=u'Ya la has usado. Vuelve al descansar.' if not R['subita'] else u'Todavía tienes tu acción.' if T['accion'] else u'')
        if h.get('furtivo'):
            pon('punteria', u'Apuntar', 'adicional', 'nadie', ayuda=u'Si no te mueves, tu próximo ataque es más fácil.', g='clase',
                no=u'Ya te has movido.' if T['andado'] else u'')
            vista = [e for e in malos if self.se_ve(yo, self.pos(e))]
            pon('esconderse', u'Esconderte', 'adicional', 'nadie', ayuda=u'Detrás de una columna, si no te ve nadie. Desde ahí atacas a traición.', g='clase',
                no=u'Te están viendo.' if vista else u'')
        if 'canalizar' in R:
            cerca = [e for e in malos if self.cerca(yo, self.pos(e)) <= 6 and self.se_ve(yo, self.pos(e))]
            pon('expulsar', u'Expulsar muertos vivientes', 'accion', 'nadie', cerca, u'Todos los muertos a nueve metros salen corriendo, si no aguantan.', g='clase',
                quedan=R['canalizar'], no=u'Ya no te queda. Vuelve al descansar.' if not R['canalizar'] else u'No hay ninguno tan cerca.' if not cerca else u'')
        d = self.P and self.av.RITO
        if d and P['id'] == d['pelea']:
            jefe = next((e for e in malos if self.figs[e]['jefe']), None)
            if self.vale(d['pide']) and jefe and not P['dicho']:
                pon('rito:nombre', d['nombre'], 'accion', 'nadie', ayuda=u'Ahora sabéis cómo se llama.', g='rito', no=u'' if self.se_ve(yo, self.pos(jefe)) else u'No te ve.')
            if P['dicho']:
                llega = [k for k in al if any(self.cerca(k, o) <= 1 for o in self._casillas_de(d['cosa']))]
                pon('rito:tocar', d['tocar'], 'accion', 'nadie', g='rito', no=d['suena'] if P.get('toco') == P['ronda'] else u'' if llega else u'La campana queda lejos.',
                    ayuda=u'Tres veces, una por ronda. Lleváis %d.%s' % (P['toques'], u'' if self.tiene(d['objeto']) else u' Sin badajo hay que darle a pulso.'))
        for nombre, coste in ((u'esquivar', 'accion'), (u'correr', 'accion'), (u'retirarse', 'accion')):
            c = 'adicional' if h.get('furtivo') and nombre != u'esquivar' and T['adicional'] else coste
            pon(nombre, dict(esquivar=u'Esquivar', correr=u'Correr', retirarse=u'Retirarse')[nombre], c, 'nadie', g='maniobra',
                ayuda=dict(esquivar=u'Hasta tu próximo turno es más difícil darte.', correr=u'Te mueves el doble.',
                           retirarse=u'Este turno te puedes ir sin que te peguen.')[nombre], no=u'Ya lo has hecho.' if nombre == 'retirarse' and self.marca(i, 'retirada') else u'')
        pon('ayudar', u'Ayudar', 'accion', 'enemigo', [e for e in malos if a_mano(e)], u'Distraes a un enemigo y al siguiente de los tuyos le es más fácil darle.', g='maniobra')
        caidos = [j for j in mios if not self.c(j).muerto and self.c(j).inconsciente and not self.c(j).estable and a_mano(j)]
        if caidos:
            pon('atender', u'Atender a quien ha caído', 'accion', 'aliado', caidos, u'Para que no se muera.', g='maniobra')
        q = self.tiene(POCION)
        if q:
            pon('pocion', POCION, 'adicional', 'aliado', [j for j in mios if not self.c(j).muerto and self.c(j).pg < self.c(j).ficha.pg_max and (j == i or a_mano(j))],
                u'Recupera 2d4 + 2 de vida. Para ti o para quien tengas al lado.', g='cosa', quedan=q)
        q = self.tiene(AGUA)
        if q:
            pon('agua', AGUA, 'accion', 'enemigo', [e for e in malos if self.cerca(yo, self.pos(e)) <= 4 and self.se_ve(yo, self.pos(e))],
                u'Se la tiras a un muerto, a seis metros como mucho. Quema.', g='cosa', quedan=q)
        return r

    @staticmethod
    def _nivel(con):
        from magia import conjuro
        return conjuro(con)['nivel']

    # ------------------------------------------------------------------ hacerlo
    def usa(self, i, ident, blanco=None, junto=None):
        """Hace una de las opciones. Es la única puerta: comprueba, cobra y resuelve.

        `junto` es la casilla desde la que pegar si hay que acercarse; sin ella se elige la que
        menos golpes cuesta y menos hace andar.
        """
        o = next((x for x in self.opciones(i) if x['id'] == ident), None)
        if o is None:
            raise NoSePuede(u'Eso no lo puedes hacer ahora.')
        if not o['si']:
            raise NoSePuede(o['no'])
        if o['blanco'] in ('enemigo', 'aliado') and blanco not in o['blancos']:
            raise NoSePuede(u'A ese no llegas.')
        k = CONJUROS.get(ident[8:]) if ident.startswith('conjuro:') else None
        T, P = self.P['turno'], self.P
        if o['blanco'] == 'casilla':
            blanco = tuple(blanco) if isinstance(blanco, (list, tuple)) else ()
            if len(blanco) != 2 or not all(isinstance(z, int) for z in blanco) or not self.libre(*blanco) or self.cerca(self.pos(i), blanco) > k['alcance'] or not self.se_ve(self.pos(i), blanco):
                raise NoSePuede(u'Ahí no puedes aparecer.')
        # acercarse antes, si hace falta
        toca = (1 if ident in ('ayudar', 'atender', 'pocion') or (k and k['alcance'] == 1) else
                next(a['alcance'][0] for a in self.c(i).ataques if 'arma:' + a['id'] == ident) if ident.startswith('arma:') and not o['lejos'] else None)
        if toca and ident.startswith('arma:') and not any(self.cerca(q, self.pos(blanco)) <= toca for q in self.alcance(i)):
            toca = None                                          # no llega andando: la lanza
        if toca and blanco != i and self.cerca(self.pos(i), self.pos(blanco)) > toca:
            if not self._acercate(i, lambda q: self.cerca(q, self.pos(blanco)) <= toca, junto):
                return
        if ident == 'rito:tocar' and not any(self.cerca(self.pos(i), c) <= 1 for c in self._casillas_de(self.av.RITO['cosa'])):
            if not self._acercate(i, lambda q: any(self.cerca(q, c) <= 1 for c in self._casillas_de(self.av.RITO['cosa'])), junto):
                return
        if o['coste'] in ('accion', 'adicional'):
            T[o['coste']] -= 1
        if ident.startswith('arma:'):
            arma = next(a for a in self.c(i).ataques if 'arma:' + a['id'] == ident)
            for _ in range(arma['veces'] if i not in HEROES else 1):
                if self.P and blanco in self.figs and self.c(blanco).en_pie and self.en_pie(i):
                    self._golpe(i, blanco, arma)
        elif k:
            self._conjura(i, ident[8:], k, blanco)
        else:
            getattr(self, '_h_' + re.sub(r'\W', '_', ident))(i, blanco)

    def _acercate(self, i, vale, junto=None):
        al = self.alcance(i)
        sitios = [q for q in al if vale(q) and (junto is None or q == tuple(junto))] or [q for q in al if vale(q)]
        if not sitios:
            raise NoSePuede(u'Hasta ahí no llegas en este turno.')

        def cuesta(q):
            cam = self.camino(al, q)
            return (sum(len(self.quien_pega_al_irse(i, a, b)) for a, b in zip(cam, cam[1:])), al[q][0],
                    sum(1 for e in self.rivales(i) if self.cerca(self.pos(e), q) <= 1), q)
        return self.anda(i, min(sitios, key=cuesta))

    def _conjura(self, i, con, k, b):
        n, nivel, T, f = self.nom(i), self._nivel(con), self.P['turno'], self.c(i).ficha
        nombre, d = di(con, 'conjuros'), self.p.dados
        ya = k['hace'] == 'arma' and self.marca(i, 'arma_espiritual')
        if nivel and not ya:
            T['hueco'] = 1
            self.p.magia.lanza(n, con)
            self.P.pop('avisa_' + con, None)
            self._sin_concentrarse()
        quien = (u'Lanzas %s' if i == self.E['yo'] else self.el(i, 1) + u' lanza %s') % nombre.lower()
        mod = f.mod(HEROES[i]['aptitud'])
        arma = dict(id=con, nombre=nombre.lower(), bono=f.competencia() + mod, dano=k.get('dano'), tipo=k.get('tipo'), mas=[], lejos=True, alcance=[k['alcance']])
        if k['hace'] == 'ataca':
            for _ in range(k.get('veces', 1)):
                if b not in self.figs or not self.c(b).en_pie:
                    otros = [e for e in self.rivales(i) if self.se_ve(self.pos(i), self.pos(e))]
                    if not otros:
                        break
                    b = min(otros, key=lambda e: self.cerca(self.pos(i), self.pos(e)))
                r = self._golpe(i, b, arma, conjuro=True)
                if r['toca'] and k.get('marca') and self.P and self.en_pie(b):
                    self.pon_marca(k['marca'], b, i, ['inicio' if k['marca'] == 'lento' else 'fin', i], vence=1)
        elif k['hace'] == 'arma':
            if not ya:
                self.pon_marca('arma_espiritual', i, i, None, sostiene=con)
            arma.update(dano='%s%+d' % (k['dano'], mod), lejos=False, alcance=[99], nombre=u'el martillo de luz')
            self._golpe(i, b, arma, conjuro=True)
        elif k['hace'] == 'dardos':
            t = [d.dano(k['dano'], motivo=nombre) for _ in range(k['veces'])]
            self.emite(dict(t='golpe', id=i, a=b, lejos=1, conjuro=con, veces=k['veces']), estado=False)
            n1, palabra = self._dana(i, b, dict(total=sum(x['total'] for x in t)), k['tipo'])
            if i == self.E['yo']:
                self.emite(dict(t='dado', q=i, dados=[dict(lados=4, sale=x['grupos'][0]['caidos'][0]) for x in t], bien=1, r=u'%d de daño' % n1, dano=1), estado=False)
            self.linea(dict(t=u'%s contra %s' % (quien, self.el(b)), d=u'Le quita%s %d' % (u's' if i == self.E['yo'] else u'', n1), q=i, bien=1,
                            det=u'Los dardos no fallan. %s.' % u' + '.join(str(x['total']) for x in t)))
            self.hecho(u'%s lanza tres dardos de luz contra %s y no falla ninguno%s.' % (self.el(i, 1), self.el(b), u' y ' + self._acaba_con(b) if not self.c(b).en_pie else u''))
            self._tras_dano(b, n1, i)
        elif k['hace'] in ('salva', 'cono'):
            blancos = [b] if k['hace'] == 'salva' else self.en_cono(i, b, k['alcance'])
            t = d.dano(k['dano'], motivo=nombre)
            self.emite(dict(t='golpe', id=i, a=b, lejos=1, conjuro=con, casillas=[list(q) for q in self.cono(i, b, k['alcance'])] if k['hace'] == 'cono' else None), estado=False)
            if i == self.E['yo']:
                self.emite(dict(t='dado', q=i, dados=[dict(lados=g['caras'], sale=n1) for g in t['grupos'] for n1 in g['caidos']], bien=1, r=u'%d si no se apartan' % t['total']
                                if k['hace'] == 'cono' else u'%d si no se aparta' % t['total'], dano=1), estado=False)
            for q in blancos:
                s = self._salva(q, k['salva'], self.cd(i))
                parte = 1. if not s['pasa'] else .5 if k['hace'] == 'cono' else 0.
                n1, palabra = self._dana(i, q, t, k['tipo'], parte) if parte else (0, u'')
                self.linea(dict(t=u'%s contra %s' % (quien, self.el(q)), d=(u'Se aparta%s' % (u' a medias, y pierde %d' % n1 if n1 else u'') if s['pasa'] else u'Le da, y pierde %d' % n1),
                                q=i, n=s['natural'], bien=int(not s['pasa']),
                                det=u'Para apartarse saca %d %+d = %d y le hacía falta %d. Daño %s: %d.' % (s['natural'], s['total'] - s['natural'], s['total'], self.cd(i),
                                                                                                         tipo_en_claro(k['tipo']), t['total'])))
                self.hecho(u'%s lanza %s y %s %s.' % (self.el(i, 1), nombre.lower(), self.el(q), u'se aparta' + (u' a medias' if n1 else u' a tiempo') if s['pasa'] and self.c(q).en_pie
                                                      else u'arde y ' + self._acaba_con(q) if not self.c(q).en_pie else u'se lo lleva de lleno'))
                self._tras_dano(q, n1, i)
        elif k['hace'] == 'cura':
            t = d.tira(k['dados'], motivo=nombre)
            self._cura(i, b, t['total'] + mod + 2 + nivel, quien + (u' sobre %s' % self.el(b) if b != i else u''), [n1 for n1 in t['grupos'][0]['caidos']], mod + 2 + nivel)
        elif k['hace'] == 'bendice':
            van = sorted([j for j in GRUPO if self.en_pie(j) and self.cerca(self.pos(i), self.pos(j)) <= k['alcance']], key=BENDECIR.index)[:3]
            for j in van:
                self.pon_marca('bendecido', j, i, None, sostiene=con)
            self.linea(dict(t=quien, d=u'Bendice a %s' % lista([self.el(j) for j in van]), q=i, bien=1, det=u'Suman 1d4 al atacar y al aguantar, mientras Durn no pierda el hilo.'))
            self.hecho(u'%s bendice a %s.' % (self.el(i, 1), lista([self.el(j) for j in van])))
            self.emite(dict(t='bendice', id=i, a=van))
        elif k['hace'] == 'salta':
            de = self.pos(i)
            self.pon_en(i, *b)
            self.linea(dict(s=u'%s desaparece en una niebla de plata y sale al otro lado.' % self.el(i, 1)))
            self.hecho(u'%s desaparece en una niebla de plata y sale en otro sitio de la sala.' % self.el(i, 1))
            self.emite(dict(t='salta', id=i, de=list(de), a=list(b)))

    def _cura(self, i, b, n, que, caidos=(), fijo=0):
        estaba = self.c(b).pg
        self.co.cura(self.nom(b), n)
        n = self.c(b).pg - estaba
        if i == self.E['yo'] and caidos:
            self.emite(dict(t='dado', q=i, dados=[dict(lados=4 if max(caidos) <= 4 else 10 if len(caidos) == 1 else 8, sale=x) for x in caidos], bien=1, r=u'+%d de vida' % n, dano=1), estado=False)
        self.emite(dict(t='cura', id=b, n=n, de=i))
        if estaba <= 0:
            self.emite(dict(t='levanta', id=b))
        self.linea(dict(t=que, d=u'%s recupera %d%s' % (self.el(b, 1) if b != self.E['yo'] else u'Recuperas', n, u' y se levanta' if estaba <= 0 else u'')
                        if b != self.E['yo'] else u'Recuperas %d%s' % (n, u' y te levantas' if estaba <= 0 else u''), q=i, bien=1,
                        det=u'%s%s.' % (u' + '.join(str(x) for x in caidos), u' %+d' % fijo if fijo else u'') if caidos else u''))
        self.hecho(u'%s cura a %s%s.' % (self.el(i, 1), self.el(b) if b != i else (u'sí misma' if self.figs[i].get('ella') else u'sí mismo'), u', que estaba en el suelo y se levanta' if estaba <= 0 else u''))

    def _h_esquivar(self, i, b):
        self.pon_marca('esquiva', i, i, ['inicio', i])
        self.linea(dict(t=u'Te pones en guardia' if i == self.E['yo'] else u'%s se pone en guardia' % self.el(i, 1), d=u'Es más difícil darle' if i != self.E['yo'] else u'Es más difícil darte', q=i, bien=1, det=u'Hasta su próximo turno.'))
        self.hecho(u'%s se pone en guardia.' % self.el(i, 1))
        self.emite(dict(t='guardia', id=i))

    def _h_correr(self, i, b):
        T = self.P['turno']
        T['mov'] += T['pasos']
        self.linea(dict(s=u'%s echa a correr: %d casillas.' % (self.el(i, 1), T['mov']) if i != self.E['yo'] else u'Echas a correr. Te quedan %d casillas.' % T['mov']))
        self.emite(dict(t='nota'))

    def _h_retirarse(self, i, b):
        self.pon_marca('retirada', i, i, ['fin', i])
        self.linea(dict(s=u'%s baja el arma un palmo y busca por dónde irse.' % self.el(i, 1) if i != self.E['yo'] else u'Buscas por dónde irte. Este turno nadie te pega al moverte.'))
        self.emite(dict(t='nota'))

    def _h_ayudar(self, i, b):
        self.pon_marca('distraido', b, i, ['inicio', i])
        self.linea(dict(t=u'Distraes %s' % self.al(b) if i == self.E['yo'] else u'%s distrae %s' % (self.el(i, 1), self.al(b)), d=u'Al siguiente de los tuyos le es más fácil', q=i, bien=1, det=u''))
        self.hecho(u'%s distrae %s para que otro acierte.' % (self.el(i, 1), self.al(b)))
        self.emite(dict(t='golpe', id=i, a=b, lejos=0, conjuro='', amago=1))

    def _h_atender(self, i, b):
        s = self._cansancio(i)
        t = tira_prueba(self.c(i).ficha, u'Medicina', 10, dados=self.p.dados, suma=s)
        if t['pasa']:
            self.c(b).estable = True
            self.c(b).olvida_muerte()
        self.linea(dict(t=u'%s atiende a %s' % (self.el(i, 1), self.el(b)) if i != self.E['yo'] else u'Atiendes a %s' % self.el(b), n=t['natural'], q=i, bien=int(t['pasa']),
                        d=u'Ya no se muere' if t['pasa'] else u'No hay manera', det=u'%d en el dado %+d = %d. Hacía falta 10.' % (t['natural'], t['total'] - t['natural'], t['total'])))
        self.hecho(u'%s %s a %s en el suelo.' % (self.el(i, 1), u'estabiliza' if t['pasa'] else u'no consigue estabilizar', self.el(b)))
        self.emite(dict(t='nota'))

    def _h_aliento(self, i, b):
        self.E['recursos'][i]['aliento'] -= 1
        t, f = self.p.dados.tira('1d10', motivo=u'tomar aliento'), self.c(i).ficha
        self._cura(i, i, t['total'] + f.nivel, u'Tomas aliento' if i == self.E['yo'] else u'%s toma aliento' % self.el(i, 1), t['grupos'][0]['caidos'], f.nivel)

    def _h_subita(self, i, b):
        self.E['recursos'][i]['subita'] -= 1
        self.P['turno']['accion'] += 1
        self.linea(dict(s=u'%s aprieta los dientes. Otra vez.' % self.el(i, 1) if i != self.E['yo'] else u'Aprietas los dientes. Tienes otra acción.'))
        self.hecho(u'%s saca fuerzas y ataca otra vez.' % self.el(i, 1))
        self.emite(dict(t='nota'))

    def _h_punteria(self, i, b):
        self.P['turno']['mov'] = 0
        self.pon_marca('punteria', i, i, ['fin', i])
        self.linea(dict(s=u'%s contiene la respiración y apunta.' % self.el(i, 1) if i != self.E['yo'] else u'Contienes la respiración y apuntas.'))
        self.emite(dict(t='nota'))

    def _h_esconderse(self, i, b):
        t = tira_prueba(self.c(i).ficha, u'Sigilo', 15, dados=self.p.dados, suma=self._cansancio(i), suerte=True)
        if t['pasa']:
            self.pon_marca('escondida', i, i, ['fin', i], vence=1)
        self.linea(dict(t=u'%s se esconde' % self.el(i, 1) if i != self.E['yo'] else u'Te escondes', n=t['natural'], q=i, bien=int(t['pasa']), d=u'Nadie sabe dónde está' if t['pasa'] else u'Se oye un paso',
                        det=u'%d en el dado %+d = %d. Hacía falta 15.' % (t['natural'], t['total'] - t['natural'], t['total'])))
        self.emite(dict(t='nota'))

    def _h_expulsar(self, i, b):
        self.E['recursos'][i]['canalizar'] -= 1
        self.emite(dict(t='expulsa', id=i))
        huyen, aguantan = [], []
        for e in [e for e in self.rivales(i) if self.cerca(self.pos(i), self.pos(e)) <= 6 and self.se_ve(self.pos(i), self.pos(e))]:
            s = self._salva(e, 'sab', self.cd(i))
            (aguantan if s['pasa'] else huyen).append(e)
            if not s['pasa']:
                self.pon_marca('expulsado', e, i, None)
        self.linea(dict(t=u'%s levanta el símbolo' % self.el(i, 1) if i != self.E['yo'] else u'Levantas el símbolo', q=i, bien=int(bool(huyen)),
                        d=u'Huye%s %s' % (u'n' if len(huyen) > 1 else u'', lista([self.el(e) for e in huyen])) if huyen else u'No se mueve ninguno',
                        det=u'Cada uno tira para aguantar y le hace falta %d. Aguantan: %s.' % (self.cd(i), lista([self.el(e) for e in aguantan]) or u'ninguno')))
        self.hecho(u'%s levanta el símbolo sagrado y %s.' % (self.el(i, 1), u'%s sale%s huyendo' % (lista([self.el(e) for e in huyen]), u'n' if len(huyen) > 1 else u'') if huyen else u'los muertos no se mueven'))

    def _h_pocion(self, i, b):
        self.gasta(POCION)
        t = self.p.dados.tira('2d4', motivo=u'poción')
        self._cura(i, b, t['total'] + 2, (u'Bebes una poción' if b == i else u'Le das una poción a %s' % self.el(b)) if i == self.E['yo'] else
                   (u'%s bebe una poción' % self.el(i, 1) if b == i else u'%s le da una poción a %s' % (self.el(i, 1), self.el(b))), t['grupos'][0]['caidos'], 2)

    def _h_agua(self, i, b):
        self.gasta(AGUA)
        f = self.c(i).ficha
        cd = 8 + f.competencia() + f.mod('des')
        t, s = self.p.dados.dano('2d8', motivo=AGUA), self._salva(b, 'des', cd)
        self.emite(dict(t='golpe', id=i, a=b, lejos=1, conjuro='agua'), estado=False)
        n = 0
        if not s['pasa']:
            n, _ = self._dana(i, b, t, 'Radiant')
        self.linea(dict(t=(u'Le tiras el agua bendita %s' if i == self.E['yo'] else self.el(i, 1) + u' le tira el agua bendita %s') % self.al(b), q=i, n=s['natural'], bien=int(not s['pasa']),
                        d=u'Le quema: pierde %d' % n if not s['pasa'] else u'El frasco se rompe contra la pared', det=u'Para apartarse saca %d y le hacía falta %d.' % (s['total'], cd)))
        self.hecho(u'%s tira un frasco de agua bendita %s y %s.' % (self.el(i, 1), self.al(b), (u'le quema' + (u' y ' + self._acaba_con(b) if not self.c(b).en_pie else u'')) if n else u'falla'))
        self._tras_dano(b, n, i)

    # ------------------------------------------------------------------ el rito
    def _h_rito_nombre(self, i, b):
        d, P = self.av.RITO, self.P
        jefe = next(e for e in self.rivales(i) if self.figs[e]['jefe'])
        P['dicho'] = P['ronda']                                  # en qué ronda se dijo: los compañeros esperan a que quien juega toque
        self.pon_marca('quieto', jefe, i, None)
        self.emite(dict(t='nombre', id=i, a=jefe))
        self.cuenta_escrito(d['dicho'])
        self.linea(dict(s=d['ahora']))
        self.hecho(u'%s dice en voz alta el nombre del campanero, Tobías Arce, y él deja de pelear y escucha. Faltan tres toques de campana, y hay que dejar que se calle entre uno y otro.' % self.el(i, 1))

    def _h_rito_tocar(self, i, b):
        d, P = self.av.RITO, self.P
        bien = True
        if not self.tiene(d['objeto']):
            t = tira_prueba(self.c(i).ficha, d['tira'][0], d['tira'][1], dados=self.p.dados, suma=self._cansancio(i), ventaja=1 if d['tira'][0] in HEROES[i].get('ventaja_en', ()) else 0)
            bien = t['pasa']
            if i == self.E['yo']:
                self.emite(dict(t='dado', q=i, dados=[dict(lados=20, sale=t['natural'])], bien=int(bien), r=u'Suena' if bien else u'No suena'), estado=False)
        if not bien:
            self.cuenta_escrito(d['falla'])
            self.hecho(u'%s golpea la campana y no suena como debe.' % self.el(i, 1))
            return
        P['toques'], P['toco'] = P['toques'] + 1, P['ronda']
        self.emite(dict(t='campana', limpia=P['toques']))
        self.cuenta_escrito(d['toque'][P['toques'] - 1])
        self.hecho(u'%s toca la campana por Tobías Arce. Va el toque %d de tres.' % (self.el(i, 1), P['toques']))
        for e in self.rivales(i):
            if not self.figs[e]['jefe']:
                self.pon_marca('duda', e, i, ['fin', e])
        if P['toques'] >= d['toques']:
            for e in list(self.rivales(i)):
                self.emite(dict(t='descansa', id=e), estado=False)
            self._gana(por_rito=True)

    # ------------------------------------------------------------------ lo que se le ocurra
    EFECTOS = {'derribar': u'tirarlo al suelo', 'empujar': u'empujarlo', 'estorbar': u'estorbarle', 'distraer': u'distraerlo', 'danar': u'hacerle daño', 'nada': u''}

    def improvisa(self, i, que, efecto, b, habilidad, dificultad):
        """Una ocurrencia escrita a mano. Cuesta la acción, se tira, y si sale tiene un efecto de esta lista."""
        T = self.P['turno']
        if not T['accion']:
            raise NoSePuede(u'Ya has usado tu acción en este turno.')
        if b is not None and b not in self.rivales(i):
            b = None
        if efecto != 'nada' and b is None:
            cerca = sorted(self.rivales(i), key=lambda e: self.cerca(self.pos(i), self.pos(e)))
            b = cerca[0] if cerca else None
        if b is not None and efecto in ('derribar', 'empujar', 'estorbar') and self.cerca(self.pos(i), self.pos(b)) > 1:
            if any(self.cerca(q, self.pos(b)) <= 1 for q in self.alcance(i)):
                if not self._acercate(i, lambda q: self.cerca(q, self.pos(b)) <= 1):
                    return None
            elif self.cerca(self.pos(i), self.pos(b)) > 6:
                raise NoSePuede(u'Está demasiado lejos para eso.')
        T['accion'] -= 1
        t = self.tirada(i, habilidad, dificultad) if habilidad and habilidad != 'ninguna' else None
        bien = t is None or t['pasa']
        if bien and b is not None and efecto != 'nada':
            if efecto == 'derribar':
                self.p.condiciones.pon(self.nom(b), 'Prone', fuente=que[:60])
            elif efecto == 'empujar':
                (x0, y0), (x1, y1) = self.pos(i), self.pos(b)
                dx, dy, cam = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0), [(x1, y1)]
                while len(cam) < 3 and self.libre(cam[-1][0] + dx, cam[-1][1] + dy):
                    cam.append((cam[-1][0] + dx, cam[-1][1] + dy))
                if len(cam) > 1:
                    self.pon_en(b, *cam[-1])
                    self.emite(dict(t='mueve', mueve=[dict(id=b, camino=[list(q) for q in cam])], empujon=1))
                else:
                    self.p.condiciones.pon(self.nom(b), 'Prone', fuente=que[:60])
            elif efecto == 'estorbar':
                self.pon_marca('debilitado', b, i, ['fin', b])
            elif efecto == 'distraer':
                self.pon_marca('distraido', b, i, ['inicio', i])
            elif efecto == 'danar':
                n, _ = self._dana(i, b, self.p.dados.dano('1d6', motivo=u'improvisado'), 'Bludgeoning')
                self.linea(dict(s=u'%s pierde %d.' % (self.el(b, 1), n)))
                self._tras_dano(b, n, i)
        self.hecho(u'%s intenta esto: «%s». %s%s' % (self.el(i, 1), que, u'LO CONSIGUE' if bien else u'NO LO CONSIGUE',
                                                    u', y logra %s: %s.' % (self.EFECTOS[efecto], self.el(b)) if bien and b is not None and efecto != 'nada' else u'.'))
        self.emite(dict(t='nota'))
        return bien

    def estados(self, i):
        """Lo que se ve encima de cada figura."""
        r = []
        if self.P:
            r = [ESTADO[m['que']] for m in self.P['marcas'] if m['en'] == i and m['que'] in ESTADO]
            if i in HEROES and self.co and self.c(i).inconsciente:
                r.append(u'En el suelo')
        r += [condicion(c) for c in self.p.condiciones.de(self.nom(i)) if c not in ('Unconscious', 'Incapacitated', 'Prone')]
        if self.p.condiciones.puesta(self.nom(i), 'Prone'):
            r.append(u'Derribado')
        ella = self.figs[i].get('ella')
        return [DE_ELLA.get(x, re.sub('([ai]d)o$', r'\1a', x)) if ella else x for x in dict.fromkeys(r)]
