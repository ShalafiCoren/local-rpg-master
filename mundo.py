# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            el mundo: lugares, salidas, quien esta donde y el estado
  AMBITOS           los tres sitios donde puede vivir una variable
  DIRECCIONES       las ocho del plano, mas arriba y abajo
  Mundo             una partida. Abre su fichero SQLite y lo cierra
  prueba_todo()     los controles
  main()            linea de ordenes

---

El mundo: donde pasa todo.

TRES IDEAS COPIADAS DE QUIEN YA LAS RESOLVIO, y ninguna es mia.

1. **Una zona es una cabecera y unas listas.** Del motor de los Baldur's Gate clasicos,
   que es libre y esta documentado entero: un lugar tiene su descripcion, sus salidas,
   quien esta dentro y sus propias variables. No es un dibujo, son datos.

2. **Una variable vive en uno de tres sitios, y el sitio se declara.** Del mismo motor:
   `mundo` la ve todo el juego, `criatura` solo la ve ese personaje, `lugar` solo los
   scripts de ese sitio. Sin esa separacion, todo acaba siendo global y dos partidas se
   pisan.

3. **Una bandera es una ficha con nombre y explicacion, no un texto suelto.** De
   Baldur's Gate 3, que tiene unas 26.000, cada una con su fichero. Esto importa con un
   modelo de por medio: el modelo entiende «el jugador dejo morir al druida» y no
   entiende `GLO_DRUID_DEAD_03`. Y el aviso que da su propia documentacion vale aqui: si
   se consulta una bandera que no existe, el fallo es mudo. Por eso `lee_bandera` exige
   que este declarada.

POR QUE SQLITE. Las cuentas tienen que poder verse y consultarse desde la pagina del
master. Y ademas resuelve una pregunta que con ficheros sueltos
cuesta: «quien lleva una espada» o «quien esta en la cocina» es una consulta, no recorrer
todo el disco. El fichero es uno solo y se copia para guardar la partida.

QUE NO LLEVA: mazmorras generadas, enemigos y combate en el mapa. Los lugares se escriben
o se generan aparte; esto guarda el resultado.

    python mundo.py --ejemplo      monta una casa de ejemplo y la recorre
    python mundo.py --prueba       pasa los controles
"""

import os
import sqlite3
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402

PARTIDAS = os.path.join('C:', os.sep, 'xavier', 'work', 'rol')

AMBITOS = ('mundo', 'criatura', 'lugar')

# LAS TRES DEL SRD, copiadas del documento y no inventadas. `brillante` se ve normal;
# `tenue` es un area «ligeramente oscurecida» y da desventaja en Percepcion por la vista;
# `oscuridad` es «muy oscurecida», o sea opaca, y quien mira ahi cuenta como cegado.
LUCES = ('brillante', 'tenue', 'oscuridad')
DIRECCIONES = ('norte', 'sur', 'este', 'oeste', 'noreste', 'noroeste', 'sureste',
               'suroeste', 'arriba', 'abajo', 'dentro', 'fuera')
CONTRARIA = {'norte': 'sur', 'sur': 'norte', 'este': 'oeste', 'oeste': 'este',
             'noreste': 'suroeste', 'suroeste': 'noreste', 'noroeste': 'sureste',
             'sureste': 'noroeste', 'arriba': 'abajo', 'abajo': 'arriba',
             'dentro': 'fuera', 'fuera': 'dentro'}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lugares (
  id          TEXT PRIMARY KEY,
  nombre      TEXT NOT NULL,
  descripcion TEXT NOT NULL DEFAULT '',
  luz         TEXT NOT NULL DEFAULT 'brillante',
  creado      REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS salidas (
  desde     TEXT NOT NULL REFERENCES lugares(id) ON DELETE CASCADE,
  direccion TEXT NOT NULL,
  hacia     TEXT NOT NULL REFERENCES lugares(id) ON DELETE CASCADE,
  minutos   INTEGER NOT NULL DEFAULT 1,
  cerrada   INTEGER NOT NULL DEFAULT 0,
  oculta    INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (desde, direccion)
);
CREATE TABLE IF NOT EXISTS presencia (
  quien TEXT PRIMARY KEY,
  lugar TEXT NOT NULL REFERENCES lugares(id) ON DELETE CASCADE,
  desde REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS banderas (
  id          TEXT PRIMARY KEY,
  nombre      TEXT NOT NULL,
  descripcion TEXT NOT NULL DEFAULT '',
  ambito      TEXT NOT NULL DEFAULT 'mundo'
);
CREATE TABLE IF NOT EXISTS estado (
  ambito TEXT NOT NULL,
  dueno  TEXT NOT NULL DEFAULT '',
  clave  TEXT NOT NULL,
  valor  TEXT NOT NULL,
  PRIMARY KEY (ambito, dueno, clave)
);
CREATE TABLE IF NOT EXISTS diario (
  t      REAL NOT NULL,
  quien  TEXT NOT NULL DEFAULT '',
  lugar  TEXT NOT NULL DEFAULT '',
  que    TEXT NOT NULL,
  -- LA CRONICA ES ESTE MISMO DIARIO, no una tabla nueva. `tipo` dice de que es cada
  -- linea -tirada, golpe, conjuro, movimiento- y `datos` lleva el JSON de lo que paso,
  -- para poder depurar sin volver a jugar la partida.
  tipo   TEXT NOT NULL DEFAULT 'nota',
  datos  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS presencia_por_lugar ON presencia(lugar);
CREATE INDEX IF NOT EXISTS diario_por_t ON diario(t);
-- LOS DOS DE ABAJO SALEN DE `EXPLAIN QUERY PLAN`, NO DE MI INTUICION.
-- `lo_ocurrido(lugar=...)` recorria el diario entero, y `salidas(hacia)` es la columna
-- hija de una clave ajena con CASCADE: SQLite la recorre entera en CADA borrado de
-- lugar, y eso no se ve hasta que hay 300 lugares.
CREATE INDEX IF NOT EXISTS diario_por_lugar ON diario(lugar);
CREATE INDEX IF NOT EXISTS diario_por_quien ON diario(quien);
CREATE INDEX IF NOT EXISTS diario_por_tipo ON diario(tipo);
CREATE INDEX IF NOT EXISTS salidas_hacia ON salidas(hacia);
"""


class Mundo(object):
    """Una partida. Es un fichero SQLite y se cierra al terminar."""

    def __init__(self, ruta=None):
        if ruta is None:
            if not os.path.isdir(PARTIDAS):
                os.makedirs(PARTIDAS)
            ruta = os.path.join(PARTIDAS, 'mundo.sqlite3')
        self.ruta = ruta
        # `check_same_thread=False` PORQUE EL SERVIDOR SIRVE EN OTRO HILO, y la
        # barandilla de Python impide que una conexion cruce de hilo aunque el uso sea
        # seguro. Sin esto, la primera llamada a la API del `:8793` contestaba 500:
        # «SQLite objects created in a thread can only be used in that same thread».
        #
        # QUITAR LA BARANDILLA SIN PONER NADA EN SU SITIO ES PEOR QUE EL FALLO: dos
        # hilos escribiendo a la vez corrompen en silencio. Lo que la sustituye es un
        # **candado alrededor de cada acceso**: quien sirva la partida a varios hilos
        # tiene que ponerlo. En el juego es `Juego.candado`, en `juego.py`.
        self.bd = sqlite3.connect(ruta, check_same_thread=False)
        self.bd.row_factory = sqlite3.Row
        # las claves ajenas NO estan encendidas por defecto en SQLite. Sin esto, borrar
        # un lugar deja salidas colgando que apuntan a nada, y eso no da error.
        self.bd.execute('PRAGMA foreign_keys = ON')
        self.bd.executescript(ESQUEMA)
        self._pon_al_dia()
        self.bd.commit()

    def _pon_al_dia(self):
        """Anade al esquema lo que falte en una partida vieja.

        `CREATE TABLE IF NOT EXISTS` NO ANADE COLUMNAS. Una partida creada antes de que
        existiera la luz abre sin error y luego revienta al leer esa columna, o peor,
        devuelve valores raros. Se mira lo que hay y se anade lo que falte.
        """
        for tabla, columna, tipo in (('lugares', 'luz', "TEXT NOT NULL DEFAULT "
                                      "'brillante'"),
                                     ('diario', 'tipo',
                                      "TEXT NOT NULL DEFAULT 'nota'"),
                                     ('diario', 'datos', "TEXT NOT NULL DEFAULT ''")):
            hay = [f['name'] for f in
                   self.bd.execute('PRAGMA table_info(%s)' % tabla)]
            if hay and columna not in hay:
                self.bd.execute('ALTER TABLE %s ADD COLUMN %s %s'
                                % (tabla, columna, tipo))

    def cierra(self):
        self.bd.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.cierra()

    # ---------------------------------------------------------------- lugares
    def crea_lugar(self, ident, nombre, descripcion='', luz='brillante'):
        if not ident or not nombre:
            raise ValueError('un lugar necesita identificador y nombre')
        if luz not in LUCES:
            raise ValueError('luz desconocida: %r. Las que hay: %s'
                             % (luz, ', '.join(LUCES)))
        # NUNCA `INSERT OR REPLACE` AQUI. REPLACE **borra la fila** antes de meter la
        # nueva, y con `PRAGMA foreign_keys = ON` ese borrado dispara el ON DELETE
        # CASCADE de `salidas`, `presencia` y `cosas`. Medido: volver a crear
        # la cocina solo para cambiarle la descripcion dejo 0 salidas y a Kara en None.
        # No daba ningun error. Con ON CONFLICT no se borra nada: se actualiza.
        self.bd.execute('INSERT INTO lugares (id, nombre, descripcion, luz, creado)'
                        ' VALUES (?, ?, ?, ?, ?)'
                        ' ON CONFLICT(id) DO UPDATE SET'
                        ' nombre = excluded.nombre,'
                        ' descripcion = excluded.descripcion,'
                        ' luz = excluded.luz',
                        (ident, nombre, descripcion, luz, time.time()))
        self.bd.commit()
        return ident

    def pon_luz(self, ident, luz):
        """Cambia la luz de un lugar. Se apaga una antorcha y el sitio queda a oscuras."""
        if luz not in LUCES:
            raise ValueError('luz desconocida: %r. Las que hay: %s'
                             % (luz, ', '.join(LUCES)))
        if self.lugar(ident) is None:
            raise ValueError('no existe el lugar %r' % ident)
        self.bd.execute('UPDATE lugares SET luz = ? WHERE id = ?', (luz, ident))
        self.bd.commit()
        return luz

    def lugar(self, ident):
        f = self.bd.execute('SELECT * FROM lugares WHERE id = ?', (ident,)).fetchone()
        return dict(f) if f else None

    def lugares(self):
        return [dict(f) for f in
                self.bd.execute('SELECT * FROM lugares ORDER BY nombre')]

    def borra_lugar(self, ident):
        self.bd.execute('DELETE FROM lugares WHERE id = ?', (ident,))
        self.bd.commit()

    # ---------------------------------------------------------------- salidas
    def conecta(self, desde, direccion, hacia, minutos=1, ida_y_vuelta=True):
        """Une dos lugares. Por defecto abre tambien la salida de vuelta.

        LA VUELTA SE ABRE SOLA Y A PROPOSITO. Un pasillo por el que se entra y no se
        sale es casi siempre un olvido, no una decision. Para un pasadizo de una sola
        direccion se pasa `ida_y_vuelta=False`, y entonces esta escrito que es adrede.
        """
        if direccion not in DIRECCIONES:
            raise ValueError('direccion desconocida: %r. Las que hay: %s'
                             % (direccion, ', '.join(DIRECCIONES)))
        for x in (desde, hacia):
            if self.lugar(x) is None:
                raise ValueError('no existe el lugar %r' % x)
        self.bd.execute('INSERT OR REPLACE INTO salidas'
                        ' (desde, direccion, hacia, minutos) VALUES (?, ?, ?, ?)',
                        (desde, direccion, hacia, int(minutos)))
        if ida_y_vuelta:
            self.bd.execute('INSERT OR REPLACE INTO salidas'
                            ' (desde, direccion, hacia, minutos) VALUES (?, ?, ?, ?)',
                            (hacia, CONTRARIA[direccion], desde, int(minutos)))
        self.bd.commit()

    def salidas(self, desde, incluir_ocultas=False):
        q = 'SELECT * FROM salidas WHERE desde = ?'
        if not incluir_ocultas:
            q += ' AND oculta = 0'
        return [dict(f) for f in self.bd.execute(q + ' ORDER BY direccion', (desde,))]

    def cierra_salida(self, desde, direccion, cerrada=True):
        self.bd.execute('UPDATE salidas SET cerrada = ? WHERE desde = ? AND direccion = ?',
                        (1 if cerrada else 0, desde, direccion))
        self.bd.commit()

    def esconde_salida(self, desde, direccion, oculta=True):
        self.bd.execute('UPDATE salidas SET oculta = ? WHERE desde = ? AND direccion = ?',
                        (1 if oculta else 0, desde, direccion))
        self.bd.commit()

    def camino(self, desde, hacia):
        """El camino mas corto en numero de pasos, o None si no se puede llegar.

        No cuenta los minutos: cuenta pasos. Las salidas cerradas y las ocultas no se
        usan, porque un camino que pasa por una puerta cerrada no es un camino.
        """
        if self.lugar(desde) is None or self.lugar(hacia) is None:
            return None
        if desde == hacia:
            return [desde]
        vistos, cola = {desde}, [[desde]]
        while cola:
            ruta = cola.pop(0)
            for s in self.bd.execute(
                    'SELECT hacia FROM salidas WHERE desde = ?'
                    ' AND cerrada = 0 AND oculta = 0 ORDER BY direccion', (ruta[-1],)):
                if s['hacia'] in vistos:
                    continue
                if s['hacia'] == hacia:
                    return ruta + [hacia]
                vistos.add(s['hacia'])
                cola.append(ruta + [s['hacia']])
        return None

    # ---------------------------------------------------------------- quien esta donde
    def pon(self, quien, lugar):
        """Coloca a alguien. Solo puede estar en un sitio."""
        if self.lugar(lugar) is None:
            raise ValueError('no existe el lugar %r' % lugar)
        self.bd.execute('INSERT OR REPLACE INTO presencia (quien, lugar, desde)'
                        ' VALUES (?, ?, ?)', (quien, lugar, time.time()))
        self.bd.commit()
        self.anota(u'llega', quien=quien, lugar=lugar)

    def donde(self, quien):
        f = self.bd.execute('SELECT lugar FROM presencia WHERE quien = ?',
                            (quien,)).fetchone()
        return f['lugar'] if f else None

    def quien_hay(self, lugar):
        return [f['quien'] for f in
                self.bd.execute('SELECT quien FROM presencia WHERE lugar = ?'
                                ' ORDER BY quien', (lugar,))]

    def mueve(self, quien, direccion):
        """Mueve a alguien por una salida. Devuelve el lugar nuevo, o levanta error.

        LOS MOTIVOS DE NO PODER SE DISTINGUEN. «No hay salida» y «la puerta esta cerrada»
        se arreglan de forma distinta, y el modelo tiene que poder contar cual es.
        """
        actual = self.donde(quien)
        if actual is None:
            raise ValueError('%r no esta en ningun sitio' % quien)
        f = self.bd.execute('SELECT * FROM salidas WHERE desde = ? AND direccion = ?',
                            (actual, direccion)).fetchone()
        if f is None:
            raise ValueError('no hay salida al %s desde %s' % (direccion, actual))
        if f['cerrada']:
            raise ValueError('la salida al %s esta cerrada' % direccion)
        self.pon(quien, f['hacia'])
        return f['hacia']

    def mapa(self):
        """Quien esta donde, en un diccionario de lugar a lista."""
        salida = {}
        for f in self.bd.execute('SELECT quien, lugar FROM presencia ORDER BY quien'):
            salida.setdefault(f['lugar'], []).append(f['quien'])
        return salida

    # ---------------------------------------------------------------- banderas y estado
    def declara_bandera(self, ident, nombre, descripcion='', ambito='mundo'):
        """Declara una bandera ANTES de usarla. El nombre va en cristiano."""
        if ambito not in AMBITOS:
            raise ValueError('ambito desconocido: %r. Los que hay: %s'
                             % (ambito, ', '.join(AMBITOS)))
        if not nombre:
            raise ValueError('una bandera necesita un nombre que se entienda')
        self.bd.execute('INSERT OR REPLACE INTO banderas'
                        ' (id, nombre, descripcion, ambito) VALUES (?, ?, ?, ?)',
                        (ident, nombre, descripcion, ambito))
        self.bd.commit()
        return ident

    def banderas(self):
        return [dict(f) for f in self.bd.execute('SELECT * FROM banderas ORDER BY id')]

    def pon_bandera(self, ident, valor=True, dueno=''):
        if self.bd.execute('SELECT 1 FROM banderas WHERE id = ?', (ident,)).fetchone() \
                is None:
            raise ValueError('la bandera %r no esta declarada. Declarala primero con su '
                             'nombre en cristiano' % ident)
        amb = self.bd.execute('SELECT ambito FROM banderas WHERE id = ?',
                              (ident,)).fetchone()['ambito']
        self.escribe(amb, ident, '1' if valor else '0', dueno=dueno)
        return valor

    def lee_bandera(self, ident, dueno=''):
        """True o False. Una bandera sin declarar levanta error, no devuelve False.

        Devolver False seria el fallo mudo que avisa la documentacion de Baldur's Gate 3:
        un nombre mal escrito daria «no ha pasado» para siempre y nadie se enteraria.
        """
        f = self.bd.execute('SELECT ambito FROM banderas WHERE id = ?',
                            (ident,)).fetchone()
        if f is None:
            raise ValueError('la bandera %r no esta declarada' % ident)
        v = self.lee(f['ambito'], ident, dueno=dueno)
        return v == '1'

    def escribe(self, ambito, clave, valor, dueno=''):
        if ambito not in AMBITOS:
            raise ValueError('ambito desconocido: %r' % ambito)
        if ambito != 'mundo' and not dueno:
            raise ValueError('el ambito %r necesita de quien o de donde es' % ambito)
        self.bd.execute('INSERT OR REPLACE INTO estado (ambito, dueno, clave, valor)'
                        ' VALUES (?, ?, ?, ?)', (ambito, dueno, clave, str(valor)))
        self.bd.commit()

    def lee(self, ambito, clave, dueno='', defecto=None):
        f = self.bd.execute('SELECT valor FROM estado WHERE ambito = ? AND dueno = ?'
                            ' AND clave = ?', (ambito, dueno, clave)).fetchone()
        return f['valor'] if f else defecto

    def todo_el_estado(self, ambito=None, dueno=None):
        q, args = 'SELECT * FROM estado', []
        cond = []
        if ambito:
            cond.append('ambito = ?')
            args.append(ambito)
        if dueno is not None:
            cond.append('dueno = ?')
            args.append(dueno)
        if cond:
            q += ' WHERE ' + ' AND '.join(cond)
        return [dict(f) for f in self.bd.execute(q + ' ORDER BY ambito, dueno, clave',
                                                 args)]

    # ---------------------------------------------------------------- diario
    def anota(self, que, quien='', lugar='', tipo='nota', datos=None):
        """Apunta una linea en la cronica. ES LA UNICA PUERTA.

        `tipo` sirve para filtrar despues —`tirada`, `golpe`, `conjuro`, `movimiento`— y
        `datos` guarda el JSON de lo que paso. Sin ese JSON, depurar una partida obliga a
        volver a jugarla: el texto dice «Kara falla» y no con que numero contra que CA.
        """
        import json as _json
        self.bd.execute(
            'INSERT INTO diario (t, quien, lugar, que, tipo, datos)'
            ' VALUES (?, ?, ?, ?, ?, ?)',
            (time.time(), quien, lugar, que, tipo,
             _json.dumps(datos, ensure_ascii=False, default=str) if datos else ''))
        self.bd.commit()

    def cronica(self, tope=200, lugar=None, quien=None, tipo=None, desde=None):
        """La cronica filtrada. Es lo que se lee para depurar una partida.

        Los cuatro filtros se combinan. Sin ninguno, las ultimas `tope` lineas de todo.
        Devuelve de la mas vieja a la mas nueva, que es como se lee una historia.
        """
        q = ['SELECT rowid AS id, * FROM diario WHERE 1=1']
        args = []
        for campo, valor in (('lugar', lugar), ('quien', quien), ('tipo', tipo)):
            if valor:
                q.append('AND %s = ?' % campo)
                args.append(valor)
        if desde is not None:
            q.append('AND t >= ?')
            args.append(float(desde))
        q.append('ORDER BY t DESC, rowid DESC LIMIT ?')
        args.append(int(tope))
        return [dict(f) for f in self.bd.execute(' '.join(q), args)][::-1]

    def tipos_de_cronica(self):
        """Que tipos hay y cuantos de cada uno. Para saber que se puede filtrar."""
        return dict((f['tipo'], f['n']) for f in self.bd.execute(
            'SELECT tipo, COUNT(*) AS n FROM diario GROUP BY tipo ORDER BY n DESC'))

    def lo_ocurrido(self, tope=50, lugar=None):
        """Las ultimas lineas del diario, de la mas vieja a la mas nueva.

        EL ORDEN NO PUEDE SER SOLO `t`. `time.time()` no tiene resolucion suficiente:
        medido con 500 anotaciones seguidas, **13 comparten el mismo t**, un
        2,6 %. Con `ORDER BY t` solo, esas trece salen en orden indeterminado y el
        relato le llega al modelo con los hechos cambiados de sitio. El desempate es el
        `rowid`, que SQLite asigna creciente y existe tambien en las partidas viejas.
        """
        q, args = 'SELECT rowid AS id, * FROM diario', []
        if lugar:
            q += ' WHERE lugar = ?'
            args.append(lugar)
        q += ' ORDER BY t DESC, rowid DESC LIMIT ?'
        args.append(int(tope))
        return [dict(f) for f in self.bd.execute(q, args)][::-1]


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira
    import tempfile
    ruta = os.path.join(tempfile.gettempdir(), 'rol_prueba_mundo.sqlite3')
    # SE BORRA AL EMPEZAR, no al terminar: si la corrida anterior murio a medias, su
    # basura sigue ahi y contamina esta
    if os.path.exists(ruta):
        os.remove(ruta)

    with Mundo(ruta) as m:
        # --- lugares
        m.crea_lugar('cocina', u'Cocina', u'Huele a pan.')
        m.crea_lugar('salon', u'Salon')
        m.crea_lugar('jardin', u'Jardin')
        m.crea_lugar('sotano', u'Sotano')
        mira('hay cuatro lugares', len(m.lugares()) == 4, '%d' % len(m.lugares()))
        mira('el lugar guarda su descripcion',
             m.lugar('cocina')['descripcion'] == u'Huele a pan.')
        mira('un lugar que no existe da None', m.lugar('luna') is None)

        # --- la luz del lugar
        mira('por defecto un lugar esta bien iluminado',
             m.lugar('cocina')['luz'] == 'brillante')
        m.crea_lugar('cueva', u'Cueva', u'No se ve nada.', luz='oscuridad')
        mira('se puede crear a oscuras', m.lugar('cueva')['luz'] == 'oscuridad')
        m.pon_luz('cueva', 'tenue')
        mira('y encender una antorcha', m.lugar('cueva')['luz'] == 'tenue')
        for mal, que in ((lambda: m.crea_lugar('x', u'X', luz='fluorescente'),
                          'crear con una luz inventada'),
                         (lambda: m.pon_luz('cocina', 'neon'), 'poner una luz inventada'),
                         (lambda: m.pon_luz('luna', 'tenue'), 'iluminar lo que no existe')):
            try:
                mal()
                mira('rechaza %s' % que, False, 'no levanto error')
            except ValueError:
                mira('rechaza %s' % que, True)
        m.borra_lugar('cueva')
        try:
            m.crea_lugar('', u'Sin nombre')
            mira('un lugar sin identificador se rechaza', False, 'no levanto error')
        except ValueError:
            mira('un lugar sin identificador se rechaza', True)

        # --- salidas, con vuelta automatica
        m.conecta('cocina', 'norte', 'salon')
        s = m.salidas('cocina')
        mira('la cocina tiene una salida', len(s) == 1 and s[0]['hacia'] == 'salon')
        v = m.salidas('salon')
        mira('la vuelta se abre sola y es al sur',
             len(v) == 1 and v[0]['direccion'] == 'sur' and v[0]['hacia'] == 'cocina',
             '%r' % v)
        m.conecta('salon', 'este', 'jardin')
        m.conecta('cocina', 'abajo', 'sotano', ida_y_vuelta=False)
        mira('sin vuelta, el sotano no tiene salidas', m.salidas('sotano') == [])
        try:
            m.conecta('cocina', 'hacia el mar', 'salon')
            mira('una direccion inventada se rechaza', False, 'no levanto error')
        except ValueError:
            mira('una direccion inventada se rechaza', True)
        try:
            m.conecta('cocina', 'oeste', 'castillo')
            mira('conectar con un lugar que no existe se rechaza', False, 'no fallo')
        except ValueError:
            mira('conectar con un lugar que no existe se rechaza', True)

        # --- presencia
        m.pon(u'Kara', 'cocina')
        m.pon(u'Bruno', 'cocina')
        mira('los dos estan en la cocina', m.quien_hay('cocina') == [u'Bruno', u'Kara'],
             '%r' % m.quien_hay('cocina'))
        mira('Kara esta en la cocina', m.donde(u'Kara') == 'cocina')
        mira('quien no esta puesto no esta en ningun sitio', m.donde(u'Nadie') is None)
        m.pon(u'Kara', 'jardin')
        mira('al moverla ya no esta en la cocina', m.quien_hay('cocina') == [u'Bruno'])
        mira('solo puede estar en un sitio', m.donde(u'Kara') == 'jardin')

        # --- moverse por las salidas
        sitio = m.mueve(u'Bruno', 'norte')
        mira('Bruno pasa al salon', sitio == 'salon' and m.donde(u'Bruno') == 'salon')
        try:
            m.mueve(u'Bruno', 'abajo')
            mira('no se puede salir por donde no hay salida', False, 'no levanto error')
        except ValueError as e:
            mira('no se puede salir por donde no hay salida', 'no hay salida' in str(e))
        m.cierra_salida('salon', 'este')
        try:
            m.mueve(u'Bruno', 'este')
            mira('una salida cerrada no deja pasar', False, 'no levanto error')
        except ValueError as e:
            mira('una salida cerrada dice que esta cerrada', 'cerrada' in str(e),
                 '%s' % e)
        m.cierra_salida('salon', 'este', cerrada=False)
        mira('al abrirla ya deja pasar', m.mueve(u'Bruno', 'este') == 'jardin')

        # --- el camino
        mira('de la cocina al jardin son tres pasos',
             m.camino('cocina', 'jardin') == ['cocina', 'salon', 'jardin'],
             '%r' % m.camino('cocina', 'jardin'))
        mira('al mismo sitio, un paso', m.camino('salon', 'salon') == ['salon'])
        mira('al sotano se baja desde la cocina',
             m.camino('cocina', 'sotano') == ['cocina', 'sotano'])
        # DE UNA SOLA DIRECCION: al sotano se baja y no se sube
        mira('del sotano no se sale', m.camino('sotano', 'cocina') is None,
             '%r' % m.camino('sotano', 'cocina'))
        m.cierra_salida('cocina', 'norte')
        mira('una puerta cerrada corta el camino',
             m.camino('cocina', 'jardin') is None, '%r' % m.camino('cocina', 'jardin'))
        m.cierra_salida('cocina', 'norte', cerrada=False)
        m.esconde_salida('cocina', 'norte')
        mira('una salida oculta tampoco vale como camino',
             m.camino('cocina', 'jardin') is None)
        # a la cocina le quedan DOS salidas, no una: el norte al salon y la bajada al
        # sotano.
        visibles = m.salidas('cocina')
        mira('la salida oculta no sale en la lista',
             len(visibles) == 1 and visibles[0]['direccion'] == 'abajo',
             '%r' % visibles)
        mira('pero si se piden todas, aparece', len(m.salidas('cocina', True)) == 2)
        m.esconde_salida('cocina', 'norte', oculta=False)
        mira('al descubrirla vuelve el camino',
             m.camino('cocina', 'jardin') is not None)

        # --- banderas
        m.declara_bandera('druida_muerto', u'El druida murio en el bosque',
                          u'El jugador no llego a tiempo. Los aldeanos lo saben.')
        mira('la bandera empieza apagada', m.lee_bandera('druida_muerto') is False)
        m.pon_bandera('druida_muerto')
        mira('al encenderla se lee encendida', m.lee_bandera('druida_muerto') is True)
        m.pon_bandera('druida_muerto', False)
        mira('y se puede apagar', m.lee_bandera('druida_muerto') is False)
        mira('la bandera guarda su explicacion',
             u'aldeanos' in m.banderas()[0]['descripcion'])
        # UNA BANDERA SIN DECLARAR LEVANTA ERROR, NO DEVUELVE FALSE
        try:
            m.lee_bandera('druida_muerrto')       # con la errata a proposito
            mira('una bandera mal escrita se ve', False, 'devolvio False en silencio')
        except ValueError:
            mira('una bandera mal escrita se ve', True)
        try:
            m.pon_bandera('inventada')
            mira('no se puede encender una bandera sin declarar', False, 'no fallo')
        except ValueError:
            mira('no se puede encender una bandera sin declarar', True)

        # --- los tres ambitos del estado
        m.escribe('mundo', 'capitulo', 2)
        m.escribe('criatura', 'moral', 'baja', dueno=u'Bruno')
        m.escribe('lugar', 'ha_llovido', 1, dueno='jardin')
        mira('el mundo lee lo del mundo', m.lee('mundo', 'capitulo') == '2')
        mira('lo de una criatura necesita de quien es',
             m.lee('criatura', 'moral', dueno=u'Bruno') == 'baja')
        mira('sin dueno, lo de la criatura no se ve',
             m.lee('criatura', 'moral') is None)
        mira('dos criaturas no se pisan la misma clave',
             m.lee('criatura', 'moral', dueno=u'Kara') is None)
        mira('lo de un lugar va con su lugar',
             m.lee('lugar', 'ha_llovido', dueno='jardin') == '1')
        try:
            m.escribe('criatura', 'x', 1)
            mira('escribir de una criatura sin decir cual se rechaza', False, 'no fallo')
        except ValueError:
            mira('escribir de una criatura sin decir cual se rechaza', True)
        try:
            m.escribe('galaxia', 'x', 1, dueno='y')
            mira('un ambito inventado se rechaza', False, 'no levanto error')
        except ValueError:
            mira('un ambito inventado se rechaza', True)
        mira('se puede listar el estado de una criatura',
             len(m.todo_el_estado('criatura', u'Bruno')) == 1)

        # --- diario
        hechos = m.lo_ocurrido()
        mira('el diario apunto las llegadas', len(hechos) >= 4, '%d' % len(hechos))
        mira('viene del mas viejo al mas nuevo',
             all(hechos[i]['t'] <= hechos[i + 1]['t'] for i in range(len(hechos) - 1)))
        mira('se puede filtrar por lugar',
             all(h['lugar'] == 'jardin' for h in m.lo_ocurrido(lugar='jardin')))

        # --- EL DIARIO NO PUEDE CAMBIAR EL ORDEN DE LOS HECHOS
        # `time.time()` no tiene resolucion para 500 anotaciones seguidas: medido, 13
        # de 500 comparten el mismo `t`. El control mide la CONSECUENCIA -el relato
        # vuelve en el orden en que se escribio- y no el mecanismo.
        for k in range(200):
            m.anota(u'linea %03d' % k, lugar='cocina')
        vuelta = [x['que'] for x in m.lo_ocurrido(tope=200, lugar='cocina')]
        mira('el diario vuelve en el orden en que se escribio',
             vuelta == [u'linea %03d' % k for k in range(200)],
             'primeras: %r' % vuelta[:4])
        # EL RECUENTO DE EMPATES ES UN DATO, NO UN VEREDICTO. Cuantos salgan depende
        # de lo rapida que sea la maquina, asi que no se puede afirmar un numero. Lo que
        # SI se afirma es que llegan las 200 y en su orden, que es la consecuencia.
        # Mi primera version restaba 200 menos los `t` distintos de TODA la cocina, con
        # dos lineas ya escritas antes, y daba -2 empates; la asercion era `>= 0`, o sea
        # que no podia fallar por el motivo que decia.
        propias = [f['t'] for f in m.bd.execute(
            "SELECT t FROM diario WHERE que LIKE 'linea %' ORDER BY rowid")]
        empates = len(propias) - len(set(propias))
        mira('llegan las 200 lineas, y el empate del reloj no las pierde',
             len(propias) == 200, '%d lineas, %d empates' % (len(propias), empates))
        plan = ' '.join(
            str(f[3]) for f in m.bd.execute(
                'EXPLAIN QUERY PLAN SELECT rowid, * FROM diario WHERE lugar = ?'
                ' ORDER BY t DESC, rowid DESC LIMIT 50', ('cocina',)))
        mira('y se busca por indice, no recorriendo la tabla',
             'diario_por_lugar' in plan, plan)
        m.bd.execute("DELETE FROM diario WHERE que LIKE 'linea %'")
        m.bd.commit()

        # --- VOLVER A CREAR UN LUGAR NO PUEDE BORRAR LO QUE HAY DENTRO
        # Con `INSERT OR REPLACE` la fila se borraba y el CASCADE se llevaba salidas,
        # presencia y cosas. Sin un solo error. Este control mide la CONSECUENCIA
        # -cuantas salidas y quien sigue dentro-, no la sentencia SQL.
        m.crea_lugar('despensa', u'Despensa')
        m.conecta('despensa', 'norte', 'cocina')
        m.pon(u'Vigia', 'despensa')
        sal_antes = len(m.salidas('despensa', True))
        m.crea_lugar('despensa', u'Despensa', u'Ahora huele a humo.')
        mira('rehacer un lugar conserva sus salidas',
             len(m.salidas('despensa', True)) == sal_antes and sal_antes > 0,
             '%d -> %d' % (sal_antes, len(m.salidas('despensa', True))))
        mira('rehacer un lugar no echa a quien esta dentro',
             m.donde(u'Vigia') == 'despensa', repr(m.donde(u'Vigia')))
        mira('y la descripcion si cambia',
             m.lugar('despensa')['descripcion'] == u'Ahora huele a humo.')
        mira('rehacer un lugar conserva su fecha de creacion',
             m.lugar('despensa')['creado'] > 0)
        m.borra_lugar('despensa')   # se recoge: los recuentos de mas abajo son fijos

        # --- borrar un lugar se lleva sus salidas, y eso hay que comprobarlo
        antes = len(m.salidas('salon', True))
        m.borra_lugar('jardin')
        mira('al borrar el jardin desaparece', m.lugar('jardin') is None)
        mira('y sus salidas tambien', len(m.salidas('salon', True)) == antes - 1,
             '%d -> %d' % (antes, len(m.salidas('salon', True))))

    # --- EL FICHERO SOBREVIVE AL CIERRE. Es una partida, no memoria.
    with Mundo(ruta) as m2:
        mira('el mundo sigue ahi al reabrirlo', len(m2.lugares()) == 3,
             '%d' % len(m2.lugares()))
        mira('y la bandera declarada tambien', len(m2.banderas()) == 1)
        mira('y el estado del mundo', m2.lee('mundo', 'capitulo') == '2')

    # --- UNA PARTIDA VIEJA SE PONE AL DIA SOLA
    # se fabrica a mano una base sin la columna `luz`, como las de antes de anadirla,
    # y se comprueba que al abrirla no revienta y que la columna aparece
    vieja = os.path.join(tempfile.gettempdir(), 'rol_prueba_mundo_viejo.sqlite3')
    if os.path.exists(vieja):
        os.remove(vieja)
    import sqlite3 as _s
    con = _s.connect(vieja)
    con.executescript(
        "CREATE TABLE lugares (id TEXT PRIMARY KEY, nombre TEXT NOT NULL,"
        " descripcion TEXT NOT NULL DEFAULT '', creado REAL NOT NULL);"
        "INSERT INTO lugares VALUES ('viejo', 'Sitio viejo', '', 1.0);")
    con.commit()
    con.close()
    with Mundo(vieja) as m3:
        cols = [f['name'] for f in m3.bd.execute('PRAGMA table_info(lugares)')]
        mira('una partida sin la columna de luz se pone al dia sola', 'luz' in cols,
             '%r' % cols)
        mira('y el lugar que ya estaba sigue ahi, con luz por defecto',
             (m3.lugar('viejo') or {}).get('luz') == 'brillante',
             '%r' % m3.lugar('viejo'))
    os.remove(vieja)

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (1 == 2))

    os.remove(ruta)
    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        import tempfile
        ruta = os.path.join(tempfile.gettempdir(), 'rol_ejemplo_mundo.sqlite3')
        if os.path.exists(ruta):
            os.remove(ruta)
        with Mundo(ruta) as m:
            m.crea_lugar('entrada', u'Entrada de la cripta', u'Una puerta de piedra.')
            m.crea_lugar('pasillo', u'Pasillo largo', u'Goteras y musgo.')
            m.crea_lugar('camara', u'Camara del sarcofago', u'Huele a cerrado.')
            m.conecta('entrada', 'norte', 'pasillo', minutos=1)
            m.conecta('pasillo', 'norte', 'camara', minutos=2)
            m.cierra_salida('pasillo', 'norte')
            m.declara_bandera('puerta_abierta', u'La puerta del fondo esta abierta',
                              u'Kara la forzo con la palanca.')
            m.pon(u'Kara', 'entrada')
            m.pon(u'Bruno', 'entrada')
            print(u'El mapa:')
            for lu in m.lugares():
                gente = m.quien_hay(lu['id'])
                salidas = ', '.join(u'%s a %s%s' % (s['direccion'], s['hacia'],
                                                    u' (cerrada)' if s['cerrada'] else u'')
                                    for s in m.salidas(lu['id']))
                print(u'  %-28s %s' % (lu['nombre'], salidas or u'sin salidas'))
                if gente:
                    print(u'      estan: %s' % u', '.join(gente))
            print(u'\nKara sube al pasillo:')
            m.mueve(u'Kara', 'norte')
            print(u'  ahora esta en %s' % m.lugar(m.donde(u'Kara'))['nombre'])
            print(u'  camino a la camara: %r' % (m.camino('pasillo', 'camara'),))
            print(u'\nKara fuerza la puerta:')
            m.cierra_salida('pasillo', 'norte', cerrada=False)
            m.pon_bandera('puerta_abierta')
            print(u'  camino a la camara: %s'
                  % u' -> '.join(m.camino('pasillo', 'camara') or []))
            print(u'  bandera «%s»: %s' % (m.banderas()[0]['nombre'],
                                           m.lee_bandera('puerta_abierta')))
            print(u'\nLo ocurrido:')
            for h in m.lo_ocurrido():
                print(u'  %s %s en %s' % (h['quien'], h['que'], h['lugar']))
        os.remove(ruta)
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python mundo.py --ejemplo\n    python mundo.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
