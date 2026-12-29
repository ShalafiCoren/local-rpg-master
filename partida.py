# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            una partida: junta las siete piezas y comprueba que encajan
  Partida           el estado de una sesion: mundo, personajes, dados y afinidad
  guion_corto()     una aventura escrita, para ver el conjunto funcionando
  prueba_todo()     los controles de integracion
  main()            linea de ordenes

---

La partida: donde se juntan las piezas.

POR QUE EXISTE ESTE FICHERO. Cada modulo pasa sus controles por separado, y eso no
prueba que encajen. El fallo tipico de un sistema de piezas buenas es la junta: el
inventario suma un peso que la ficha no reconoce, el combate baja una vida que el mundo
no guarda, la afinidad apunta a un nombre que no existe. Aqui se corre una aventura
entera y se comprueba el estado al final.

LO QUE ESTO NO ES: no es la web, ni el bucle de juego con un jugador delante. Eso lo hacen
`mesa.py` y `juego.py`. Esto es el motor de reglas, y se ve funcionando sin ninguna pantalla.

UNA PARTIDA ES UN FICHERO. Todo vive en el mismo SQLite: lugares, presencia, banderas,
estado y afinidad. Copiar ese fichero es guardar la partida.

    python partida.py --demo       juega una aventura corta y la cuenta
    python partida.py --prueba     pasa los controles de integracion
"""

import json
import os
import re
import sqlite3
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from afinidad import Afinidad                                         # noqa: E402
from banco import Banco, corre                                        # noqa: E402
from combate import Combate, Combatiente                              # noqa: E402
from condiciones import Condiciones                                   # noqa: E402
from magia import Magia, para_el_master as magia_para_el_master       # noqa: E402
from efectos import (Efectos, condiciones_de,                             # noqa: E402
                     ficha_con, resumen_con)
from espacio import Espacio                                           # noqa: E402
from dados import Dados                                               # noqa: E402
from ficha import Ficha, lee_datos                                    # noqa: E402
from inventario import Inventario                                     # noqa: E402
from mundo import Mundo                                               # noqa: E402
from percepcion import Percepcion                                     # noqa: E402
from reglas import (catalogo_criaturas, monta_encuentro, tira_prueba,  # noqa: E402
                    presupuesto_encuentro)


ESQUEMA_FICHAS = """
CREATE TABLE IF NOT EXISTS personajes (
  nombre      TEXT PRIMARY KEY,
  ficha       TEXT NOT NULL,
  inventario  TEXT NOT NULL DEFAULT '{}',
  jugador     TEXT NOT NULL DEFAULT '',
  condiciones TEXT NOT NULL DEFAULT '{}',
  magia       TEXT NOT NULL DEFAULT '{}',
  efectos     TEXT NOT NULL DEFAULT '{}',
  guardado    REAL NOT NULL
);
"""

# `CREATE TABLE IF NOT EXISTS` NO ANADE COLUMNAS a una tabla que ya existe. Una partida
# guardada antes de que hubiera condiciones abre sin error y luego revienta al leer esa
# columna. Es la misma trampa que `mundo._pon_al_dia` ya cubre para la luz.
COLUMNAS_NUEVAS = (('personajes', 'condiciones', "TEXT NOT NULL DEFAULT '{}'"),
                   ('personajes', 'magia', "TEXT NOT NULL DEFAULT '{}'"),
                   ('personajes', 'efectos', "TEXT NOT NULL DEFAULT '{}'"))


TIPOS_DE_DANO = ('Acid', 'Bludgeoning', 'Cold', 'Fire', 'Force', 'Lightning', 'Necrotic',
                 'Piercing', 'Poison', 'Psychic', 'Radiant', 'Slashing', 'Thunder')

# DONDE VIVE EL NOMBRE DE UN PERSONAJE. Ocho sitios en cinco tablas, escritos aqui una
# sola vez porque `renombra` tiene que tocarlos TODOS o ninguno. Si alguien anade una
# tabla con una columna de personaje y no la mete aqui, renombrar la deja apuntando a un
# nombre que ya no existe, y eso no da ningun error: la relacion simplemente desaparece.
DONDE_VA_EL_NOMBRE = (
    ('personajes', 'nombre'),
    ('presencia', 'quien'),
    ('diario', 'quien'),
    ('escondidos', 'quien'),
    ('sabido', 'quien'),
    ('afinidad', 'de'),
    ('afinidad', 'a'),
    ('posicion', 'quien'),        # la casilla de la rejilla
    ('luces', 'la_lleva'),        # y la antorcha que lleva en la mano
    ('explorado', 'quien'),       # y lo que ha explorado del mapa
)
# El estado guarda el dueño en `dueno`, pero SOLO cuando el ambito es `criatura`: en los
# otros ambitos ese campo es un lugar o esta vacio. Renombrar a ciegas ahi cambiaria el
# nombre de una habitacion.
#
# `banderas` NO VA AQUI: esa tabla no tiene columna `dueno`, y el control lo para con
# `no such column: dueno`. Una lista de sitios se saca del esquema, no de memoria.
DONDE_VA_CON_AMBITO = (('estado', 'dueno'),)

# Y lo que vive en memoria, con la forma en que cada uno guarda a quien
EN_MEMORIA = ('fichas', 'mochilas', 'jugadores')


def _media_de_dados(notacion):
    """La media de una notacion `NdC+M`. None si no es una notacion de dados.

    Existe para los controles: sin ella, «este monstruo pega menos de lo que dice su
    ficha» no se puede comprobar sobre las 336 de una pasada.
    """
    m = re.match(r'^\s*(\d+)d(\d+)\s*([+-]\s*\d+)?\s*$', notacion or '')
    if not m:
        return None
    return (int(m.group(1)) * (int(m.group(2)) + 1) / 2.0
            + int((m.group(3) or '0').replace(' ', '')))


def _repite_dados(notacion, veces):
    """`2d8+5` repetido dos veces son `4d8+10`. Suma los dados, no multiplica el total.

    NO ES LO MISMO QUE `2*(2d8+5)`. Cuatro dados de ocho reparten distinto que el doble
    de dos: la media coincide y los extremos no, y el critico dobla dados, no totales.
    Por eso se reescribe la notacion en vez de multiplicar el resultado.
    """
    m = re.match(r'^\s*(\d+)d(\d+)\s*([+-]\s*\d+)?\s*$', notacion)
    if not m:
        return notacion
    n, caras, extra = int(m.group(1)), int(m.group(2)), m.group(3)
    fijo = int((extra or '0').replace(' ', '')) * veces
    salida = '%dd%d' % (n * veces, caras)
    if fijo:
        salida += '%+d' % fijo
    return salida


class Partida(object):
    """El estado de una sesion. Un fichero, un mundo, unos personajes.

    LAS FICHAS SE GUARDAN EN EL MISMO FICHERO QUE EL MUNDO. Antes vivian solo en memoria,
    y eso dejaba fuera cualquier pantalla: una web no puede pintar lo que no esta en
    disco. Se guardan como JSON dentro de una fila, no desmenuzadas en columnas, porque
    la ficha ya sabe serializarse y partirla en veinte columnas crea dos verdades que se
    separan solas.
    """

    def __init__(self, ruta=None, semilla=None):
        self.mundo = Mundo(ruta)
        self.afinidad = Afinidad(self.mundo)
        self.percepcion = Percepcion(self.mundo)
        self.dados = Dados(semilla=semilla)
        self.fichas = {}
        self.mochilas = {}
        self.jugadores = {}
        self.mundo.bd.executescript(ESQUEMA_FICHAS)
        for tabla, columna, tipo in COLUMNAS_NUEVAS:
            hay = [f['name'] for f in
                   self.mundo.bd.execute('PRAGMA table_info(%s)' % tabla)]
            if hay and columna not in hay:
                self.mundo.bd.execute('ALTER TABLE %s ADD COLUMN %s %s'
                                      % (tabla, columna, tipo))
        self.mundo.bd.commit()
        # UNA SOLA TABLA DE CONDICIONES PARA TODA LA PARTIDA. Si cada combate hiciera la
        # suya, un envenenado se curaria al empezar la pelea siguiente.
        self.condiciones = Condiciones()
        self.magia = Magia()
        self.efectos = Efectos()
        # LA REJILLA VIVE EN EL MISMO FICHERO QUE EL GRAFO, no en otro. Dos ficheros
        # para una partida es como se pierde la mitad al copiarla.
        self.espacio = Espacio(self.mundo)
        self.carga()

    def cierra(self):
        """Guarda y cierra. EL GUARDADO NO ES OPCIONAL.

        MEDIDO: antes esto solo cerraba. `mete_personaje` no escribia nada y
        nadie llamaba a `guarda()`, asi que una partida con Kara dentro se abria de
        nuevo **sin Kara**: `ValueError: no hay ningun personaje llamado 'Kara'`. El
        mundo, las banderas y el diario si sobrevivian, porque los escribe `mundo.py` en
        el momento; las fichas vivian solo en memoria.

        No daba ningun error al cerrar. Es el fallo que solo acierta menos.
        """
        try:
            self.guarda()
        finally:
            self.mundo.cierra()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.cierra()

    # ---------------------------------------------------------------- disco
    def guarda_a(self, nombre):
        """Escribe UNA ficha con su mochila. Devuelve el nombre."""
        f = self.fichas[nombre]
        suyas = {'puestas': {nombre: self.condiciones.puestas.get(nombre, {})}}
        su_magia = {'sabidos': {nombre: self.magia.sabidos.get(nombre, [])},
                    'nivel': ({nombre: self.magia.nivel[nombre]}
                              if nombre in self.magia.nivel else {}),
                    'usados': {nombre: self.magia.usados.get(nombre, {})},
                    'concentrando': ({nombre: self.magia.concentrando[nombre]}
                                     if nombre in self.magia.concentrando else {})}
        self.mundo.bd.execute(
            'INSERT INTO personajes'
            ' (nombre, ficha, inventario, jugador, condiciones, magia, efectos,'
            '  guardado)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?)'
            ' ON CONFLICT(nombre) DO UPDATE SET'
            ' ficha = excluded.ficha, inventario = excluded.inventario,'
            ' jugador = excluded.jugador, condiciones = excluded.condiciones,'
            ' magia = excluded.magia, efectos = excluded.efectos,'
            ' guardado = excluded.guardado',
            (nombre, json.dumps(f.a_dict(), ensure_ascii=False),
             json.dumps(self.mochilas[nombre].a_dict(), ensure_ascii=False),
             self.jugadores.get(nombre, ''),
             json.dumps(suyas, ensure_ascii=False),
             json.dumps(su_magia, ensure_ascii=False),
             json.dumps({'puestos': {nombre: self.efectos.puestos.get(nombre, [])},
                         'siguiente': self.efectos._siguiente},
                        ensure_ascii=False),
             time.time()))
        self.mundo.bd.commit()
        return nombre

    def guarda(self):
        """Escribe las fichas y las mochilas al fichero de la partida.

        La llama `cierra()` sola. Se puede llamar a mano tras un combate largo, pero
        no hace falta acordarse: acordarse no es un control.
        """
        for nombre in list(self.fichas):
            self.guarda_a(nombre)
        return len(self.fichas)

    def carga(self):
        """Lee las fichas del fichero. Se llama sola al abrir la partida."""
        for f in self.mundo.bd.execute('SELECT * FROM personajes ORDER BY nombre'):
            self.fichas[f['nombre']] = Ficha.de_dict(json.loads(f['ficha']))
            self.mochilas[f['nombre']] = Inventario.de_dict(json.loads(f['inventario']))
            self.jugadores[f['nombre']] = f['jugador']
            suyas = json.loads(f['condiciones'] or '{}').get('puestas', {})
            for quien, cual in suyas.items():
                if cual:
                    self.condiciones.puestas[quien] = dict(cual)
            mg = json.loads(f['magia'] or '{}')
            for quien, lista in mg.get('sabidos', {}).items():
                if lista:
                    self.magia.sabidos[quien] = list(lista)
            for quien, n in mg.get('nivel', {}).items():
                self.magia.nivel[quien] = int(n)
            for quien, cual in mg.get('concentrando', {}).items():
                self.magia.concentrando[quien] = dict(cual)
            # LAS CLAVES DE UN JSON SON TEXTO. Un hueco gastado de nivel 3 vuelve como
            # '3' y deja de casar con el 3 de la tabla: el lanzador parece tenerlos
            # todos, que es el lado comodo y por eso nadie lo nota.
            for quien, usados in mg.get('usados', {}).items():
                if usados:
                    self.magia.usados[quien] = dict((int(k), int(v))
                                                    for k, v in usados.items())
            efe = json.loads(f['efectos'] or '{}')
            for quien, lista in efe.get('puestos', {}).items():
                if lista:
                    self.efectos.puestos[quien] = [dict(e) for e in lista]
            # EL CONTADOR DE IDENTIFICADORES SE SUBE, NO SE PISA. Cada fila trae el
            # suyo; quedarse con el ultimo leido haria que dos personajes distintos
            # generaran el mismo id y `quita` se llevara el efecto que no es.
            self.efectos._siguiente = max(
                self.efectos._siguiente, int(efe.get('siguiente', 1)),
                max([e['id'] for e in efe.get('puestos', {}).get(f['nombre'], [])]
                    or [0]) + 1)
        return len(self.fichas)

    def quien_lo_lleva(self, nombre, jugador):
        """Quien maneja a este personaje: tu, el modelo, o nadie."""
        self.ficha(nombre)
        self.jugadores[nombre] = jugador
        self.guarda_a(nombre)
        return jugador

    def mete_personaje(self, ficha, lugar=None):
        """Da de alta a alguien: su ficha, su mochila y donde esta."""
        # SE COMPARA SIN MAYUSCULAS NI ESPACIOS. Con la comparacion exacta, `kara`
        # entraba como una persona nueva al lado de `Kara`, y a partir de ahi cada una
        # tenia su mitad de las relaciones.
        ya = self.quien(ficha.nombre, obligatorio=False)
        if ya is not None:
            raise ValueError('ya hay alguien llamado %r' % ya)
        if not (ficha.nombre or '').strip():
            raise ValueError('un personaje necesita un nombre')
        # EL IDENTIFICADOR ESTABLE. `Ficha.pid` existia desde el primer dia y no lo
        # usaba nadie: un campo que promete y no cumple. Se pone aqui, al dar de alta, y
        # NO CAMBIA aunque el personaje se renombre. Las tablas siguen guardando el
        # nombre —cambiarlas es una migracion grande—, asi que el pid todavia no es la
        # clave; es lo que permite comprobar que `renombra` movio a la MISMA persona.
        if not ficha.pid:
            ficha.pid = 'p%d' % (len(self.fichas) + 1)
            while any(f.pid == ficha.pid for f in self.fichas.values()):
                ficha.pid = 'p%d' % (int(ficha.pid[1:]) + 1)
        self.fichas[ficha.nombre] = ficha
        self.mochilas[ficha.nombre] = Inventario()
        if lugar:
            self.mundo.pon(ficha.nombre, lugar)
        # se escribe YA, no al cerrar: si el proceso se cae, el personaje existe
        self.guarda_a(ficha.nombre)
        return ficha

    def quien(self, nombre, obligatorio=True):
        """El nombre canonico de un personaje. `Kara`, `kara` y `Kara ` son la misma.

        MEDIDO: la identidad era texto libre, asi que `Kara` y `kara` eran dos
        personas y nadie lo veia. Ponerlos en la misma habitacion daba dos filas de
        presencia, y la afinidad entre `Kara` y `Bran ` no era la misma pareja que entre
        `Kara` y `Bran`.

        NO NORMALIZA AL ESCRIBIR, RESUELVE AL LEER. Guardar todo en minusculas perderia
        como se escribe el nombre, que es lo que se le enseña al jugador. Lo que hace es
        buscar la unica ficha que case sin mayusculas ni espacios.
        """
        if nombre in self.fichas:
            return nombre
        llave = (nombre or '').strip().casefold()
        casan = [n for n in self.fichas if n.strip().casefold() == llave]
        if len(casan) == 1:
            return casan[0]
        if len(casan) > 1:
            raise ValueError('hay %d personajes que se escriben casi igual que %r: %s'
                             % (len(casan), nombre, ', '.join(sorted(casan))))
        if obligatorio:
            raise ValueError('no hay ningun personaje llamado %r. Los que hay: %s'
                             % (nombre, ', '.join(sorted(self.fichas)) or 'ninguno'))
        return None

    def pid_de(self, nombre):
        """El identificador estable de alguien. No cambia aunque cambie el nombre."""
        return self.ficha(nombre).pid

    def renombra(self, viejo, nuevo):
        """Cambia el nombre de un personaje y arrastra TODAS sus relaciones.

        ESTA ES LA FUNCION QUE HACE QUE RENOMBRAR NO ROMPA NADA, y por eso la lista de
        sitios esta escrita una sola vez en `DONDE_VA_EL_NOMBRE`. Antes de esto,
        renombrar a alguien lo dejaba sin presencia, sin afinidades, sin lo que sabia y
        sin lo que tenia escondido — y no daba ningun error, porque las tablas guardan
        texto y el texto viejo seguia ahi, apuntando a nadie.

        El `pid` NO cambia: es lo que permite comprobar que la persona es la misma.
        """
        viejo = self.quien(viejo)
        nuevo = (nuevo or '').strip()
        if not nuevo:
            raise ValueError('un personaje necesita un nombre')
        if nuevo == viejo:
            return viejo
        otro = self.quien(nuevo, obligatorio=False)
        if otro is not None:
            raise ValueError('ya hay alguien que se llama %r' % otro)

        bd = self.mundo.bd
        # las tablas pueden no existir todavia -percepcion las crea al usarse-, asi que
        # se comprueba antes en vez de dejar que reviente a medias
        hay = set(f['name'] for f in
                  bd.execute("SELECT name FROM sqlite_master WHERE type='table'"))
        for tabla, columna in DONDE_VA_EL_NOMBRE:
            if tabla in hay:
                bd.execute('UPDATE %s SET %s = ? WHERE %s = ?'
                           % (tabla, columna, columna), (nuevo, viejo))
        for tabla, columna in DONDE_VA_CON_AMBITO:
            if tabla in hay:
                bd.execute('UPDATE %s SET %s = ? WHERE %s = ? AND ambito = ?'
                           % (tabla, columna, columna),
                           (nuevo, viejo, 'criatura'))
        bd.commit()

        # y lo que vive en memoria
        for cual in EN_MEMORIA:
            d = getattr(self, cual)
            if viejo in d:
                d[nuevo] = d.pop(viejo)
        self.fichas[nuevo].nombre = nuevo
        for tabla in (self.condiciones.puestas, self.efectos.puestos,
                      self.magia.sabidos, self.magia.nivel, self.magia.usados,
                      self.magia.concentrando):
            if viejo in tabla:
                tabla[nuevo] = tabla.pop(viejo)
        for e in self.efectos.puestos.get(nuevo, []):
            e['quien'] = nuevo
        self.guarda_a(nuevo)
        return nuevo

    def ficha(self, nombre):
        """La ficha de alguien. ES LA UNICA PUERTA, y resuelve el nombre.

        Pasa por `quien()`, asi que `kara` encuentra a `Kara` y un espacio de mas no
        crea una persona nueva. Antes comparaba la cadena tal cual.
        """
        return self.fichas[self.quien(nombre)]

    def mochila(self, nombre):
        return self.mochilas[self.quien(nombre)]

    # ---------------------------------------------------------------- la rejilla
    def coloca(self, quien, zona, x, y):
        """Pone a alguien en una casilla, **con su vision**, y apunta lo que ve.

        POR QUE EXISTE, Y ES EL MISMO FALLO QUE LA TABLA VACIA. `espacio.pon` no conoce
        las fichas: si se le llama a pelo, explora como si nadie viera en la oscuridad, y
        un enano con vision de 60 pies recordaria lo mismo que un humano a ciegas. El
        dato esta en la ficha y hay que leerlo de ahi.

        Es la unica puerta para colocar a alguien en la rejilla, igual que `que_ve` lo es
        para montar un prompt.
        """
        f = self.ficha(quien)
        return self.espacio.pon(self.quien(quien), zona, x, y,
                                vision_oscuridad=f.vision_oscuridad)

    def niebla(self, quien, zona=None):
        """Lo que ese personaje ve, recuerda y no ha visto nunca. Con su vision."""
        f = self.ficha(quien)
        return self.espacio.niebla_de(self.quien(quien), zona,
                                      vision_oscuridad=f.vision_oscuridad)

    def que_ve(self, quien):
        """Todo lo que percibe alguien. La ficha la pone la partida, no quien llama.

        ES LA UNICA PUERTA PARA MONTAR UN PROMPT. Si alguien arma el texto del modelo
        leyendo el mundo por su cuenta, se salta el filtro de la luz y de los escondidos,
        y el personaje sabe cosas que no ha visto. Eso no da error: solo hace que la
        partida deje de tener sentido.
        """
        return self.percepcion.ve(quien, self.ficha(quien))

    def lo_que_cuento(self, quien):
        """El parrafo de situacion, listo para el prompt."""
        return self.percepcion.linea_para_el_modelo(quien, self.ficha(quien))

    def mira_alrededor(self, quien):
        """Percibe y ademas apunta lo visto como sabido. Se llama al entrar en un sitio."""
        f = self.ficha(quien)
        self.percepcion.anota_lo_visto(quien, f)
        return self.percepcion.ve(quien, f)

    def vista_del_master(self):
        """TODO, sin filtrar. Es lo que va a la pagina del master.

        **EL MASTER LO SABE TODO**: el mapa entero con quien hay en cada sitio, los
        escondidos con su dificultad, las cosas ocultas, las salidas secretas, las fichas
        con sus numeros, el peso que lleva cada uno, y lo que a cada personaje se le esta
        escapando ahora mismo.

        Las dos vistas van separadas y con nombres que no se parecen —`que_ve` filtra,
        `vista_del_master` no— porque el dia que alguien coja la que no es, el fallo no
        da error: solo hace que un personaje sepa algo que no ha visto.
        """
        return {
            'mapa': self.percepcion.todo_el_mapa(),
            'banderas': [dict(b) for b in self.mundo.banderas()],
            'personajes': [
                {'nombre': n,
                 'ficha': f.a_dict(),
                 'cuentas': f.resumen(),
                 'donde': self.mundo.donde(n),
                 'escondido': self.percepcion.esta_escondido(n),
                 'mochila': self.mochilas[n].resumen(f),
                 'se_pierde': self.percepcion.que_se_pierde(n, f)}
                for n, f in sorted(self.fichas.items())],
        }

    # ---------------------------------------------------------------- equipo
    def equipa(self, quien, objeto, ranura):
        """Pone algo en una ranura Y deja la ficha de acuerdo con la mochila.

        **LA ARMADURA ESTABA EN DOS SITIOS.** `Ficha.armadura` es un texto con el nombre
        y la mochila tiene su ranura `cuerpo`. Con dos verdades, desequipar la armadura
        dejaba la clase de armadura intacta: el numero seguia siendo correcto para la
        ficha y mentiroso para la partida, y eso no da error.

        Aqui la mochila manda y la ficha la sigue. Quien equipe algo pasa por esta
        puerta; `Inventario.equipa()` a pelo solo cambia la mochila.
        """
        self.ficha(quien)                                          # que exista
        o = self.mochila(quien).equipa(objeto, ranura)
        self._pon_al_dia_la_ficha(quien)
        return o

    def desequipa(self, quien, objeto):
        self.ficha(quien)                                          # que exista
        o = self.mochila(quien).desequipa(objeto)
        self._pon_al_dia_la_ficha(quien)
        return o

    def _pon_al_dia_la_ficha(self, quien):
        """La ficha copia de la mochila que armadura lleva puesta y si lleva escudo."""
        f = self.fichas[quien]
        moch = self.mochilas[quien]
        cuerpo = moch.equipado_en(u'cuerpo')
        mano = moch.equipado_en(u'mano secundaria')
        f.armadura = cuerpo['nombre'] if cuerpo else None
        f.escudo = bool(mano and mano['nombre'] == 'Shield')
        return f

    def viste(self, quien, armadura=None, escudo=False):
        """Atajo para vestir a alguien: mete la armadura, la equipa y cuadra la ficha."""
        moch = self.mochila(quien)
        if armadura:
            if not moch._busca(armadura):
                moch.mete(armadura)
            self.equipa(quien, armadura, u'cuerpo')
        if escudo:
            if not moch._busca('Shield'):
                moch.mete('Shield')
            self.equipa(quien, 'Shield', u'mano secundaria')
        return self.ficha(quien)

    def prueba(self, quien, habilidad, dificultad, ventaja=0):
        return tira_prueba(self.ficha(quien), habilidad, dificultad,
                           ventaja=ventaja, dados=self.dados)

    def ataque_de(self, c):
        """El ataque que de verdad usa una criatura del SRD. Devuelve (accion, veces).

        AQUI SE INVENTABA EL DANO, Y SE CORRIGIO. Antes esta funcion no existia
        y `enemigo()` ponia `1d6 + el mejor modificador` a todo el mundo. Medido contra
        la ficha del SRD, el dano se quedaba corto en **246 de 329** criaturas: un
        osobuho pegaba 8,5 por turno cuando su ficha dice 28 —Rend, 2d8+5, dos veces—.

        El dato estaba escrito en el documento y el lector no lo pedia. Ahora `extrae_srd` saca las acciones y esto
        elige la que mas pega, contando el multiataque.
        """
        mejor, veces_mejor, vale_mejor = None, 1, -1
        for a in c.get('acciones') or []:
            if a['seccion'] != 'acciones' or not a['dano']:
                continue
            veces = c.get('multiataque', {}).get(a['nombre'], 1)
            # EL QUE MAS QUITA DE MEDIA CONTANDO SI ACIERTA, no el del dado mas gordo: el
            # caballero cogia la ballesta de +2 en vez del mandoble de +5. Defensa de
            # referencia, 15.
            media = a['dano']['media'] + sum(m['media'] for m in a['dano'].get('mas', ()))
            bono = (a['ataque'] or {}).get('bono', c.get('competencia') or 2)
            vale = media * veces * min(.95, max(.05, (21 + bono - 15) / 20.))
            if vale > vale_mejor:
                mejor, veces_mejor, vale_mejor = a, veces, vale
        return mejor, veces_mejor

    @staticmethod
    def ataques_del_srd(c):
        """Todos los ataques de una criatura, listos para pegar: bono, dano, tipo, alcance en
        casillas y cuantas veces por turno. De mas a menos dano."""
        salida = []
        for a in c.get('acciones') or []:
            if a['seccion'] != 'acciones' or not a['dano'] or not a['ataque']:
                continue
            pies = [int(x) for x in re.findall(r'\d+', a['ataque'].get('alcance_pies') or '5')]
            salida.append({
                'id': a['nombre'], 'nombre': a['nombre'], 'bono': a['ataque']['bono'],
                'dano': a['dano']['dados'], 'tipo': a['dano']['tipo'],
                'mas': [[m['dados'], m['tipo'], ''] for m in a['dano'].get('mas', ())],
                'lejos': a['ataque']['clase'].startswith('Ranged'),
                'alcance': [max(1, p // 5) for p in pies][:2],
                'veces': c.get('multiataque', {}).get(a['nombre'], 1)})
        return salida

    def ataques_de_heroe(self, quien):
        """Con que puede pegar un personaje: lo que lleva en las manos y en la mochila.

        El bono y el dano salen del arma y de la ficha. Antes todos llevaban +5 y 1d8+3
        escritos a mano, y cambiar de arma no cambiaba nada.
        """
        quien = self.quien(quien)
        f, catalogo, salida = self.fichas[quien], dict((a['nombre'], a) for a in lee_datos('armas')), []
        cosas = sorted(self.mochilas[quien].objetos,
                       key=lambda o: (o.get('ranura') or 'zz') != u'mano principal')
        for o in cosas:
            a = catalogo.get(o['nombre'])
            if a is None:
                continue
            prop = ' '.join(a['propiedades'])
            lejos = a['categoria'].endswith('distancia')
            mod = f.mod('des') if lejos else (max(f.mod('fue'), f.mod('des'))
                                              if 'Finesse' in prop else f.mod('fue'))
            m = re.search(r'Range (\d+)/(\d+)', prop)
            tiro = [int(m.group(1)) // 5, int(m.group(2)) // 5] if m else None
            salida.append({
                'id': a['nombre'], 'nombre': a['nombre'], 'bono': mod + f.competencia(),
                'dano': '%s%+d' % (a['dano'], mod) if mod else a['dano'],
                'tipo': a['tipo_dano'], 'mas': [], 'lejos': lejos,
                'alcance': tiro if lejos else [2 if 'Reach' in prop else 1],
                'arroja': None if lejos else tiro, 'veces': 1,
                'sutil': lejos or 'Finesse' in prop, 'dominio': a.get('dominio')})
        return salida

    def enemigo(self, nombre_srd, apodo=None):
        """Convierte una ficha del SRD en algo que puede pelear.

        TODO SALE DEL SRD: los atributos, la vida, el bono de ataque y el dano. Lo unico
        que se calcula es el respaldo para las criaturas cuya accion no trae numeros
        —un dragon que solo lanza conjuros—, y ese caso se declara en `dano_inventado`
        en vez de pasar por dato del documento.
        """
        c = catalogo_criaturas().get(nombre_srd)
        if c is None:
            raise ValueError('no existe la criatura %r en el SRD' % nombre_srd)
        atr = dict((k, v['valor']) for k, v in c['atributos'].items())
        f = Ficha(apodo or nombre_srd,
                  caracteristicas={'fue': atr.get('str', 10), 'des': atr.get('dex', 10),
                                   'con': atr.get('con', 10), 'int': atr.get('int', 10),
                                   'sab': atr.get('wis', 10), 'car': atr.get('cha', 10)},
                  pg_max=c['pg'] or 1, pg=c['pg'] or 1, ca_fija=c['ca'],
                  velocidad=c.get('velocidad') or 30)
        accion, veces = self.ataque_de(c)
        if accion is not None:
            bono = accion['ataque']['bono'] if accion['ataque'] else                 (c.get('competencia') or 2)
            # el multiataque se resuelve sumando los dados: dos Rend de 2d8+5 son 4d8+10
            dano = accion['dano']['dados'] if veces == 1 else                 _repite_dados(accion['dano']['dados'], veces)
            inventado = False
        else:
            mejor_mod = max(c['atributos'].get('str', {}).get('mod', 0),
                            c['atributos'].get('dex', {}).get('mod', 0))
            bono = mejor_mod + (c.get('competencia') or 2)
            dano = '1d6+%d' % max(0, mejor_mod)
            inventado = True
        cb = Combatiente(f, 'enemigos', bono_ataque=bono, dano=dano, es_monstruo=True)
        cb.accion_srd = accion
        cb.dano_inventado = inventado
        cb.ataques = self.ataques_del_srd(c)
        extras = c.get('extras') or {}
        for donde, clave in (('resiste', 'resistances'), ('inmune', 'immunities'),
                             ('debil', 'vulnerabilities')):
            setattr(cb, donde, set(re.findall('|'.join(TIPOS_DE_DANO), extras.get(clave, ''))))
        return cb, c

    def combate(self, heroes, enemigos):
        """Monta un combate con los personajes y unas criaturas del SRD."""
        gente = []
        for nombre in heroes:
            # LA FICHA VA CRUDA Y LOS EFECTOS DERIVADOS VAN APARTE. La ficha tiene que
            # ser la de verdad porque el combate le resta la vida; si fuera la copia con
            # los efectos puestos, el heroe saldria del combate sin un rasguño.
            armas = self.ataques_de_heroe(nombre)
            f = self.ficha(nombre)
            con = armas[0] if armas else {'bono': f.mod('fue') + f.competencia(),
                                          'dano': '1d2'}                # con las manos
            c = Combatiente(self.ficha(nombre), 'heroes', bono_ataque=con['bono'],
                            dano=con['dano'])
            c.ataques = armas
            r = self.resumen_efectivo(nombre)
            c.ca_extra = r['ca'] - self.ficha(nombre).ca()
            c.iniciativa_extra = r['iniciativa'] - self.ficha(nombre).iniciativa()
            gente.append(c)
        for e in enemigos:
            gente.append(e)
        # LA MAGIA VA DENTRO, o la concentracion no se comprueba nunca. `Combate` la
        # acepta opcional para poder montar una pelea suelta sin base de datos; una
        # pelea DE PARTIDA siempre la lleva, y eso se decide aqui y no ahi.
        co = Combate(gente, dados=self.dados, condiciones=self.condiciones,
                     espacio=self.espacio, magia=self.magia)
        # LA CRONICA SE ENGANCHA AQUI Y NO DENTRO DE `Combate`. Asi un combate montado
        # suelto —en una prueba— no necesita base de datos, y uno de partida escribe
        # todo sin que nadie se acuerde de pedirlo.
        co.cronica = self.mundo
        return co

    def ficha_efectiva(self, quien):
        """La ficha de alguien CON sus efectos puestos. Es una copia; no toca la suya.

        ES LA QUE TIENE QUE USAR TODO LO QUE LEA NUMEROS -la pantalla, el combate, el
        texto que se le pasa al modelo-. Leer `ficha()` a pelo da el numero sin los
        efectos y no da ningun error: el personaje bendecido pega como si no lo
        estuviera.
        """
        return ficha_con(self.ficha(quien), self.efectos, quien)

    def resumen_efectivo(self, quien):
        """Las cuentas de alguien con todo puesto: lo de base y lo derivado."""
        return resumen_con(self.ficha(quien), self.efectos, quien)

    def condiciones_efectivas(self, quien):
        """Las condiciones de alguien, las puestas a mano Y las que dan sus efectos."""
        return sorted(set(self.condiciones.de(quien))
                      | set(condiciones_de(self.efectos, quien)))

    def pasa_ronda(self, quien=None):
        """Pasa una ronda a TODO lo que caduca, en un solo sitio.

        Condiciones y efectos caducan por separado y se pasan juntos: si cada uno se
        pasara donde toca, alguien se olvidaria de uno y ese envenenamiento duraria para
        siempre, sin dar ningun error.
        """
        return {'condiciones': self.condiciones.pasa_ronda(quien),
                'efectos': self.efectos.pasa_ronda(quien)}

    def descanso_largo(self, quien=None):
        """Un descanso largo: vuelven los huecos y se van los efectos que caducan."""
        self.magia.descanso_largo(quien)
        return self.efectos.descanso_largo(quien)

    def estado(self):
        return {'lugares': len(self.mundo.lugares()),
                'personajes': sorted(self.fichas),
                'mapa': self.mundo.mapa(),
                'banderas': [b['id'] for b in self.mundo.banderas()]}


def guion_corto(p, contar=None):
    """Una aventura escrita. Devuelve el parte de lo que paso.

    Es lo que en un juego seria la primera escena: llegar, forzar una puerta, pelear y
    repartir lo que haya. Sirve para ver las siete piezas trabajando juntas.
    """
    di = contar or (lambda *a: None)
    m, af = p.mundo, p.afinidad

    # el mundo
    m.crea_lugar('entrada', u'Entrada de la cripta', u'Una puerta de piedra, atrancada.')
    m.crea_lugar('camara', u'Camara del sarcofago', u'Huele a cerrado y a moho.')
    m.conecta('entrada', 'norte', 'camara', minutos=2)
    m.cierra_salida('entrada', 'norte')
    m.declara_bandera('cripta_abierta', u'La puerta de la cripta esta abierta',
                      u'Alguien la forzo desde fuera.')

    # los personajes
    # LA ARMADURA NO SE PONE EN EL CONSTRUCTOR. Se mete en la mochila y se equipa con
    # `viste()`, que deja la ficha de acuerdo con lo que lleva puesto. Escribirla en los
    # dos sitios era lo que creaba las dos verdades.
    kara = p.mete_personaje(
        Ficha(u'Kara', nivel=3, caracteristicas={'fue': 16, 'des': 12, 'con': 14,
                                                 'sab': 12},
              competente_en=[u'Atletismo', u'Percepcion'], salvaciones=['fue', 'con'],
              pg_max=28), 'entrada')
    bruno = p.mete_personaje(
        Ficha(u'Bruno', nivel=3, caracteristicas={'fue': 10, 'des': 16, 'con': 12,
                                                  'sab': 14},
              competente_en=[u'Sigilo', u'Percepcion', u'Medicina'],
              pg_max=22), 'entrada')
    p.viste(u'Kara', 'Chain Mail', escudo=True)
    p.viste(u'Bruno', 'Leather Armor')
    for quien, cosas in ((u'Kara', ['Longsword']),
                         (u'Bruno', ['Shortbow', 'Dagger'])):
        for cosa in cosas:
            p.mochila(quien).mete(cosa)
    p.equipa(u'Kara', 'Longsword', u'mano principal')
    p.equipa(u'Bruno', 'Shortbow', u'mano principal')
    p.mochila(u'Kara').cobra('gp', 25)

    di(u'%s (CA %d, %d de vida) y %s (CA %d, %d de vida) llegan a la cripta.'
       % (kara.nombre, kara.ca(), kara.pg, bruno.nombre, bruno.ca(), bruno.pg))
    for quien in (u'Kara', u'Bruno'):
        p.mira_alrededor(quien)
    di(u'  Kara ve: %s' % p.lo_que_cuento(u'Kara'))

    # la puerta
    t = p.prueba(u'Kara', u'Atletismo', 'normal')
    di(u'Kara empuja la puerta: Atletismo %+d contra CD %d, saca %d -> %s'
       % (t['modificador'], t['dificultad'], t['total'],
          u'cede' if t['pasa'] else u'no cede'))
    if not t['pasa']:
        t2 = p.prueba(u'Kara', u'Atletismo', 'normal', ventaja=1)
        di(u'  Bruno le ayuda, asi que repite con ventaja: %d -> %s'
           % (t2['total'], u'cede' if t2['pasa'] else u'sigue sin ceder'))
        t = t2
    if t['pasa']:
        m.cierra_salida('entrada', 'norte', cerrada=False)
        m.pon_bandera('cripta_abierta')
        af.mutuo(u'Kara', u'Bruno', u'forzamos la puerta juntos', 12, dias=30)
        m.mueve(u'Kara', 'norte')
        m.mueve(u'Bruno', 'norte')
        for quien in (u'Kara', u'Bruno'):
            p.mira_alrededor(quien)
        di(u'  entran en %s' % m.lugar(m.donde(u'Kara'))['nombre'])
        di(u'  Kara ve: %s' % p.lo_que_cuento(u'Kara'))
    else:
        di(u'  se quedan fuera')
        return

    # el encuentro, montado con el presupuesto del SRD
    xp = presupuesto_encuentro(3, 2, 'baja')
    nombres, sobra = monta_encuentro(3, 2, 'baja',
                                     entre=[u'Skeleton', u'Goblin Warrior', u'Zombie'],
                                     azar=p.dados)
    di(u'\nPresupuesto del encuentro: %d XP. Salen: %s (sobran %d)'
       % (xp, u', '.join(nombres) or u'nada', sobra))
    enemigos = []
    for i, n in enumerate(nombres, 1):
        c, ficha_srd = p.enemigo(n, apodo=u'%s %d' % (n, i))
        enemigos.append(c)
        di(u'  %s: CA %d, %d de vida, CR %s'
           % (c.nombre, c.ficha.ca(), c.ficha.pg, ficha_srd['cr']))

    if not enemigos:
        return
    co = p.combate([u'Kara', u'Bruno'], enemigos)
    di(u'\nOrden de turno: %s' % u' > '.join(co.orden))
    vueltas = 0
    while not co.acabado() and vueltas < 300:
        vueltas += 1
        quien = co.actual()
        if quien is not None and quien.en_pie:
            otros = [c for c in co.gente if c.bando != quien.bando and c.en_pie]
            if not otros:
                otros = [c for c in co.gente if c.bando != quien.bando and not c.muerto]
            if otros:
                co.ataca(quien.nombre, otros[0].nombre)
        if co.acabado():
            break
        co.pasa_turno()
    di(u'\nGanan: %s, en %d rondas' % (co.ganador(), co.ronda))
    for g in co.resumen()['gente']:
        di(u'  %-18s %-13s %3d de %3d' % (g['nombre'], g['estado'], g['pg'], g['pg_max']))

    # despues del combate: el botin y lo que se recuerdan
    if co.ganador() == 'heroes':
        p.mochila(u'Kara').cobra('gp', 40)
        af.mutuo(u'Kara', u'Bruno', u'sobrevivimos a la cripta', 20, dias=None)
        m.anota(u'sale vivo de la cripta', quien=u'Kara', lugar='camara')
        di(u'\nDespues:')
        for uno, otro in ((u'Kara', u'Bruno'), (u'Bruno', u'Kara')):
            di(u'  ' + af.linea_para_el_modelo(uno, otro))
        r = p.mochila(u'Kara').resumen(kara)
        di(u'  mochila de Kara: %.2f de %g libras, %.2f en oro'
           % (r['peso'], r['capacidad'], r['en_oro']))


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira
    import tempfile
    ruta = os.path.join(tempfile.gettempdir(), 'rol_prueba_partida.sqlite3')
    if os.path.exists(ruta):
        os.remove(ruta)

    # --- la aventura entera corre sin romperse, con varias semillas
    finales = []
    for semilla in (1, 2, 3, 5, 8, 13):
        if os.path.exists(ruta):
            os.remove(ruta)
        with Partida(ruta, semilla=semilla) as p:
            lineas = []
            guion_corto(p, contar=lineas.append)
            finales.append(len(lineas))
            mira('la aventura con semilla %d cuenta algo' % semilla, len(lineas) > 3,
                 '%d lineas' % len(lineas))
            e = p.estado()
            mira('con semilla %d quedan dos lugares' % semilla, e['lugares'] == 2,
                 '%r' % e['lugares'])
            mira('y los dos personajes estan dados de alta con semilla %d' % semilla,
                 e['personajes'] == [u'Bruno', u'Kara'], '%r' % e['personajes'])
    mira('distintas semillas cuentan historias distintas', len(set(finales)) > 1,
         '%r' % finales)

    # --- una partida controlada, para mirar el estado por dentro
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=4) as p:
        guion_corto(p)
        m, af = p.mundo, p.afinidad

        # LA JUNTA ENTRE MUNDO Y PERSONAJES
        sitios = set(m.donde(n) for n in (u'Kara', u'Bruno'))
        mira('los dos estan en un lugar que existe',
             all(s and m.lugar(s) for s in sitios), '%r' % sitios)

        # LA JUNTA ENTRE FICHA E INVENTARIO
        kara = p.ficha(u'Kara')
        moch = p.mochila(u'Kara')
        mira('la mochila de Kara pesa lo que suman sus cosas',
             abs(moch.peso() - (moch.peso_objetos() + moch.peso_monedas())) < 0.001)
        mira('y no va sobrecargada', not moch.sobrecargado(kara),
             '%r de %r' % (moch.peso(), kara.capacidad()))
        mira('lleva la espada equipada',
             (moch.equipado_en(u'mano principal') or {}).get('nombre') == 'Longsword')
        mira('con cota de malla y escudo, la clase de armadura es 18', kara.ca() == 18,
             '%r' % kara.ca())

        # LA ARMADURA ESTA EN UN SOLO SITIO: la mochila manda y la ficha la sigue
        mira('la ficha dice la misma armadura que la ranura del cuerpo',
             kara.armadura == (moch.equipado_en(u'cuerpo') or {}).get('nombre'),
             '%r contra %r' % (kara.armadura,
                               (moch.equipado_en(u'cuerpo') or {}).get('nombre')))
        antes_ca = kara.ca()
        p.desequipa(u'Kara', 'Chain Mail')
        mira('al quitarse la armadura, la clase de armadura BAJA',
             kara.ca() < antes_ca, '%r -> %r' % (antes_ca, kara.ca()))
        mira('y la ficha ya no dice que la lleve', kara.armadura is None,
             '%r' % kara.armadura)
        mira('pero la armadura sigue en la mochila',
             moch._busca('Chain Mail') is not None)
        mira('y sigue pesando lo mismo', moch.peso_objetos() > 50,
             '%r' % moch.peso_objetos())
        p.equipa(u'Kara', 'Chain Mail', u'cuerpo')
        mira('al volver a ponersela, vuelve la clase de armadura',
             kara.ca() == antes_ca, '%r' % kara.ca())
        p.desequipa(u'Kara', 'Shield')
        mira('sin escudo baja dos', kara.ca() == antes_ca - 2, '%r' % kara.ca())
        mira('y la ficha dice que no lleva escudo', kara.escudo is False)
        p.equipa(u'Kara', 'Shield', u'mano secundaria')
        mira('y al ponerselo vuelve', kara.ca() == antes_ca)

        # LA JUNTA ENTRE COMBATE Y FICHA: la vida que quedó es la de la ficha
        mira('la vida de Kara esta entre 0 y su maximo',
             0 <= kara.pg <= kara.pg_max, '%r de %r' % (kara.pg, kara.pg_max))

        # LA JUNTA ENTRE MUNDO Y PERCEPCION
        v = p.que_ve(u'Kara')
        mira('Kara percibe el sitio donde esta', v['lugar'] == m.donde(u'Kara'))
        mira('y ve a Bruno, que esta con ella', u'Bruno' in v['veo'], '%r' % v['veo'])
        mira('no se ve a si misma', u'Kara' not in v['veo'])
        linea = p.lo_que_cuento(u'Kara')
        mira('la linea de situacion nombra el sitio',
             (m.lugar(v['lugar']) or {})['nombre'] in linea, linea)
        mira('y nombra a quien esta con ella', u'Bruno' in linea, linea)
        mira('al mirar alrededor se recuerda el sitio',
             p.percepcion.sabe(u'Kara', 'lugar', v['lugar']))
        mira('y a quien vio', p.percepcion.sabe(u'Kara', 'persona', u'Bruno'))
        # LO QUE PERCIBE SALE DE SU FICHA, no de un parametro suelto
        mira('la partida pone la ficha por su cuenta',
             p.que_ve(u'Kara')['percepcion_pasiva'] == kara.percepcion_pasiva())

        # EL MASTER LO VE TODO, Y EL PERSONAJE NO
        p.percepcion.esconde(u'Bruno', cd=30)
        vm = p.vista_del_master()
        mira('la vista del master trae el mapa entero',
             len(vm['mapa']) == len(m.lugares()), '%d' % len(vm['mapa']))
        mira('y los dos personajes con sus numeros',
             [x['nombre'] for x in vm['personajes']] == [u'Bruno', u'Kara'],
             '%r' % [x['nombre'] for x in vm['personajes']])
        mira('con la clase de armadura de cada uno',
             all('ca' in x['cuentas'] for x in vm['personajes']))
        mira('y lo que lleva en la mochila',
             all('peso' in x['mochila'] for x in vm['personajes']))
        mira('el master sabe que Bruno esta escondido, y con que dificultad',
             [x['escondido'] for x in vm['personajes'] if x['nombre'] == u'Bruno']
             == [30], '%r' % vm['personajes'][0].get('escondido'))
        mira('y Kara NO lo ve', u'Bruno' not in p.que_ve(u'Kara')['veo'],
             '%r' % p.que_ve(u'Kara')['veo'])
        mira('el master ve ademas lo que se le escapa a Kara',
             u'Bruno' in [x['se_pierde']['personas'] and x['se_pierde']['personas'][0]
                          for x in vm['personajes'] if x['nombre'] == u'Kara'],
             '%r' % [x['se_pierde'] for x in vm['personajes']
                     if x['nombre'] == u'Kara'])
        p.percepcion.sale_de_esconderse(u'Bruno')

        # LA JUNTA ENTRE MUNDO Y AFINIDAD: los nombres son los mismos
        for uno, otro in ((u'Kara', u'Bruno'), (u'Bruno', u'Kara')):
            v = af.entre(uno, otro)
            mira('%s siente algo por %s' % (uno, otro), v != 0, '%r' % v)
            linea = af.linea_para_el_modelo(uno, otro)
            mira('la linea de %s nombra a %s' % (uno, otro), otro in linea, linea)

        # LAS BANDERAS
        mira('la bandera de la cripta esta declarada',
             [x['id'] for x in m.banderas()] == ['cripta_abierta'])
        mira('y se puede leer sin error', m.lee_bandera('cripta_abierta') in (True, False))

        # EL DIARIO
        mira('el diario tiene lo que paso', len(m.lo_ocurrido()) >= 2,
             '%d' % len(m.lo_ocurrido()))

    # --- LA PARTIDA SOBREVIVE AL CIERRE
    with Mundo(ruta) as m2:
        af2 = Afinidad(m2)
        mira('al reabrir el fichero siguen los lugares', len(m2.lugares()) == 2)
        mira('y la afinidad', af2.entre(u'Kara', u'Bruno') != 0)
        mira('y quien esta donde', m2.donde(u'Kara') is not None)

    # --- los enemigos salen del SRD y no se inventan
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=9) as p:
        c, srd = p.enemigo(u'Goblin Warrior')
        mira('el goblin trae su vida del SRD', c.ficha.pg_max == 10, '%r' % c.ficha.pg_max)
        mira('y sus atributos', c.ficha.caracteristicas['des'] == 15)
        mira('es un monstruo, asi que muere al llegar a cero', c.es_monstruo)
        mira('su bono de ataque sale de su ficha del SRD, no de una cuenta mia',
             c.bono_ataque == 4, '%r' % c.bono_ataque)

        # --- EL DANO SALE DEL SRD, Y ESTE ES EL CONTROL QUE FALTABA
        # Antes `enemigo()` ponia `1d6 + modificador` a las 336 criaturas.
        # Medido contra el documento, el dano se quedaba corto en 246 de 329.
        mira('el dano de un dado repetido se suma, no se multiplica',
             _repite_dados('2d8+5', 2) == '4d8+10'
             and _repite_dados('1d6', 3) == '3d6'
             and _repite_dados('1d10-1', 2) == '2d10-2',
             '%r' % [_repite_dados('2d8+5', 2), _repite_dados('1d6', 3)])
        mira('control: lo que no es notacion de dados se devuelve igual',
             _repite_dados('la mitad de su invocador', 2)
             == 'la mitad de su invocador')

        ow, csrd = p.enemigo(u'Owlbear')
        mira('el osobuho pega lo que dice su ficha: 2 x 2d8+5',
             ow.dano == '4d8+10', '%r' % ow.dano)
        mira('y ataca con el +7 de su Rend', ow.bono_ataque == 7,
             '%r' % ow.bono_ataque)
        mira('y no hay nada inventado en el', ow.dano_inventado is False)
        mira('la accion elegida viene con su nombre del SRD',
             ow.accion_srd and ow.accion_srd['nombre'] == 'Rend',
             '%r' % (ow.accion_srd or {}).get('nombre'))

        # NINGUNA CRIATURA SE QUEDA CORTA, y esa es la medida que importa. La cuenta se
        # hace sobre las 336, no sobre una: un control de una sola ficha no habria visto
        # las 246.
        cortas, medibles, inventadas = [], 0, 0
        for nombre_c, ficha_c in catalogo_criaturas().items():
            if ficha_c.get('cr') is None:
                continue
            accion, veces = p.ataque_de(ficha_c)
            if accion is None:
                inventadas += 1
                continue
            cb, _ = p.enemigo(nombre_c)
            mio = _media_de_dados(cb.dano)
            if mio is None:
                continue
            medibles += 1
            corta = accion['dano']['media'] * veces - mio
            if corta - 0.51 > 0:
                cortas.append((nombre_c, mio, accion['dano']['media'] * veces))
        mira('ninguna criatura pega menos de lo que dice su ficha',
             not cortas, '%d cortas: %r' % (len(cortas), cortas[:3]))
        mira('y se mide el dano de casi todas', medibles >= 290, '%d' % medibles)
        # LAS QUE NO TRAEN NUMEROS SE DECLARAN. Un dragon que solo lanza conjuros no
        # tiene dano de ataque en su ficha: ahi el respaldo es mio, y lo dice la bandera
        # `dano_inventado` en vez de colarse como dato del documento.
        mira('unas pocas fichas no traen ataque con numeros, y son pocas',
             0 < inventadas < 60, '%d' % inventadas)
        mira('control: el goblin no esta marcado como inventado',
             c.dano_inventado is False)
        try:
            p.enemigo(u'Quimera de Cristal')
            mira('una criatura que no esta en el SRD se rechaza', False, 'no fallo')
        except ValueError:
            mira('una criatura que no esta en el SRD se rechaza', True)
        try:
            p.mete_personaje(Ficha(u'Uno'))
            p.mete_personaje(Ficha(u'Uno'))
            mira('dos personajes con el mismo nombre se rechazan', False, 'no fallo')
        except ValueError:
            mira('dos personajes con el mismo nombre se rechazan', True)
        try:
            p.ficha(u'Nadie')
            mira('preguntar por quien no existe se rechaza', False, 'no fallo')
        except ValueError:
            mira('preguntar por quien no existe se rechaza', True)

    # --- LAS FICHAS SOBREVIVEN AL CIERRE, que es lo que hace posible una pantalla
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=21) as p:
        guion_corto(p)
        p.quien_lo_lleva(u'Kara', 'jugador')
        p.quien_lo_lleva(u'Bruno', 'modelo')
        cuantas = p.guarda()
        mira('se guardan las dos fichas', cuantas == 2, '%r' % cuantas)
        antes = dict((n, f.a_dict()) for n, f in p.fichas.items())
        cuentas = dict((n, f.resumen()) for n, f in p.fichas.items())
        mochilas = dict((n, m.a_dict()) for n, m in p.mochilas.items())
    with Partida(ruta) as p2:
        mira('al reabrir estan los dos personajes',
             sorted(p2.fichas) == [u'Bruno', u'Kara'], '%r' % sorted(p2.fichas))
        mira('las fichas vuelven igual',
             dict((n, f.a_dict()) for n, f in p2.fichas.items()) == antes)
        mira('y sus cuentas tambien',
             dict((n, f.resumen()) for n, f in p2.fichas.items()) == cuentas)
        mira('las mochilas vuelven igual',
             dict((n, m.a_dict()) for n, m in p2.mochilas.items()) == mochilas)
        mira('y quien lleva a cada uno',
             p2.jugadores == {u'Kara': 'jugador', u'Bruno': 'modelo'},
             '%r' % p2.jugadores)
        mira('el mundo sigue sabiendo donde estan',
             p2.mundo.donde(u'Kara') is not None)
        # LA PANTALLA SE PUEDE PINTAR DESDE UN FICHERO RECIEN ABIERTO
        vm = p2.vista_del_master()
        mira('la vista del master sale entera de disco',
             len(vm['personajes']) == 2 and bool(vm['mapa']),
             '%r personajes, %r lugares' % (len(vm['personajes']), len(vm['mapa'])))
        mira('con los retratos que le tocan a cada uno',
             all('nombre' in x for x in vm['personajes']))

    # --- Y SOBREVIVEN SIN QUE NADIE LLAME A guarda()
    # EL BLOQUE DE ARRIBA LLAMA A `p.guarda()` A MANO, Y POR ESO PASABA CON EL FALLO
    # DENTRO. Medido: sin esa llamada, la partida se reabria SIN el personaje
    # -`ValueError: no hay ningun personaje llamado 'Kara'`-. Una prueba que hace lo que
    # el usuario no va a hacer mide otra cosa.
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=31) as p:
        p.mete_personaje(Ficha(u'Sola', pg_max=24, pg=24))
        filas = p.mundo.bd.execute('SELECT COUNT(*) FROM personajes').fetchone()[0]
        mira('un personaje recien creado ya esta en disco', filas == 1, '%r' % filas)
        p.ficha(u'Sola').pg = 4
        p.quien_lo_lleva(u'Sola', 'jugador')
        # y se sale del `with` sin llamar a guarda(), que es lo normal
    with Partida(ruta) as p2:
        mira('al reabrir el personaje sigue estando', u'Sola' in p2.fichas,
             '%r' % sorted(p2.fichas))
        mira('y con las heridas que traia, no curado',
             p2.fichas[u'Sola'].pg == 4,
             '%r' % (p2.fichas.get(u'Sola') and p2.fichas[u'Sola'].pg))
        mira('y sabiendo quien lo lleva',
             p2.jugadores.get(u'Sola') == 'jugador', '%r' % p2.jugadores)

    # --- LAS CONDICIONES SOBREVIVEN AL CIERRE, IGUAL QUE LA VIDA
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=41) as p:
        p.mete_personaje(Ficha(u'Enferma', pg_max=20, pg=20))
        p.condiciones.pon(u'Enferma', 'Poisoned', fuente=u'la cena del posadero',
                          rondas=5)
        p.condiciones.pon(u'Enferma', 'Exhaustion')
        p.condiciones.pon(u'Enferma', 'Exhaustion')
    with Partida(ruta) as p2:
        mira('al reabrir sigue envenenada',
             p2.condiciones.tiene(u'Enferma', 'Poisoned'),
             '%r' % p2.condiciones.de(u'Enferma'))
        mira('con su fuente y sus rondas',
             p2.condiciones.puesta(u'Enferma', 'Poisoned')
             == {'fuente': u'la cena del posadero', 'rondas': 5, 'nivel': 1},
             '%r' % p2.condiciones.puesta(u'Enferma', 'Poisoned'))
        mira('y el agotamiento con su nivel',
             p2.condiciones.nivel(u'Enferma') == 2,
             '%r' % p2.condiciones.nivel(u'Enferma'))
        mira('control: quien no tenia nada sigue sin nada',
             p2.condiciones.de(u'Nadie') == [])

    # --- LA MAGIA TAMBIEN SOBREVIVE, Y CON LOS HUECOS GASTADOS
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=51) as p:
        p.mete_personaje(Ficha(u'Maga', nivel=5, pg_max=22, pg=22))
        p.magia.aprende(u'Maga', 'Fireball', nivel_personaje=5)
        p.magia.aprende(u'Maga', 'Acid Splash')
        p.magia.lanza(u'Maga', 'Fireball')
        quedaban = p.magia.libres(u'Maga')
    with Partida(ruta) as p2:
        mira('al reabrir sigue sabiendo sus conjuros',
             p2.magia.sabe(u'Maga', 'Fireball')
             and p2.magia.sabe(u'Maga', 'Acid Splash'),
             '%r' % p2.magia.sabidos.get(u'Maga'))
        mira('y con su nivel de lanzadora', p2.magia.nivel.get(u'Maga') == 5,
             '%r' % p2.magia.nivel.get(u'Maga'))
        # EL HUECO GASTADO SIGUE GASTADO. Si las claves volvieran como texto, `libres`
        # no casaria y la maga saldria con todos los huecos: el fallo cae del lado
        # comodo y por eso nadie lo nota hasta que lanza cuatro Fireballs seguidas.
        mira('y el hueco gastado sigue gastado',
             p2.magia.libres(u'Maga') == quedaban,
             '%r contra %r' % (p2.magia.libres(u'Maga'), quedaban))
        mira('control: las claves de los huecos vuelven como numeros',
             all(isinstance(k, int) for k in p2.magia.usados.get(u'Maga', {})),
             '%r' % p2.magia.usados.get(u'Maga'))
        p2.magia.descanso_largo(u'Maga')
        mira('y el descanso largo se los devuelve',
             p2.magia.libres(u'Maga') == p2.magia.huecos(u'Maga'))

    # --- LOS EFECTOS: SOBREVIVEN, ARRASTRAN Y NO TOCAN LA FICHA
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=61) as p:
        p.mete_personaje(Ficha(u'Bendecida', nivel=5,
                               caracteristicas={'fue': 14, 'des': 12},
                               pg_max=30, pg=30))
        carga0 = p.ficha(u'Bendecida').capacidad()
        ca0 = p.ficha(u'Bendecida').ca()
        p.efectos.pon(u'Bendecida', clave='fue', modo='sumar', valor=4,
                      origen=u'pocion de fuerza', rondas=10)
        p.efectos.pon(u'Bendecida', clave='ca', modo='sumar', valor=2,
                      origen=u'escudo de fe', rondas=10)
        p.efectos.pon(u'Bendecida', condicion='Poisoned', origen=u'la arana',
                      rondas=3)
        mira('la ficha efectiva lleva la Fuerza subida',
             p.ficha_efectiva(u'Bendecida').caracteristicas['fue'] == 18,
             '%r' % p.ficha_efectiva(u'Bendecida').caracteristicas['fue'])
        mira('LA FICHA GUARDADA NO SE TOCA',
             p.ficha(u'Bendecida').caracteristicas['fue'] == 14,
             '%r' % p.ficha(u'Bendecida').caracteristicas['fue'])
        mira('y la carga sube sola, porque se calcula de la Fuerza',
             p.ficha_efectiva(u'Bendecida').capacidad() > carga0,
             '%d -> %d' % (carga0, p.ficha_efectiva(u'Bendecida').capacidad()))
        mira('el resumen efectivo suma el +2 a la clase de armadura',
             p.resumen_efectivo(u'Bendecida')['ca'] == ca0 + 2,
             '%d -> %d' % (ca0, p.resumen_efectivo(u'Bendecida')['ca']))
        # LAS CONDICIONES SON LAS PUESTAS **Y** LAS QUE DAN LOS EFECTOS. Mirar solo una
        # de las dos listas deja media regla sin aplicar y no da error.
        p.condiciones.pon(u'Bendecida', 'Blinded', fuente=u'el polvo')
        mira('las condiciones efectivas juntan las dos fuentes',
             p.condiciones_efectivas(u'Bendecida') == ['Blinded', 'Poisoned'],
             '%r' % p.condiciones_efectivas(u'Bendecida'))
        mira('control: la tabla de condiciones sola no ve la del efecto',
             'Poisoned' not in p.condiciones.de(u'Bendecida'),
             '%r' % p.condiciones.de(u'Bendecida'))
        ident = p.efectos.de(u'Bendecida')[0]['id']
    with Partida(ruta) as p2:
        mira('al reabrir siguen los tres efectos',
             len(p2.efectos.de(u'Bendecida')) == 3,
             '%r' % len(p2.efectos.de(u'Bendecida')))
        mira('y siguen arrastrando',
             p2.ficha_efectiva(u'Bendecida').caracteristicas['fue'] == 18)
        mira('con su origen y sus rondas',
             p2.efectos.origenes(u'Bendecida')
             == [u'escudo de fe', u'la arana', u'pocion de fuerza'],
             '%r' % p2.efectos.origenes(u'Bendecida'))
        # EL CONTADOR NO PUEDE REPETIR IDENTIFICADORES AL VOLVER DE DISCO, o `quita` se
        # lleva el efecto que no es y nadie ve el error.
        nuevo_ef = p2.efectos.pon(u'Bendecida', clave='des', modo='sumar', valor=1,
                                  origen=u'z')
        mira('y el contador de identificadores no repite',
             nuevo_ef['id'] > ident, '%r contra %r' % (nuevo_ef['id'], ident))
        p2.efectos.quita(u'Bendecida', nuevo_ef['id'])

        # --- PASAR DE RONDA MUEVE LOS DOS RELOJES A LA VEZ
        p2.condiciones.pon(u'Bendecida', 'Frightened', fuente=u'el troll', rondas=1)
        r = p2.pasa_ronda()
        mira('pasar de ronda caduca las condiciones',
             (u'Bendecida', 'Frightened') in r['condiciones'], '%r' % r['condiciones'])
        mira('y baja el reloj de los efectos',
             p2.efectos.de(u'Bendecida')[0]['rondas'] == 9,
             '%r' % p2.efectos.de(u'Bendecida')[0]['rondas'])

        # --- EL DESCANSO LARGO
        p2.magia.aprende(u'Bendecida', 'Fireball', nivel_personaje=5)
        p2.magia.lanza(u'Bendecida', 'Fireball')
        p2.efectos.pon(u'Bendecida', clave='fue', modo='sumar', valor=1,
                       origen=u'espada +1')
        idos = p2.descanso_largo(u'Bendecida')
        mira('el descanso largo devuelve los huecos',
             p2.magia.libres(u'Bendecida') == p2.magia.huecos(u'Bendecida'))
        mira('y se lleva los efectos que caducan', len(idos) == 3, '%r' % len(idos))
        mira('pero deja los permanentes',
             [e['origen'] for e in p2.efectos.de(u'Bendecida')] == [u'espada +1'],
             '%r' % [e['origen'] for e in p2.efectos.de(u'Bendecida')])

    # --- Y EL EFECTO TIENE QUE LLEGAR AL COMBATE, QUE ES DONDE SE NOTA
    # Comprobar que `resumen_efectivo` devuelve +2 no prueba que el combate lo use: son
    # dos cosas, y la segunda es la que se ve en la mesa. Aqui se mide la CA que el
    # combate consulta de verdad, y se mira con el interruptor puesto y quitado.
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=71) as p:
        p.mete_personaje(Ficha(u'Escudada', nivel=3, caracteristicas={'des': 14},
                               armadura='Leather Armor', pg_max=30, pg=30))
        p.mete_personaje(Ficha(u'Rapida', nivel=3, caracteristicas={'des': 10},
                               pg_max=30, pg=30))
        enemigo, _ = p.enemigo(u'Goblin Warrior')
        co = p.combate([u'Escudada', u'Rapida'], [enemigo])
        ca_sin = [c for c in co.gente if c.nombre == u'Escudada'][0].ca()
        mira('sin efectos, la CA del combate es la de la ficha',
             ca_sin == p.ficha(u'Escudada').ca(), '%r' % ca_sin)

        p.efectos.pon(u'Escudada', clave='ca', modo='sumar', valor=2,
                      origen=u'escudo de fe')
        co2 = p.combate([u'Escudada', u'Rapida'], [enemigo])
        ca_con = [c for c in co2.gente if c.nombre == u'Escudada'][0].ca()
        mira('con el efecto, el combate ve dos mas',
             ca_con == ca_sin + 2, '%d -> %d' % (ca_sin, ca_con))
        mira('y la ficha guardada sigue igual',
             p.ficha(u'Escudada').ca() == ca_sin)
        # LA VIDA SE QUEDA EN LA FICHA DE VERDAD. Si el combate recibiera la copia con
        # los efectos, el heroe saldria del combate sin un rasguño y nadie lo veria.
        co2.dana(u'Escudada', 7, de_quien=u'el goblin')
        mira('el dano del combate se queda en la ficha de la partida',
             p.ficha(u'Escudada').pg == 23, '%r' % p.ficha(u'Escudada').pg)

        # EL BONO DE INICIATIVA TAMBIEN LLEGA. Con +20 la lenta va delante, siempre.
        p.efectos.pon(u'Rapida', clave='iniciativa', modo='sumar', valor=20,
                      origen=u'pocion de celeridad')
        # LA MISMA PARTIDA CON DADOS DISTINTOS, no doce partidas nuevas. Los efectos
        # se escriben a disco al cerrar, igual que las condiciones, asi que una partida
        # recien abierta sobre el mismo fichero NO ve lo que la de al lado aun no ha
        # guardado. Mi primera version hacia eso y daba 5 de 12: el control estaba mal,
        # no el bono.
        adelanta = 0
        for semilla in range(12):
            p.dados = Dados(semilla=semilla)
            co3 = p.combate([u'Escudada', u'Rapida'], [enemigo])
            if co3.orden.index(u'Rapida') < co3.orden.index(u'Escudada'):
                adelanta += 1
        mira('con +20 a la iniciativa va delante en las 12 tiradas',
             adelanta == 12, '%d de 12' % adelanta)

    # --- LA IDENTIDAD: NI DOS KARAS, NI PERDER NADA AL RENOMBRAR
    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta, semilla=81) as p:
        p.mundo.crea_lugar('taberna', u'La taberna')
        p.mundo.crea_lugar('bodega', u'La bodega', luz='oscuridad')
        p.mete_personaje(Ficha(u'Kara', nivel=3, pg_max=24, pg=24), lugar='taberna')
        p.mete_personaje(Ficha(u'Bran', nivel=3, pg_max=24, pg=24), lugar='taberna')

        # `Kara` Y `kara` NO PUEDEN SER DOS PERSONAS
        for casi in (u'kara', u'KARA', u' Kara ', u'Kara '):
            try:
                p.mete_personaje(Ficha(casi))
                mira('dar de alta a %r se rechaza' % casi, False, 'entro')
            except ValueError:
                mira('dar de alta a %r se rechaza' % casi, True)
        mira('y leer la ficha por cualquiera de esas formas da la misma',
             all(p.ficha(x) is p.ficha(u'Kara')
                 for x in (u'kara', u'KARA', u' Kara ')))
        try:
            p.mete_personaje(Ficha(u'   '))
            mira('un nombre en blanco se rechaza', False, 'entro')
        except ValueError:
            mira('un nombre en blanco se rechaza', True)
        mira('control: un nombre de verdad distinto si entra',
             p.mete_personaje(Ficha(u'Karana')) is not None)
        p.fichas.pop(u'Karana')

        # EL PID EXISTE Y ES SUYO
        mira('cada personaje trae su identificador estable',
             p.pid_de(u'Kara') and p.pid_de(u'Bran')
             and p.pid_de(u'Kara') != p.pid_de(u'Bran'),
             '%r %r' % (p.pid_de(u'Kara'), p.pid_de(u'Bran')))
        pid_antes = p.pid_de(u'Kara')

        # SE LE CUELGAN RELACIONES DE LOS OCHO SITIOS
        p.afinidad.anota(u'Kara', u'Bran', u'le salvo la vida', 20, eje='amistad')
        p.afinidad.anota(u'Bran', u'Kara', u'le debe una', 10, eje='amistad')
        p.mundo.anota(u'Kara entra en la taberna', quien=u'Kara', lugar='taberna')
        p.mundo.escribe('criatura', 'humor', 'sombrio', dueno=u'Kara')
        p.percepcion.esconde(u'Kara', cd=17)
        p.percepcion.recuerda(u'Kara', 'lugar', 'bodega', u'huele a vino')
        p.condiciones.pon(u'Kara', 'Poisoned', fuente=u'la cena')
        p.efectos.pon(u'Kara', clave='fue', modo='sumar', valor=2, origen=u'pocion')
        p.magia.aprende(u'Kara', 'Fireball', nivel_personaje=5)
        p.magia.lanza(u'Kara', 'Fireball')
        p.quien_lo_lleva(u'Kara', u'jugador')
        p.mochila(u'Kara').mete(u'Antorcha', 1, 1.0)

        def foto(nombre):
            """Todo lo que cuelga de un nombre, contado. Es la vara del renombrado."""
            bd = p.mundo.bd
            return {
                'donde': p.mundo.donde(nombre),
                'afinidad': bd.execute(
                    'SELECT COUNT(*) FROM afinidad WHERE de = ? OR a = ?',
                    (nombre, nombre)).fetchone()[0],
                'diario': bd.execute('SELECT COUNT(*) FROM diario WHERE quien = ?',
                                     (nombre,)).fetchone()[0],
                'estado': p.mundo.lee('criatura', 'humor', dueno=nombre),
                'escondido': bd.execute(
                    'SELECT COUNT(*) FROM escondidos WHERE quien = ?',
                    (nombre,)).fetchone()[0],
                'sabido': bd.execute('SELECT COUNT(*) FROM sabido WHERE quien = ?',
                                     (nombre,)).fetchone()[0],
                'personajes': bd.execute(
                    'SELECT COUNT(*) FROM personajes WHERE nombre = ?',
                    (nombre,)).fetchone()[0],
                'condiciones': p.condiciones.de(nombre),
                'efectos': len(p.efectos.de(nombre)),
                'huecos': p.magia.libres(nombre),
                'jugador': p.jugadores.get(nombre),
                'mochila': len(p.mochila(nombre).objetos) if nombre in p.fichas else -1,
                'casilla': (p.espacio.posicion_de(nombre) or {}).get('x'),
                'explorado': bd.execute(
                    'SELECT COUNT(*) FROM explorado WHERE quien = ?',
                    (nombre,)).fetchone()[0],
                'lleva_luz': bd.execute(
                    'SELECT COUNT(*) FROM luces WHERE la_lleva = ?',
                    (nombre,)).fetchone()[0],
            }

        # LA REJILLA TAMBIEN CUELGA DEL NOMBRE, y renombrar tiene que arrastrarla.
        # ESTO VA ANTES DE LA FOTO A PROPOSITO. Puesto despues, el control marcaba en
        # rojo un renombrado correcto: la vara se saca ANTES del cambio y tiene que
        # incluir todo lo que se quiere conservar, o no mide lo nuevo.
        p.espacio.crea_zona('taberna_z', u'La taberna', 12, 8, lugar='taberna')
        p.espacio.pon(u'Kara', 'taberna_z', 3, 3)
        p.espacio.pon_foco('su_antorcha', 'taberna_z', clase=u'antorcha',
                           la_lleva=u'Kara')
        mira('esta colocada en la rejilla',
             p.espacio.posicion_de(u'Kara')['x'] == 3)
        mira('y lleva su antorcha', len(p.espacio.luces_de('taberna_z')) == 1)

        # --- LA NIEBLA DE GUERRA PASA POR LA FICHA
        # `espacio.pon` no conoce las fichas. Si se le llama a pelo, un enano con vision
        # de 60 pies explora lo mismo que un humano a ciegas. `Partida.coloca` es la
        # unica puerta, y esto lo mide.
        p.espacio.crea_zona('sotano_z', u'El sotano', 30, 30,
                            luz_ambiente='oscuridad')
        p.mete_personaje(Ficha(u'Topo', nivel=1, pg_max=9, vision_oscuridad=60),
                         lugar='taberna')
        p.mete_personaje(Ficha(u'Ciego', nivel=1, pg_max=9, vision_oscuridad=0),
                         lugar='taberna')
        p.coloca(u'Topo', 'sotano_z', 5, 5)
        p.coloca(u'Ciego', 'sotano_z', 5, 5)
        topo = len(p.espacio.recuerda(u'Topo', 'sotano_z'))
        ciego = len(p.espacio.recuerda(u'Ciego', 'sotano_z'))
        mira('el que ve en la oscuridad explora a oscuras', topo > 0, '%d' % topo)
        mira('y el que no ve, no explora nada', ciego == 0, '%d' % ciego)
        # CONTROL POSITIVO: si `coloca` no leyera la ficha, los dos numeros serian
        # iguales y las dos lineas de arriba no probarian nada.
        mira('control: la vision de la ficha CAMBIA lo explorado', topo != ciego,
             '%d contra %d' % (topo, ciego))
        n = p.niebla(u'Topo', 'sotano_z')
        mira('la niebla dice los tres estados',
             len(n['ve']) + len(n['recuerda']) + len(n['oculto']) == 900,
             '%d+%d+%d' % (len(n['ve']), len(n['recuerda']), len(n['oculto'])))
        mira('y queda mapa por descubrir', len(n['oculto']) > 0,
             '%d' % len(n['oculto']))
        mira('coloca resuelve el nombre como las demas puertas',
             p.coloca(u'topo', 'sotano_z', 5, 6)[0] == 'sotano_z')

        # Y KARA TIENE NIEBLA EN SU ZONA, que es lo que la foto del renombrado mide.
        p.coloca(u'Kara', 'taberna_z', 3, 3)
        mira('Kara ha explorado la taberna',
             len(p.espacio.recuerda(u'Kara', 'taberna_z')) > 0)

        antes = foto(u'Kara')
        mira('antes de renombrar, Kara tiene relaciones en los ocho sitios',
             antes['donde'] == 'taberna' and antes['afinidad'] == 2
             and antes['diario'] >= 1 and antes['estado'] == 'sombrio'
             and antes['escondido'] == 1 and antes['sabido'] == 1
             and antes['personajes'] == 1 and antes['condiciones']
             and antes['efectos'] == 1 and antes['huecos'],
             '%r' % antes)

        p.renombra(u'Kara', u'Karaluna')
        despues = foto(u'Karaluna')
        # LA VARA ES LA FOTO ENTERA, NO UN CAMPO. Comprobar solo la presencia habria
        # dado verde con la afinidad y lo escondido perdidos.
        mira('al renombrar no se pierde NINGUNA relacion',
             despues == antes, '%r\n         contra %r' % (despues, antes))
        mira('y el identificador estable es el mismo',
             p.pid_de(u'Karaluna') == pid_antes,
             '%r contra %r' % (p.pid_de(u'Karaluna'), pid_antes))
        mira('la ficha sabe su nombre nuevo',
             p.ficha(u'Karaluna').nombre == u'Karaluna')
        mira('y la casilla de la rejilla viaja con ella',
             p.espacio.posicion_de(u'Karaluna')
             and p.espacio.posicion_de(u'Karaluna')['x'] == 3,
             '%r' % p.espacio.posicion_de(u'Karaluna'))
        mira('y la antorcha que lleva sigue siendo suya',
             len(p.espacio.luces_de('taberna_z')) == 1
             and p.espacio.luces_de('taberna_z')[0]['la_lleva'] == u'Karaluna',
             '%r' % p.espacio.luces_de('taberna_z'))
        mira('control: el nombre viejo ya no tiene casilla',
             p.espacio.posicion_de(u'Kara') is None)
        viejo_rastro = foto(u'Kara')
        mira('y no queda rastro del nombre viejo en ninguna tabla',
             viejo_rastro['afinidad'] == 0 and viejo_rastro['diario'] == 0
             and viejo_rastro['escondido'] == 0 and viejo_rastro['sabido'] == 0
             and viejo_rastro['personajes'] == 0
             and viejo_rastro['donde'] is None
             and viejo_rastro['estado'] is None,
             '%r' % viejo_rastro)
        # LA OTRA PUNTA DE LA AFINIDAD TAMBIEN SE MUEVE. Es la que se olvida: `de` y `a`
        # son dos columnas y renombrar solo una deja la pareja rota.
        mira('la afinidad de Bran hacia ella apunta al nombre nuevo',
             p.afinidad.entre(u'Bran', u'Karaluna') == 10,
             '%r' % p.afinidad.entre(u'Bran', u'Karaluna'))

        try:
            p.renombra(u'Karaluna', u'bran')
            mira('renombrar a un nombre que ya existe se rechaza', False, 'paso')
        except ValueError:
            mira('renombrar a un nombre que ya existe se rechaza', True)
        try:
            p.renombra(u'Karaluna', u'  ')
            mira('renombrar a un nombre en blanco se rechaza', False, 'paso')
        except ValueError:
            mira('renombrar a un nombre en blanco se rechaza', True)
        mira('control: renombrar a lo mismo no rompe nada',
             p.renombra(u'Karaluna', u'Karaluna') == u'Karaluna'
             and foto(u'Karaluna') == antes)
        # LA COBERTURA DE LA LISTA, MEDIDA CONTRA EL ESQUEMA DE VERDAD.
        # `DONDE_VA_EL_NOMBRE` es una lista a mano, y una lista a mano envejece: alguien
        # añade una tabla con una columna de personaje, no la mete aqui, y renombrar
        # deja esa relacion apuntando a nadie sin dar ningun error. Este control le
        # pregunta al esquema —no a mi memoria— que columnas guardan un personaje, y
        # falla si alguna no esta cubierta ni declarada como excluida.
        COLUMNAS_DE_PERSONAJE = ('quien', 'de', 'a', 'dueno')
        # las que llevan uno de esos nombres y NO son un personaje, dichas una a una
        NO_SON_PERSONAJES = {
            ('salidas', 'desde'), ('salidas', 'hacia'),
            ('lugares', 'nombre'), ('banderas', 'nombre'), ('cosas', 'nombre'),
            ('objetos', 'nombre'), ('zonas', 'nombre'),
        }
        COLUMNAS_DE_PERSONAJE = COLUMNAS_DE_PERSONAJE + ('la_lleva',)
        cubiertas = set(DONDE_VA_EL_NOMBRE) | set(DONDE_VA_CON_AMBITO)
        bd = p.mundo.bd
        tablas = [f['name'] for f in bd.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
            " AND name NOT LIKE 'sqlite_%'")]
        sin_cubrir = []
        for tabla in tablas:
            for col in bd.execute('PRAGMA table_info(%s)' % tabla):
                par = (tabla, col['name'])
                if col['name'] in COLUMNAS_DE_PERSONAJE and par not in cubiertas \
                        and par not in NO_SON_PERSONAJES:
                    sin_cubrir.append(par)
        # `personajes.nombre` es la clave primaria y va aparte en la lista
        mira('la lista de sitios cubre TODAS las columnas de personaje del esquema',
             not sin_cubrir,
             '%d sin cubrir de %d tablas: %r'
             % (len(sin_cubrir), len(tablas), sin_cubrir[:4]))
        mira('y la cobertura se dice: %d columnas cubiertas en %d tablas'
             % (len(cubiertas), len(tablas)), len(cubiertas) >= 8,
             '%r' % sorted(cubiertas))
        # CONTROL POSITIVO DE ESTE CONTROL: si se quita una de la lista, tiene que
        # saltar. Sin esto, «0 sin cubrir» puede significar «no he mirado».
        # SIEMPRE LA MISMA. Quitaba la primera de un conjunto, que cambia en cada arranque:
        # si caia `luces.la_lleva`, que no se llama como una columna de personaje, el
        # control fallaba sin que nada estuviera roto (155 de 156).
        falsas = set(cubiertas) - {('presencia', 'quien')}
        colados = [(tb, c['name']) for tb in tablas
                   for c in bd.execute('PRAGMA table_info(%s)' % tb)
                   if c['name'] in COLUMNAS_DE_PERSONAJE
                   and (tb, c['name']) not in falsas
                   and (tb, c['name']) not in NO_SON_PERSONAJES]
        mira('control: quitando una de la lista, el detector la ve',
             len(colados) >= 1, '%r' % colados)

    with Partida(ruta) as pr:
        mira('y el nombre nuevo sobrevive al cierre', u'Karaluna' in pr.fichas,
             '%r' % sorted(pr.fichas))
        mira('con su identificador', pr.pid_de(u'Karaluna') == pid_antes,
             '%r' % pr.pid_de(u'Karaluna'))

    # --- Y UNA PARTIDA DE ANTES DE QUE HUBIERA CONDICIONES SE PONE AL DIA SOLA
    # `CREATE TABLE IF NOT EXISTS` no anade columnas: sin la migracion, abrir una
    # partida vieja revienta al leer `condiciones`, y no al abrirla, sino despues.
    if os.path.exists(ruta):
        os.remove(ruta)
    vieja = sqlite3.connect(ruta)
    vieja.executescript(
        "CREATE TABLE personajes (nombre TEXT PRIMARY KEY, ficha TEXT NOT NULL,"
        " inventario TEXT NOT NULL DEFAULT '{}', jugador TEXT NOT NULL DEFAULT '',"
        " guardado REAL NOT NULL);")
    vieja.execute("INSERT INTO personajes VALUES (?, ?, '{}', '', 0)",
                  (u'Antigua', json.dumps(Ficha(u'Antigua', pg_max=9, pg=9).a_dict())))
    vieja.commit()
    vieja.close()
    with Partida(ruta) as pv:
        mira('una partida sin la columna de condiciones abre igual',
             u'Antigua' in pv.fichas, '%r' % sorted(pv.fichas))
        columnas = [f['name'] for f in
                    pv.mundo.bd.execute('PRAGMA table_info(personajes)')]
        mira('y las tres columnas nuevas aparecen',
             all(c in columnas for c in ('condiciones', 'magia', 'efectos')),
             '%r' % columnas)
        pv.condiciones.pon(u'Antigua', 'Blinded')
    with Partida(ruta) as pv2:
        mira('y ya guarda condiciones', pv2.condiciones.tiene(u'Antigua', 'Blinded'))

    # --- LO QUE FALLABA Y SE ENCONTRO JUGANDO. Fijo aqui.
    with Partida(':memory:', semilla=5) as pn:
        mal_ca, mal_vel, mal_dano, sin_ataques = [], [], [], []
        for n, c in catalogo_criaturas().items():
            cb, _ = pn.enemigo(n)
            if cb.ca() != c['ca']:
                mal_ca.append((n, cb.ca(), c['ca']))
            if cb.ficha.velocidad != (c.get('velocidad') or 30):
                mal_vel.append((n, cb.ficha.velocidad, c.get('velocidad')))
            for a in cb.ataques:
                if _media_de_dados(a['dano']) is None and not a['dano'].isdigit():
                    mal_dano.append((n, a['dano']))
            if not cb.ataques and any(a['ataque'] and a['dano'] for a in c['acciones']
                                      if a['seccion'] == 'acciones'):
                sin_ataques.append(n)
        mira('las 336 criaturas pelean con la defensa de su ficha', not mal_ca,
             '%d mal: %r' % (len(mal_ca), mal_ca[:3]))
        mira('y con su velocidad', not mal_vel, '%d mal: %r' % (len(mal_vel), mal_vel[:3]))
        mira('y con un dano que se puede tirar', not mal_dano, '%r' % mal_dano[:4])
        mira('y ninguna que tenga ataques se queda sin ellos', not sin_ataques,
             '%r' % sin_ataques[:4])
        cab, _ = pn.enemigo('Knight')
        mira('el caballero para 18 y pega con el mandoble, +5 y dos veces',
             cab.ca() == 18 and cab.bono_ataque == 5 and cab.dano == '4d6+6',
             '%r %r %r' % (cab.ca(), cab.bono_ataque, cab.dano))
        esq, _ = pn.enemigo('Skeleton')
        mira('al esqueleto la maza le hace el doble y el veneno nada',
             esq.debil == {'Bludgeoning'} and esq.inmune == {'Poison'},
             '%r %r' % (esq.debil, esq.inmune))

        pn.mete_personaje(Ficha(u'Vera', nivel=3, caracteristicas={'fue': 8, 'des': 17}))
        for cosa in ('Dagger', 'Light Crossbow', 'Greatsword'):
            pn.mochila('vera').mete(cosa)
        pn.equipa(u'Vera', 'Light Crossbow', u'mano principal')
        ar = dict((a['id'], a) for a in pn.ataques_de_heroe('Vera'))
        mira('la mochila tambien se encuentra en minusculas', len(ar) == 3, '%r' % list(ar))
        mira('lo que lleva en la mano va primero',
             pn.ataques_de_heroe('Vera')[0]['id'] == 'Light Crossbow')
        mira('la ballesta usa la Destreza: +5 y 1d8+3, a 16 y a 64 casillas',
             (ar['Light Crossbow']['bono'], ar['Light Crossbow']['dano'],
              ar['Light Crossbow']['alcance']) == (5, '1d8+3', [16, 64]),
             '%r' % ar['Light Crossbow'])
        mira('la daga es sutil y tambien', ar['Dagger']['bono'] == 5 and ar['Dagger']['sutil'])
        mira('el mandoble usa la Fuerza y le sale mal',
             ar['Greatsword']['bono'] == 1 and ar['Greatsword']['dano'] == '2d6-1',
             '%r' % ar['Greatsword'])
        co = pn.combate([u'Vera'], [esq])
        mira('y pelea con su arma, no con una puesta a mano',
             co.por_nombre[u'Vera'].bono_ataque == 5 and co.por_nombre[u'Vera'].dano == '1d8+3')

    if os.path.exists(ruta):
        os.remove(ruta)
    with Partida(ruta) as pc:
        pc.mete_personaje(Ficha(u'Elia', nivel=3))
        pc.magia.aprende(u'Elia', 'Bless', nivel_personaje=3)
        pc.magia.lanza(u'Elia', 'Bless')
    with Partida(ruta) as pc:
        mira('la concentracion sobrevive a cerrar y abrir',
             (pc.magia.concentra_en(u'Elia') or {}).get('conjuro') == 'Bless',
             '%r' % pc.magia.concentra_en(u'Elia'))

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (1 == 2))

    if os.path.exists(ruta):
        os.remove(ruta)
    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--demo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--demo':
        import tempfile
        ruta = os.path.join(tempfile.gettempdir(), 'rol_demo_partida.sqlite3')
        if os.path.exists(ruta):
            os.remove(ruta)
        semilla = int(argv[2]) if len(argv) > 2 else 7
        with Partida(ruta, semilla=semilla) as p:
            guion_corto(p, contar=lambda s: print(s))
        os.remove(ruta)
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python partida.py --demo [semilla]\n    python partida.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
