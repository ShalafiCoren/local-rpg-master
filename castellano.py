# -*- coding: utf-8 -*-
"""Todo lo que lee quien juega, en castellano. Aquí se traduce; en ningún otro sitio.

Las piezas de reglas guardan los nombres del documento en inglés, porque son la llave del
catálogo, y las habilidades sin tilde. Eso no se toca: se traduce al salir a la pantalla.

Los nombres son los OFICIALES, de la traducción española del SRD 5.2.1: `datos/castellano.json`
los empareja por sus cifras, no a ojo (lo hace `extrae_castellano.py`). Lo que no esté en el
documento va en `PROPIOS`.

    python castellano.py "Fireball"
    python castellano.py --prueba
"""

import io
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
from ficha import CARACTERISTICAS, HABILIDADES                        # noqa: E402

HABILIDAD = {u'Investigacion': u'Investigación', u'Religion': u'Religión', u'Percepcion': u'Percepción', u'Engano': u'Engaño',
             u'Intimidacion': u'Intimidación', u'Interpretacion': u'Interpretación', u'Persuasion': u'Persuasión',
             u'Juego de Manos': u'Juego de manos', u'Trato con Animales': u'Trato con animales'}
CARACTERISTICA = {u'Constitucion': u'Constitución', u'Sabiduria': u'Sabiduría'}
CONDICION = {'Blinded': u'Cegado', 'Charmed': u'Hechizado', 'Deafened': u'Ensordecido', 'Exhaustion': u'Cansancio',
             'Frightened': u'Asustado', 'Grappled': u'Agarrado', 'Incapacitated': u'Incapacitado', 'Invisible': u'Invisible',
             'Paralyzed': u'Paralizado', 'Petrified': u'Petrificado', 'Poisoned': u'Envenenado', 'Prone': u'Derribado',
             'Restrained': u'Apresado', 'Stunned': u'Aturdido', 'Unconscious': u'Inconsciente'}
DANO = {'Acid': u'de ácido', 'Bludgeoning': u'contundente', 'Cold': u'de frío', 'Fire': u'de fuego', 'Force': u'de fuerza',
        'Lightning': u'de relámpago', 'Necrotic': u'necrótico', 'Piercing': u'perforante', 'Poison': u'de veneno',
        'Psychic': u'psíquico', 'Radiant': u'radiante', 'Slashing': u'cortante', 'Thunder': u'de trueno'}
# En femenino, para quien lo es. Lo que acaba en -ado o -ido cambia solo; esto, no.
PROPIOS = {}
_DICHO = {}


def _todo():
    if not _DICHO:
        r = os.path.join(AQUI, 'datos', 'castellano.json')
        _DICHO.update(json.load(io.open(r, encoding='utf-8')) if os.path.exists(r) else {'': {}})
    return _DICHO


def di(nombre, grupo=None):
    """El nombre en castellano de un arma, un conjuro o una criatura. Lo que no esté sale igual."""
    if nombre in PROPIOS:
        return PROPIOS[nombre]
    d = _todo()
    for g in ([grupo] if grupo else sorted(d)):
        if nombre in d.get(g, {}):
            return d[g][nombre]
    return nombre


def habilidad(h):
    return HABILIDAD.get(h, h)


def caracteristica(clave):
    n = dict(CARACTERISTICAS).get(clave, clave)
    return CARACTERISTICA.get(n, n)


def condicion(c, ella=False):
    n = CONDICION.get(c, c)
    return re.sub('([ai]d)o$', r'\1a', n) if ella else n


def dano(tipo):
    return DANO.get(tipo, tipo or u'')


def metros(casillas):
    """Una casilla son metro y medio, como en el documento español."""
    m = casillas * 1.5
    return (u'%d' % m if m == int(m) else (u'%.1f' % m).replace('.', ',')) + u' m'


def lista(cosas):
    cosas = [c for c in cosas if c]
    return u'' if not cosas else cosas[0] if len(cosas) == 1 else u', '.join(cosas[:-1]) + (
        u' e ' if re.match(u'(?i)h?i(?!e)', cosas[-1]) else u' y ') + cosas[-1]


def prueba_todo():
    b = Banco()
    mira = b.mira
    mira('todas las habilidades salen con su tilde',
         [habilidad(h) for h, _ in HABILIDADES if re.search(r'(acion|asion|igion|pcion|Engano)$', habilidad(h))] == [])
    mira('y las características', caracteristica('con') == u'Constitución' and caracteristica('fue') == u'Fuerza')
    mira('derribada, si es ella', condicion('Prone', True) == u'Derribada' and condicion('Prone') == u'Derribado')
    mira('inconsciente no cambia', condicion('Unconscious', True) == u'Inconsciente')
    mira('seis casillas son nueve metros', metros(6) == u'9 m' and metros(1) == u'1,5 m')
    mira('las listas acaban en «y»', lista([u'a', u'b', u'c']) == u'a, b y c' and lista([u'uno']) == u'uno' and lista([]) == u'')
    mira('y en «e» delante de «i»', lista([u'Kara', u'Inés']) == u'Kara e Inés' and lista([u'agua', u'hielo']) == u'agua y hielo')
    d = _todo()
    if '' in d:
        mira('falta datos/castellano.json', False)
        return b.informe()
    from condiciones import nombres
    from inventario import catalogo as cosas
    from magia import catalogo as conjuros
    from reglas import catalogo_criaturas
    for que, todos, grupos in (('conjuros', conjuros(), ['conjuros']), ('criaturas', catalogo_criaturas(), ['criaturas']),
                               ('armas y armaduras', cosas(), ['armas', 'armaduras']), ('condiciones', nombres(), ['condiciones'])):
        faltan = [n for n in todos if not any(n in d.get(g, {}) for g in grupos)]
        mira('%s: los %d tienen nombre español' % (que, len(list(todos))), not faltan, '%d sin él: %r' % (len(faltan), faltan[:4]))
    mira('las condiciones de aquí son las del documento',
         all(d['condiciones'].get(k) == v for k, v in CONDICION.items()),
         '%r' % [(k, v, d['condiciones'].get(k)) for k, v in CONDICION.items() if d['condiciones'].get(k) != v][:5])
    raros = [v for g in d.values() for v in g.values() if re.search(u'[\u00ad\n\t]|  |- ', v)]
    mira('ningún nombre lleva guiones de corte ni espacios de más', not raros, '%r' % raros[:4])
    mira('Bola de fuego es Bola de fuego', di('Fireball') == u'Bola de fuego')
    mira('control: lo que no existe sale tal cual', di('Nombrequenoexiste') == 'Nombrequenoexiste')
    return b.informe()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--prueba' in sys.argv:
        raise SystemExit(corre(prueba_todo))
    for a in sys.argv[1:]:
        print(a, '->', di(a))
