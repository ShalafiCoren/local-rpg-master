# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            los efectos activos: lo que cambia un numero de la ficha y caduca
  MODOS             los cinco, con el orden en que se aplican y por que
  CLAVES_BASE       lo que se guarda en la ficha y por tanto arrastra a lo demas
  CLAVES_DERIVADAS  lo que la ficha calcula, donde el efecto es un anadido encima
  clave_valida()    si una clave existe de verdad
  Efectos           quien tiene que efecto, con su origen y su duracion
      .pon .quita .quita_de_origen .de .origenes
      .pasa_ronda .descanso_largo
      .a_dict .de_dict
  valor_con()       aplica los efectos de una clave sobre un valor base
  ficha_con()       una COPIA de la ficha con los efectos de base puestos
  resumen_con()     el resumen de la ficha con los efectos derivados encima
  condiciones_de()  las condiciones que conceden los efectos activos
  para_el_master()  una linea por efecto
  prueba_todo()     los controles
  ejemplo()         una escena para verlo funcionando
  main()
  main()             La linea de ordenes. Reconoce `--prueba`, `--ejemplo`.
---

Los efectos activos.

**ESTO NO SALE DEL SRD: ES EL MODELO DE FOUNDRY, Y SE DICE.** El documento no define
«efecto activo»; describe cada conjuro y cada condicion por separado. Foundry VTT
resolvio el problema con una tabla de cambios, cada uno con su **modo**, y eso es lo que
se copia aqui. Los modos son suyos; los numeros que se meten en ellos salen del SRD.

**PARA QUE SIRVE, con el numero delante.** Sin esto, cada condicion nueva y cada conjuro
con duracion pide una columna en la ficha: «bendecido», «envenenado», «+1 a la espada»,
«sobrecargado». Con esto son filas de una tabla. Es la diferencia entre anadir una fila y
tocar el esquema.

**Y LA DECISION QUE EVITA EL FALLO MAS REPETIDO: UN EFECTO NO ESCRIBE EN LA FICHA.**
Devuelve una vista. Si el efecto escribiera el valor, la ficha y la tabla de efectos
serian dos verdades sobre lo mismo, y quitar el efecto obligaria a deshacer la cuenta
—y a acertar—. Es el mismo fallo de la armadura (ficha y mochila) y de la inconsciencia
(puntos de vida y condicion). Aqui la ficha guarda lo que se decide y el efecto se aplica
al leer.

**CLAVES DE BASE Y CLAVES DERIVADAS, que no es lo mismo.** Subir la Fuerza con un efecto
tiene que subir tambien la capacidad de carga, porque la ficha la calcula de la Fuerza.
Un +2 a la clase de armadura, en cambio, va **encima** de lo que la ficha calcula. Por
eso hay dos listas y se validan las dos: una clave que no exista levanta error en vez de
no hacer nada en silencio.

LOS NOMBRES REPETIDOS SON A PROPOSITO. `a_dict`, `de_dict`, `pon`, `quita`, `de`,
`pasa_ronda`, `descanso_largo`, `para_el_master` y `ejemplo` se llaman igual en
`condiciones`, `magia` y aqui. No es un descuido: es **la misma interfaz**, para que la
partida los guarde, los cargue y los pase de ronda con el mismo codigo, y para que quien
lea uno sepa leer los otros. Lo que si seria un fallo es que dos se llamaran igual y
significaran cosas distintas.

    python efectos.py --prueba
    python efectos.py --ejemplo
"""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
from condiciones import nombres as nombres_de_condicion               # noqa: E402
from ficha import CARACTERISTICAS, Ficha, HABILIDADES                 # noqa: E402

# LOS CINCO MODOS SON LOS DE FOUNDRY. El sexto suyo, «Custom», es codigo del sistema y
# aqui no tiene sentido: si hace falta logica, se escribe una regla, no un efecto.
#
# EL ORDEN LO ELIJO YO Y LO DIGO. Foundry documenta los modos pero el informe no trajo
# su orden, asi que esto es una decision mia, no un dato del documento:
#
#   1. multiplicar   escala lo que habia
#   2. sumar         los bonos planos se suman sobre lo escalado
#   3. bajar         un techo: solo baja si el valor pasa de ahi
#   4. subir         un suelo: solo sube si el valor no llega
#   5. sustituir     manda sobre todo lo demas, por definicion
#
# El motivo del orden: «subir» y «bajar» son suelos y techos, asi que tienen que ir
# DESPUES de la aritmetica o no acotan nada; y «sustituir» va el ultimo porque si no,
# cualquier suma posterior lo desharia.
MODOS = ('multiplicar', 'sumar', 'bajar', 'subir', 'sustituir')

CLAVES_BASE = tuple([c for c, _ in CARACTERISTICAS]
                    + ['nivel', 'velocidad', 'pg_max', 'vision_oscuridad'])
CLAVES_DERIVADAS = tuple(['ca', 'iniciativa', 'percepcion_pasiva', 'competencia',
                          'capacidad', 'arrastre']
                         + ['habilidad.%s' % h for h, _ in HABILIDADES]
                         + ['salvacion.%s' % c for c, _ in CARACTERISTICAS])


def clave_valida(clave):
    """Comprueba que la clave existe. Levanta si no.

    NO DEVUELVE FALSO: levanta. Un efecto sobre una clave que no existe no hace nada y
    no da ningun error, asi que el que lo escribio cree que su pocion funciona. Ese es
    el fallo mudo que esta funcion existe para evitar.
    """
    if clave not in CLAVES_BASE and clave not in CLAVES_DERIVADAS:
        raise ValueError('no existe la clave %r. Las de base: %s. Las derivadas: %s'
                         % (clave, ', '.join(CLAVES_BASE),
                            ', '.join(CLAVES_DERIVADAS)))
    return clave


class Efectos(object):
    """Quien tiene que efecto. Vive en memoria; la partida lo guarda con la ficha."""

    def __init__(self):
        self.puestos = {}        # quien -> [efecto]
        self._siguiente = 1

    def pon(self, quien, clave=None, modo='sumar', valor=0, origen='', rondas=None,
            condicion=None):
        """Pone un efecto. Devuelve su ficha, con el identificador.

        Un efecto cambia **una** clave, o concede **una** condicion, o las dos cosas.
        `origen` es lo que lo causa —un conjuro, una pocion, un objeto— y sirve para
        quitarlos todos juntos cuando el conjuro acaba.
        """
        if clave is None and condicion is None:
            raise ValueError('un efecto tiene que cambiar una clave o dar una condicion')
        if clave is not None:
            clave_valida(clave)
            if modo not in MODOS:
                raise ValueError('modo desconocido: %r. Los que hay: %s'
                                 % (modo, ', '.join(MODOS)))
        if condicion is not None and condicion not in nombres_de_condicion():
            raise ValueError('no existe la condicion %r' % condicion)
        e = {'id': self._siguiente, 'quien': quien, 'clave': clave, 'modo': modo,
             'valor': valor, 'origen': origen, 'rondas': rondas,
             'condicion': condicion}
        self._siguiente += 1
        self.puestos.setdefault(quien, []).append(e)
        return e

    def quita(self, quien, ident):
        antes = len(self.puestos.get(quien, []))
        self.puestos[quien] = [e for e in self.puestos.get(quien, [])
                               if e['id'] != ident]
        return len(self.puestos[quien]) < antes

    def quita_de_origen(self, quien, origen):
        """Quita todos los de un origen. Es lo que pasa cuando acaba un conjuro."""
        antes = len(self.puestos.get(quien, []))
        self.puestos[quien] = [e for e in self.puestos.get(quien, [])
                               if e['origen'] != origen]
        return antes - len(self.puestos[quien])

    def limpia(self, quien):
        self.puestos.pop(quien, None)

    def de(self, quien, clave=None):
        """Los efectos de alguien. `clave` filtra."""
        suyos = list(self.puestos.get(quien, []))
        if clave is not None:
            suyos = [e for e in suyos if e['clave'] == clave]
        return suyos

    def origenes(self, quien):
        return sorted(set(e['origen'] for e in self.de(quien) if e['origen']))

    def pasa_ronda(self, quien=None):
        """Baja un turno a los que caducan. Devuelve los que se fueron."""
        idos = []
        for q in ([quien] if quien else list(self.puestos)):
            quedan = []
            for e in self.puestos.get(q, []):
                if e['rondas'] is None:
                    quedan.append(e)
                    continue
                e['rondas'] -= 1
                if e['rondas'] > 0:
                    quedan.append(e)
                else:
                    idos.append(e)
            self.puestos[q] = quedan
        return idos

    def descanso_largo(self, quien=None):
        """Un descanso largo se lleva los que caducan. Los permanentes se quedan.

        UN EFECTO SIN RONDAS NO ES «ETERNO POR DESCUIDO»: es el `+1` de una espada
        magica o el rasgo de una especie. Si el descanso se los llevara, habria que
        volver a ponerlos cada mañana y alguien se olvidaria.
        """
        idos = []
        for q in ([quien] if quien else list(self.puestos)):
            quedan = [e for e in self.puestos.get(q, []) if e['rondas'] is None]
            idos.extend([e for e in self.puestos.get(q, []) if e['rondas'] is not None])
            self.puestos[q] = quedan
        return idos

    def a_dict(self):
        return {'puestos': dict((q, [dict(e) for e in v])
                                for q, v in self.puestos.items() if v),
                'siguiente': self._siguiente}

    @classmethod
    def de_dict(cls, d):
        x = cls()
        d = d or {}
        x.puestos = dict((q, [dict(e) for e in v])
                         for q, v in d.get('puestos', {}).items())
        # el contador tiene que quedar POR ENCIMA del mayor id que ya existe, o dos
        # efectos comparten identificador y `quita` se lleva el que no es
        mayor = max([e['id'] for v in x.puestos.values() for e in v] or [0])
        x._siguiente = max(int(d.get('siguiente', 1)), mayor + 1)
        return x


def valor_con(base, efectos_de_la_clave):
    """Aplica una lista de efectos sobre un valor. Devuelve el numero final.

    El orden es el de `MODOS` y esta explicado ahi arriba. Dentro de un mismo modo se
    aplican en el orden en que se pusieron, que es el unico orden que existe.
    """
    v = base
    for modo in MODOS:
        for e in [x for x in efectos_de_la_clave if x['modo'] == modo]:
            if modo == 'multiplicar':
                v = v * e['valor']
            elif modo == 'sumar':
                v = v + e['valor']
            elif modo == 'bajar':
                v = min(v, e['valor'])
            elif modo == 'subir':
                v = max(v, e['valor'])
            elif modo == 'sustituir':
                v = e['valor']
    return v


def ficha_con(ficha, efectos, quien=None):
    """Una COPIA de la ficha con los efectos de base aplicados.

    NO TOCA LA FICHA ORIGINAL. Devolver una copia es lo que hace que quitar un efecto no
    necesite deshacer nada: se vuelve a pedir la vista y ya esta.

    Y como se aplica sobre lo GUARDADO, lo calculado sale solo: un +2 a la Fuerza sube
    tambien la capacidad de carga, porque la ficha la calcula de la Fuerza.
    """
    quien = quien if quien is not None else ficha.nombre
    d = ficha.a_dict()
    suyos = efectos.de(quien)
    for c, _ in CARACTERISTICAS:
        de_esa = [e for e in suyos if e['clave'] == c]
        if de_esa:
            d['caracteristicas'][c] = int(
                valor_con(d['caracteristicas'][c], de_esa))
    for clave in ('nivel', 'velocidad', 'pg_max', 'vision_oscuridad'):
        de_esa = [e for e in suyos if e['clave'] == clave]
        if de_esa:
            d[clave] = int(valor_con(d[clave], de_esa))
    # los puntos de vida actuales no pueden pasar del maximo que quede
    d['pg'] = min(d['pg'], d['pg_max'])
    nueva = Ficha.de_dict(d)
    return nueva


def resumen_con(ficha, efectos, quien=None):
    """El resumen de la ficha con TODO puesto: lo de base y lo derivado.

    Lo de base viaja dentro de la ficha —y arrastra lo que se calcule de ello—; lo
    derivado se suma encima del numero ya calculado.
    """
    quien = quien if quien is not None else ficha.nombre
    vista = ficha_con(ficha, efectos, quien)
    r = vista.resumen()
    suyos = efectos.de(quien)
    for clave in ('ca', 'iniciativa', 'percepcion_pasiva', 'competencia',
                  'capacidad', 'arrastre'):
        de_esa = [e for e in suyos if e['clave'] == clave]
        if de_esa:
            r[clave] = valor_con(r[clave], de_esa)
    for h, _ in HABILIDADES:
        de_esa = [e for e in suyos if e['clave'] == 'habilidad.%s' % h]
        if de_esa:
            r['habilidades'][h] = valor_con(r['habilidades'][h], de_esa)
    return r


def condiciones_de(efectos, quien):
    """Las condiciones que conceden los efectos activos de alguien, sin repetir."""
    return sorted(set(e['condicion'] for e in efectos.de(quien) if e['condicion']))


def para_el_master(efectos, quien):
    """Una linea por efecto, con su origen y lo que le queda."""
    lineas = []
    for e in efectos.de(quien):
        trozos = []
        if e['clave']:
            trozos.append('%s: %s %s' % (e['clave'], e['modo'], e['valor']))
        if e['condicion']:
            trozos.append('da %s' % e['condicion'])
        linea = ' y '.join(trozos)
        if e['origen']:
            linea += ', por %s' % e['origen']
        if e['rondas'] is not None:
            linea += ', %d rondas' % e['rondas']
        lineas.append(linea)
    return lineas


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira

    mira('los cinco modos de Foundry, menos el de codigo', len(MODOS) == 5,
         '%r' % (MODOS,))
    mira('las claves de base son las seis caracteristicas y cuatro mas',
         len(CLAVES_BASE) == 10, '%r' % (CLAVES_BASE,))
    mira('y las derivadas incluyen las 18 habilidades',
         sum(1 for c in CLAVES_DERIVADAS if c.startswith('habilidad.')) == 18)
    for buena in ('fue', 'velocidad', 'ca', 'habilidad.Sigilo', 'salvacion.des'):
        mira('la clave %r existe' % buena, clave_valida(buena) == buena)
    for mala in ('fuerza', 'CA', 'habilidad.Nadar', 'suerte'):
        try:
            clave_valida(mala)
            mira('la clave inventada %r se rechaza' % mala, False, 'no fallo')
        except ValueError:
            mira('la clave inventada %r se rechaza' % mala, True)

    # --- LA CUENTA, MODO A MODO
    mira('sumar suma', valor_con(10, [{'modo': 'sumar', 'valor': 3}]) == 13)
    mira('multiplicar multiplica',
         valor_con(10, [{'modo': 'multiplicar', 'valor': 2}]) == 20)
    mira('sustituir manda', valor_con(10, [{'modo': 'sustituir', 'valor': 5}]) == 5)
    mira('subir es un suelo: sube si no llega',
         valor_con(10, [{'modo': 'subir', 'valor': 14}]) == 14)
    mira('y no baja si ya pasa',
         valor_con(20, [{'modo': 'subir', 'valor': 14}]) == 20)
    mira('bajar es un techo: baja si se pasa',
         valor_con(20, [{'modo': 'bajar', 'valor': 14}]) == 14)
    mira('y no sube si no llega',
         valor_con(10, [{'modo': 'bajar', 'valor': 14}]) == 10)

    # EL ORDEN IMPORTA Y ES UNA DECISION MIA. Estos casos la fijan por escrito: si
    # alguien cambia el orden de `MODOS`, estos numeros cambian y el banco lo dice.
    mezcla = [{'modo': 'sumar', 'valor': 5}, {'modo': 'multiplicar', 'valor': 2}]
    mira('multiplicar va antes que sumar: 10 x2 +5 = 25',
         valor_con(10, mezcla) == 25, '%r' % valor_con(10, mezcla))
    tope = [{'modo': 'sumar', 'valor': 50}, {'modo': 'bajar', 'valor': 20}]
    mira('el techo va despues de la suma, o no acotaria nada',
         valor_con(10, tope) == 20, '%r' % valor_con(10, tope))
    manda = [{'modo': 'sustituir', 'valor': 1}, {'modo': 'sumar', 'valor': 100}]
    mira('sustituir gana aunque se pusiera antes',
         valor_con(10, manda) == 1, '%r' % valor_con(10, manda))
    mira('sin efectos, el valor no cambia', valor_con(7, []) == 7)

    # --- PONER Y QUITAR
    ef = Efectos()
    mira('al empezar nadie tiene nada', ef.de(u'Kara') == [])
    e1 = ef.pon(u'Kara', clave='fue', modo='sumar', valor=2,
                origen=u'pocion de fuerza', rondas=10)
    mira('se pone y se ve', len(ef.de(u'Kara')) == 1)
    mira('y trae su identificador', e1['id'] == 1)
    e2 = ef.pon(u'Kara', clave='ca', modo='sumar', valor=2, origen=u'escudo de fe')
    mira('dos efectos distintos tienen id distinto', e2['id'] != e1['id'])
    mira('el filtro por clave funciona', len(ef.de(u'Kara', clave='fue')) == 1)
    mira('los origenes se listan',
         ef.origenes(u'Kara') == [u'escudo de fe', u'pocion de fuerza'],
         '%r' % ef.origenes(u'Kara'))
    ef.quita(u'Kara', e2['id'])
    mira('se quita por id', len(ef.de(u'Kara')) == 1)
    mira('control: Bruno no tiene nada de Kara', ef.de(u'Bruno') == [])

    # UN EFECTO SOBRE UNA CLAVE QUE NO EXISTE NO PUEDE PASAR EN SILENCIO
    try:
        ef.pon(u'Kara', clave='suerte', valor=1)
        mira('un efecto sobre una clave inventada se rechaza', False, 'no fallo')
    except ValueError:
        mira('un efecto sobre una clave inventada se rechaza', True)
    try:
        ef.pon(u'Kara', clave='fue', modo='duplicar', valor=1)
        mira('un modo inventado se rechaza', False, 'no fallo')
    except ValueError:
        mira('un modo inventado se rechaza', True)
    try:
        ef.pon(u'Kara')
        mira('un efecto que no hace nada se rechaza', False, 'no fallo')
    except ValueError:
        mira('un efecto que no hace nada se rechaza', True)

    # --- LA FICHA NO SE TOCA, SE MIRA
    f = Ficha(u'Kara', nivel=5, caracteristicas={'fue': 14, 'des': 12},
              velocidad=30)
    ef2 = Efectos()
    carga_antes = f.capacidad()
    ef2.pon(u'Kara', clave='fue', modo='sumar', valor=4, origen=u'fuerza de toro')
    vista = ficha_con(f, ef2)
    mira('la vista lleva la Fuerza subida', vista.caracteristicas['fue'] == 18,
         '%r' % vista.caracteristicas['fue'])
    mira('LA FICHA ORIGINAL NO SE TOCA', f.caracteristicas['fue'] == 14,
         '%r' % f.caracteristicas['fue'])
    # ESTA ES LA PRUEBA DE QUE LAS CLAVES DE BASE ARRASTRAN: la capacidad de carga la
    # calcula la ficha de la Fuerza, asi que sube sola sin un efecto sobre ella.
    mira('y la capacidad de carga sube sola', vista.capacidad() > carga_antes,
         '%d -> %d' % (carga_antes, vista.capacidad()))
    ef2.quita_de_origen(u'Kara', u'fuerza de toro')
    mira('al quitarlo no hay nada que deshacer',
         ficha_con(f, ef2).capacidad() == carga_antes)

    # --- LO DERIVADO VA ENCIMA
    ef3 = Efectos()
    ca_base = f.ca()
    ef3.pon(u'Kara', clave='ca', modo='sumar', valor=2, origen=u'escudo de fe')
    r = resumen_con(f, ef3)
    mira('un +2 a la clase de armadura se suma encima', r['ca'] == ca_base + 2,
         '%d -> %d' % (ca_base, r['ca']))
    mira('y la ficha sigue sin enterarse', f.ca() == ca_base)
    ef3.pon(u'Kara', clave='habilidad.Sigilo', modo='sumar', valor=5,
            origen=u'capa elfica')
    r = resumen_con(f, ef3)
    mira('y una habilidad tambien',
         r['habilidades']['Sigilo'] == f.habilidad('Sigilo') + 5,
         '%r' % r['habilidades']['Sigilo'])
    mira('control: las demas habilidades no se mueven',
         r['habilidades']['Atletismo'] == f.habilidad('Atletismo'))

    # --- LOS PUNTOS DE VIDA NO PUEDEN PASAR DEL MAXIMO QUE QUEDE
    f2 = Ficha(u'Bruno', pg_max=30, pg=30)
    ef4 = Efectos()
    ef4.pon(u'Bruno', clave='pg_max', modo='sumar', valor=-20, origen=u'maldicion')
    vista = ficha_con(f2, ef4)
    mira('si baja el maximo, la vida actual baja con el',
         vista.pg_max == 10 and vista.pg == 10, '%d de %d' % (vista.pg, vista.pg_max))
    mira('y el original sigue entero', f2.pg == 30 and f2.pg_max == 30)

    # --- LAS CONDICIONES QUE CONCEDE UN EFECTO
    ef5 = Efectos()
    ef5.pon(u'Kara', condicion='Poisoned', origen=u'el veneno de la arana', rondas=6)
    mira('un efecto puede dar una condicion',
         condiciones_de(ef5, u'Kara') == ['Poisoned'],
         '%r' % condiciones_de(ef5, u'Kara'))
    try:
        ef5.pon(u'Kara', condicion='Maldito')
        mira('una condicion inventada se rechaza', False, 'no fallo')
    except ValueError:
        mira('una condicion inventada se rechaza', True)
    ef5.pon(u'Kara', clave='velocidad', modo='sustituir', valor=0,
            condicion='Grappled', origen=u'la red')
    mira('un efecto puede cambiar un numero Y dar una condicion',
         sorted(condiciones_de(ef5, u'Kara')) == ['Grappled', 'Poisoned'])
    mira('y el numero se aplica',
         ficha_con(Ficha(u'Kara', velocidad=30), ef5).velocidad == 0)

    # --- LAS RONDAS Y EL DESCANSO
    ef6 = Efectos()
    ef6.pon(u'Kara', clave='ca', modo='sumar', valor=2, origen=u'conjuro', rondas=2)
    ef6.pon(u'Kara', clave='fue', modo='sumar', valor=1, origen=u'espada +1')
    mira('pasa una ronda y siguen los dos',
         not ef6.pasa_ronda() and len(ef6.de(u'Kara')) == 2)
    idos = ef6.pasa_ronda()
    mira('pasa otra y caduca el del conjuro', len(idos) == 1 and
         idos[0]['origen'] == u'conjuro', '%r' % idos)
    mira('y el permanente sigue', len(ef6.de(u'Kara')) == 1)
    ef6.pon(u'Kara', clave='des', modo='sumar', valor=2, origen=u'pocion', rondas=100)
    ef6.descanso_largo(u'Kara')
    mira('el descanso largo se lleva lo que caduca',
         len(ef6.de(u'Kara')) == 1, '%r' % ef6.de(u'Kara'))
    mira('y deja el permanente, que es el +1 de la espada',
         ef6.de(u'Kara')[0]['origen'] == u'espada +1')

    # --- IDA Y VUELTA A DICT
    ef7 = Efectos()
    a = ef7.pon(u'Kara', clave='fue', modo='sumar', valor=2, origen=u'x')
    bb = ef7.pon(u'Kara', clave='ca', modo='sumar', valor=1, origen=u'y', rondas=3)
    d = ef7.a_dict()
    otra = Efectos.de_dict(d)
    mira('los efectos vuelven igual', otra.a_dict()['puestos'] == d['puestos'])
    # EL CONTADOR TIENE QUE QUEDAR POR ENCIMA DEL MAYOR ID QUE YA HAY. Si vuelve a 1,
    # el siguiente efecto repite identificador y `quita` se lleva el que no es.
    nuevo = otra.pon(u'Kara', clave='des', modo='sumar', valor=1, origen=u'z')
    mira('y el contador no repite identificadores',
         nuevo['id'] > max(a['id'], bb['id']), '%r' % nuevo['id'])
    otra.quita(u'Kara', nuevo['id'])
    mira('quitar el nuevo deja los dos de antes', len(otra.de(u'Kara')) == 2)

    # --- EL PARTE
    lineas = para_el_master(ef7, u'Kara')
    mira('el parte tiene una linea por efecto', len(lineas) == 2, '%r' % lineas)
    mira('y dice el origen', all('por ' in x for x in lineas), '%r' % lineas)
    mira('y las rondas de los que caducan',
         any('3 rondas' in x for x in lineas), '%r' % lineas)

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (1 == 2))
    return b.informe()


def ejemplo():
    f = Ficha(u'Kara', nivel=5, caracteristicas={'fue': 14, 'des': 14, 'con': 12},
              armadura='Leather Armor', velocidad=30)
    ef = Efectos()
    print(u'Kara sin nada encima')
    print(u'-' * 66)
    r0 = f.resumen()
    print(u'  Fuerza %d · CA %d · velocidad %d · carga %d · Sigilo %+d'
          % (f.caracteristicas['fue'], r0['ca'], f.velocidad, r0['capacidad'],
             r0['habilidades']['Sigilo']))
    print()
    ef.pon(u'Kara', clave='fue', modo='sumar', valor=4,
           origen=u'pocion de fuerza de gigante', rondas=10)
    ef.pon(u'Kara', clave='ca', modo='sumar', valor=2, origen=u'escudo de fe', rondas=10)
    ef.pon(u'Kara', clave='habilidad.Sigilo', modo='sumar', valor=5,
           origen=u'capa elfica')
    ef.pon(u'Kara', clave='velocidad', modo='sustituir', valor=0,
           condicion='Grappled', origen=u'la red del cazador', rondas=3)
    print(u'Lo que lleva encima:')
    for l in para_el_master(ef, u'Kara'):
        print(u'  %s' % l)
    print()
    r = resumen_con(f, ef)
    vista = ficha_con(f, ef)
    print(u'Kara con todo puesto')
    print(u'-' * 66)
    print(u'  Fuerza %d · CA %d · velocidad %d · carga %d · Sigilo %+d'
          % (vista.caracteristicas['fue'], r['ca'], vista.velocidad, r['capacidad'],
             r['habilidades']['Sigilo']))
    print(u'  condiciones que le dan los efectos: %s'
          % (u', '.join(condiciones_de(ef, u'Kara')) or u'ninguna'))
    print()
    print(u'  La carga sube de %d a %d sin que nadie ponga un efecto sobre ella:'
          % (r0['capacidad'], r['capacidad']))
    print(u'  la ficha la calcula de la Fuerza, asi que arrastra sola.')
    print()
    print(u'  Y LA FICHA DE VERDAD SIGUE INTACTA: Fuerza %d, CA %d, velocidad %d.'
          % (f.caracteristicas['fue'], f.ca(), f.velocidad))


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
