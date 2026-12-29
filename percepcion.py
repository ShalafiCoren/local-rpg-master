# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            que sabe cada personaje de donde esta y de que tiene alrededor
  CD_ESCONDERSE     la dificultad de la accion de Esconderse, del SRD
  MEJOR_LUZ         la luz sube un escalon si ves en la oscuridad
  luz_efectiva()    la luz que percibe UNA criatura, no la del sitio
  Percepcion        las cosas del mundo, quien esta escondido y lo que cada uno sabe
  prueba_todo()     los controles
  main()            linea de ordenes

---

La percepcion: lo que cada personaje sabe de su alrededor.

**LO QUE HAY Y LO QUE SE VE NO SON LO MISMO, Y ESA ES TODA LA IDEA.** El mundo sabe la
verdad: quien esta en cada sitio y que hay tirado por ahi. Un personaje solo conoce una
parte, y esa parte depende de la luz, de si ve en la oscuridad, y de si alguien se ha
escondido bien. Si el modelo recibe la verdad entera, los personajes saben cosas que no
deberian saber, y eso no da error: solo hace que la partida no tenga sentido.

**LAS REGLAS SALEN DEL SRD 5.2.1, LEIDAS DEL PDF Y NO DE MEMORIA:**

  - *"In a Lightly Obscured area —such as an area with Dim Light— you have Disadvantage
    on Wisdom (Perception) checks that rely on sight."*
  - *"A Heavily Obscured area —such as an area with Darkness— is opaque. You have the
    Blinded condition when trying to see something there."*
  - Vision en la oscuridad: *"you can see in Dim Light within a specified range as if it
    were Bright Light and in Darkness within that range as if it were Dim Light."*
  - Esconderse: *"you must succeed on a DC 15 Dexterity (Stealth) check... Make note of
    your check's total, which is the DC for a creature to find you with a Wisdom
    (Perception) check."* Y se deja de estar escondido al hacer un ruido mas alto que un
    susurro, al atacar, al lanzar un conjuro con componente verbal, o cuando te
    encuentran.

**LA SIMPLIFICACION QUE HAY, DICHA PARA QUE NADIE LA SUPONGA.** El mundo es un grafo
de habitaciones y no hay distancias. Asi que la vision en la oscuridad se aplica a la
habitacion entera: si la tienes, el sitio cuenta un escalon mejor iluminado, sin mirar
los pies de alcance. El alcance ya se guarda en la ficha, asi que el dia que haya
coordenadas se afina aqui y no hay que tocar los personajes.

**LO QUE SE RECUERDA ES OTRA TABLA.** Ver algo y saberlo no es lo mismo: un personaje que
estuvo en la cripta sabe que existe aunque ahora este en su casa. Por eso hay una tabla
de lo sabido, aparte de lo que se ve ahora mismo.

    python percepcion.py --ejemplo    dos personajes, una cueva y alguien escondido
    python percepcion.py --prueba     pasa los controles
"""

import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
from dados import Dados                                               # noqa: E402
from ficha import Ficha                                               # noqa: E402
from mundo import LUCES, Mundo                                        # noqa: E402
from reglas import tira_prueba                                        # noqa: E402

CD_ESCONDERSE = 15          # DC 15 Dexterity (Stealth), literal del SRD

# la luz sube un escalon para quien ve en la oscuridad
MEJOR_LUZ = {'oscuridad': 'tenue', 'tenue': 'brillante', 'brillante': 'brillante'}

# que clases de cosa se pueden recordar
# `salida` ESTA POR UN MOTIVO. Entrar en una habitacion a oscuras dejaba al personaje
# encerrado: `ve()` no devuelve salidas cuando esta ciego, asi que ni siquiera veia la
# puerta por la que acababa de entrar.
# La regla que lo arregla es la de sentido comun: **te acuerdas de la puerta que acabas de
# cruzar**. Se guarda como sabido —no como visto— y por eso hace falta esta clase.
CLASES = ('lugar', 'persona', 'cosa', 'hecho', 'salida')

ESQUEMA = """
CREATE TABLE IF NOT EXISTS cosas (
  id           TEXT PRIMARY KEY,
  nombre       TEXT NOT NULL,
  descripcion  TEXT NOT NULL DEFAULT '',
  lugar        TEXT REFERENCES lugares(id) ON DELETE CASCADE,
  oculta       INTEGER NOT NULL DEFAULT 0,
  cd_encontrar INTEGER NOT NULL DEFAULT 15,
  creado       REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS escondidos (
  quien TEXT PRIMARY KEY,
  lugar TEXT NOT NULL,
  cd    INTEGER NOT NULL,
  desde REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sabido (
  quien      TEXT NOT NULL,
  clase      TEXT NOT NULL,
  referencia TEXT NOT NULL,
  nota       TEXT NOT NULL DEFAULT '',
  cuando     REAL NOT NULL,
  PRIMARY KEY (quien, clase, referencia)
);
CREATE INDEX IF NOT EXISTS cosas_por_lugar ON cosas(lugar);
CREATE INDEX IF NOT EXISTS escondidos_por_lugar ON escondidos(lugar);
"""


def luz_efectiva(luz_del_sitio, vision_oscuridad=0):
    """La luz que percibe una criatura. No es la del sitio si ve en la oscuridad."""
    if luz_del_sitio not in LUCES:
        raise ValueError('luz desconocida: %r' % luz_del_sitio)
    if vision_oscuridad:
        return MEJOR_LUZ[luz_del_sitio]
    return luz_del_sitio


class Percepcion(object):
    """Las cosas del mundo, quien se esconde, y lo que cada uno sabe."""

    def __init__(self, mundo):
        self.mundo = mundo
        self.bd = mundo.bd
        self.bd.executescript(ESQUEMA)
        self.bd.commit()

    # ---------------------------------------------------------------- cosas
    def deja(self, ident, nombre, lugar, descripcion='', oculta=False,
             cd_encontrar=15):
        """Deja una cosa en un lugar. `oculta` es un secreto que hay que buscar."""
        if self.mundo.lugar(lugar) is None:
            raise ValueError('no existe el lugar %r' % lugar)
        if not ident or not nombre:
            raise ValueError('una cosa necesita identificador y nombre')
        self.bd.execute('INSERT OR REPLACE INTO cosas'
                        ' (id, nombre, descripcion, lugar, oculta, cd_encontrar, creado)'
                        ' VALUES (?, ?, ?, ?, ?, ?, ?)',
                        (ident, nombre, descripcion, lugar, 1 if oculta else 0,
                         int(cd_encontrar), time.time()))
        self.bd.commit()
        return ident

    def coge(self, ident):
        """Saca una cosa del mundo. Lo que pase con ella despues es del inventario."""
        f = self.bd.execute('SELECT * FROM cosas WHERE id = ?', (ident,)).fetchone()
        if f is None:
            raise ValueError('no hay ninguna cosa %r en el mundo' % ident)
        self.bd.execute('DELETE FROM cosas WHERE id = ?', (ident,))
        self.bd.commit()
        return dict(f)

    def cosas_en(self, lugar, incluir_ocultas=False):
        q = 'SELECT * FROM cosas WHERE lugar = ?'
        if not incluir_ocultas:
            q += ' AND oculta = 0'
        return [dict(f) for f in self.bd.execute(q + ' ORDER BY nombre', (lugar,))]

    def destapa(self, ident):
        """Una cosa oculta deja de estarlo. La han encontrado."""
        self.bd.execute('UPDATE cosas SET oculta = 0 WHERE id = ?', (ident,))
        self.bd.commit()

    # ---------------------------------------------------------------- esconderse
    def esconde(self, quien, ficha=None, dados=None, cd=None):
        """La accion de Esconderse. Devuelve el desglose, o None si no lo consigue.

        Con `cd` puesto se salta la tirada y se usa ese numero, que es lo que hace falta
        cuando el master decide. Sin el, tira Sigilo contra CD 15.
        """
        lugar = self.mundo.donde(quien)
        if lugar is None:
            raise ValueError('%r no esta en ningun sitio' % quien)
        if cd is not None:
            total, t = int(cd), None
        else:
            if ficha is None:
                raise ValueError('para tirar Sigilo hace falta la ficha de %r' % quien)
            t = tira_prueba(ficha, u'Sigilo', CD_ESCONDERSE, dados=dados or Dados())
            if not t['pasa']:
                self.sale_de_esconderse(quien)
                return t
            total = t['total']
        self.bd.execute('INSERT OR REPLACE INTO escondidos (quien, lugar, cd, desde)'
                        ' VALUES (?, ?, ?, ?)', (quien, lugar, total, time.time()))
        self.bd.commit()
        return t

    def sale_de_esconderse(self, quien):
        """Deja de estar escondido. Al atacar, al hablar alto, o al encontrarlo."""
        self.bd.execute('DELETE FROM escondidos WHERE quien = ?', (quien,))
        self.bd.commit()

    def esta_escondido(self, quien):
        f = self.bd.execute('SELECT cd FROM escondidos WHERE quien = ?',
                            (quien,)).fetchone()
        return f['cd'] if f else None

    def escondidos_en(self, lugar):
        return dict((f['quien'], f['cd']) for f in self.bd.execute(
            'SELECT quien, cd FROM escondidos WHERE lugar = ?', (lugar,)))

    def busca(self, quien, ficha, dados=None):
        """Buscar a los escondidos y las cosas ocultas del sitio. Devuelve lo encontrado.

        **EN LA OSCURIDAD NO SE BUSCA CON LOS OJOS.** Si la criatura cuenta como cegada,
        la busqueda por vista no encuentra nada y se dice por que.
        """
        lugar = self.mundo.donde(quien)
        if lugar is None:
            raise ValueError('%r no esta en ningun sitio' % quien)
        sitio = self.mundo.lugar(lugar)
        luz = luz_efectiva(sitio['luz'], ficha.vision_oscuridad)
        if luz == 'oscuridad':
            return {'encontrados': [], 'cosas': [], 'ciego': True,
                    'porque': u'no ve nada: esta a oscuras'}
        d = dados or Dados()
        # en luz tenue, la percepcion por vista va con desventaja
        ventaja = -1 if luz == 'tenue' else 0
        encontrados, cosas = [], []
        for otro, cd in sorted(self.escondidos_en(lugar).items()):
            if otro == quien:
                continue
            t = tira_prueba(ficha, u'Percepcion', cd, ventaja=ventaja, dados=d)
            if t['pasa']:
                encontrados.append(otro)
                self.sale_de_esconderse(otro)
        for c in self.cosas_en(lugar, incluir_ocultas=True):
            if not c['oculta']:
                continue
            t = tira_prueba(ficha, u'Percepcion', c['cd_encontrar'], ventaja=ventaja,
                            dados=d)
            if t['pasa']:
                cosas.append(c['nombre'])
                self.destapa(c['id'])
        return {'encontrados': encontrados, 'cosas': cosas, 'ciego': False,
                'porque': u'' if luz == 'brillante' else u'con desventaja: hay poca luz'}

    # ---------------------------------------------------------------- lo que se ve
    def ve(self, quien, ficha):
        """LA PUERTA UNICA: todo lo que percibe alguien ahora mismo.

        Devuelve solo lo que ese personaje puede saber. Quien monte un prompt para el
        modelo tiene que sacarlo de aqui y no de la base de datos directamente: si hay
        dos puertas, una se queda sin el filtro y nadie se entera.
        """
        lugar = self.mundo.donde(quien)
        if lugar is None:
            return {'lugar': None, 'porque': u'no esta en ningun sitio'}
        sitio = self.mundo.lugar(lugar)
        luz = luz_efectiva(sitio['luz'], ficha.vision_oscuridad)
        ciego = luz == 'oscuridad'
        escondidos = self.escondidos_en(lugar)
        presentes = [x for x in self.mundo.quien_hay(lugar) if x != quien]
        a_la_vista = [x for x in presentes if x not in escondidos]

        salida = {
            'lugar': lugar,
            'nombre': sitio['nombre'],
            'descripcion': u'' if ciego else sitio['descripcion'],
            'luz': sitio['luz'],
            'luz_efectiva': luz,
            'ciego': ciego,
            've_en_la_oscuridad': bool(ficha.vision_oscuridad),
            'percepcion_pasiva': ficha.percepcion_pasiva(),
            # EN LA OSCURIDAD NO SE VE A NADIE, PERO SE OYE A QUIEN NO SE ESCONDE
            'veo': [] if ciego else a_la_vista,
            'oigo': a_la_vista if ciego else [],
            'salidas': [] if ciego else [
                {'direccion': s['direccion'], 'hacia': s['hacia'],
                 'nombre': (self.mundo.lugar(s['hacia']) or {}).get('nombre'),
                 'cerrada': bool(s['cerrada'])}
                for s in self.mundo.salidas(lugar)],
            'cosas': [] if ciego else [c['nombre'] for c in self.cosas_en(lugar)],
        }
        # los escondidos con CD por DEBAJO de la percepcion pasiva se ven sin tirar
        if not ciego:
            solos = [x for x, cd in sorted(escondidos.items())
                     if x != quien and cd <= ficha.percepcion_pasiva()]
            salida['veo'] = sorted(set(salida['veo'] + solos))
            for x in solos:
                self.sale_de_esconderse(x)
        salida['estoy_escondido'] = self.esta_escondido(quien) is not None
        return salida

    # ---------------------------------------------------------------- la vista del master
    def verdad_de(self, lugar):
        """TODO lo que hay de verdad en un sitio. Esta vista NO filtra nada.

        **EL MASTER LO SABE TODO.** El filtro de la luz y de los escondidos es para los
        personajes, no para quien lleva la partida. Aqui salen los escondidos con su
        dificultad, las cosas ocultas, las salidas secretas y la luz real.

        Va con nombre propio y separada de `ve()` a proposito: son dos vistas del mismo
        sitio que dicen cosas distintas, y mezclarlas es como se filtra a un personaje
        algo que no deberia saber.
        """
        sitio = self.mundo.lugar(lugar)
        if sitio is None:
            return None
        escondidos = self.escondidos_en(lugar)
        return {
            'lugar': lugar,
            'nombre': sitio['nombre'],
            'descripcion': sitio['descripcion'],
            'luz': sitio['luz'],
            'quien_hay': self.mundo.quien_hay(lugar),
            'escondidos': escondidos,
            'cosas': self.cosas_en(lugar, incluir_ocultas=True),
            'ocultas': [c['nombre'] for c in self.cosas_en(lugar, True) if c['oculta']],
            'salidas': self.mundo.salidas(lugar, incluir_ocultas=True),
            'secretas': [s['direccion'] for s in self.mundo.salidas(lugar, True)
                         if s['oculta']],
        }

    def todo_el_mapa(self):
        """La verdad de todos los sitios de una vez. Para la pagina del master."""
        return [self.verdad_de(lu['id']) for lu in self.mundo.lugares()]

    def que_se_pierde(self, quien, ficha):
        """Lo que hay delante de alguien y NO esta percibiendo. Solo para el master.

        Sirve para dos cosas: que el master vea de un vistazo lo que se le escapa al
        grupo, y para comprobar que el filtro funciona. Si esto sale vacio cuando hay
        alguien escondido, el filtro esta roto.
        """
        lugar = self.mundo.donde(quien)
        if lugar is None:
            return None
        verdad = self.verdad_de(lugar)
        visto = self.ve(quien, ficha)
        return {
            'lugar': lugar,
            'personas': sorted(set(verdad['quien_hay'])
                               - set(visto['veo']) - set(visto['oigo']) - {quien}),
            'cosas': sorted(set(c['nombre'] for c in verdad['cosas'])
                            - set(visto['cosas'])),
            'salidas': sorted(set(s['direccion'] for s in verdad['salidas'])
                              - set(s['direccion'] for s in visto['salidas'])),
            'ciego': visto['ciego'],
        }

    def linea_para_el_modelo(self, quien, ficha):
        """Un parrafo corto con lo que percibe. Esto es lo que va al prompt."""
        v = self.ve(quien, ficha)
        if v['lugar'] is None:
            return u'%s no esta en ningun sitio.' % quien
        if v['ciego']:
            t = [u'Estas a oscuras y no ves nada.']
            if v['oigo']:
                t.append(u'Oyes a %s.' % u', '.join(v['oigo']))
            return u' '.join(t)
        t = [u'Estas en %s.' % v['nombre']]
        if v['descripcion']:
            t.append(v['descripcion'])
        if v['luz_efectiva'] == 'tenue':
            t.append(u'Hay poca luz.')
        if v['veo']:
            t.append(u'Contigo hay %s.' % u', '.join(v['veo']))
        else:
            t.append(u'No hay nadie mas.')
        if v['cosas']:
            t.append(u'Ves %s.' % u', '.join(v['cosas']))
        abiertas = [s for s in v['salidas'] if not s['cerrada']]
        if abiertas:
            t.append(u'Salidas: %s.' % u', '.join(
                u'%s a %s' % (s['direccion'], s['nombre'] or s['hacia'])
                for s in abiertas))
        cerradas = [s for s in v['salidas'] if s['cerrada']]
        if cerradas:
            t.append(u'Cerrada: %s.' % u', '.join(
                u'%s a %s' % (s['direccion'], s['nombre'] or s['hacia'])
                for s in cerradas))
        if v['estoy_escondido']:
            t.append(u'Estas escondido.')
        return u' '.join(t)

    # ---------------------------------------------------------------- lo que se sabe
    def recuerda(self, quien, clase, referencia, nota='', cuando=None):
        """Apunta que alguien sabe algo. Lo sabido no se borra al irse del sitio."""
        if clase not in CLASES:
            raise ValueError('clase desconocida: %r. Las que hay: %s'
                             % (clase, ', '.join(CLASES)))
        self.bd.execute('INSERT OR REPLACE INTO sabido'
                        ' (quien, clase, referencia, nota, cuando)'
                        ' VALUES (?, ?, ?, ?, ?)',
                        (quien, clase, referencia, nota,
                         time.time() if cuando is None else float(cuando)))
        self.bd.commit()

    def sabe(self, quien, clase, referencia):
        return self.bd.execute(
            'SELECT 1 FROM sabido WHERE quien = ? AND clase = ? AND referencia = ?',
            (quien, clase, referencia)).fetchone() is not None

    def lo_que_sabe(self, quien, clase=None):
        q, args = 'SELECT * FROM sabido WHERE quien = ?', [quien]
        if clase:
            q += ' AND clase = ?'
            args.append(clase)
        return [dict(f) for f in self.bd.execute(q + ' ORDER BY clase, referencia', args)]

    def anota_lo_visto(self, quien, ficha):
        """Guarda como sabido lo que ese personaje esta viendo ahora.

        Se llama al entrar en un sitio. Asi un personaje recuerda las habitaciones por
        las que paso y a quien vio, aunque ahora este en otra punta del mapa.
        """
        v = self.ve(quien, ficha)
        if v['lugar'] is None or v['ciego']:
            return 0
        n = 0
        self.recuerda(quien, 'lugar', v['lugar'], v['nombre'])
        n += 1
        for otro in v['veo']:
            self.recuerda(quien, 'persona', otro, u'visto en %s' % v['nombre'])
            n += 1
        for s in v['salidas']:
            self.recuerda(quien, 'lugar', s['hacia'],
                          u'se llega desde %s por el %s' % (v['nombre'], s['direccion']))
            n += 1
        return n


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira
    import tempfile
    ruta = os.path.join(tempfile.gettempdir(), 'rol_prueba_percepcion.sqlite3')
    if os.path.exists(ruta):
        os.remove(ruta)

    # --- la luz efectiva, que es la regla de la que cuelga todo
    mira('sin vision, la luz es la del sitio',
         luz_efectiva('oscuridad') == 'oscuridad'
         and luz_efectiva('tenue') == 'tenue'
         and luz_efectiva('brillante') == 'brillante')
    mira('con vision, la oscuridad se vuelve penumbra',
         luz_efectiva('oscuridad', 60) == 'tenue')
    mira('y la penumbra se vuelve luz normal',
         luz_efectiva('tenue', 60) == 'brillante')
    mira('la luz normal no mejora mas', luz_efectiva('brillante', 60) == 'brillante')
    try:
        luz_efectiva('fluorescente')
        mira('una luz inventada se rechaza', False, 'no levanto error')
    except ValueError:
        mira('una luz inventada se rechaza', True)

    with Mundo(ruta) as m:
        p = Percepcion(m)
        m.crea_lugar('salon', u'Salon', u'Hay una chimenea encendida.')
        m.crea_lugar('sotano', u'Sotano', u'Huele a humedad.', luz='oscuridad')
        m.crea_lugar('pasillo', u'Pasillo', u'Estrecho.', luz='tenue')
        m.conecta('salon', 'abajo', 'sotano')
        m.conecta('salon', 'norte', 'pasillo')

        humano = Ficha(u'Kara', nivel=3, caracteristicas={'des': 14, 'sab': 14},
                       competente_en=[u'Percepcion', u'Sigilo'])
        enano = Ficha(u'Bruno', nivel=3, caracteristicas={'des': 16, 'sab': 10},
                      competente_en=[u'Sigilo'], vision_oscuridad=60)
        m.pon(u'Kara', 'salon')
        m.pon(u'Bruno', 'salon')

        # --- lo basico: ver el sitio y a quien hay
        v = p.ve(u'Kara', humano)
        mira('ve el sitio donde esta', v['lugar'] == 'salon' and v['nombre'] == u'Salon')
        mira('ve su descripcion', u'chimenea' in v['descripcion'])
        mira('ve a quien hay con ella', v['veo'] == [u'Bruno'], '%r' % v['veo'])
        mira('no se ve a si misma', u'Kara' not in v['veo'])
        mira('no esta ciega', not v['ciego'])
        mira('ve las dos salidas', len(v['salidas']) == 2, '%r' % v['salidas'])
        mira('la salida trae el nombre del destino a donde va',
             all(s['nombre'] for s in v['salidas']), '%r' % v['salidas'])

        # --- LA OSCURIDAD: quien no ve en ella, no ve nada
        m.pon(u'Kara', 'sotano')
        m.pon(u'Bruno', 'sotano')
        v = p.ve(u'Kara', humano)
        mira('a oscuras cuenta como ciega', v['ciego'])
        mira('y no ve a nadie', v['veo'] == [], '%r' % v['veo'])
        mira('pero oye a quien no se esconde', v['oigo'] == [u'Bruno'], '%r' % v['oigo'])
        mira('no ve la descripcion del sitio', v['descripcion'] == u'')
        mira('ni las salidas', v['salidas'] == [])

        # --- EL QUE VE EN LA OSCURIDAD SI VE
        v2 = p.ve(u'Bruno', enano)
        mira('el que ve en la oscuridad no esta ciego', not v2['ciego'])
        mira('y si ve a la otra', v2['veo'] == [u'Kara'], '%r' % v2['veo'])
        mira('la luz del sitio sigue siendo oscuridad', v2['luz'] == 'oscuridad')
        mira('pero para el es penumbra', v2['luz_efectiva'] == 'tenue')

        # --- las cosas del mundo
        p.deja('mesa', u'una mesa de roble', 'salon')
        p.deja('trampilla', u'una trampilla', 'salon', oculta=True, cd_encontrar=12)
        m.pon(u'Kara', 'salon')
        v = p.ve(u'Kara', humano)
        mira('ve la mesa', u'una mesa de roble' in v['cosas'], '%r' % v['cosas'])
        mira('NO ve la trampilla, que esta oculta',
             u'una trampilla' not in v['cosas'], '%r' % v['cosas'])
        mira('pero el mundo si la tiene',
             len(p.cosas_en('salon', incluir_ocultas=True)) == 2)
        try:
            p.deja('x', u'X', 'luna')
            mira('dejar algo en un sitio que no existe se rechaza', False, 'no fallo')
        except ValueError:
            mira('dejar algo en un sitio que no existe se rechaza', True)
        cogida = p.coge('mesa')
        mira('coger la saca del mundo', cogida['nombre'] == u'una mesa de roble'
             and p.cosas_en('salon') == [])
        try:
            p.coge('mesa')
            mira('coger dos veces se rechaza', False, 'no levanto error')
        except ValueError:
            mira('coger dos veces se rechaza', True)

        # --- ESCONDERSE
        m.pon(u'Bruno', 'salon')
        p.esconde(u'Bruno', cd=25)          # con CD alta, no lo ve de pasada
        mira('queda escondido', p.esta_escondido(u'Bruno') == 25)
        v = p.ve(u'Kara', humano)
        mira('Kara ya no lo ve', v['veo'] == [], '%r' % v['veo'])
        mira('pero el mundo sabe que esta ahi',
             u'Bruno' in m.quien_hay('salon'))
        # BUSCARLO: con CD 25 y su percepcion, casi nunca; con CD baja, siempre
        p.sale_de_esconderse(u'Bruno')
        p.esconde(u'Bruno', cd=5)
        v = p.ve(u'Kara', humano)
        mira('un escondite malo se ve sin tirar, por percepcion pasiva',
             v['veo'] == [u'Bruno'], '%r' % v['veo'])
        mira('y deja de estar escondido', p.esta_escondido(u'Bruno') is None)

        p.esconde(u'Bruno', cd=30)
        d = Dados(semilla=3)
        r = p.busca(u'Kara', humano, dados=d)
        mira('buscar con CD 30 casi nunca encuentra', r['encontrados'] == [],
             '%r' % r['encontrados'])
        p.sale_de_esconderse(u'Bruno')
        p.esconde(u'Bruno', cd=2)
        r = p.busca(u'Kara', humano, dados=d)
        mira('con CD 2 lo encuentra', r['encontrados'] == [u'Bruno'],
             '%r' % r['encontrados'])
        mira('y lo saca de su escondite', p.esta_escondido(u'Bruno') is None)

        # BUSCAR UNA COSA OCULTA, SIN DEPENDER DE LA SUERTE. Con una trampilla de CD 12 y
        # la comprobacion «lo encontrado casa con lo visible», fallaba porque una busqueda
        # ANTERIOR ya la habia destapado. Con CD 1 y CD 40 el
        # resultado es el mismo siempre y el control mide lo que dice medir.
        p.deja('facil', u'una moneda en el suelo', 'salon', oculta=True, cd_encontrar=1)
        p.deja('dificil', u'una losa suelta', 'salon', oculta=True, cd_encontrar=40)
        visibles_antes = [c['nombre'] for c in p.cosas_en('salon')]
        mira('lo oculto no se ve antes de buscar',
             u'una moneda en el suelo' not in visibles_antes
             and u'una losa suelta' not in visibles_antes, '%r' % visibles_antes)
        r = p.busca(u'Kara', humano, dados=Dados(semilla=1))
        mira('con CD 1 la encuentra siempre', u'una moneda en el suelo' in r['cosas'],
             '%r' % r['cosas'])
        mira('con CD 40 no la encuentra nunca', u'una losa suelta' not in r['cosas'],
             '%r' % r['cosas'])
        visibles = [c['nombre'] for c in p.cosas_en('salon')]
        mira('lo encontrado pasa a verse', u'una moneda en el suelo' in visibles,
             '%r' % visibles)
        mira('y lo no encontrado sigue oculto', u'una losa suelta' not in visibles,
             '%r' % visibles)

        # BUSCAR A OSCURAS NO ENCUENTRA NADA, Y SE DICE POR QUE
        m.pon(u'Kara', 'sotano')
        r = p.busca(u'Kara', humano, dados=Dados(semilla=1))
        mira('a oscuras no se busca con los ojos', r['ciego'] and r['encontrados'] == [])
        mira('y se dice el motivo', u'oscuras' in r['porque'], r['porque'])

        # EN PENUMBRA SE BUSCA CON DESVENTAJA
        m.pon(u'Kara', 'pasillo')
        r = p.busca(u'Kara', humano, dados=Dados(semilla=1))
        mira('en penumbra se avisa de la desventaja', u'poca luz' in r['porque'],
             r['porque'])

        # --- esconderse tirando de verdad
        m.pon(u'Bruno', 'salon')
        t = p.esconde(u'Bruno', ficha=enano, dados=Dados(semilla=7))
        mira('la tirada de esconderse va contra CD 15', t['dificultad'] == 15)
        mira('si pasa queda escondido con su total',
             (p.esta_escondido(u'Bruno') == t['total']) == t['pasa'],
             '%r %r' % (t['pasa'], p.esta_escondido(u'Bruno')))
        try:
            p.esconde(u'Nadie', cd=10)
            mira('esconder a quien no esta en el mapa se rechaza', False, 'no fallo')
        except ValueError:
            mira('esconder a quien no esta en el mapa se rechaza', True)

        # --- EL MASTER LO VE TODO, Y ESO SE COMPRUEBA CONTRA EL PERSONAJE
        m.pon(u'Kara', 'salon')
        m.pon(u'Bruno', 'salon')
        p.esconde(u'Bruno', cd=30)
        p.deja('secreto', u'un pasadizo', 'salon', oculta=True, cd_encontrar=40)
        m.esconde_salida('salon', 'norte')
        verdad = p.verdad_de('salon')
        visto = p.ve(u'Kara', humano)
        mira('el master ve a los dos que hay', sorted(verdad['quien_hay']) ==
             [u'Bruno', u'Kara'], '%r' % verdad['quien_hay'])
        mira('y sabe quien esta escondido y con que dificultad',
             verdad['escondidos'] == {u'Bruno': 30}, '%r' % verdad['escondidos'])
        mira('el personaje NO lo ve', visto['veo'] == [], '%r' % visto['veo'])
        mira('el master ve la cosa oculta',
             u'un pasadizo' in verdad['ocultas'], '%r' % verdad['ocultas'])
        mira('el personaje NO la ve', u'un pasadizo' not in visto['cosas'],
             '%r' % visto['cosas'])
        mira('el master ve la salida secreta', 'norte' in verdad['secretas'],
             '%r' % verdad['secretas'])
        mira('el personaje NO la ve',
             'norte' not in [s['direccion'] for s in visto['salidas']],
             '%r' % visto['salidas'])
        mira('el master ve la luz de verdad del sitio', verdad['luz'] == 'brillante')
        mira('un sitio que no existe no tiene verdad', p.verdad_de('luna') is None)

        # y el chivato que dice QUE se esta perdiendo el personaje
        falta = p.que_se_pierde(u'Kara', humano)
        mira('el master ve que a Kara se le escapa Bruno',
             falta['personas'] == [u'Bruno'], '%r' % falta)
        mira('y el pasadizo', u'un pasadizo' in falta['cosas'], '%r' % falta['cosas'])
        mira('y la salida secreta', 'norte' in falta['salidas'], '%r' % falta['salidas'])
        # CONTROL DEL PROPIO CHIVATO: sin nada escondido, no se pierde a nadie
        p.sale_de_esconderse(u'Bruno')
        m.esconde_salida('salon', 'norte', oculta=False)
        p.destapa('secreto')
        falta = p.que_se_pierde(u'Kara', humano)
        mira('sin nada escondido no se pierde nada',
             falta['personas'] == [] and falta['salidas'] == [], '%r' % falta)
        mira('el mapa entero del master trae todos los sitios',
             len(p.todo_el_mapa()) == len(m.lugares()))

        # --- LA LINEA PARA EL MODELO
        p.sale_de_esconderse(u'Bruno')
        m.pon(u'Kara', 'salon')
        m.pon(u'Bruno', 'salon')
        linea = p.linea_para_el_modelo(u'Kara', humano)
        mira('la linea nombra el sitio', u'Salon' in linea, linea)
        mira('y a quien hay', u'Bruno' in linea, linea)
        mira('y las salidas', u'Salidas' in linea, linea)
        mira('no nombra lo oculto', u'trampilla' not in linea or
             u'una trampilla' in [c['nombre'] for c in p.cosas_en('salon')], linea)
        m.pon(u'Kara', 'sotano')
        linea = p.linea_para_el_modelo(u'Kara', humano)
        mira('a oscuras la linea lo dice', u'oscuras' in linea, linea)
        mira('y no cuenta el sitio', u'Sotano' not in linea, linea)
        linea = p.linea_para_el_modelo(u'Nadie', humano)
        mira('quien no esta en el mapa tambien tiene su linea',
             u'no esta en ningun sitio' in linea, linea)

        # --- LO QUE SE RECUERDA
        m.pon(u'Kara', 'salon')
        n = p.anota_lo_visto(u'Kara', humano)
        mira('al mirar se apunta lo visto', n >= 3, '%r' % n)
        mira('sabe donde estuvo', p.sabe(u'Kara', 'lugar', 'salon'))
        mira('y sabe que existe el sotano, porque vio la salida',
             p.sabe(u'Kara', 'lugar', 'sotano'))
        mira('y a quien vio', p.sabe(u'Kara', 'persona', u'Bruno'))
        mira('Bruno no sabe nada todavia', p.lo_que_sabe(u'Bruno') == [])
        # LO SABIDO NO SE OLVIDA AL IRSE
        m.pon(u'Kara', 'pasillo')
        mira('al irse sigue sabiendo donde estuvo', p.sabe(u'Kara', 'lugar', 'salon'))
        mira('aunque ya no lo vea', p.ve(u'Kara', humano)['lugar'] == 'pasillo')
        mira('se puede listar solo lo de una clase',
             all(x['clase'] == 'lugar' for x in p.lo_que_sabe(u'Kara', 'lugar')))
        # A OSCURAS NO SE APRENDE NADA
        m.pon(u'Bruno', 'sotano')
        humano_a_oscuras = Ficha(u'Kara2', caracteristicas={'sab': 14})
        m.pon(u'Kara2', 'sotano')
        n = p.anota_lo_visto(u'Kara2', humano_a_oscuras)
        mira('a oscuras no se aprende nada', n == 0 and p.lo_que_sabe(u'Kara2') == [])
        try:
            p.recuerda(u'Kara', 'chisme', 'x')
            mira('una clase de recuerdo inventada se rechaza', False, 'no fallo')
        except ValueError:
            mira('una clase de recuerdo inventada se rechaza', True)

    # --- SOBREVIVE AL CIERRE
    with Mundo(ruta) as m2:
        p2 = Percepcion(m2)
        mira('lo sabido sigue ahi al reabrir', p2.sabe(u'Kara', 'lugar', 'salon'))
        mira('y las cosas del mundo tambien',
             len(p2.cosas_en('salon', incluir_ocultas=True)) >= 1)

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (luz_efectiva('brillante') == 'oscuridad'))

    os.remove(ruta)
    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        import tempfile
        ruta = os.path.join(tempfile.gettempdir(), 'rol_ejemplo_percepcion.sqlite3')
        if os.path.exists(ruta):
            os.remove(ruta)
        with Mundo(ruta) as m:
            p = Percepcion(m)
            d = Dados(semilla=11)
            m.crea_lugar('taberna', u'La taberna', u'Huele a cerveza y a lena.')
            m.crea_lugar('bodega', u'La bodega', u'Barriles hasta el techo.',
                         luz='oscuridad')
            m.conecta('taberna', 'abajo', 'bodega')
            p.deja('barril', u'un barril abierto', 'taberna')
            p.deja('llave', u'una llave bajo la mesa', 'taberna', oculta=True,
                   cd_encontrar=12)

            kara = Ficha(u'Kara', nivel=3, caracteristicas={'des': 14, 'sab': 14},
                         competente_en=[u'Percepcion'])
            ladron = Ficha(u'Sombra', nivel=3, caracteristicas={'des': 18, 'sab': 10},
                           competente_en=[u'Sigilo'])
            enano = Ficha(u'Durn', nivel=3, caracteristicas={'sab': 12},
                          vision_oscuridad=60)
            for quien in (u'Kara', u'Sombra', u'Durn'):
                m.pon(quien, 'taberna')

            print(u'--- Lo que ve cada uno en la taberna')
            for quien, f in ((u'Kara', kara), (u'Sombra', ladron), (u'Durn', enano)):
                print(u'  %-7s %s' % (quien, p.linea_para_el_modelo(quien, f)))

            print(u'\n--- Sombra se esconde')
            t = p.esconde(u'Sombra', ficha=ladron, dados=d)
            print(u'  Sigilo contra CD 15: saca %d -> %s'
                  % (t['total'], u'se esconde' if t['pasa'] else u'no lo consigue'))
            print(u'  Kara: %s' % p.linea_para_el_modelo(u'Kara', kara))

            print(u'\n--- Kara busca')
            r = p.busca(u'Kara', kara, dados=d)
            print(u'  encuentra personas: %s' % (r['encontrados'] or u'a nadie'))
            print(u'  encuentra cosas: %s' % (r['cosas'] or u'nada'))
            print(u'  Kara: %s' % p.linea_para_el_modelo(u'Kara', kara))

            print(u'\n--- Bajan a la bodega, que esta a oscuras')
            for quien in (u'Kara', u'Durn'):
                m.pon(quien, 'bodega')
            for quien, f in ((u'Kara', kara), (u'Durn', enano)):
                print(u'  %-7s %s' % (quien, p.linea_para_el_modelo(quien, f)))

            print(u'\n--- Lo que recuerda Kara despues')
            m.pon(u'Kara', 'taberna')
            p.anota_lo_visto(u'Kara', kara)
            for s in p.lo_que_sabe(u'Kara'):
                print(u'  %-8s %-10s %s' % (s['clase'], s['referencia'], s['nota']))
        os.remove(ruta)
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python percepcion.py --ejemplo\n    python percepcion.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
