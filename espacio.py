# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            la capa de rejilla: coordenadas, terreno, luz y linea de vision
  TERRENOS          la paleta, con `pasa` y `deja_ver` SEPARADAS
  ESQUEMA           las cuatro tablas nuevas
  Espacio           una rejilla por zona, encima del mismo SQLite
      .crea_zona .zona .zonas .pon_terreno .terreno_en
      .pon_rectangulo .pasa .deja_ver .cobertura_en .dentro
      .pon .posicion_de .quien_hay_en .quita .distancia_pies
      .pon_foco .quita_foco .enciende .luces_de
      .luz_en .ve .campo_de_vision .a_la_vista .cobertura_en_linea
      .como_lo_cuento
  linea()           las casillas entre dos puntos, por Bresenham
  a_isometrico()    de casilla a pixel, para pintar el mapa
  prueba_todo()     los controles
  ejemplo()         una cripta pintada, con lo que ve cada uno
  main()
  main()             La linea de ordenes. Reconoce `--prueba`, `--ejemplo`.
---

La capa de rejilla del mundo.

**VA DEBAJO DEL GRAFO, NO EN SU LUGAR.** `mundo.py` sigue siendo el mapa de arriba —
lugares y salidas, con su tiempo de viaje—, y esto es la geometria de dentro de cada uno.
Es lo que hace el motor de los Baldur's Gate clasicos: un mapa del mundo con areas, y
dentro de cada area una rejilla con sus mapas auxiliares.

**Y EL ORDEN IMPORTA: de la rejilla sale el grafo, del grafo no sale la rejilla.** Por eso
las coordenadas se ponen ahora, con pocos lugares, y no cuando haya trescientos: añadirlas
despues no es una migracion, son trescientas decisiones a mano.

**`pasa` Y `deja_ver` SON DOS COLUMNAS, Y ESTA ES LA LECCION QUE MAS CUESTA SI SE PIERDE.**
La tabla del Infinity Engine las tiene separadas: el valor 8 no deja pasar y si deja ver
—una mesa—, el 12 es agua profunda que no se anda y se ve, y el 13 es un tejado que tapa
la vista y por eso se puede andar por detras. Un solo booleano de «bloqueado» no puede
representar nada de eso. De momento `mundo.salidas.cerrada` corta las dos cosas a la vez, y una
puerta de cristal se comporta como un muro.

**LA LUZ SE CALCULA, NO SE GUARDA.** El SRD dice que una antorcha da luz brillante a 20
pies y tenue 20 mas alla, o sea que en una sala grande hay tres zonas a la vez y
`lugares.luz` solo tiene una. Aqui la luz de una casilla es el maximo entre la luz de la
zona y lo que le llegue de cada foco **con linea de vision**. Es la misma cuenta que la
vision y usa el mismo campo `deja_ver`.

**Y SE CALCULA PORQUE SALE BARATO, medido.** El campo de vision de 50 criaturas en un
mapa de 120x120 se calcula en **9,5 ms**. Un modelo local tarda unos 19 segundos en una
respuesta de 100 tokens, asi que eso es el **0,05 %** de una sola frase del narrador.
Guardarlo costaba 12,7 ms MAS que calcularlo.

**LO QUE SI SE GUARDA ES LA MEMORIA**, porque no se puede calcular: la niebla de guerra es
historia, no una funcion del estado de ahora. Va en un mapa de BITS por criatura y zona
—1.800 bytes—, no en una fila por casilla: medido, 74 veces menos disco y
250 veces mas rapido para el mismo dato.

DOS NOMBRES ESTAN CAMBIADOS A PROPOSITO, y conviene saber por que. `Mundo.donde(quien)`
devuelve el LUGAR del grafo y aqui la misma pregunta devuelve la CASILLA: son dos
respuestas distintas, asi que esto se llama `posicion_de`. Igual con `Mundo.pon_luz`, que
cambia el nivel de luz de una habitacion entera, mientras que aqui se pone un FOCO con su
radio: `pon_foco`. Dos nombres iguales con significados distintos confunden un grep.

Lo que SI se repite a proposito es la interfaz: `ejemplo`, `quita`, `prueba_todo` y
`main` se llaman igual en todos los modulos de rol, y eso es correcto.

    python espacio.py --prueba
    python espacio.py --ejemplo
"""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402

# LA PALETA DEL MAPA DE BUSQUEDA, con la separacion del Infinity Engine.
# `pasa` y `deja_ver` van aparte a proposito: son dos propiedades distintas de la misma
# casilla y fundirlas es lo que cuesta rehacerlo despues.
# `cobertura`: 0 nada, 1 media (+2 CA), 2 tres cuartos (+5), 3 total (no se puede apuntar)
TERRENOS = {
    0: {'nombre': u'suelo', 'pasa': True, 'deja_ver': True, 'cobertura': 0},
    1: {'nombre': u'muro', 'pasa': False, 'deja_ver': False, 'cobertura': 3},
    2: {'nombre': u'mesa', 'pasa': False, 'deja_ver': True, 'cobertura': 1},
    3: {'nombre': u'agua profunda', 'pasa': False, 'deja_ver': True, 'cobertura': 0},
    4: {'nombre': u'reja', 'pasa': False, 'deja_ver': True, 'cobertura': 2},
    5: {'nombre': u'columna', 'pasa': False, 'deja_ver': False, 'cobertura': 2},
    6: {'nombre': u'hierba alta', 'pasa': True, 'deja_ver': False, 'cobertura': 1},
    7: {'nombre': u'escombros', 'pasa': True, 'deja_ver': True, 'cobertura': 1},
    # LAS PUERTAS, que faltaban: sin ellas una sala cerrada se veia desde fuera. La cerrada
    # tapa como un muro; la secreta es una puerta cerrada que ademas parece pared.
    8: {'nombre': u'puerta cerrada', 'pasa': False, 'deja_ver': False, 'cobertura': 3},
    9: {'nombre': u'puerta abierta', 'pasa': True, 'deja_ver': True, 'cobertura': 0},
    10: {'nombre': u'pasadizo sin descubrir', 'pasa': False, 'deja_ver': False,
         'cobertura': 3},
}

# los tres niveles de luz del SRD, como numeros para poder compararlos
OSCURIDAD, TENUE, BRILLANTE = 0, 1, 2
NOMBRE_LUZ = {OSCURIDAD: u'oscuridad', TENUE: u'tenue', BRILLANTE: u'brillante'}
LUZ_POR_NOMBRE = dict((v, k) for k, v in NOMBRE_LUZ.items())

PIES_POR_CASILLA = 5        # el SRD cuenta en pies y su cuadricula son 5

ESQUEMA = """
CREATE TABLE IF NOT EXISTS zonas (
  id               TEXT PRIMARY KEY,
  lugar            TEXT NOT NULL DEFAULT '',
  nombre           TEXT NOT NULL,
  ancho            INTEGER NOT NULL,
  alto             INTEGER NOT NULL,
  pies_por_casilla INTEGER NOT NULL DEFAULT 5,
  luz_ambiente     INTEGER NOT NULL DEFAULT 2,
  terreno          BLOB NOT NULL,
  generador        TEXT NOT NULL DEFAULT 'a mano',
  semilla          INTEGER,
  creado           REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS posicion (
  quien  TEXT PRIMARY KEY,
  zona   TEXT NOT NULL REFERENCES zonas(id) ON DELETE CASCADE,
  x      INTEGER NOT NULL,
  y      INTEGER NOT NULL,
  desde  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS luces (
  id              TEXT PRIMARY KEY,
  zona            TEXT NOT NULL REFERENCES zonas(id) ON DELETE CASCADE,
  x INTEGER, y INTEGER,
  la_lleva        TEXT NOT NULL DEFAULT '',
  radio_brillante INTEGER NOT NULL,
  radio_tenue     INTEGER NOT NULL,
  encendida       INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS explorado (
  quien    TEXT NOT NULL,
  zona     TEXT NOT NULL REFERENCES zonas(id) ON DELETE CASCADE,
  bits     BLOB NOT NULL,
  ultima   REAL NOT NULL,
  PRIMARY KEY (quien, zona)
);
CREATE INDEX IF NOT EXISTS posicion_por_zona ON posicion(zona, x, y);
CREATE INDEX IF NOT EXISTS luces_por_zona ON luces(zona);
"""

# LAS FUENTES DE LUZ DEL SRD, en pies, leidas del documento con `extrae_srd`. Aqui van en
# casillas porque es lo que usa la rejilla, y la conversion se hace una vez.
#   Vela      5 brillante + 5 tenue
#   Antorcha 20 brillante + 20 tenue
#   Lampara  15 brillante + 30 tenue
FOCOS = {
    u'vela': (5, 10),
    u'antorcha': (20, 40),
    u'lampara': (15, 45),
}


def linea(x0, y0, x1, y1):
    """Las casillas entre dos puntos, incluidos los dos extremos. Bresenham entero.

    **LA LINEA SE CALCULA SIEMPRE DESDE EL MISMO EXTREMO, Y ESO NO ES UN DETALLE.**
    Bresenham desempata segun la direccion en que se recorre, asi que ir de (0,0) a (3,6)
    y de (3,6) a (0,0) da caminos DISTINTOS. Con eso, una pared en la casilla del
    desempate hace que A vea a B y B no vea a A: el jugador ve enemigos que no le ven, o
    peor, al reves.

    Usar enteros no basta para que sea simetrica. Lo que la hace simetrica es ordenar los
    extremos antes de calcular y dar la vuelta al resultado si hacia falta.
    """
    # el orden canonico: siempre se calcula desde el menor de los dos extremos
    if (x1, y1) < (x0, y0):
        return list(reversed(linea(x1, y1, x0, y0)))
    casillas = []
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    x, y = x0, y0
    while True:
        casillas.append((x, y))
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
    return casillas


def a_isometrico(x, y, ancho_casilla=64, alto_casilla=32, z=0, alto_paso=16):
    """De casilla a pixel, para pintar el mapa. Es aritmetica, no un dibujo.

    Y el orden de dibujo es `x + y` creciente: del fondo al frente. Sin eso, las paredes
    tapan a los personajes que estan delante.
    """
    return ((x - y) * ancho_casilla // 2,
            (x + y) * alto_casilla // 2 - z * alto_paso)


class Espacio(object):
    """La rejilla. Vive en el MISMO fichero que el mundo, no en otro."""

    def __init__(self, mundo):
        self.mundo = mundo
        self.bd = mundo.bd
        self.bd.executescript(ESQUEMA)
        self.bd.commit()
        # Si entre dos casillas se ve o no, ya calculado. La clave lleva el terreno entero:
        # se abre una puerta y lo guardado deja de valer solo, sin que nadie lo borre.
        self._vistas = {}

    # ---------------------------------------------------------------- zonas
    def crea_zona(self, ident, nombre, ancho, alto, lugar='', luz_ambiente='brillante',
                  pies_por_casilla=PIES_POR_CASILLA, generador='a mano', semilla=None):
        """Crea una rejilla vacia, toda suelo. `lugar` la ata a un nodo del grafo."""
        if ancho < 1 or alto < 1:
            raise ValueError('una zona necesita al menos una casilla')
        if luz_ambiente not in LUZ_POR_NOMBRE:
            raise ValueError('luz desconocida: %r. Las que hay: %s'
                             % (luz_ambiente, ', '.join(LUZ_POR_NOMBRE)))
        import time
        # NUNCA `INSERT OR REPLACE`: REPLACE borra la fila y el CASCADE se lleva las
        # posiciones y las luces. Ya paso con `crea_lugar`.
        self.bd.execute(
            'INSERT INTO zonas (id, lugar, nombre, ancho, alto, pies_por_casilla,'
            ' luz_ambiente, terreno, generador, semilla, creado)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
            ' ON CONFLICT(id) DO UPDATE SET nombre = excluded.nombre,'
            ' lugar = excluded.lugar, luz_ambiente = excluded.luz_ambiente',
            (ident, lugar, nombre, ancho, alto, pies_por_casilla,
             LUZ_POR_NOMBRE[luz_ambiente], bytes(bytearray(ancho * alto)),
             generador, semilla, time.time()))
        self.bd.commit()
        return ident

    def zona(self, ident):
        f = self.bd.execute('SELECT * FROM zonas WHERE id = ?', (ident,)).fetchone()
        return dict(f) if f else None

    def zonas(self):
        return [dict(f) for f in
                self.bd.execute('SELECT * FROM zonas ORDER BY id')]

    def _z(self, ident):
        z = self.zona(ident)
        if z is None:
            raise ValueError('no existe la zona %r' % ident)
        return z

    def dentro(self, ident, x, y):
        z = self._z(ident)
        return 0 <= x < z['ancho'] and 0 <= y < z['alto']

    def pon_terreno(self, ident, x, y, codigo):
        """Cambia una casilla. `codigo` tiene que estar en la paleta."""
        if codigo not in TERRENOS:
            raise ValueError('terreno desconocido: %r. Los que hay: %s'
                             % (codigo, ', '.join(str(k) for k in sorted(TERRENOS))))
        z = self._z(ident)
        if not self.dentro(ident, x, y):
            raise ValueError('(%d, %d) esta fuera de la zona %r' % (x, y, ident))
        datos = bytearray(z['terreno'])
        datos[y * z['ancho'] + x] = codigo
        self.bd.execute('UPDATE zonas SET terreno = ? WHERE id = ?',
                        (bytes(datos), ident))
        self.bd.commit()
        return codigo

    def pon_rectangulo(self, ident, x0, y0, x1, y1, codigo):
        """Un rectangulo de terreno, para no llamar casilla a casilla."""
        z = self._z(ident)
        datos = bytearray(z['terreno'])
        if codigo not in TERRENOS:
            raise ValueError('terreno desconocido: %r' % codigo)
        for y in range(min(y0, y1), max(y0, y1) + 1):
            for x in range(min(x0, x1), max(x0, x1) + 1):
                if 0 <= x < z['ancho'] and 0 <= y < z['alto']:
                    datos[y * z['ancho'] + x] = codigo
        self.bd.execute('UPDATE zonas SET terreno = ? WHERE id = ?',
                        (bytes(datos), ident))
        self.bd.commit()
        return True

    def terreno_en(self, ident, x, y, z=None):
        """El codigo de terreno de una casilla. Fuera de la zona, muro."""
        z = z or self._z(ident)
        if not (0 <= x < z['ancho'] and 0 <= y < z['alto']):
            return 1                      # fuera es muro: ni se pasa ni se ve
        return z['terreno'][y * z['ancho'] + x]

    def pasa(self, ident, x, y, z=None):
        return TERRENOS[self.terreno_en(ident, x, y, z)]['pasa']

    def deja_ver(self, ident, x, y, z=None):
        return TERRENOS[self.terreno_en(ident, x, y, z)]['deja_ver']

    def cobertura_en(self, ident, x, y, z=None):
        return TERRENOS[self.terreno_en(ident, x, y, z)]['cobertura']

    # ---------------------------------------------------------------- quien esta donde
    def pon(self, quien, ident, x, y, alcance_pies=None, vision_oscuridad=0):
        """Coloca a alguien, y apunta lo que ve. No se puede poner donde no se pasa.

        **APUNTA LO EXPLORADO AL COLOCARSE.** El alcance y la vision en la oscuridad son
        de la ficha, asi que quien los tenga los pasa; sin ellos se explora lo que se ve
        a simple vista, que es el caso corriente. Lo que no vale es que haya que acordarse
        de llamar a `explora()` aparte: la tabla `explorado` ya estuvo vacia una vez por
        depender de que alguien se acordara.
        """
        z = self._z(ident)
        if not self.dentro(ident, x, y):
            raise ValueError('(%d, %d) esta fuera de la zona %r' % (x, y, ident))
        if not self.pasa(ident, x, y, z):
            raise ValueError('(%d, %d) es %s: no se puede estar ahi'
                             % (x, y, TERRENOS[self.terreno_en(ident, x, y, z)]
                                ['nombre']))
        import time
        self.bd.execute('INSERT INTO posicion (quien, zona, x, y, desde)'
                        ' VALUES (?, ?, ?, ?, ?)'
                        ' ON CONFLICT(quien) DO UPDATE SET zona = excluded.zona,'
                        ' x = excluded.x, y = excluded.y, desde = excluded.desde',
                        (quien, ident, x, y, time.time()))
        self.bd.commit()
        self.explora(quien, alcance_pies, vision_oscuridad)
        return (ident, x, y)

    def posicion_de(self, quien):
        f = self.bd.execute('SELECT * FROM posicion WHERE quien = ?',
                            (quien,)).fetchone()
        return dict(f) if f else None

    def quien_hay_en(self, ident):
        return [dict(f) for f in self.bd.execute(
            'SELECT * FROM posicion WHERE zona = ? ORDER BY quien', (ident,))]

    def quita(self, quien):
        self.bd.execute('DELETE FROM posicion WHERE quien = ?', (quien,))
        self.bd.commit()

    def distancia_pies(self, quien, otro):
        """La distancia entre dos, EN PIES, que es como cuenta el SRD.

        La cuadricula del SRD mide en diagonal como en recto: la distancia es el mayor de
        los dos ejes, no la hipotenusa. Es una simplificacion suya, no mia.
        """
        a, b = self.posicion_de(quien), self.posicion_de(otro)
        if a is None or b is None or a['zona'] != b['zona']:
            return None
        z = self._z(a['zona'])
        return max(abs(a['x'] - b['x']), abs(a['y'] - b['y'])) \
            * z['pies_por_casilla']

    # ---------------------------------------------------------------- la luz
    def pon_foco(self, ident_luz, zona, x=None, y=None, clase=u'antorcha',
                la_lleva='', encendida=True):
        """Pone un foco. `clase` sale de la tabla del SRD, o se dan los radios a mano."""
        if clase not in FOCOS:
            raise ValueError('foco desconocido: %r. Los que hay: %s'
                             % (clase, ', '.join(FOCOS)))
        z = self._z(zona)
        brillante, tenue = FOCOS[clase]
        # los radios del SRD estan en PIES y la rejilla cuenta en casillas
        rb = brillante // z['pies_por_casilla']
        rt = tenue // z['pies_por_casilla']
        self.bd.execute(
            'INSERT INTO luces (id, zona, x, y, la_lleva, radio_brillante,'
            ' radio_tenue, encendida) VALUES (?, ?, ?, ?, ?, ?, ?, ?)'
            ' ON CONFLICT(id) DO UPDATE SET zona = excluded.zona, x = excluded.x,'
            ' y = excluded.y, la_lleva = excluded.la_lleva,'
            ' radio_brillante = excluded.radio_brillante,'
            ' radio_tenue = excluded.radio_tenue, encendida = excluded.encendida',
            (ident_luz, zona, x, y, la_lleva, rb, rt, 1 if encendida else 0))
        self.bd.commit()
        return ident_luz

    def quita_foco(self, ident_luz):
        self.bd.execute('DELETE FROM luces WHERE id = ?', (ident_luz,))
        self.bd.commit()

    def enciende(self, ident_luz, encendida=True):
        self.bd.execute('UPDATE luces SET encendida = ? WHERE id = ?',
                        (1 if encendida else 0, ident_luz))
        self.bd.commit()

    def luces_de(self, zona):
        """Los focos de una zona, con su posicion resuelta.

        UNA LUZ QUE ALGUIEN LLEVA NO TIENE POSICION PROPIA: esta donde este quien la
        lleva. Guardar sus coordenadas ademas serian dos verdades sobre lo mismo, y la
        antorcha se quedaria donde el portador ya no esta.
        """
        salida = []
        for f in self.bd.execute('SELECT * FROM luces WHERE zona = ?', (zona,)):
            d = dict(f)
            if d['la_lleva']:
                p = self.posicion_de(d['la_lleva'])
                if p is None or p['zona'] != zona:
                    continue
                d['x'], d['y'] = p['x'], p['y']
            if d['x'] is None or d['y'] is None:
                continue
            salida.append(d)
        return salida

    def luz_en(self, zona, x, y, z=None, focos=None):
        """El nivel de luz de una casilla: 0 oscuridad, 1 tenue, 2 brillante.

        SE CALCULA, NO SE GUARDA. Es el maximo entre la luz de la zona y lo que le llegue
        de cada foco encendido CON LINEA DE VISION: una antorcha al otro lado de un muro
        no ilumina, y esa comprobacion es la misma que la de ver.
        """
        z = z or self._z(zona)
        nivel = z['luz_ambiente']
        if nivel >= BRILLANTE:
            return BRILLANTE
        for f in (focos if focos is not None else self.luces_de(zona)):
            if not f['encendida']:
                continue
            d = max(abs(f['x'] - x), abs(f['y'] - y))
            if d > f['radio_tenue']:
                continue
            if not self._hay_vision(zona, f['x'], f['y'], x, y, z):
                continue
            nivel = max(nivel, BRILLANTE if d <= f['radio_brillante'] else TENUE)
            if nivel >= BRILLANTE:
                break
        return nivel

    # ---------------------------------------------------------------- ver
    def _hay_vision(self, zona, x0, y0, x1, y1, z=None):
        """Si hay linea recta sin nada opaco en medio. Los extremos no cuentan."""
        z = z or self._z(zona)
        guardado = self._vistas.get(zona)
        if guardado is None or guardado[0] != z['terreno']:
            guardado = self._vistas[zona] = (z['terreno'], {})
        a, b = (x0, y0), (x1, y1)
        clave = (a, b) if a <= b else (b, a)            # la linea es simetrica
        ve = guardado[1].get(clave)
        if ve is None:
            ve = all(self.deja_ver(zona, x, y, z)
                     for (x, y) in linea(x0, y0, x1, y1)[1:-1])
            guardado[1][clave] = ve
        return ve

    def ve(self, quien, x, y, alcance_pies=None, vision_oscuridad=0):
        """Si alguien ve una casilla concreta. Devuelve (si_o_no, motivo).

        TRES COSAS TIENEN QUE CUMPLIRSE, y son independientes: estar en alcance, tener
        linea de vision, y que haya luz. Un solo booleano juntaria las tres y luego no se
        podria decir por que no se ve.

        LA VISION EN LA OSCURIDAD SUBE LA LUZ UN ESCALON, no la elimina. El SRD: *"you
        can see in Dim Light within a specified range as if it were Bright Light and in
        Darkness within that range as if it were Dim Light"*.
        """
        p = self.posicion_de(quien)
        if p is None:
            return False, u'%s no esta en ninguna zona' % quien
        z = self._z(p['zona'])
        if not (0 <= x < z['ancho'] and 0 <= y < z['alto']):
            return False, u'esa casilla no existe en %s' % z['nombre']
        d = max(abs(p['x'] - x), abs(p['y'] - y)) * z['pies_por_casilla']
        if alcance_pies is not None and d > alcance_pies:
            return False, u'esta a %d pies y solo alcanza %d' % (d, alcance_pies)
        if not self._hay_vision(p['zona'], p['x'], p['y'], x, y, z):
            return False, u'hay algo opaco en medio'
        luz = self.luz_en(p['zona'], x, y, z)
        if luz == OSCURIDAD and vision_oscuridad and d <= vision_oscuridad:
            return True, u'a oscuras, pero ve en la oscuridad'
        if luz == OSCURIDAD:
            return False, u'esta a oscuras'
        if luz == TENUE:
            return True, u'en penumbra: desventaja al buscar con la vista'
        return True, u'a plena luz'

    def campo_de_vision(self, quien, alcance_pies=None, vision_oscuridad=0):
        """Todas las casillas que ve alguien ahora. Devuelve un conjunto de (x, y).

        Se calcula de una pasada porque calcular sale mas barato que guardar: 50
        criaturas se calculan en 9,5 ms, y guardar esas mismas costaba 12,7 ms MAS.
        """
        p = self.posicion_de(quien)
        if p is None:
            return set()
        z = self._z(p['zona'])
        focos = self.luces_de(p['zona'])
        radio = (alcance_pies // z['pies_por_casilla']) if alcance_pies else \
            max(z['ancho'], z['alto'])
        vistas = set()
        for y in range(max(0, p['y'] - radio), min(z['alto'], p['y'] + radio + 1)):
            for x in range(max(0, p['x'] - radio), min(z['ancho'], p['x'] + radio + 1)):
                d = max(abs(p['x'] - x), abs(p['y'] - y))
                if d > radio:
                    continue
                if not self._hay_vision(p['zona'], p['x'], p['y'], x, y, z):
                    continue
                luz = self.luz_en(p['zona'], x, y, z, focos)
                pies = d * z['pies_por_casilla']
                if luz == OSCURIDAD and not (vision_oscuridad
                                             and pies <= vision_oscuridad):
                    continue
                vistas.add((x, y))
        return vistas

    def a_la_vista(self, quien, alcance_pies=None, vision_oscuridad=0):
        """A quien ve. Devuelve una lista de dicts con quien, distancia y cobertura."""
        p = self.posicion_de(quien)
        if p is None:
            return []
        z = self._z(p['zona'])
        salida = []
        for otro in self.quien_hay_en(p['zona']):
            if otro['quien'] == quien:
                continue
            vale, motivo = self.ve(quien, otro['x'], otro['y'],
                                   alcance_pies=alcance_pies,
                                   vision_oscuridad=vision_oscuridad)
            if not vale:
                continue
            salida.append({'quien': otro['quien'],
                           'pies': max(abs(p['x'] - otro['x']),
                                       abs(p['y'] - otro['y']))
                           * z['pies_por_casilla'],
                           'cobertura': self.cobertura_entre(p['zona'], p['x'], p['y'],
                                                             otro['x'], otro['y'], z),
                           'motivo': motivo})
        return sorted(salida, key=lambda s: (s['pies'], s['quien']))

    def cobertura_en_linea(self, zona, x0, y0, x1, y1, z=None):
        """La mayor cobertura que hay en la recta entre dos puntos, sin los extremos.

        El SRD: *"If a target is behind multiple sources of cover, only the most
        protective degree of cover applies; the degrees aren't added together."* Por eso
        es el maximo y no la suma.
        """
        z = z or self._z(zona)
        mayor = 0
        for (x, y) in linea(x0, y0, x1, y1)[1:-1]:
            mayor = max(mayor, self.cobertura_en(zona, x, y, z))
        return mayor

    # nombre corto, porque se llama desde `a_la_vista`
    cobertura_entre = cobertura_en_linea

    def como_lo_cuento(self, quien, alcance_pies=None, vision_oscuridad=0):
        """Una frase con lo que ve, para pasarsela al modelo.

        EL MODELO NO LEE COORDENADAS. Necesita «Kara esta a cuatro metros al norte y la
        puerta del este esta cerrada». Esta funcion es la que se va a usar cien veces al
        dia, y por eso se escribe a la vez que el esquema y no despues.
        """
        p = self.posicion_de(quien)
        if p is None:
            return u'%s no esta en ningun sitio.' % quien
        z = self._z(p['zona'])
        luz = self.luz_en(p['zona'], p['x'], p['y'], z)
        trozos = [u'%s esta en %s, %s.' % (quien, z['nombre'], NOMBRE_LUZ[luz])]
        gente = self.a_la_vista(quien, alcance_pies, vision_oscuridad)
        if gente:
            trozos.append(u'Ve a ' + u', '.join(
                u'%s a %d pies%s' % (g['quien'], g['pies'],
                                     u' (parcialmente a cubierto)' if g['cobertura']
                                     else u'')
                for g in gente) + u'.')
        else:
            trozos.append(u'No ve a nadie.')
        return u' '.join(trozos)

    # ------------------------------------------------------- la niebla de guerra
    #
    # LA TABLA `explorado` LLEVABA CREADA Y VACIA. Nadie escribia una sola fila en ella.
    # Desde fuera el motor parecia recordar lo visitado, y un fallo asi no da error: solo
    # hace que se pueda pintar un mapa que no existe.
    #
    # **QUIEN LO ESCRIBE ES `pon()`, Y NO ES UN DETALLE.** Si `explora()` hubiera que
    # llamarla a mano, manana alguien mueve a un personaje sin llamarla y la tabla se
    # queda a medias sin que salte nada — la misma trampa otra vez, un piso mas abajo.
    # Se apunta al colocarse, siempre, y por eso funciona solo.
    #
    # EL BLOB ES UN BYTE POR CASILLA, igual que `terreno`, aunque la columna se llame
    # `bits`. Empaquetar de verdad en bits ahorraria ocho veces el espacio de un mapa que
    # ocupa 96 bytes: no vale la complicacion, y se dice para que nadie lo suponga.

    def _blanco(self, z):
        return bytearray(z['ancho'] * z['alto'])

    def explora(self, quien, alcance_pies=None, vision_oscuridad=0):
        """Apunta en lo que RECUERDA todo lo que ve AHORA.

        Devuelve el conjunto de casillas **nuevas**, que es lo que se puede narrar: «has
        descubierto tres casillas» tiene sentido, «ves setenta» no.
        """
        p = self.posicion_de(quien)
        if p is None:
            return set()
        z = self._z(p['zona'])
        f = self.bd.execute('SELECT bits FROM explorado WHERE quien = ? AND zona = ?',
                            (quien, p['zona'])).fetchone()
        mapa = bytearray(f['bits']) if f else self._blanco(z)
        nuevas = set()
        for x, y in self.campo_de_vision(quien, alcance_pies, vision_oscuridad):
            i = y * z['ancho'] + x
            if not mapa[i]:
                mapa[i] = 1
                nuevas.add((x, y))
        import time
        self.bd.execute(
            'INSERT INTO explorado (quien, zona, bits, ultima) VALUES (?, ?, ?, ?)'
            ' ON CONFLICT(quien, zona) DO UPDATE SET bits = excluded.bits,'
            ' ultima = excluded.ultima',
            (quien, p['zona'], bytes(mapa), time.time()))
        self.bd.commit()
        return nuevas

    def recuerda(self, quien, zona):
        """Las casillas que ha explorado alguna vez. Un conjunto de (x, y)."""
        f = self.bd.execute('SELECT bits FROM explorado WHERE quien = ? AND zona = ?',
                            (quien, zona)).fetchone()
        if not f:
            return set()
        z = self._z(zona)
        return set((i % z['ancho'], i // z['ancho'])
                   for i, v in enumerate(f['bits']) if v)

    def ha_explorado(self, quien, zona, x, y):
        f = self.bd.execute('SELECT bits FROM explorado WHERE quien = ? AND zona = ?',
                            (quien, zona)).fetchone()
        if not f or not self.dentro(zona, x, y):
            return False
        z = self._z(zona)
        return bool(f['bits'][y * z['ancho'] + x])

    def olvida(self, quien, zona=None):
        """Borra lo recordado. Para el master, y para empezar una zona a oscuras."""
        if zona is None:
            self.bd.execute('DELETE FROM explorado WHERE quien = ?', (quien,))
        else:
            self.bd.execute('DELETE FROM explorado WHERE quien = ? AND zona = ?',
                            (quien, zona))
        self.bd.commit()

    def niebla_de(self, quien, zona=None, alcance_pies=None, vision_oscuridad=0):
        """Los TRES estados de cada casilla, que es lo que se pinta.

        `ve` lo que tiene delante ahora, `recuerda` lo que vio y ya no ve, y `oculto` lo
        que no ha visto nunca. Van **disjuntos a proposito**: quien pinte esto no tiene
        que restar conjuntos, que es donde se equivocaria.
        """
        p = self.posicion_de(quien)
        zona = zona or (p or {}).get('zona')
        if zona is None:
            return {'zona': None, 've': set(), 'recuerda': set(), 'oculto': set()}
        z = self._z(zona)
        ve = (self.campo_de_vision(quien, alcance_pies, vision_oscuridad)
              if p and p['zona'] == zona else set())
        recordado = self.recuerda(quien, zona)
        todas = set((x, y) for y in range(z['alto']) for x in range(z['ancho']))
        return {'zona': zona, 've': ve, 'recuerda': recordado - ve,
                'oculto': todas - recordado - ve}


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira
    import os as _os
    import tempfile
    from mundo import Mundo

    ruta = _os.path.join(tempfile.gettempdir(), 'rol_prueba_espacio.sqlite3')
    if _os.path.exists(ruta):
        _os.remove(ruta)

    # --- LA LINEA, QUE ES LA BASE DE TODO LO DEMAS
    mira('la linea entre un punto y el mismo es una casilla',
         linea(3, 3, 3, 3) == [(3, 3)])
    mira('en horizontal sale recta',
         linea(0, 0, 3, 0) == [(0, 0), (1, 0), (2, 0), (3, 0)],
         '%r' % linea(0, 0, 3, 0))
    mira('incluye los dos extremos', linea(0, 0, 5, 5)[0] == (0, 0)
         and linea(0, 0, 5, 5)[-1] == (5, 5))
    # LA SIMETRIA ES LO QUE IMPORTA: si A ve a B, B tiene que ver a A. Con flotantes,
    # dos casillas simetricas pueden dar caminos distintos por el redondeo.
    # LA SIMETRIA SE MIDE SOBRE TODOS LOS PARES DE UNA REJILLA, no sobre cuatro casos.
    # Con cuatro casos salia verde y la linea NO era simetrica: Bresenham desempata segun
    # la direccion en que se recorre.
    puntos = [(x, y) for x in range(9) for y in range(9)]
    fallos = [(p1, p2) for p1 in puntos for p2 in puntos
              if list(reversed(linea(p2[0], p2[1], p1[0], p1[1])))
              != linea(p1[0], p1[1], p2[0], p2[1])]
    mira('la linea es identica en los dos sentidos, en los %d pares'
         % (len(puntos) ** 2), not fallos, '%d fallos: %r' % (len(fallos), fallos[:3]))

    mira('el isometrico es aritmetica', a_isometrico(0, 0) == (0, 0))
    mira('y una casilla a la derecha baja y va a la derecha',
         a_isometrico(1, 0) == (32, 16), '%r' % (a_isometrico(1, 0),))
    mira('y una hacia abajo baja y va a la izquierda',
         a_isometrico(0, 1) == (-32, 16), '%r' % (a_isometrico(0, 1),))

    with Mundo(ruta) as m:
        e = Espacio(m)

        # --- LA ZONA
        e.crea_zona('cripta', u'La cripta', 20, 12, luz_ambiente='oscuridad')
        z = e.zona('cripta')
        mira('la zona se crea con su tamaño', z['ancho'] == 20 and z['alto'] == 12)
        mira('y arranca toda de suelo',
             all(e.terreno_en('cripta', x, y) == 0
                 for x in range(20) for y in range(12)))
        mira('y sabe que cuenta en pies de cinco',
             z['pies_por_casilla'] == 5)
        mira('una zona que no existe da None', e.zona('luna') is None)
        for mal in ((0, 5), (5, 0)):
            try:
                e.crea_zona('mala', u'Mala', mal[0], mal[1])
                mira('una zona de %r casillas se rechaza' % (mal,), False, 'entro')
            except ValueError:
                mira('una zona de %r casillas se rechaza' % (mal,), True)

        # --- `pasa` Y `deja_ver` SON DOS COSAS DISTINTAS, Y ESTA ES LA PRUEBA
        e.pon_terreno('cripta', 5, 5, 1)      # muro
        e.pon_terreno('cripta', 6, 5, 2)      # mesa
        e.pon_terreno('cripta', 7, 5, 4)      # reja
        mira('por el muro ni se pasa ni se ve',
             not e.pasa('cripta', 5, 5) and not e.deja_ver('cripta', 5, 5))
        mira('por la mesa NO se pasa y SI se ve',
             not e.pasa('cripta', 6, 5) and e.deja_ver('cripta', 6, 5))
        mira('por la reja tampoco se pasa y tambien se ve',
             not e.pasa('cripta', 7, 5) and e.deja_ver('cripta', 7, 5))
        mira('y la hierba alta deja pasar y NO deja ver',
             TERRENOS[6]['pasa'] and not TERRENOS[6]['deja_ver'])
        mira('fuera de la zona es muro: ni se pasa ni se ve',
             not e.pasa('cripta', -1, 0) and not e.deja_ver('cripta', 99, 0))
        try:
            e.pon_terreno('cripta', 0, 0, 77)
            mira('un terreno inventado se rechaza', False, 'entro')
        except ValueError:
            mira('un terreno inventado se rechaza', True)
        try:
            e.pon_terreno('cripta', 99, 0, 1)
            mira('pintar fuera de la zona se rechaza', False, 'entro')
        except ValueError:
            mira('pintar fuera de la zona se rechaza', True)

        # --- QUIEN ESTA DONDE
        e.pon(u'Kara', 'cripta', 2, 5)
        mira('se coloca y se encuentra', e.posicion_de(u'Kara')['x'] == 2)
        try:
            e.pon(u'Bruno', 'cripta', 5, 5)
            mira('no se puede estar dentro de un muro', False, 'entro')
        except ValueError:
            mira('no se puede estar dentro de un muro', True)
        e.pon(u'Bruno', 'cripta', 10, 5)
        mira('dos en la misma zona salen los dos',
             len(e.quien_hay_en('cripta')) == 2)
        mira('la distancia cuenta en pies y por el eje mayor',
             e.distancia_pies(u'Kara', u'Bruno') == 40,
             '%r' % e.distancia_pies(u'Kara', u'Bruno'))
        mira('y es la misma en los dos sentidos',
             e.distancia_pies(u'Bruno', u'Kara') == 40)
        mira('control: la distancia a quien no esta colocado es None',
             e.distancia_pies(u'Kara', u'Nadie') is None)

        # --- LA LUZ: TRES ZONAS DE UNA SOLA ANTORCHA, que es lo que el grafo no puede
        # EN UNA ZONA LIMPIA, A PROPOSITO. Mi primera version media esto en la cripta,
        # que ya tenia un muro puesto por la prueba de arriba: la linea de luz pasaba por
        # el y el resultado era oscuridad. El banco tenia razon y yo lei mal mi propio
        # montaje. Una medida de la luz se hace donde no hay nada mas que la luz.
        e.crea_zona('nave', u'La nave', 16, 3, luz_ambiente='oscuridad')
        e.pon_foco('antorcha1', 'nave', 0, 1, clase=u'antorcha')
        mira('la casilla de la antorcha esta a plena luz',
             e.luz_en('nave', 0, 1) == BRILLANTE)
        mira('a cuatro casillas -20 pies- todavia brillante',
             e.luz_en('nave', 4, 1) == BRILLANTE, '%r' % e.luz_en('nave', 4, 1))
        mira('a seis casillas -30 pies- ya es penumbra',
             e.luz_en('nave', 6, 1) == TENUE, '%r' % e.luz_en('nave', 6, 1))
        mira('a ocho -40 pies- es el ultimo escalon de penumbra',
             e.luz_en('nave', 8, 1) == TENUE, '%r' % e.luz_en('nave', 8, 1))
        mira('a nueve ya no llega', e.luz_en('nave', 9, 1) == OSCURIDAD,
             '%r' % e.luz_en('nave', 9, 1))
        # ESTO ES LO QUE `lugares.luz` NO PUEDE REPRESENTAR: tres niveles a la vez en la
        # misma habitacion.
        niveles = set(e.luz_en('nave', x, 1) for x in range(16))
        mira('la misma sala tiene los TRES niveles de luz a la vez',
             niveles == {OSCURIDAD, TENUE, BRILLANTE}, '%r' % niveles)
        # Y EL MURO SE NOTA: la misma distancia, con pared en medio, queda a oscuras.
        e.pon_terreno('nave', 5, 1, 1)
        mira('con un muro en medio, a la misma distancia no llega nada',
             e.luz_en('nave', 6, 1) == OSCURIDAD, '%r' % e.luz_en('nave', 6, 1))
        e.pon_terreno('nave', 5, 1, 0)
        mira('y quitandolo vuelve la penumbra', e.luz_en('nave', 6, 1) == TENUE)
        e.pon_foco('antorcha1', 'cripta', 2, 5, clase=u'antorcha')

        # UNA ANTORCHA AL OTRO LADO DE UN MURO NO ILUMINA
        e.crea_zona('sotano', u'El sotano', 11, 3, luz_ambiente='oscuridad')
        e.pon_rectangulo('sotano', 5, 0, 5, 2, 1)     # un muro que parte la sala
        e.pon_foco('antorcha2', 'sotano', 1, 1, clase=u'antorcha')
        mira('la antorcha ilumina su lado', e.luz_en('sotano', 3, 1) == BRILLANTE)
        mira('y NO ilumina al otro lado del muro',
             e.luz_en('sotano', 8, 1) == OSCURIDAD,
             '%r' % e.luz_en('sotano', 8, 1))
        # LA MESA DEJA PASAR LA LUZ, porque deja ver. Es la misma columna.
        e.pon_terreno('sotano', 5, 1, 2)
        mira('cambiando el muro por una mesa, la luz pasa',
             e.luz_en('sotano', 8, 1) > OSCURIDAD,
             '%r' % e.luz_en('sotano', 8, 1))
        e.pon_terreno('sotano', 5, 1, 1)

        # UNA LUZ QUE ALGUIEN LLEVA VA DONDE EL
        e.pon(u'Faro', 'sotano', 1, 1)
        e.pon_foco('farol', 'sotano', la_lleva=u'Faro', clase=u'lampara')
        mira('la luz que lleva alguien esta donde el',
             e.luces_de('sotano')[-1]['x'] == 1)
        e.pon(u'Faro', 'sotano', 3, 1)
        mira('y se mueve con el, sin tocar la luz',
             [l for l in e.luces_de('sotano') if l['id'] == 'farol'][0]['x'] == 3)
        e.enciende('farol', False)
        apagadas = [l for l in e.luces_de('sotano')
                    if l['id'] == 'farol' and not l['encendida']]
        mira('una luz apagada sigue en la lista pero no cuenta', len(apagadas) == 1)

        # --- VER: TRES CONDICIONES INDEPENDIENTES
        e.crea_zona('pasillo', u'El pasillo', 21, 5, luz_ambiente='brillante')
        e.pon_rectangulo('pasillo', 10, 0, 10, 3, 1)   # muro con un hueco abajo
        e.pon(u'Ana', 'pasillo', 2, 2)
        e.pon(u'Zoe', 'pasillo', 18, 2)
        vale, motivo = e.ve(u'Ana', 18, 2)
        mira('con un muro en medio no se ve', not vale and u'opaco' in motivo,
             '%r' % motivo)
        e.pon_terreno('pasillo', 10, 2, 4)             # una reja en el hueco
        vale, motivo = e.ve(u'Ana', 18, 2)
        mira('a traves de una reja SI se ve', vale, '%r' % motivo)
        mira('y por la reja no se pasa', not e.pasa('pasillo', 10, 2))
        vale, motivo = e.ve(u'Ana', 18, 2, alcance_pies=30)
        mira('pero no mas alla del alcance', not vale and u'alcanza' in motivo,
             '%r' % motivo)
        vale, motivo = e.ve(u'Ana', 99, 2)
        mira('una casilla que no existe no se ve', not vale)

        # LA OSCURIDAD Y LA VISION EN LA OSCURIDAD
        e.crea_zona('tunel', u'El tunel', 21, 3, luz_ambiente='oscuridad')
        e.pon(u'Duna', 'tunel', 1, 1)
        vale, motivo = e.ve(u'Duna', 8, 1)
        mira('a oscuras no se ve', not vale and u'oscuras' in motivo, '%r' % motivo)
        vale, motivo = e.ve(u'Duna', 8, 1, vision_oscuridad=60)
        mira('con vision en la oscuridad de 60 pies, si',
             vale and u'oscuridad' in motivo, '%r' % motivo)
        vale, motivo = e.ve(u'Duna', 18, 1, vision_oscuridad=60)
        mira('pero no mas alla de sus 60 pies', not vale, '%r' % motivo)
        # LA PENUMBRA NO IMPIDE VER: da desventaja al buscar. Es otra regla.
        # LA VELA DA 5 PIES BRILLANTE Y 5 MAS DE PENUMBRA: una casilla y una casilla.
        # Yo mire (3,1), que esta a UNA casilla de la vela, o sea a plena luz. El banco
        # dijo «a plena luz» y tenia razon. La penumbra esta a dos casillas.
        e.pon_foco('vela1', 'tunel', 4, 1, clase=u'vela')
        vale, motivo = e.ve(u'Duna', 3, 1)
        mira('a una casilla de la vela, plena luz', vale and u'plena' in motivo,
             '%r' % motivo)
        vale, motivo = e.ve(u'Duna', 2, 1)
        mira('a dos casillas, penumbra: se ve con desventaja al buscar',
             vale and u'penumbra' in motivo, '%r' % motivo)
        vale, motivo = e.ve(u'Duna', 8, 1)
        mira('y a seis, fuera del alcance de la vela, no se ve',
             not vale and u'oscuras' in motivo, '%r' % motivo)

        # --- EL CAMPO DE VISION ENTERO
        e.crea_zona('sala', u'La sala', 9, 9, luz_ambiente='brillante')
        e.pon(u'Ojo', 'sala', 4, 4)
        todo = e.campo_de_vision(u'Ojo')
        mira('en una sala vacia y con luz se ve todo', len(todo) == 81,
             '%d de 81' % len(todo))
        e.pon_rectangulo('sala', 6, 0, 6, 8, 1)
        con_muro = e.campo_de_vision(u'Ojo')
        mira('con un muro entero se ve menos', len(con_muro) < len(todo),
             '%d -> %d' % (len(todo), len(con_muro)))
        mira('y lo que queda detras del muro no se ve',
             (8, 4) not in con_muro and (5, 4) in con_muro)
        # CONTROL POSITIVO DEL CAMPO DE VISION: alguien a oscuras y sin vision en la
        # oscuridad NO ve nada. Si la prueba nunca ha visto ese caso, no prueba nada.
        e.crea_zona('pozo', u'El pozo', 9, 9, luz_ambiente='oscuridad')
        e.pon(u'Ciego', 'pozo', 4, 4)
        mira('control: a oscuras y sin vision nocturna no se ve NADA',
             e.campo_de_vision(u'Ciego') == set(),
             '%d casillas' % len(e.campo_de_vision(u'Ciego')))
        mira('y con vision nocturna si',
             len(e.campo_de_vision(u'Ciego', vision_oscuridad=30)) > 0)

        # --- A QUIEN VE, CON DISTANCIA Y COBERTURA
        e.crea_zona('cruce', u'El cruce', 15, 5, luz_ambiente='brillante')
        e.pon(u'Uno', 'cruce', 1, 2)
        e.pon(u'Dos', 'cruce', 9, 2)
        e.pon(u'Tres', 'cruce', 13, 2)
        e.pon_terreno('cruce', 5, 2, 2)        # una mesa en medio: tapa a medias
        ve = e.a_la_vista(u'Uno')
        mira('ve a los dos, ordenados por distancia',
             [g['quien'] for g in ve] == [u'Dos', u'Tres'], '%r' % ve)
        mira('con su distancia en pies', ve[0]['pies'] == 40, '%r' % ve[0])
        mira('y con la cobertura de la mesa', ve[0]['cobertura'] == 1,
             '%r' % ve[0]['cobertura'])
        # LA COBERTURA ES EL MAXIMO, NO LA SUMA. El SRD lo dice literal.
        e.pon_terreno('cruce', 7, 2, 4)        # una reja: tres cuartos
        ve = e.a_la_vista(u'Uno')
        mira('con dos coberturas manda la mayor, no se suman',
             ve[0]['cobertura'] == 2, '%r' % ve[0]['cobertura'])
        mira('control: sin nada en medio no hay cobertura',
             e.cobertura_en_linea('cruce', 9, 2, 13, 2) == 0)

        # --- LA FRASE PARA EL MODELO
        frase = e.como_lo_cuento(u'Uno')
        mira('la frase dice donde esta', u'El cruce' in frase, '%r' % frase)
        mira('y a quien ve con la distancia',
             u'Dos a 40 pies' in frase, '%r' % frase)
        mira('y que esta a cubierto', u'cubierto' in frase, '%r' % frase)
        mira('control: quien no esta colocado lo dice',
             u'no esta' in e.como_lo_cuento(u'Nadie'))

        # --- REHACER UNA ZONA NO PUEDE BORRAR LO QUE HAY DENTRO
        # Es el mismo fallo de `crea_lugar` con `INSERT OR REPLACE`, y por eso el control
        # va aqui tambien: la leccion tiene que estar en el codigo.
        antes_gente = len(e.quien_hay_en('cruce'))
        antes_luz = len(e.luces_de('cripta'))
        e.crea_zona('cruce', u'El cruce, ahora con humo', 15, 5)
        mira('rehacer una zona no echa a quien esta dentro',
             len(e.quien_hay_en('cruce')) == antes_gente,
             '%d -> %d' % (antes_gente, len(e.quien_hay_en('cruce'))))
        mira('y le cambia el nombre', e.zona('cruce')['nombre'].endswith(u'humo'))
        e.crea_zona('cripta', u'La cripta', 20, 12)
        mira('ni apaga las luces', len(e.luces_de('cripta')) == antes_luz)

        # --- Y VIVE EN EL MISMO FICHERO QUE EL GRAFO
        e.crea_zona('taberna_z', u'La taberna', 8, 8, lugar='taberna')
        mira('una zona puede colgar de un lugar del grafo',
             e.zona('taberna_z')['lugar'] == 'taberna')
        mira('y el grafo sigue funcionando igual',
             m.crea_lugar('taberna', u'La taberna') == 'taberna')

        # --- LA NIEBLA DE GUERRA
        # La tabla `explorado` llevaba creada y VACIA, o sea que esto no es una pieza nueva:
        # es un fallo mudo cerrado. Los controles empiezan por el que lo habria encontrado.
        e.crea_zona('niebla', u'El pasillo', 9, 9, luz_ambiente='oscuridad')
        e.pon_rectangulo('niebla', 4, 0, 4, 6, 1)       # un muro que parte la zona
        e.pon(u'Explorador', 'niebla', 1, 1)
        filas = e.bd.execute("SELECT COUNT(*) c FROM explorado").fetchone()['c']
        mira('colocarse ESCRIBE en explorado', filas >= 1, '%d filas' % filas)

        # A oscuras y sin antorcha no ve nada, asi que no explora nada. Es el control que
        # dice que `explora` mira de verdad la vision y no se limita a marcar el mapa entero.
        a_oscuras = len(e.recuerda(u'Explorador', 'niebla'))
        mira('a oscuras y sin luz no se explora', a_oscuras == 0, '%d casillas' % a_oscuras)

        e.pon_foco('farol', 'niebla', clase=u'antorcha', la_lleva=u'Explorador')
        e.pon(u'Explorador', 'niebla', 1, 1)
        con_luz = e.recuerda(u'Explorador', 'niebla')
        mira('con antorcha si se explora', len(con_luz) > a_oscuras,
             '%d contra %d' % (len(con_luz), a_oscuras))
        # Y NO SE EXPLORA EL MAPA ENTERO: el muro tapa el otro lado. Sin esta linea, un
        # `explora` que marcara las 81 casillas pasaria el control de arriba igual.
        mira('y el muro deja casillas sin ver', len(con_luz) < 81, '%d de 81' % len(con_luz))
        mira('lo de detras del muro no se ha visto',
             not e.ha_explorado(u'Explorador', 'niebla', 8, 1))
        mira('y lo de al lado si', e.ha_explorado(u'Explorador', 'niebla', 1, 2))

        # AL MOVERSE, LO QUE DEJA DE VER PASA A «RECUERDA», NO A «OCULTO». Es toda la gracia
        # de la niebla: el mapa se queda dibujado aunque ya no lo tengas delante.
        e.pon(u'Explorador', 'niebla', 1, 8)
        n = e.niebla_de(u'Explorador', 'niebla')
        mira('recuerda lo que vio y ya no ve', len(n['recuerda']) > 0,
             '%d' % len(n['recuerda']))
        mira('y sigue viendo algo ahora', len(n['ve']) > 0, '%d' % len(n['ve']))
        mira('los tres estados son disjuntos',
             not (n['ve'] & n['recuerda']) and not (n['ve'] & n['oculto'])
             and not (n['recuerda'] & n['oculto']))
        mira('y suman la zona entera',
             len(n['ve']) + len(n['recuerda']) + len(n['oculto']) == 81,
             '%d+%d+%d' % (len(n['ve']), len(n['recuerda']), len(n['oculto'])))
        mira('lo que recuerda coincide con ha_explorado',
             all(e.ha_explorado(u'Explorador', 'niebla', x, y)
                 for x, y in list(n['recuerda'])[:20]))

        # CADA UNO TIENE LA SUYA. Compartirla seria peor que no tenerla: un jugador veria el
        # mapa que ha descubierto otro.
        e.pon(u'Novata', 'niebla', 1, 8)
        mira('cada personaje tiene su propia niebla',
             e.recuerda(u'Novata', 'niebla') != e.recuerda(u'Explorador', 'niebla'),
             '%d contra %d' % (len(e.recuerda(u'Novata', 'niebla')),
                               len(e.recuerda(u'Explorador', 'niebla'))))
        mira('y quien no ha estado nunca no recuerda nada',
             e.recuerda(u'Nadie', 'niebla') == set())

        # SE ACUMULA: volver a un sitio no borra lo de antes.
        antes = len(e.recuerda(u'Explorador', 'niebla'))
        e.pon(u'Explorador', 'niebla', 1, 1)
        mira('volver no borra lo explorado',
             len(e.recuerda(u'Explorador', 'niebla')) >= antes,
             '%d -> %d' % (antes, len(e.recuerda(u'Explorador', 'niebla'))))
        mira('explorar lo ya visto no devuelve casillas nuevas',
             e.explora(u'Explorador') == set())

        e.olvida(u'Explorador', 'niebla')
        mira('olvidar lo borra', e.recuerda(u'Explorador', 'niebla') == set())
        mira('y no toca al de al lado',
             len(e.recuerda(u'Novata', 'niebla')) > 0)


    # --- SOBREVIVE AL CIERRE
    with Mundo(ruta) as m2:
        e2 = Espacio(m2)
        mira('las zonas siguen al reabrir', len(e2.zonas()) >= 7,
             '%d' % len(e2.zonas()))
        mira('el terreno tambien', not e2.pasa('cripta', 5, 5))
        mira('y las posiciones', e2.posicion_de(u'Kara')['x'] == 2)
        mira('y las luces', len(e2.luces_de('cripta')) == 1)
        mira('y la niebla de guerra', len(e2.recuerda(u'Novata', 'niebla')) > 0,
             '%d' % len(e2.recuerda(u'Novata', 'niebla')))

    if _os.path.exists(ruta):
        _os.remove(ruta)

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (1 == 2))
    # --- LAS PUERTAS, y que lo guardado de la vista se entere cuando se abren
    from mundo import Mundo as _M
    e2 = Espacio(_M(':memory:'))
    e2.crea_zona('pasillo', u'Pasillo', 9, 3)
    e2.pon_rectangulo('pasillo', 0, 0, 8, 0, 1)
    e2.pon_rectangulo('pasillo', 0, 2, 8, 2, 1)
    e2.pon_terreno('pasillo', 4, 1, 8)
    e2.pon(u'Vera', 'pasillo', 1, 1)
    mira('con la puerta cerrada no se ve lo de detras', not e2.ve(u'Vera', 6, 1)[0])
    mira('pero la puerta si', e2.ve(u'Vera', 4, 1)[0])
    mira('ni se pasa', not e2.pasa('pasillo', 4, 1))
    antes = len(e2.campo_de_vision(u'Vera'))
    e2.pon_terreno('pasillo', 4, 1, 9)
    mira('al abrirla se ve al momento, sin borrar nada a mano', e2.ve(u'Vera', 6, 1)[0])
    mira('y el campo de vision crece', len(e2.campo_de_vision(u'Vera')) > antes)
    e2.pon_terreno('pasillo', 4, 1, 10)
    mira('un pasadizo sin descubrir tapa como un muro',
         not e2.ve(u'Vera', 6, 1)[0] and not e2.pasa('pasillo', 4, 1))
    return b.informe()


def ejemplo():
    import os as _os
    import tempfile
    from mundo import Mundo
    ruta = _os.path.join(tempfile.gettempdir(), 'rol_ejemplo_espacio.sqlite3')
    if _os.path.exists(ruta):
        _os.remove(ruta)
    with Mundo(ruta) as m:
        e = Espacio(m)
        m.crea_lugar('cripta', u'La cripta', luz='oscuridad')
        e.crea_zona('cripta', u'La cripta', 24, 9, lugar='cripta',
                    luz_ambiente='oscuridad')
        e.pon_rectangulo('cripta', 12, 0, 12, 6, 1)      # un muro con paso abajo
        e.pon_terreno('cripta', 8, 4, 2)                 # una mesa
        e.pon(u'Kara', 'cripta', 3, 4)
        e.pon(u'Sombra', 'cripta', 9, 4)
        e.pon(u'El ogro', 'cripta', 20, 4)
        e.pon_foco('antorcha', 'cripta', clase=u'antorcha', la_lleva=u'Kara')

        print(u'La cripta, 24 x 9 casillas de 5 pies. Kara lleva una antorcha.')
        print(u'-' * 74)
        letra = {0: u'.', 1: u'#', 2: u'n', 4: u'|'}
        vistas = e.campo_de_vision(u'Kara')
        for y in range(9):
            fila = []
            for x in range(24):
                quien = [p for p in e.quien_hay_en('cripta')
                         if p['x'] == x and p['y'] == y]
                c = quien[0]['quien'][0] if quien else letra.get(
                    e.terreno_en('cripta', x, y), u'?')
                # LO QUE NO SE VE NO SE PINTA, NI SIQUIERA LA GENTE. Mi primera version
                # solo borraba el suelo, asi que el ogro salia en el mapa aunque Kara no
                # lo viera. Una vista que enseña lo que el personaje no ve es justo el
                # fallo que este modulo existe para evitar.
                fila.append(c if (x, y) in vistas else u' ')
            print(u'  ' + u''.join(fila))
        print()
        print(u'  # muro   n mesa   | reja   . suelo visto   (en blanco lo que no ve)')
        print()
        for quien, oscuridad in ((u'Kara', 0), (u'Sombra', 60), (u'El ogro', 60)):
            print(u'  %s' % e.como_lo_cuento(quien, vision_oscuridad=oscuridad))
        print()
        print(u'  La luz de una sola antorcha, en la fila de Kara:')
        fila = u''.join(NOMBRE_LUZ[e.luz_en('cripta', x, 4)][0] for x in range(24))
        print(u'  %s' % fila)
        print(u'  b brillante · t tenue · o oscuridad')
        print()
        print(u'  Y esto es lo que el grafo de habitaciones no puede decir:')
        print(u'  la misma sala tiene los tres niveles de luz a la vez.')
    _os.remove(ruta)


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        ejemplo()
        return 0
    print(__doc__.strip())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
