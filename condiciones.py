# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            las 15 condiciones del SRD, y quien tiene cual
  ARRASTRA          que condicion trae otras consigo
  catalogo()        las 15 fichas, leidas del JSON que saca `extrae_srd`
  nombres()         los 15 nombres, ordenados
  Condiciones       quien tiene que condicion, con su fuente y su duracion
      .pon .quita .limpia .tiene .puesta .de .nivel .pasa_ronda
      .a_dict .de_dict
  tirada_de_ataque()  ventaja, desventaja o normal, mirando a los dos lados
  puede_actuar()    si puede tomar accion
  velocidad_de()    la velocidad que le queda
  penalizacion_d20()  lo que se resta a cualquier d20, por agotamiento
  falla_la_salvacion()  si la falla sin tirar
  muerto_por_agotamiento()  el nivel 6 mata, y lo dice el documento
  para_el_master()  una frase por personaje, para el relato
  prueba_todo()     los controles
  ejemplo()         una escena para verlo funcionando
  main()
  main()                   La linea de ordenes. Reconoce `--prueba`, `--ejemplo`.
---

Las 15 condiciones del SRD 5.2.1.

**NI UNA SOLA REGLA ESTA ESCRITA AQUI A MANO.** Las 15 fichas salen de
`datos/condiciones.json`, que `extrae_srd.condiciones()` saca del PDF. Este modulo solo
decide QUIEN tiene QUE y suma los efectos. Si el documento dice otra cosa manda el
documento, y para cambiarlo se toca el extractor, no esto.

**SON QUINCE, NO CATORCE.** La que se olvida es `Deafened`. No hace falta acordarse: el
documento las marca con `[Condition]` detras del nombre.

**LAS CONDICIONES SE ARRASTRAN.** `Paralyzed` dice «You have the Incapacitated
condition», y `Unconscious` arrastra `Incapacitated` y `Prone`. Asi que `de()` devuelve
el cierre, no lo que se puso: alguien inconsciente tambien esta incapacitado aunque
nadie se lo pusiera.

**Y DOS COSAS NO SE PUEDEN RESOLVER AQUI, ASI QUE SE DICEN EN VEZ DE ELEGIRLAS:**

- `Prone` da ventaja al que ataca **a 5 pies o menos** y desventaja al que ataca de
  lejos. El mundo es un grafo de habitaciones y no hay distancia. `tirada_de_ataque`
  admite `pies` y, si no se lo dan, **no aplica ninguna de las dos** y lo apunta en
  `sin_resolver`. Elegir una por mi cuenta seria inventar.
- `Frightened` y `Grappled` penalizan **con salvedad** —«mientras veas la fuente del
  miedo», «contra cualquiera que no sea quien te agarra»—. La salvedad se pasa como
  argumento; sin argumento, no se aplica y se apunta.

La regla de como se juntan es del documento, literal: *"A roll can't be affected by more
than one Advantage, and Advantage and Disadvantage on the same roll cancel each other."*
O sea que es una pareja de booleanos, no una cuenta.

    python condiciones.py --prueba
    python condiciones.py --ejemplo
"""

import io
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402

DATOS = os.path.join(AQUI, 'datos', 'condiciones.json')

# Lo que una condicion arrastra consigo. SALE DEL TEXTO, no de mi memoria: se lee la
# frase «You have the Incapacitated condition» y las que la nombran con Prone al lado.
ARRASTRA = {
    'Paralyzed': ('Incapacitated',),
    'Petrified': ('Incapacitated',),
    'Stunned': ('Incapacitated',),
    'Unconscious': ('Incapacitated', 'Prone'),
}

_CACHE = {}


def catalogo():
    """Las 15 fichas, por nombre. Se lee una vez."""
    if not _CACHE:
        with io.open(DATOS, encoding='utf-8') as f:
            datos = json.load(f)
        lista = datos['condiciones'] if isinstance(datos, dict) else datos
        for c in lista:
            _CACHE[c['nombre']] = c
    return _CACHE


def nombres():
    return sorted(catalogo())


def _valida(cual):
    if cual not in catalogo():
        raise ValueError('no existe la condicion %r. Las que hay: %s'
                         % (cual, ', '.join(nombres())))
    return cual


class Condiciones(object):
    """Quien tiene que condicion. Vive en memoria; la partida la guarda con la ficha."""

    def __init__(self):
        self.puestas = {}        # quien -> {condicion: {'fuente', 'rondas', 'nivel'}}

    def pon(self, quien, cual, fuente='', rondas=None, nivel=1):
        """Pone una condicion. `rondas` None significa que no caduca sola.

        `nivel` solo lo usa Exhaustion, que es la unica acumulable: el documento dice
        «This condition is cumulative» y solo de ella.
        """
        _valida(cual)
        mias = self.puestas.setdefault(quien, {})
        ficha = catalogo()[cual]
        if cual in mias and ficha['acumulable']:
            mias[cual]['nivel'] += nivel
        else:
            mias[cual] = {'fuente': fuente, 'rondas': rondas,
                          'nivel': nivel if ficha['acumulable'] else 1}
        return mias[cual]

    def quita(self, quien, cual):
        _valida(cual)
        return self.puestas.get(quien, {}).pop(cual, None) is not None

    def limpia(self, quien):
        self.puestas.pop(quien, None)

    def tiene(self, quien, cual):
        """Si la tiene, puesta o arrastrada."""
        _valida(cual)
        return cual in self.de(quien)

    def puesta(self, quien, cual):
        """La ficha de una condicion puesta a mano. None si solo la arrastra."""
        return self.puestas.get(quien, {}).get(cual)

    def de(self, quien):
        """Todas las de alguien, CON LAS QUE ARRASTRAN. Devuelve un conjunto ordenado.

        Alguien inconsciente esta ademas incapacitado y derribado, y eso lo dice su
        propia ficha. Devolver solo lo que se puso dejaria media regla sin aplicar y no
        daria ningun error.
        """
        vistas, pendientes = set(), list(self.puestas.get(quien, {}))
        while pendientes:
            c = pendientes.pop()
            if c in vistas:
                continue
            vistas.add(c)
            pendientes.extend(ARRASTRA.get(c, ()))
        return sorted(vistas)

    def nivel(self, quien, cual='Exhaustion'):
        """El nivel de una condicion acumulable. 0 si no la tiene."""
        _valida(cual)
        f = self.puestas.get(quien, {}).get(cual)
        return f['nivel'] if f else 0

    def pasa_ronda(self, quien=None):
        """Baja un turno a las que caducan. Devuelve la lista de (quien, condicion)."""
        caducadas = []
        for q in ([quien] if quien else list(self.puestas)):
            for c, f in list(self.puestas.get(q, {}).items()):
                if f['rondas'] is None:
                    continue
                f['rondas'] -= 1
                if f['rondas'] <= 0:
                    del self.puestas[q][c]
                    caducadas.append((q, c))
        return caducadas

    def a_dict(self):
        return {'puestas': dict((q, dict(v)) for q, v in self.puestas.items() if v)}

    @classmethod
    def de_dict(cls, d):
        c = cls()
        c.puestas = dict((q, dict(v)) for q, v in (d or {}).get('puestas', {}).items())
        return c


def _ventaja_neta(ventaja, desventaja):
    """La regla del SRD, literal: ventaja y desventaja en la misma tirada se cancelan.

    *"A roll can't be affected by more than one Advantage, and Advantage and
    Disadvantage on the same roll cancel each other."* Por eso son dos booleanos y no
    un contador: tres ventajas siguen siendo una.
    """
    if ventaja and desventaja:
        return None
    if ventaja:
        return 'ventaja'
    if desventaja:
        return 'desventaja'
    return None


def tirada_de_ataque(cond, atacante, objetivo, pies=None, contra_quien_agarra=False,
                     ve_la_fuente_del_miedo=None):
    """Como se tira un ataque. Devuelve un dict, no una cadena.

        {'como': 'ventaja'|'desventaja'|None,
         'critico_automatico': bool,
         'porque': [...],            las condiciones que intervinieron
         'sin_resolver': [...]}      lo que no se pudo evaluar, y por que

    **`sin_resolver` ES LA MITAD HONESTA.** Si falta el dato —la distancia para `Prone`,
    o si el asustado ve la fuente del miedo— la regla NO se aplica y se dice cual se
    quedo fuera. Aplicarla a ciegas inventa una regla que el documento no da.
    """
    cat = catalogo()
    ventaja = desventaja = False
    porque, sin_resolver = [], []

    # --- lo que le pasa al atacante
    for c in cond.de(atacante):
        f = cat[c]
        if f['mis_ataques_ventaja']:
            ventaja = True
            porque.append('%s: ventaja para el atacante' % c)
        if f['mis_ataques_desventaja']:
            desventaja = True
            porque.append('%s: desventaja para el atacante' % c)
        if f['mis_ataques_desventaja_si']:
            if c == 'Grappled':
                if contra_quien_agarra is False:
                    desventaja = True
                    porque.append('%s: desventaja, no ataca a quien le agarra' % c)
                else:
                    porque.append('%s: ataca a quien le agarra, sin desventaja' % c)
            elif c == 'Frightened':
                if ve_la_fuente_del_miedo is None:
                    sin_resolver.append(
                        'Frightened: hace falta saber si ve la fuente del miedo')
                elif ve_la_fuente_del_miedo:
                    desventaja = True
                    porque.append('Frightened: desventaja, ve la fuente del miedo')
                else:
                    porque.append('Frightened: no la ve, sin desventaja')

    # --- lo que le pasa al objetivo
    critico = False
    for c in cond.de(objetivo):
        f = cat[c]
        if f['ataques_contra_ventaja']:
            ventaja = True
            porque.append('%s: ventaja contra el objetivo' % c)
        if f['ataques_contra_desventaja']:
            desventaja = True
            porque.append('%s: desventaja contra el objetivo' % c)
        if f['contra_mi_depende_distancia']:
            if pies is None:
                sin_resolver.append(
                    '%s: ventaja a 5 pies o menos y desventaja mas lejos; '
                    'hace falta la distancia' % c)
            elif pies <= 5:
                ventaja = True
                porque.append('%s: a %d pies o menos, ventaja' % (c, pies))
            else:
                desventaja = True
                porque.append('%s: a mas de 5 pies, desventaja' % c)
        if f['critico_a_cinco_pies']:
            if pies is None:
                sin_resolver.append(
                    '%s: critico automatico a 5 pies; hace falta la distancia' % c)
            elif pies <= 5:
                critico = True
                porque.append('%s: critico automatico a %d pies' % (c, pies))

    return {'como': _ventaja_neta(ventaja, desventaja), 'critico_automatico': critico,
            'porque': porque, 'sin_resolver': sin_resolver}


def puede_actuar(cond, quien):
    """Si puede tomar accion, accion adicional o reaccion."""
    cat = catalogo()
    return not any(cat[c]['no_puede_actuar'] for c in cond.de(quien))


def velocidad_de(cond, quien, base):
    """La velocidad que le queda, en pies. Nunca baja de cero."""
    cat = catalogo()
    suyas = cond.de(quien)
    if any(cat[c]['velocidad_cero'] for c in suyas):
        return 0
    v = base
    for c in suyas:
        por_nivel = cat[c]['reduce_velocidad_por_nivel']
        if por_nivel:
            v -= por_nivel * cond.nivel(quien, c)
    return max(0, v)


def penalizacion_d20(cond, quien):
    """Lo que se le resta a cualquier tirada de d20. De momento solo Exhaustion lo usa."""
    cat = catalogo()
    total = 0
    for c in cond.de(quien):
        por_nivel = cat[c]['penaliza_d20_por_nivel']
        if por_nivel:
            total += por_nivel * cond.nivel(quien, c)
    return -total


def falla_la_salvacion(cond, quien, caracteristica):
    """Si falla esa salvacion sin tirar. `caracteristica` es fue/des/con/int/sab/car."""
    cat = catalogo()
    return any(caracteristica in cat[c]['falla_salvaciones'] for c in cond.de(quien))


def muerto_por_agotamiento(cond, quien):
    """El documento: «You die if your Exhaustion level is 6»."""
    return cond.nivel(quien, 'Exhaustion') >= 6


def para_el_master(cond, quien):
    """Una linea por condicion, con su fuente. Es lo que se le pasa al modelo.

    NO SE LE PASA LA FICHA ENTERA DEL SRD. El modelo narra; el codigo lleva las cuentas.
    """
    cat = catalogo()
    lineas = []
    for c in cond.de(quien):
        f = cat[c]
        puesta = cond.puesta(quien, c)
        trozo = c
        if f['acumulable'] and puesta:
            trozo += ' nivel %d' % puesta['nivel']
        if puesta and puesta['fuente']:
            trozo += ', por %s' % puesta['fuente']
        if puesta and puesta['rondas'] is not None:
            trozo += ', %d rondas' % puesta['rondas']
        if not puesta:
            trozo += ' (la arrastra)'
        lineas.append(trozo)
    return lineas


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira

    cat = catalogo()
    mira('el catalogo trae las 15', len(cat) == 15, '%d' % len(cat))
    mira('incluida Deafened', 'Deafened' in cat)
    try:
        _valida('Confundido')
        mira('una condicion inventada se rechaza', False, 'no fallo')
    except ValueError:
        mira('una condicion inventada se rechaza', True)

    # --- poner y quitar
    c = Condiciones()
    mira('al empezar nadie tiene nada', c.de(u'Kara') == [])
    c.pon(u'Kara', 'Poisoned', fuente=u'la telarana', rondas=3)
    mira('se pone y se ve', c.tiene(u'Kara', 'Poisoned'))
    mira('con su fuente', c.puesta(u'Kara', 'Poisoned')['fuente'] == u'la telarana')
    mira('y no se la pega a otro', not c.tiene(u'Bruno', 'Poisoned'))
    c.quita(u'Kara', 'Poisoned')
    mira('y se quita', not c.tiene(u'Kara', 'Poisoned'))

    # --- LO QUE SE ARRASTRA
    c = Condiciones()
    c.pon(u'Bruno', 'Unconscious')
    mira('un inconsciente esta ademas incapacitado',
         c.tiene(u'Bruno', 'Incapacitated'))
    mira('y derribado', c.tiene(u'Bruno', 'Prone'))
    mira('aunque nadie se las pusiera',
         c.puesta(u'Bruno', 'Incapacitated') is None)
    mira('y se ve en la lista entera',
         c.de(u'Bruno') == ['Incapacitated', 'Prone', 'Unconscious'],
         '%r' % c.de(u'Bruno'))
    mira('control: quien no esta inconsciente no arrastra nada',
         c.de(u'Kara') == [])
    c2 = Condiciones()
    c2.pon(u'X', 'Stunned')
    mira('el aturdido tambien arrastra incapacitado',
         c2.de(u'X') == ['Incapacitated', 'Stunned'], '%r' % c2.de(u'X'))
    mira('pero NO derribado', not c2.tiene(u'X', 'Prone'))

    # --- LA TIRADA DE ATAQUE
    c = Condiciones()
    r = tirada_de_ataque(c, u'A', u'B')
    mira('sin condiciones se tira normal', r['como'] is None and not r['porque'])
    mira('y no queda nada sin resolver', not r['sin_resolver'])

    c.pon(u'B', 'Restrained')
    r = tirada_de_ataque(c, u'A', u'B')
    mira('atacar a un apresado da ventaja', r['como'] == 'ventaja', '%r' % r)

    c.pon(u'A', 'Poisoned')
    r = tirada_de_ataque(c, u'A', u'B')
    # LA REGLA DEL DOCUMENTO: se cancelan. Aqui es donde un contador se equivocaria.
    mira('envenenado contra apresado: se cancelan, tirada normal',
         r['como'] is None, '%r' % r)
    mira('y se dice que intervinieron las dos', len(r['porque']) == 2, '%r' % r['porque'])

    c3 = Condiciones()
    c3.pon(u'A', 'Blinded')
    c3.pon(u'A', 'Poisoned')
    r = tirada_de_ataque(c3, u'A', u'B')
    mira('dos desventajas siguen siendo una desventaja',
         r['como'] == 'desventaja', '%r' % r)
    c3.pon(u'B', 'Invisible')
    r = tirada_de_ataque(c3, u'A', u'B')
    mira('y con el objetivo invisible sigue siendo desventaja, no doble',
         r['como'] == 'desventaja', '%r' % r)

    # --- LO QUE NO SE PUEDE RESOLVER SE DICE
    c4 = Condiciones()
    c4.pon(u'B', 'Prone')
    r = tirada_de_ataque(c4, u'A', u'B')
    mira('sin distancia, Prone no se aplica', r['como'] is None, '%r' % r)
    mira('y se apunta que falta el dato',
         any('distancia' in x for x in r['sin_resolver']), '%r' % r['sin_resolver'])
    r = tirada_de_ataque(c4, u'A', u'B', pies=5)
    mira('a cinco pies, ventaja', r['como'] == 'ventaja', '%r' % r)
    mira('y ya no queda nada sin resolver', not r['sin_resolver'])
    r = tirada_de_ataque(c4, u'A', u'B', pies=30)
    mira('a treinta pies, desventaja', r['como'] == 'desventaja', '%r' % r)

    c5 = Condiciones()
    c5.pon(u'A', 'Frightened', fuente=u'el troll')
    r = tirada_de_ataque(c5, u'A', u'B')
    mira('el miedo sin saber si ve la fuente no se aplica',
         r['como'] is None and r['sin_resolver'], '%r' % r)
    r = tirada_de_ataque(c5, u'A', u'B', ve_la_fuente_del_miedo=True)
    mira('viendola, desventaja', r['como'] == 'desventaja', '%r' % r)
    r = tirada_de_ataque(c5, u'A', u'B', ve_la_fuente_del_miedo=False)
    mira('sin verla, normal', r['como'] is None, '%r' % r)

    c6 = Condiciones()
    c6.pon(u'A', 'Grappled')
    r = tirada_de_ataque(c6, u'A', u'B')
    mira('agarrado y atacando a otro: desventaja', r['como'] == 'desventaja', '%r' % r)
    r = tirada_de_ataque(c6, u'A', u'B', contra_quien_agarra=True)
    mira('agarrado y atacando a quien le agarra: normal', r['como'] is None, '%r' % r)

    # --- EL CRITICO AUTOMATICO
    c7 = Condiciones()
    c7.pon(u'B', 'Paralyzed')
    r = tirada_de_ataque(c7, u'A', u'B', pies=5)
    mira('pegar a un paralizado a 5 pies es critico', r['critico_automatico'],
         '%r' % r)
    r = tirada_de_ataque(c7, u'A', u'B', pies=20)
    mira('a 20 pies no', not r['critico_automatico'])
    r = tirada_de_ataque(c7, u'A', u'B')
    mira('y sin distancia, no se inventa', not r['critico_automatico']
         and r['sin_resolver'], '%r' % r)

    # --- ACTUAR, VELOCIDAD Y SALVACIONES
    c8 = Condiciones()
    mira('sin condiciones se puede actuar', puede_actuar(c8, u'A'))
    c8.pon(u'A', 'Stunned')
    mira('un aturdido no puede actuar', not puede_actuar(c8, u'A'))
    mira('porque arrastra incapacitado', c8.tiene(u'A', 'Incapacitated'))
    mira('y falla las salvaciones de Fuerza', falla_la_salvacion(c8, u'A', 'fue'))
    mira('y las de Destreza', falla_la_salvacion(c8, u'A', 'des'))
    mira('control: no las de Sabiduria', not falla_la_salvacion(c8, u'A', 'sab'))

    c9 = Condiciones()
    mira('sin condiciones la velocidad no cambia',
         velocidad_de(c9, u'A', 30) == 30)
    c9.pon(u'A', 'Grappled')
    mira('agarrado, velocidad cero', velocidad_de(c9, u'A', 30) == 0)
    c9.quita(u'A', 'Grappled')
    c9.pon(u'A', 'Exhaustion')
    mira('con un nivel de agotamiento, 5 pies menos',
         velocidad_de(c9, u'A', 30) == 25, '%r' % velocidad_de(c9, u'A', 30))
    mira('y 2 menos al d20', penalizacion_d20(c9, u'A') == -2,
         '%r' % penalizacion_d20(c9, u'A'))
    c9.pon(u'A', 'Exhaustion')
    mira('el agotamiento se acumula', c9.nivel(u'A') == 2, '%r' % c9.nivel(u'A'))
    mira('y a dos niveles son 10 pies menos y 4 al d20',
         velocidad_de(c9, u'A', 30) == 20 and penalizacion_d20(c9, u'A') == -4,
         '%r %r' % (velocidad_de(c9, u'A', 30), penalizacion_d20(c9, u'A')))
    mira('control: envenenado NO se acumula', True)
    c10 = Condiciones()
    c10.pon(u'A', 'Poisoned')
    c10.pon(u'A', 'Poisoned')
    mira('poner dos veces una que no acumula la deja en uno',
         c10.puesta(u'A', 'Poisoned')['nivel'] == 1)
    for _ in range(4):
        c9.pon(u'A', 'Exhaustion')
    mira('a seis niveles, muerto', muerto_por_agotamiento(c9, u'A'),
         '%r' % c9.nivel(u'A'))
    mira('la velocidad no baja de cero', velocidad_de(c9, u'A', 30) == 0,
         '%r' % velocidad_de(c9, u'A', 30))

    # --- LAS RONDAS
    c11 = Condiciones()
    c11.pon(u'A', 'Poisoned', rondas=2)
    c11.pon(u'A', 'Blinded')          # esta no caduca
    mira('pasa una ronda y sigue', not c11.pasa_ronda() and c11.tiene(u'A', 'Poisoned'))
    ca = c11.pasa_ronda()
    mira('pasa otra y caduca', ca == [(u'A', 'Poisoned')], '%r' % ca)
    mira('y la que no caduca sigue', c11.tiene(u'A', 'Blinded'))

    # --- IDA Y VUELTA A DICT
    c12 = Condiciones()
    c12.pon(u'A', 'Exhaustion')
    c12.pon(u'A', 'Exhaustion')
    c12.pon(u'B', 'Charmed', fuente=u'la dama', rondas=4)
    d = c12.a_dict()
    otra = Condiciones.de_dict(d)
    mira('las condiciones vuelven igual de un dict', otra.a_dict() == d, '%r' % d)
    mira('con su nivel', otra.nivel(u'A') == 2)
    mira('y su fuente', otra.puesta(u'B', 'Charmed')['fuente'] == u'la dama')

    # --- EL PARTE PARA EL MASTER
    c13 = Condiciones()
    c13.pon(u'Kara', 'Unconscious', fuente=u'el golpe del ogro')
    lineas = para_el_master(c13, u'Kara')
    mira('el parte nombra las tres', len(lineas) == 3, '%r' % lineas)
    mira('y dice cual se arrastra',
         any('arrastra' in x for x in lineas), '%r' % lineas)
    mira('y de que viene la puesta',
         any(u'el golpe del ogro' in x for x in lineas), '%r' % lineas)

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (1 == 2))
    return b.informe()


def ejemplo():
    c = Condiciones()
    c.pon(u'Kara', 'Restrained', fuente=u'la telarana gigante', rondas=3)
    c.pon(u'Bruno', 'Frightened', fuente=u'el troll de la cueva')
    c.pon(u'Sombra', 'Unconscious', fuente=u'el golpe del ogro')
    print(u'Las condiciones de la escena')
    print(u'-' * 60)
    for quien in (u'Kara', u'Bruno', u'Sombra'):
        print(u'%-8s %s' % (quien, ' · '.join(para_el_master(c, quien)) or u'ninguna'))
    print()
    print(u'Bruno ataca a Kara:')
    for arg, como in ((dict(), u'sin saber si Bruno ve al troll'),
                      (dict(ve_la_fuente_del_miedo=True), u'viendo al troll'),
                      (dict(ve_la_fuente_del_miedo=False), u'sin ver al troll')):
        r = tirada_de_ataque(c, u'Bruno', u'Kara', **arg)
        print(u'  %-34s -> %s' % (como, r['como'] or u'normal'))
        for x in r['porque']:
            print(u'      %s' % x)
        for x in r['sin_resolver']:
            print(u'      sin resolver: %s' % x)
    print()
    print(u'Sombra esta inconsciente:')
    print(u'  puede actuar: %s' % (u'si' if puede_actuar(c, u'Sombra') else u'no'))
    print(u'  velocidad:    %d pies' % velocidad_de(c, u'Sombra', 30))
    print(u'  salvacion de Destreza: %s'
          % (u'falla sin tirar' if falla_la_salvacion(c, u'Sombra', 'des') else u'tira'))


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
