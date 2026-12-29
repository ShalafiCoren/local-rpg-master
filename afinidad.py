# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            que se llevan entre ellos, y por que
  EJES              amistad y romance, separados
  ETIQUETAS         los cortes: de un numero sale una palabra
  TOPE              la afinidad se queda entre -100 y +100
  etiqueta()        la palabra que le toca a un numero
  Afinidad          la tabla de motivos. Se guarda en el mismo fichero del mundo
  prueba_todo()     los controles
  main()            linea de ordenes

---

La afinidad entre personajes.

**UN NUMERO POR PAREJA ORDENADA, QUE ES SUMA DE MOTIVOS CON FECHA.** No es un numero
suelto que alguien sube y baja: es la suma de razones con nombre, y cada una caduca sola.
Copiado de dos juegos grandes donde lleva anos funcionando.

Cuatro decisiones y por que cada una:

1. **Va en una direccion.** A puede querer a B sin que B quiera a A. Es lo que permite el
   malentendido, que es donde esta el drama. Un solo numero por pareja lo hace imposible.
2. **Se puede explicar.** `por_que()` devuelve la lista de motivos vivos. Se puede
   ensenar en pantalla por que alguien te odia, igual que el desplegable de Crusader
   Kings. Un numero sin motivos no se puede discutir ni corregir.
3. **Caduca solo.** Cada motivo se apaga poco a poco hasta su fecha. No hace falta un
   proceso de olvido aparte ni que nadie se acuerde de limpiar.
4. **Cuesta cero tokens y no se alucina.** El modelo lee una linea —`Ana: +45, amiga, te
   debe un favor`— y escribe motivos nuevos. La cuenta la lleva el codigo.

**Y EL TOPE POR MOTIVO, QUE ES LO QUE EVITA LA PATOLOGIA.** Si insultar resta 8 y no hay
tope, cien insultos llegan a -100 y el personaje te odia para siempre por una tonteria
repetida. Con tope 3, el cuarto insulto empuja fuera al primero. Esto sale de RimWorld,
que lo llama limite de pila.

**LOS DOS EJES ESTAN DESDE EL PRINCIPIO.** Amistad y romance van por separado, como en
los Sims. Con un solo numero, un amigo muy cercano y una pareja se leen igual. Si al
final se decide usar uno solo, sobra codigo; si se decide al reves, no hay que rehacerlo.

    python afinidad.py --ejemplo    dos personajes y su historia
    python afinidad.py --prueba     pasa los controles
"""

import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
from mundo import Mundo                                               # noqa: E402

EJES = ('amistad', 'romance')
TOPE = 100
DIA = 86400.0

# los cortes salen de Crusader Kings, que los tiene probados en un juego grande
ETIQUETAS = [
    (80, u'devocion'),
    (45, u'amistad'),
    (15, u'simpatia'),
    (-15, u'indiferencia'),
    (-45, u'recelo'),
    (-80, u'enemistad'),
    (-1000, u'odio'),
]

# el eje del romance necesita sus propias palabras: un +40 no es «simpatia»
ETIQUETAS_ROMANCE = [
    (80, u'amor'),
    (45, u'enamoramiento'),
    (15, u'atraccion'),
    (-15, u'nada'),
    (-45, u'rechazo'),
    (-1000, u'repulsion'),
]

ESQUEMA = """
CREATE TABLE IF NOT EXISTS afinidad (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  de        TEXT NOT NULL,
  a         TEXT NOT NULL,
  eje       TEXT NOT NULL DEFAULT 'amistad',
  motivo    TEXT NOT NULL,
  valor     REAL NOT NULL,
  nace      REAL NOT NULL,
  caduca    REAL,
  grupo     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS afinidad_pareja ON afinidad(de, a, eje);
-- `limpia_caducados` recorria la tabla entera; con 50 personajes son
-- 2.450 parejas por eje y se nota.
CREATE INDEX IF NOT EXISTS afinidad_caduca ON afinidad(caduca);
"""


def etiqueta(valor, eje='amistad'):
    """De un numero sale una palabra. La primera que le cuadra, de arriba abajo.

    CADA EJE TIENE SUS PALABRAS. Con una sola escala, un +40 de romance salia como
    «simpatia», que no dice lo que esta pasando. La palabra es lo que lee el modelo y lo
    que se ensena en pantalla: si no nombra la relacion, no sirve.
    """
    tabla = ETIQUETAS_ROMANCE if eje == 'romance' else ETIQUETAS
    for corte, nombre in tabla:
        if valor >= corte:
            return nombre
    return tabla[-1][1]


class Afinidad(object):
    """La tabla de motivos. Vive en el mismo fichero SQLite que el mundo."""

    def __init__(self, mundo):
        self.mundo = mundo
        self.bd = mundo.bd
        self.bd.executescript(ESQUEMA)
        self.bd.commit()

    # ---------------------------------------------------------------- escribir
    def anota(self, de, a, motivo, valor, dias=None, eje='amistad', grupo='',
              tope_pila=3, ahora=None):
        """Apunta un motivo. `dias` None significa que no caduca.

        `grupo` sirve para el tope de pila: los motivos del mismo grupo entre las mismas
        dos personas no pueden ser mas de `tope_pila`; al pasarse, se va el mas viejo. Si
        no se dice grupo, se usa el propio motivo.
        """
        if eje not in EJES:
            raise ValueError('eje desconocido: %r. Los que hay: %s'
                             % (eje, ', '.join(EJES)))
        if de == a:
            raise ValueError('la afinidad es entre dos, no de alguien consigo mismo')
        if not motivo:
            raise ValueError('un motivo necesita nombre: es lo que se ensena en pantalla')
        t = time.time() if ahora is None else float(ahora)
        grupo = grupo or motivo
        caduca = None if dias is None else t + float(dias) * DIA
        self.bd.execute('INSERT INTO afinidad (de, a, eje, motivo, valor, nace, caduca,'
                        ' grupo) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                        (de, a, eje, motivo, float(valor), t, caduca, grupo))
        # TOPE DE PILA: el cuarto insulto empuja fuera al primero
        if tope_pila:
            sobran = self.bd.execute(
                'SELECT id FROM afinidad WHERE de = ? AND a = ? AND eje = ?'
                ' AND grupo = ? ORDER BY nace DESC LIMIT -1 OFFSET ?',
                (de, a, eje, grupo, int(tope_pila))).fetchall()
            for f in sobran:
                self.bd.execute('DELETE FROM afinidad WHERE id = ?', (f['id'],))
        self.bd.commit()

    def mutuo(self, uno, otro, motivo, valor, **k):
        """Apunta el mismo motivo en las dos direcciones. Para lo que viven los dos."""
        self.anota(uno, otro, motivo, valor, **k)
        self.anota(otro, uno, motivo, valor, **k)

    def olvida(self, de, a, eje=None):
        """Borra los motivos entre dos. Para empezar de cero a proposito."""
        q = 'DELETE FROM afinidad WHERE de = ? AND a = ?'
        args = [de, a]
        if eje:
            q += ' AND eje = ?'
            args.append(eje)
        self.bd.execute(q, args)
        self.bd.commit()

    def limpia_caducados(self, ahora=None):
        """Quita de la tabla los que ya no pesan. Devuelve cuantos se fueron.

        No hace falta llamarlo: `entre()` ya los descuenta. Sirve para que la tabla no
        crezca sin parar en una partida larga.
        """
        t = time.time() if ahora is None else float(ahora)
        cur = self.bd.execute('DELETE FROM afinidad WHERE caduca IS NOT NULL'
                              ' AND caduca <= ?', (t,))
        self.bd.commit()
        return cur.rowcount

    # ---------------------------------------------------------------- leer
    def _vivos(self, de, a, eje, ahora):
        """Los motivos que aun pesan, con su valor ya rebajado por el tiempo.

        EL VALOR BAJA EN LINEA RECTA HASTA SU FECHA. Un motivo de -25 a cuarenta dias
        pesa -25 el primer dia y -12,5 el veinte. Asi el rencor se va solo y no hace
        falta que nadie lo borre.
        """
        salida = []
        for f in self.bd.execute(
                'SELECT * FROM afinidad WHERE de = ? AND a = ? AND eje = ?'
                ' ORDER BY nace', (de, a, eje)):
            if f['caduca'] is None:
                salida.append({'motivo': f['motivo'], 'valor': f['valor'],
                               'nace': f['nace'], 'caduca': None, 'queda': 1.0})
                continue
            if f['caduca'] <= ahora:
                continue
            largo = f['caduca'] - f['nace']
            queda = 1.0 if largo <= 0 else max(0.0, (f['caduca'] - ahora) / largo)
            salida.append({'motivo': f['motivo'], 'valor': round(f['valor'] * queda, 2),
                           'nace': f['nace'], 'caduca': f['caduca'],
                           'queda': round(queda, 3)})
        return salida

    def entre(self, de, a, eje='amistad', ahora=None):
        """Lo que `de` siente por `a`. Un entero entre -100 y +100."""
        if eje not in EJES:
            raise ValueError('eje desconocido: %r' % eje)
        t = time.time() if ahora is None else float(ahora)
        total = sum(m['valor'] for m in self._vivos(de, a, eje, t))
        return int(round(max(-TOPE, min(TOPE, total))))

    def por_que(self, de, a, eje='amistad', ahora=None):
        """Los motivos vivos, del que mas pesa al que menos. Esto es lo que se ensena."""
        t = time.time() if ahora is None else float(ahora)
        vivos = self._vivos(de, a, eje, t)
        return sorted(vivos, key=lambda m: -abs(m['valor']))

    def como_se_llevan(self, de, a, eje='amistad', ahora=None):
        v = self.entre(de, a, eje, ahora)
        return {'de': de, 'a': a, 'eje': eje, 'valor': v, 'etiqueta': etiqueta(v, eje),
                'motivos': self.por_que(de, a, eje, ahora)}

    def linea_para_el_modelo(self, de, a, eje='amistad', ahora=None, cuantos=2):
        """Una linea corta para meter en el prompt. Nada de numeros sueltos sin contexto.

        Sale asi: `Ana: +45, amistad (te curo la herida, te mintio una vez)`.
        """
        c = self.como_se_llevan(de, a, eje, ahora)
        motivos = u', '.join(m['motivo'] for m in c['motivos'][:cuantos])
        if motivos:
            return u'%s: %+d, %s (%s)' % (a, c['valor'], c['etiqueta'], motivos)
        return u'%s: %+d, %s' % (a, c['valor'], c['etiqueta'])

    def con_quien(self, de, eje='amistad', ahora=None):
        """Todos los que le importan a alguien, ordenados de mejor a peor."""
        otros = set(f['a'] for f in self.bd.execute(
            'SELECT DISTINCT a FROM afinidad WHERE de = ? AND eje = ?', (de, eje)))
        filas = [self.como_se_llevan(de, o, eje, ahora) for o in otros]
        return sorted(filas, key=lambda c: -c['valor'])

    def rasgos(self, uno, otro, iguales=0, opuestos=0, eje='amistad', ahora=None):
        """Los rasgos de personalidad: los iguales suman y los opuestos restan.

        Van sin caducidad y en las dos direcciones, porque el caracter no se olvida.
        Cinco por rasgo igual y menos cinco por opuesto, que son los valores de Crusader
        Kings.
        """
        valor = 5 * int(iguales) - 5 * int(opuestos)
        if not valor:
            return 0
        self.mutuo(uno, otro, u'caracter parecido' if valor > 0 else u'caracter opuesto',
                   valor, dias=None, eje=eje, grupo='caracter', tope_pila=1, ahora=ahora)
        return valor


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira
    import tempfile
    ruta = os.path.join(tempfile.gettempdir(), 'rol_prueba_afinidad.sqlite3')
    if os.path.exists(ruta):
        os.remove(ruta)
    t0 = 1000000.0          # un instante fijo, para poder viajar en el tiempo

    with Mundo(ruta) as m:
        af = Afinidad(m)

        # --- lo basico
        mira('dos desconocidos estan a cero', af.entre(u'Ana', u'Beto') == 0)
        mira('y su etiqueta es la neutra', etiqueta(0) == u'indiferencia')
        af.anota(u'Ana', u'Beto', u'me curo la herida', 30, dias=None, ahora=t0)
        mira('un motivo suma', af.entre(u'Ana', u'Beto', ahora=t0) == 30)

        # --- VA EN UNA DIRECCION
        mira('Beto no siente lo mismo', af.entre(u'Beto', u'Ana', ahora=t0) == 0)
        af.anota(u'Beto', u'Ana', u'me debe dinero', -20, dias=None, ahora=t0)
        mira('cada direccion lleva su cuenta',
             af.entre(u'Ana', u'Beto', ahora=t0) == 30
             and af.entre(u'Beto', u'Ana', ahora=t0) == -20)

        # --- SE PUEDE EXPLICAR
        por = af.por_que(u'Ana', u'Beto', ahora=t0)
        mira('se puede ensenar por que', len(por) == 1
             and por[0]['motivo'] == u'me curo la herida', '%r' % por)
        af.anota(u'Ana', u'Beto', u'me grito delante de todos', -12, dias=None, ahora=t0)
        por = af.por_que(u'Ana', u'Beto', ahora=t0)
        mira('los motivos salen del que mas pesa al que menos',
             [p['valor'] for p in por] == [30, -12], '%r' % por)
        mira('y la suma es la que se ve', af.entre(u'Ana', u'Beto', ahora=t0) == 18)

        # --- CADUCA SOLO, Y EN LINEA RECTA
        af.olvida(u'Ana', u'Beto')
        af.anota(u'Ana', u'Beto', u'me presto la capa', 20, dias=10, ahora=t0)
        mira('recien puesto pesa entero', af.entre(u'Ana', u'Beto', ahora=t0) == 20)
        mira('a la mitad del plazo pesa la mitad',
             af.entre(u'Ana', u'Beto', ahora=t0 + 5 * DIA) == 10,
             '%r' % af.entre(u'Ana', u'Beto', ahora=t0 + 5 * DIA))
        mira('al 80 por ciento del plazo queda el 20',
             af.entre(u'Ana', u'Beto', ahora=t0 + 8 * DIA) == 4)
        mira('pasado el plazo ya no pesa',
             af.entre(u'Ana', u'Beto', ahora=t0 + 11 * DIA) == 0)
        mira('y desaparece de los motivos',
             af.por_que(u'Ana', u'Beto', ahora=t0 + 11 * DIA) == [])
        mira('sin plazo no se gasta',
             af.entre(u'Beto', u'Ana', ahora=t0 + 3650 * DIA) == -20)

        # --- EL TOPE DE PILA
        af.olvida(u'Ana', u'Beto')
        for i in range(10):
            af.anota(u'Ana', u'Beto', u'me insulto', -8, dias=None, grupo='insulto',
                     ahora=t0 + i)
        mira('diez insultos guardan solo tres',
             len(af.por_que(u'Ana', u'Beto', ahora=t0 + 20)) == 3,
             '%r' % af.por_que(u'Ana', u'Beto', ahora=t0 + 20))
        mira('asi que no baja de -24, y no de -80',
             af.entre(u'Ana', u'Beto', ahora=t0 + 20) == -24,
             '%r' % af.entre(u'Ana', u'Beto', ahora=t0 + 20))
        # y el tope se puede subir cuando el motivo si debe acumular
        af.olvida(u'Ana', u'Beto')
        for i in range(6):
            af.anota(u'Ana', u'Beto', u'me salvo la vida', 15, dias=None,
                     grupo='salvar', tope_pila=6, ahora=t0 + i)
        mira('con tope 6 se guardan los seis',
             len(af.por_que(u'Ana', u'Beto', ahora=t0 + 20)) == 6)

        # --- EL TOPE DE -100 A +100
        af.olvida(u'Ana', u'Beto')
        for i in range(20):
            af.anota(u'Ana', u'Beto', u'motivo %d' % i, 30, dias=None,
                     grupo='g%d' % i, ahora=t0 + i)
        mira('no se pasa de +100', af.entre(u'Ana', u'Beto', ahora=t0 + 30) == 100)
        af.olvida(u'Ana', u'Beto')
        for i in range(20):
            af.anota(u'Ana', u'Beto', u'motivo %d' % i, -30, dias=None,
                     grupo='g%d' % i, ahora=t0 + i)
        mira('ni baja de -100', af.entre(u'Ana', u'Beto', ahora=t0 + 30) == -100)

        # --- LAS ETIQUETAS
        mira('+90 es devocion', etiqueta(90) == u'devocion')
        mira('+50 es amistad', etiqueta(50) == u'amistad')
        mira('+20 es simpatia', etiqueta(20) == u'simpatia')
        mira('0 es indiferencia', etiqueta(0) == u'indiferencia')
        mira('-30 es recelo', etiqueta(-30) == u'recelo')
        mira('-90 es odio', etiqueta(-90) == u'odio')
        mira('los cortes no dejan huecos',
             all(etiqueta(v) for v in range(-100, 101)))
        # CADA EJE CON SUS PALABRAS
        # los cortes son 80 / 45 / 15 / -15 / -45: un +40 cae en atraccion, no en
        # enamoramiento.
        mira('+40 de romance es atraccion', etiqueta(40, 'romance') == u'atraccion',
             '%r' % etiqueta(40, 'romance'))
        mira('+50 de romance ya es enamoramiento',
             etiqueta(50, 'romance') == u'enamoramiento')
        mira('+90 de romance es amor', etiqueta(90, 'romance') == u'amor')
        mira('-30 de romance es rechazo', etiqueta(-30, 'romance') == u'rechazo')
        mira('-50 de romance es repulsion', etiqueta(-50, 'romance') == u'repulsion',
             '%r' % etiqueta(-50, 'romance'))
        mira('el romance no usa las palabras de la amistad',
             etiqueta(40, 'romance') != etiqueta(40))
        mira('el romance tampoco deja huecos',
             all(etiqueta(v, 'romance') for v in range(-100, 101)))

        # --- LOS DOS EJES SON INDEPENDIENTES
        af.olvida(u'Ana', u'Beto')
        af.anota(u'Ana', u'Beto', u'buen companero', 40, dias=None, ahora=t0)
        af.anota(u'Ana', u'Beto', u'me beso', 60, dias=None, eje='romance', ahora=t0)
        mira('la amistad va por su lado', af.entre(u'Ana', u'Beto', ahora=t0) == 40)
        mira('y el romance por el suyo',
             af.entre(u'Ana', u'Beto', 'romance', ahora=t0) == 60)
        mira('los motivos no se mezclan',
             len(af.por_que(u'Ana', u'Beto', 'romance', ahora=t0)) == 1)
        try:
            af.anota(u'Ana', u'Beto', u'x', 1, eje='envidia')
            mira('un eje inventado se rechaza', False, 'no levanto error')
        except ValueError:
            mira('un eje inventado se rechaza', True)

        # --- lo que tiene que fallar
        for mal, que in (
                (lambda: af.anota(u'Ana', u'Ana', u'me caigo bien', 10), 'consigo mismo'),
                (lambda: af.anota(u'Ana', u'Beto', u'', 10), 'un motivo sin nombre'),
                (lambda: af.entre(u'Ana', u'Beto', 'galaxia'), 'leer un eje inventado')):
            try:
                mal()
                mira('rechaza %s' % que, False, 'no levanto error')
            except ValueError:
                mira('rechaza %s' % que, True)

        # --- mutuo y rasgos
        af.olvida(u'Ana', u'Beto')
        af.olvida(u'Beto', u'Ana')
        af.mutuo(u'Ana', u'Beto', u'sobrevivimos juntos', 25, dias=None, ahora=t0)
        mira('lo mutuo va en las dos direcciones',
             af.entre(u'Ana', u'Beto', ahora=t0) == 25
             and af.entre(u'Beto', u'Ana', ahora=t0) == 25)
        af.rasgos(u'Ana', u'Beto', iguales=3, opuestos=1, ahora=t0)
        mira('tres rasgos iguales y uno opuesto suman 10',
             af.entre(u'Ana', u'Beto', ahora=t0) == 35,
             '%r' % af.entre(u'Ana', u'Beto', ahora=t0))
        mira('y tambien en la otra direccion',
             af.entre(u'Beto', u'Ana', ahora=t0) == 35)
        af.rasgos(u'Ana', u'Beto', iguales=0, opuestos=4, ahora=t0 + 1)
        mira('el caracter no se acumula: se sustituye',
             af.entre(u'Ana', u'Beto', ahora=t0 + 2) == 5,
             '%r' % af.por_que(u'Ana', u'Beto', ahora=t0 + 2))

        # --- la linea para el modelo
        af.olvida(u'Ana', u'Beto')
        af.anota(u'Ana', u'Beto', u'me curo la herida', 40, dias=None, ahora=t0)
        af.anota(u'Ana', u'Beto', u'me mintio una vez', -10, dias=None, ahora=t0)
        linea = af.linea_para_el_modelo(u'Ana', u'Beto', ahora=t0)
        mira('la linea lleva el nombre, el numero y la palabra',
             u'Beto' in linea and u'+30' in linea and u'simpatia' in linea, linea)
        mira('y lleva los motivos, que es lo que el modelo entiende',
             u'me curo la herida' in linea, linea)
        mira('no es un numero suelto sin contexto', u'(' in linea, linea)

        # --- con quien, ordenado
        af.anota(u'Ana', u'Carla', u'me robo', -50, dias=None, ahora=t0)
        af.anota(u'Ana', u'Dario', u'me salvo', 70, dias=None, ahora=t0)
        lista = af.con_quien(u'Ana', ahora=t0)
        mira('salen los tres', len(lista) == 3, '%r' % [c['a'] for c in lista])
        mira('de mejor a peor', [c['a'] for c in lista] == [u'Dario', u'Beto', u'Carla'],
             '%r' % [(c['a'], c['valor']) for c in lista])

        # --- limpiar caducados no cambia las cuentas
        af.anota(u'Ana', u'Beto', u'algo viejo', 50, dias=1, ahora=t0 - 10 * DIA)
        antes = af.entre(u'Ana', u'Beto', ahora=t0)
        fuera = af.limpia_caducados(ahora=t0)
        mira('se van los caducados', fuera >= 1, '%r' % fuera)
        mira('y la cuenta no cambia', af.entre(u'Ana', u'Beto', ahora=t0) == antes)

    # --- SOBREVIVE AL CIERRE
    with Mundo(ruta) as m2:
        af2 = Afinidad(m2)
        mira('la afinidad sigue ahi al reabrir',
             af2.entre(u'Ana', u'Dario', ahora=t0) == 70,
             '%r' % af2.entre(u'Ana', u'Dario', ahora=t0))

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (etiqueta(0) == u'devocion'))

    os.remove(ruta)
    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        import tempfile
        ruta = os.path.join(tempfile.gettempdir(), 'rol_ejemplo_afinidad.sqlite3')
        if os.path.exists(ruta):
            os.remove(ruta)
        t0 = time.time()
        with Mundo(ruta) as m:
            af = Afinidad(m)
            print(u'Dia 0: se conocen.')
            af.rasgos(u'Laura', u'Tomás', iguales=2, opuestos=0, ahora=t0)
            print(u'  ' + af.linea_para_el_modelo(u'Laura', u'Tomás', ahora=t0))
            print(u'\nDia 1: Tomás le cura una herida.')
            af.anota(u'Laura', u'Tomás', u'me curo la herida', 35, dias=60,
                     ahora=t0 + DIA)
            print(u'  ' + af.linea_para_el_modelo(u'Laura', u'Tomás', ahora=t0 + DIA))
            print(u'\nDia 2: discuten delante de todos. Ella se lo toma peor.')
            af.anota(u'Laura', u'Tomás', u'me grito delante de todos', -25, dias=40,
                     ahora=t0 + 2 * DIA)
            af.anota(u'Tomás', u'Laura', u'discutimos', -10, dias=40, ahora=t0 + 2 * DIA)
            for uno, otro in ((u'Laura', u'Tomás'), (u'Tomás', u'Laura')):
                print(u'  ' + af.linea_para_el_modelo(uno, otro, ahora=t0 + 2 * DIA))
            print(u'\nDia 30: el tiempo pasa y el enfado se gasta.')
            for uno, otro in ((u'Laura', u'Tomás'), (u'Tomás', u'Laura')):
                print(u'  ' + af.linea_para_el_modelo(uno, otro, ahora=t0 + 30 * DIA))
            print(u'\nPor que Laura lo ve asi, el dia 30:')
            for mo in af.por_que(u'Laura', u'Tomás', ahora=t0 + 30 * DIA):
                print(u'  %+7.2f  %s' % (mo['valor'], mo['motivo']))
            print(u'\nDia 45: se besan.')
            af.anota(u'Laura', u'Tomás', u'nos besamos', 40, dias=None, eje='romance',
                     ahora=t0 + 45 * DIA)
            print(u'  amistad: ' + af.linea_para_el_modelo(u'Laura', u'Tomás',
                                                           ahora=t0 + 45 * DIA))
            print(u'  romance: ' + af.linea_para_el_modelo(u'Laura', u'Tomás',
                                                           'romance',
                                                           ahora=t0 + 45 * DIA))
        os.remove(ruta)
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python afinidad.py --ejemplo\n    python afinidad.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
