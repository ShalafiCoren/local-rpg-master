# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES                la ficha de personaje: caracteristicas, habilidades y cuentas
  CARACTERISTICAS       las seis, con su nombre corto y largo
  HABILIDADES           las 18 del SRD, cada una con la caracteristica que usa
  modificador()         de una puntuacion sale el modificador
  competencia()         el bono de competencia por nivel
  catalogo_armaduras()  el catalogo extraido del SRD, cacheado
  tabla_capacidad()     el multiplicador de carga por tamano, cacheado
  Ficha                 una ficha. Lo que se calcula no se guarda
  prueba_todo()         los controles
  main()                linea de ordenes
  lee_datos()          Lee `datos/<nombre>.json` y lo cachea. ES EL UNICO CARGADOR DE LA CARPETA.
---

La ficha de personaje, con las cuentas de las reglas de 5E.

LO QUE SE CALCULA NO SE GUARDA. El modificador sale de la puntuacion, la clase de
armadura sale de lo que lleva puesto y la carga sale de la Fuerza. Guardar cualquiera de
esos numeros crea dos verdades que se separan solas: alguien sube la Fuerza y la carga
se queda en el valor viejo, sin que nada avise.

LAS REGLAS SALEN DEL SRD, NO DE MI MEMORIA. Las armaduras y la tabla de carga se
extraen del PDF con `extrae_srd.py`. Las formulas —modificador, competencia, percepcion
pasiva— van escritas aqui porque son una linea cada una, y cada una tiene su control con
valores que se pueden mirar en el documento.

QUE NO LLEVA, y se dice para que nadie lo suponga: clases, subclases, conjuros, dotes y
rasgos de especie. Eso es el siguiente escalon y necesita mas datos del SRD. Con lo que
hay ya se puede tirar una prueba de habilidad, calcular la clase de armadura, saber
cuanto se puede cargar y ordenar una iniciativa.

    python ficha.py --ejemplo      ensena una ficha de ejemplo con sus cuentas
    python ficha.py --prueba       pasa los controles
"""

import io
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(AQUI, 'datos')

# EL HERMANO SE IMPORTA POR RUTA ABSOLUTA Y A PROPOSITO. Estos modulos se corren con
# `python -P`, que NO pone el directorio del script en la ruta de busqueda; sin esta
# linea, `import banco` falla al ejecutarlo asi. Se anade este directorio y solo este,
# que es conocido, en vez de volver a abrir la puerta del directorio actual.
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402

CARACTERISTICAS = [
    ('fue', u'Fuerza'),
    ('des', u'Destreza'),
    ('con', u'Constitucion'),
    ('int', u'Inteligencia'),
    ('sab', u'Sabiduria'),
    ('car', u'Carisma'),
]
CLAVES = [c for c, _ in CARACTERISTICAS]

# LAS 18 DEL SRD. Una por linea, con la caracteristica que usa.
HABILIDADES = [
    (u'Atletismo', 'fue'),
    (u'Acrobacias', 'des'),
    (u'Juego de Manos', 'des'),
    (u'Sigilo', 'des'),
    (u'Arcanos', 'int'),
    (u'Historia', 'int'),
    (u'Investigacion', 'int'),
    (u'Naturaleza', 'int'),
    (u'Religion', 'int'),
    (u'Trato con Animales', 'sab'),
    (u'Perspicacia', 'sab'),
    (u'Medicina', 'sab'),
    (u'Percepcion', 'sab'),
    (u'Supervivencia', 'sab'),
    (u'Engano', 'car'),
    (u'Intimidacion', 'car'),
    (u'Interpretacion', 'car'),
    (u'Persuasion', 'car'),
]
POR_HABILIDAD = dict(HABILIDADES)

TAMANO_DEFECTO = 'pequeno_mediano'

_cache = {}


def lee_datos(nombre):
    """Lee `datos/<nombre>.json` y lo cachea. ES EL UNICO CARGADOR DE LA CARPETA.

    HABIA TRES COPIAS: aqui, en `condiciones.py` y en `magia.py`. Tres copias del mismo
    cargador se separan solas —una cachea, otra no,
    otra avisa distinto cuando falta el fichero— y entonces dos modulos leen el mismo
    JSON con comportamientos que ya no son el mismo.

    Avisa con la orden que hay que correr, que es lo que hace util el fallo: sin esto,
    un fichero que falta sale como `FileNotFoundError` y nadie sabe que lo genera
    `extrae_srd.py`.
    """
    return _lee(nombre)


def _lee(nombre):
    if nombre not in _cache:
        ruta = os.path.join(DATOS, nombre + '.json')
        if not os.path.exists(ruta):
            raise SystemExit('falta %s. Corre antes: python extrae_srd.py' % ruta)
        _cache[nombre] = json.load(io.open(ruta, encoding='utf-8'))
    return _cache[nombre]


def catalogo_armaduras():
    """El catalogo del SRD, indexado por nombre."""
    return dict((a['nombre'], a) for a in _lee('armaduras'))


def tabla_capacidad():
    return _lee('capacidad')


def modificador(puntuacion):
    """De la puntuacion sale el modificador. 10 y 11 dan 0; 8 da -1; 20 da +5.

    `//` en Python redondea hacia abajo tambien con negativos, que es lo que pide la
    regla: una puntuacion de 1 da -5, no -4.
    """
    return (int(puntuacion) - 10) // 2


def competencia(nivel):
    """El bono de competencia. +2 de nivel 1 a 4, y sube uno cada cuatro niveles."""
    nivel = max(1, min(20, int(nivel)))
    return 2 + (nivel - 1) // 4


class Ficha(object):
    """Una ficha. Se construye con lo que se decide; lo demas se calcula."""

    def __init__(self, nombre, nivel=1, caracteristicas=None, competente_en=None,
                 salvaciones=None, tamano=TAMANO_DEFECTO, armadura=None, escudo=False,
                 pg_max=None, pg=None, velocidad=30, pid=None, vision_oscuridad=0,
                 ca_fija=None, pericia=None):
        self.nombre = nombre
        # LA DEFENSA QUE EL DOCUMENTO DA HECHA. Las criaturas del SRD traen su numero y no la
        # armadura de la que sale: sin esto, un caballero de 18 peleaba con 10.
        self.ca_fija = None if ca_fija is None else int(ca_fija)
        self.pid = pid
        self.nivel = max(1, min(20, int(nivel)))
        self.caracteristicas = dict((c, 10) for c in CLAVES)
        for c, v in (caracteristicas or {}).items():
            if c not in self.caracteristicas:
                raise ValueError('caracteristica desconocida: %r' % c)
            self.caracteristicas[c] = int(v)
        self.competente_en = list(competente_en or [])
        for h in self.competente_en:
            if h not in POR_HABILIDAD:
                raise ValueError('habilidad desconocida: %r' % h)
        # PERICIA: la competencia cuenta dos veces. Sin ella no hay picaro que valga.
        self.pericia = list(pericia or [])
        for h in self.pericia:
            if h not in self.competente_en:
                raise ValueError('pericia sin competencia: %r' % h)
        self.salvaciones = list(salvaciones or [])
        for s in self.salvaciones:
            if s not in CLAVES:
                raise ValueError('salvacion desconocida: %r' % s)
        self.tamano = tamano
        self.armadura = armadura
        self.escudo = bool(escudo)
        self.velocidad = velocidad
        # VISION EN LA OSCURIDAD, EN PIES. 0 significa que no la tiene. El SRD lo dice
        # asi: *"you can see in Dim Light within a specified range as if it were Bright
        # Light and in Darkness within that range as if it were Dim Light"*. Lo tipico
        # son 60 pies. Se guarda el alcance aunque la percepcion no use distancias: el dia que
        # haya coordenadas, el dato ya esta y no hay que volver a crear los personajes.
        self.vision_oscuridad = int(vision_oscuridad)
        # LOS PUNTOS DE GOLPE SI SE GUARDAN, porque no se deducen: dependen de la clase
        # y de lo que se tiro al subir de nivel. Lo que no se guarda es el maximo cuando
        # se puede calcular; aqui se acepta y se pone un suelo razonable.
        self.pg_max = int(pg_max) if pg_max is not None else self._pg_por_defecto()
        self.pg = int(pg) if pg is not None else self.pg_max

    def _pg_por_defecto(self):
        """Un maximo de partida para no dejarlo en cero: 8 + Con, y 5 + Con por nivel."""
        return max(1, 8 + self.mod('con') + (self.nivel - 1) * (5 + self.mod('con')))

    # -------------------------------------------------------------- las cuentas
    def mod(self, clave):
        if clave not in self.caracteristicas:
            raise ValueError('caracteristica desconocida: %r' % clave)
        return modificador(self.caracteristicas[clave])

    def competencia(self):
        return competencia(self.nivel)

    def habilidad(self, nombre):
        """El modificador total de una habilidad, con competencia si la tiene."""
        if nombre not in POR_HABILIDAD:
            raise ValueError('habilidad desconocida: %r' % nombre)
        total = self.mod(POR_HABILIDAD[nombre])
        if nombre in self.competente_en:
            total += self.competencia() * (2 if nombre in self.pericia else 1)
        return total

    def salvacion(self, clave):
        total = self.mod(clave)
        if clave in self.salvaciones:
            total += self.competencia()
        return total

    def ca(self):
        """Clase de armadura. Sin armadura son 10 + Destreza.

        El tope de Destreza de las armaduras medias es el detalle que se olvida: con
        Destreza 18 y peto, se suman 2 y no 4.
        """
        if self.ca_fija is not None:
            return self.ca_fija
        des = self.mod('des')
        if not self.armadura:
            base = 10 + des
        else:
            a = catalogo_armaduras().get(self.armadura)
            if a is None:
                raise ValueError('armadura desconocida: %r' % self.armadura)
            base = a['ca_base']
            if a['suma_destreza']:
                tope = a['tope_destreza']
                base += des if tope is None else min(des, tope)
        if self.escudo:
            base += catalogo_armaduras()['Shield']['bono_ca']
        return base

    def estorba_sigilo(self):
        if not self.armadura:
            return False
        return bool(catalogo_armaduras().get(self.armadura, {}).get('estorba_sigilo'))

    def fuerza_insuficiente(self):
        """True si la armadura pide mas Fuerza de la que tiene. En 5.2.1 eso resta
        velocidad, no impide ponersela."""
        if not self.armadura:
            return False
        pide = catalogo_armaduras().get(self.armadura, {}).get('fuerza_minima', 0)
        return bool(pide) and self.caracteristicas['fue'] < pide

    def capacidad(self):
        """Cuanto puede llevar encima, en libras."""
        t = tabla_capacidad().get(self.tamano)
        if t is None:
            raise ValueError('tamano desconocido: %r' % self.tamano)
        return self.caracteristicas['fue'] * t['carga']

    def arrastre(self):
        t = tabla_capacidad().get(self.tamano)
        return self.caracteristicas['fue'] * t['arrastre']

    def iniciativa(self):
        return self.mod('des')

    def percepcion_pasiva(self):
        return 10 + self.habilidad(u'Percepcion')

    def peso_armadura(self):
        p = 0.0
        if self.armadura:
            p += catalogo_armaduras()[self.armadura]['peso_lb']
        if self.escudo:
            p += catalogo_armaduras()['Shield']['peso_lb']
        return p

    # -------------------------------------------------------------- disco
    def a_dict(self):
        """Solo lo que se decide. Lo calculado no viaja, para que no envejezca."""
        return {'nombre': self.nombre, 'pid': self.pid, 'nivel': self.nivel,
                'caracteristicas': dict(self.caracteristicas),
                'competente_en': list(self.competente_en),
                'salvaciones': list(self.salvaciones), 'tamano': self.tamano,
                'armadura': self.armadura, 'escudo': self.escudo,
                'pg_max': self.pg_max, 'pg': self.pg, 'velocidad': self.velocidad,
                'vision_oscuridad': self.vision_oscuridad, 'ca_fija': self.ca_fija,
                'pericia': list(self.pericia)}

    @classmethod
    def de_dict(cls, d):
        return cls(**d)

    def resumen(self):
        """Las cuentas en un diccionario, para la pagina del master."""
        return {'ca': self.ca(), 'iniciativa': self.iniciativa(),
                'competencia': self.competencia(),
                'percepcion_pasiva': self.percepcion_pasiva(),
                'capacidad': self.capacidad(), 'arrastre': self.arrastre(),
                'pg': self.pg, 'pg_max': self.pg_max,
                'estorba_sigilo': self.estorba_sigilo(),
                'fuerza_insuficiente': self.fuerza_insuficiente(),
                'mods': dict((c, self.mod(c)) for c in CLAVES),
                'habilidades': dict((h, self.habilidad(h)) for h, _ in HABILIDADES)}


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira

    # --- modificador: los valores de la tabla del SRD
    tabla = {1: -5, 2: -4, 3: -4, 8: -1, 9: -1, 10: 0, 11: 0, 12: 1,
             15: 2, 16: 3, 18: 4, 20: 5, 30: 10}
    bien = all(modificador(k) == v for k, v in tabla.items())
    mira('el modificador casa con la tabla del SRD', bien,
         '%r' % {k: modificador(k) for k in tabla})
    mira('11 y 10 dan lo mismo', modificador(10) == modificador(11) == 0)

    # --- competencia por nivel
    esperado = {1: 2, 4: 2, 5: 3, 8: 3, 9: 4, 12: 4, 13: 5, 16: 5, 17: 6, 20: 6}
    bien = all(competencia(k) == v for k, v in esperado.items())
    mira('la competencia sube cada cuatro niveles', bien,
         '%r' % {k: competencia(k) for k in esperado})

    # --- las 18 habilidades
    mira('hay 18 habilidades', len(HABILIDADES) == 18, '%d' % len(HABILIDADES))
    mira('no hay habilidades repetidas', len(POR_HABILIDAD) == 18)
    reparto = {}
    for _, c in HABILIDADES:
        reparto[c] = reparto.get(c, 0) + 1
    mira('el reparto por caracteristica es el del SRD',
         reparto == {'fue': 1, 'des': 3, 'int': 5, 'sab': 5, 'car': 4},
         '%r' % reparto)
    mira('Constitucion no tiene habilidades', 'con' not in reparto)

    # --- una ficha concreta, con cuentas que se pueden repasar a mano
    p = Ficha(u'Kara', nivel=5,
              caracteristicas={'fue': 16, 'des': 14, 'con': 15,
                               'int': 10, 'sab': 12, 'car': 8},
              competente_en=[u'Atletismo', u'Percepcion', u'Sigilo'],
              salvaciones=['fue', 'con'], armadura='Chain Mail', escudo=True)
    mira('modificadores de Kara', (p.mod('fue'), p.mod('des'), p.mod('car')) == (3, 2, -1),
         '%r' % [p.mod(c) for c in CLAVES])
    mira('competencia de nivel 5 es +3', p.competencia() == 3)
    mira('Atletismo con competencia es +6', p.habilidad(u'Atletismo') == 6,
         '%d' % p.habilidad(u'Atletismo'))
    mira('Acrobacias sin competencia es +2', p.habilidad(u'Acrobacias') == 2)
    mira('salvacion de Fuerza con competencia es +6', p.salvacion('fue') == 6)
    mira('salvacion de Destreza sin competencia es +2', p.salvacion('des') == 2)
    mira('percepcion pasiva es 10 + 1 + 3', p.percepcion_pasiva() == 14,
         '%d' % p.percepcion_pasiva())

    # --- LA CLASE DE ARMADURA, que es donde se cuelan los errores
    mira('cota de malla y escudo son 18', p.ca() == 18, '%d' % p.ca())
    mira('la cota de malla NO suma Destreza', Ficha('x', caracteristicas={'des': 20},
                                                    armadura='Chain Mail').ca() == 16)
    mira('sin armadura son 10 + Destreza',
         Ficha('x', caracteristicas={'des': 16}).ca() == 13)
    mira('con armadura ligera suma toda la Destreza',
         Ficha('x', caracteristicas={'des': 20}, armadura='Leather Armor').ca() == 16)
    # el tope de las medias: Destreza 20 son +5, pero el peto solo deja +2
    mira('el peto topa la Destreza en +2',
         Ficha('x', caracteristicas={'des': 20}, armadura='Breastplate').ca() == 16,
         '%d' % Ficha('x', caracteristicas={'des': 20}, armadura='Breastplate').ca())
    mira('el escudo suma 2',
         Ficha('x', armadura='Leather Armor', escudo=True).ca()
         - Ficha('x', armadura='Leather Armor').ca() == 2)

    # --- la carga
    mira('Fuerza 16 lleva 240 libras', p.capacidad() == 240, '%r' % p.capacidad())
    mira('Fuerza 16 arrastra 480', p.arrastre() == 480)
    mira('un diminuto con Fuerza 8 lleva 60',
         Ficha('x', caracteristicas={'fue': 8}, tamano='diminuto').capacidad() == 60)
    mira('la armadura y el escudo pesan 61 libras', p.peso_armadura() == 61,
         '%r' % p.peso_armadura())

    # --- avisos
    mira('la cota de malla estorba el sigilo', p.estorba_sigilo())
    mira('Fuerza 16 basta para la cota de malla', not p.fuerza_insuficiente())
    mira('Fuerza 10 no basta para la cota de malla',
         Ficha('x', caracteristicas={'fue': 10}, armadura='Chain Mail')
         .fuerza_insuficiente())
    mira('el cuero no estorba el sigilo',
         not Ficha('x', armadura='Leather Armor').estorba_sigilo())

    # --- ida y vuelta a disco
    d = p.a_dict()
    q = Ficha.de_dict(d)
    mira('la ficha vuelve igual de disco', q.a_dict() == d)
    mira('y sus cuentas tambien', q.resumen() == p.resumen())
    mira('lo calculado NO se guarda', 'ca' not in d and 'capacidad' not in d,
         '%r' % sorted(d))

    # --- lo que tiene que fallar
    for mal, que in ((lambda: Ficha('x', caracteristicas={'xxx': 10}), 'caracteristica'),
                     (lambda: Ficha('x', competente_en=[u'Volar']), 'habilidad'),
                     (lambda: Ficha('x', salvaciones=['zzz']), 'salvacion')):
        try:
            mal()
            mira('rechaza una %s inventada' % que, False, 'no levanto error')
        except ValueError:
            mira('rechaza una %s inventada' % que, True)
    try:
        Ficha('x', armadura='Armadura de Cristal').ca()
        mira('rechaza una armadura inventada', False, 'no levanto error')
    except ValueError:
        mira('rechaza una armadura inventada', True)

    # --- CONTROL POSITIVO: el banco sabe fallar
    mira('control: un valor mal puesto se ve', not (modificador(10) == 1))

    # --- vision en la oscuridad
    mira('por defecto no se ve en la oscuridad', Ficha('x').vision_oscuridad == 0)
    enano = Ficha('x', vision_oscuridad=60)
    mira('se guarda el alcance en pies', enano.vision_oscuridad == 60)
    mira('y viaja al disco y vuelve',
         Ficha.de_dict(enano.a_dict()).vision_oscuridad == 60)

    # --- los topes de nivel
    mira('nivel 0 se sube a 1', Ficha('x', nivel=0).nivel == 1)
    mira('nivel 99 se baja a 20', Ficha('x', nivel=99).nivel == 20)

    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        p = Ficha(u'Kara', nivel=5,
                  caracteristicas={'fue': 16, 'des': 14, 'con': 15,
                                   'int': 10, 'sab': 12, 'car': 8},
                  competente_en=[u'Atletismo', u'Percepcion', u'Sigilo'],
                  salvaciones=['fue', 'con'], armadura='Chain Mail', escudo=True)
        r = p.resumen()
        print(u'%s, nivel %d' % (p.nombre, p.nivel))
        print(u'  ' + u'  '.join(u'%s %2d (%+d)' % (n[:3].upper(),
                                                    p.caracteristicas[c], p.mod(c))
                                 for c, n in CARACTERISTICAS))
        print(u'  CA %d   iniciativa %+d   competencia +%d   percepcion pasiva %d'
              % (r['ca'], r['iniciativa'], r['competencia'], r['percepcion_pasiva']))
        print(u'  puntos de golpe %d de %d' % (r['pg'], r['pg_max']))
        print(u'  lleva hasta %g libras y arrastra %g' % (r['capacidad'], r['arrastre']))
        print(u'  habilidades con competencia: %s'
              % u', '.join(u'%s %+d' % (h, r['habilidades'][h]) for h in p.competente_en))
        if r['estorba_sigilo']:
            print(u'  aviso: la armadura da desventaja en Sigilo')
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python ficha.py --ejemplo\n    python ficha.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
