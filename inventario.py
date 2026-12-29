# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            el inventario: que lleva cada uno, cuanto pesa y que va puesto
  MONEDAS           las cinco del SRD, con su valor relativo al oro
  POR_MONEDA_LIBRA  cincuenta monedas pesan una libra, lo dice el SRD
  catalogo()        armas y armaduras del SRD, juntas y por nombre
  Inventario        lo que lleva un personaje. Lo que se calcula no se guarda
  prueba_todo()     los controles
  main()            linea de ordenes

---

El inventario, con peso de verdad.

POR QUE PROPIO Y NO UNA LIBRERIA. Medido: en npm hay exactamente **un**
paquete con peso y capacidad de carga, y tiene 1 estrella y 20 descargas al mes; en PyPI
hay uno, en alfa y con licencia que contagia. Lo que si tiene usuarios limita por numero
de objetos, no por peso. Adoptar cualquiera de los dos es adoptar su mantenimiento.
Sumar peso por cantidad son cien lineas.

LAS DOS REGLAS QUE LO SOSTIENEN, leidas en el SRD y no de memoria:

  - se lleva encima **Fuerza x 15** libras, y eso cambia con el tamano de la criatura
  - *"A coin weighs about a third of an ounce, so fifty coins weigh a pound"*

EL DINERO PESA, y es el detalle que casi nadie implementa. Mil monedas de oro son veinte
libras: con Fuerza 10 eso ya es el 13 % de lo que se puede cargar. Si el dinero no pesa,
el inventario miente justo cuando la partida se pone interesante.

LO QUE VA PUESTO SE MARCA, NO SE SACA. Una armadura equipada sigue pesando. Solo cambia
que cuenta para la clase de armadura.

    python inventario.py --ejemplo     una mochila de ejemplo con sus cuentas
    python inventario.py --prueba      pasa los controles
"""

import io
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
from ficha import Ficha, catalogo_armaduras                           # noqa: E402

DATOS = os.path.join(AQUI, 'datos')

# las cinco del SRD, con lo que vale cada una en piezas de oro
MONEDAS = [('pp', u'platino', 10.0), ('gp', u'oro', 1.0), ('ep', u'electro', 0.5),
           ('sp', u'plata', 0.1), ('cp', u'cobre', 0.01)]
VALOR = dict((c, v) for c, _, v in MONEDAS)
POR_MONEDA_LIBRA = 50.0

# las ranuras: en cada una cabe una cosa
RANURAS = (u'mano principal', u'mano secundaria', u'cuerpo', u'cabeza')

_catalogo = {}


def catalogo():
    """Armas y armaduras del SRD, en un solo diccionario por nombre.

    Se juntan a proposito: quien mete algo en la mochila no tiene por que saber de que
    tabla del PDF salio. Cada entrada conserva su `familia` para quien si lo necesite.
    """
    if not _catalogo:
        for familia, fichero in (('arma', 'armas.json'), ('armadura', 'armaduras.json')):
            ruta = os.path.join(DATOS, fichero)
            if not os.path.exists(ruta):
                raise SystemExit('falta %s. Corre antes: python extrae_srd.py' % ruta)
            for x in json.load(io.open(ruta, encoding='utf-8')):
                entrada = dict(x)
                entrada['familia'] = familia
                _catalogo[x['nombre']] = entrada
    return _catalogo


class Inventario(object):
    """Lo que lleva encima un personaje: objetos, lo equipado y el dinero."""

    def __init__(self, objetos=None, monedas=None):
        self.objetos = []
        for o in (objetos or []):
            self.objetos.append(dict(o))
        self.monedas = dict((c, 0) for c, _, _ in MONEDAS)
        for c, n in (monedas or {}).items():
            if c not in self.monedas:
                raise ValueError('moneda desconocida: %r' % c)
            self.monedas[c] = int(n)

    # -------------------------------------------------------------- objetos
    def _busca(self, nombre):
        for o in self.objetos:
            if o['nombre'] == nombre:
                return o
        return None

    def mete(self, nombre, cantidad=1, peso_lb=None, ranura=None):
        """Mete algo. Si esta en el catalogo del SRD, coge de ahi peso y precio.

        UN OBJETO DE FUERA DEL CATALOGO TIENE QUE TRAER SU PESO. Poner cero por defecto
        haria que una mochila llena de cosas inventadas no pesara nada, y el aviso de
        sobrecarga no saltaria nunca. Es un fallo que no da error: el numero sale y
        miente.
        """
        if cantidad < 1:
            raise ValueError('cantidad tiene que ser 1 o mas: %r' % cantidad)
        ficha_cat = catalogo().get(nombre)
        if ficha_cat is None and peso_lb is None:
            raise ValueError('%r no esta en el catalogo del SRD: dime cuanto pesa'
                             % nombre)
        ya = self._busca(nombre)
        if ya:
            ya['cantidad'] += cantidad
            return ya
        o = {'nombre': nombre, 'cantidad': cantidad,
             'peso_lb': float(peso_lb if peso_lb is not None
                              else ficha_cat.get('peso_lb', 0)),
             'equipado': False, 'ranura': ranura,
             'del_srd': ficha_cat is not None}
        if ficha_cat:
            o['familia'] = ficha_cat.get('familia')
            o['precio'] = ficha_cat.get('precio')
            o['moneda'] = ficha_cat.get('moneda')
        self.objetos.append(o)
        return o

    def saca(self, nombre, cantidad=1):
        """Quita. Si se queda a cero, desaparece de la lista."""
        o = self._busca(nombre)
        if o is None:
            raise ValueError('no lleva %r' % nombre)
        if cantidad > o['cantidad']:
            raise ValueError('lleva %d de %r y quieres sacar %d'
                             % (o['cantidad'], nombre, cantidad))
        o['cantidad'] -= cantidad
        if o['cantidad'] == 0:
            self.objetos.remove(o)
        return o['cantidad']

    def equipa(self, nombre, ranura):
        """Pone algo en una ranura. Si habia otra cosa, sale de la ranura, no de la
        mochila."""
        if ranura not in RANURAS:
            raise ValueError('ranura desconocida: %r. Las que hay: %s'
                             % (ranura, ', '.join(RANURAS)))
        o = self._busca(nombre)
        if o is None:
            raise ValueError('no lleva %r' % nombre)
        for otro in self.objetos:
            if otro.get('ranura') == ranura and otro['equipado']:
                otro['equipado'] = False
                otro['ranura'] = None
        o['equipado'] = True
        o['ranura'] = ranura
        return o

    def desequipa(self, nombre):
        o = self._busca(nombre)
        if o is None:
            raise ValueError('no lleva %r' % nombre)
        o['equipado'] = False
        o['ranura'] = None
        return o

    def equipado_en(self, ranura):
        for o in self.objetos:
            if o['equipado'] and o.get('ranura') == ranura:
                return o
        return None

    # -------------------------------------------------------------- dinero
    def cobra(self, moneda, cantidad):
        if moneda not in self.monedas:
            raise ValueError('moneda desconocida: %r' % moneda)
        self.monedas[moneda] += int(cantidad)
        return self.monedas[moneda]

    def paga(self, moneda, cantidad):
        if moneda not in self.monedas:
            raise ValueError('moneda desconocida: %r' % moneda)
        if self.monedas[moneda] < cantidad:
            raise ValueError('lleva %d %s y quiere pagar %d'
                             % (self.monedas[moneda], moneda, cantidad))
        self.monedas[moneda] -= int(cantidad)
        return self.monedas[moneda]

    def en_oro(self):
        """Todo el dinero convertido a piezas de oro."""
        return round(sum(n * VALOR[c] for c, n in self.monedas.items()), 2)

    def cuantas_monedas(self):
        return sum(self.monedas.values())

    # -------------------------------------------------------------- pesos
    def peso_objetos(self):
        return round(sum(o['peso_lb'] * o['cantidad'] for o in self.objetos), 3)

    def peso_monedas(self):
        return round(self.cuantas_monedas() / POR_MONEDA_LIBRA, 3)

    def peso(self):
        return round(self.peso_objetos() + self.peso_monedas(), 3)

    def sobra(self, personaje):
        """Cuanto margen de carga le queda. Negativo significa pasado de peso."""
        return round(personaje.capacidad() - self.peso(), 3)

    def sobrecargado(self, personaje):
        return self.peso() > personaje.capacidad()

    def resumen(self, personaje=None):
        r = {'objetos': len(self.objetos),
             'piezas': sum(o['cantidad'] for o in self.objetos),
             'peso_objetos': self.peso_objetos(),
             'peso_monedas': self.peso_monedas(), 'peso': self.peso(),
             'en_oro': self.en_oro(),
             'equipado': dict((ra, (self.equipado_en(ra) or {}).get('nombre'))
                              for ra in RANURAS)}
        if personaje is not None:
            r['capacidad'] = personaje.capacidad()
            r['sobra'] = self.sobra(personaje)
            r['sobrecargado'] = self.sobrecargado(personaje)
        return r

    # -------------------------------------------------------------- disco
    def a_dict(self):
        return {'objetos': [dict(o) for o in self.objetos],
                'monedas': dict(self.monedas)}

    @classmethod
    def de_dict(cls, d):
        return cls(objetos=d.get('objetos'), monedas=d.get('monedas'))


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira

    kara = Ficha(u'Kara', caracteristicas={'fue': 16})     # capacidad 240 lb

    # --- el catalogo
    cat = catalogo()
    mira('el catalogo junta armas y armaduras', len(cat) == 37 + 13, '%d' % len(cat))
    mira('la daga esta y es un arma', cat['Dagger']['familia'] == 'arma')
    mira('la cota de malla esta y es armadura',
         cat['Chain Mail']['familia'] == 'armadura')

    # --- meter y sacar
    inv = Inventario()
    inv.mete('Dagger')
    mira('meter una daga deja un objeto', len(inv.objetos) == 1)
    mira('la daga pesa 1 libra', inv.peso_objetos() == 1, '%r' % inv.peso_objetos())
    inv.mete('Dagger', 4)
    mira('meter mas apila en el mismo objeto', len(inv.objetos) == 1)
    mira('cinco dagas pesan 5', inv.peso_objetos() == 5, '%r' % inv.peso_objetos())
    inv.saca('Dagger', 3)
    mira('sacar tres deja dos', inv._busca('Dagger')['cantidad'] == 2)
    inv.saca('Dagger', 2)
    mira('al llegar a cero desaparece', inv.objetos == [])

    # --- lo que tiene que fallar
    for mal, que in (
            (lambda: inv.mete('Espada Laser'), 'un objeto de fuera sin peso'),
            (lambda: inv.mete('Dagger', 0), 'cantidad cero'),
            (lambda: inv.saca('Dagger'), 'sacar lo que no lleva'),
            (lambda: inv.equipa('Dagger', u'sombrero'), 'una ranura inventada'),
            (lambda: Inventario(monedas={'xx': 3}), 'una moneda inventada')):
        try:
            mal()
            mira('rechaza %s' % que, False, 'no levanto error')
        except ValueError:
            mira('rechaza %s' % que, True)

    # UN OBJETO DE FUERA DEL CATALOGO SI ENTRA, SI TRAE SU PESO
    inv.mete(u'Cuerda del abuelo', 1, peso_lb=10)
    mira('un objeto de fuera con su peso si entra', inv.peso_objetos() == 10)
    mira('y queda marcado como de fuera del SRD',
         inv._busca(u'Cuerda del abuelo')['del_srd'] is False)
    inv.saca(u'Cuerda del abuelo')

    # --- EL DINERO PESA
    inv = Inventario(monedas={'gp': 50})
    mira('cincuenta monedas pesan una libra', inv.peso_monedas() == 1,
         '%r' % inv.peso_monedas())
    inv.cobra('gp', 950)
    mira('mil monedas pesan veinte libras', inv.peso_monedas() == 20,
         '%r' % inv.peso_monedas())
    mira('mil de oro valen mil en oro', inv.en_oro() == 1000)
    inv.cobra('sp', 100)
    mira('cien de plata valen diez de oro', inv.en_oro() == 1010, '%r' % inv.en_oro())
    mira('y el peso sube con ellas', inv.peso_monedas() == 22, '%r' % inv.peso_monedas())
    inv.paga('gp', 1000)
    mira('pagar descuenta', inv.monedas['gp'] == 0)
    try:
        inv.paga('gp', 1)
        mira('no se puede pagar lo que no se tiene', False, 'no levanto error')
    except ValueError:
        mira('no se puede pagar lo que no se tiene', True)

    # --- capacidad
    inv = Inventario()
    inv.mete('Chain Mail')              # 55 lb
    inv.mete('Shield')                  # 6 lb
    inv.mete('Longsword')               # 3 lb
    mira('la armadura, el escudo y la espada pesan 64', inv.peso() == 64,
         '%r' % inv.peso())
    mira('con Fuerza 16 sobran 176 libras', inv.sobra(kara) == 176,
         '%r' % inv.sobra(kara))
    mira('no va sobrecargado', not inv.sobrecargado(kara))
    inv.mete('Plate Armor', 3)          # 65 x 3 = 195 mas
    mira('con tres armaduras completas SI va sobrecargado', inv.sobrecargado(kara))
    mira('y el margen sale negativo', inv.sobra(kara) < 0, '%r' % inv.sobra(kara))

    # el caso que solo se ve si el dinero pesa
    flojo = Ficha(u'Flojo', caracteristicas={'fue': 8})   # capacidad 120
    inv = Inventario(monedas={'gp': 6000})                # 120 libras justas
    mira('6.000 monedas pesan 120 libras', inv.peso() == 120)
    mira('con Fuerza 8 eso es justo el limite', not inv.sobrecargado(flojo))
    inv.cobra('gp', 1)
    mira('una moneda mas y ya va pasado', inv.sobrecargado(flojo))

    # --- ranuras
    inv = Inventario()
    inv.mete('Longsword')
    inv.mete('Dagger')
    inv.mete('Chain Mail')
    inv.equipa('Longsword', u'mano principal')
    mira('la espada queda en la mano principal',
         inv.equipado_en(u'mano principal')['nombre'] == 'Longsword')
    inv.equipa('Dagger', u'mano principal')
    mira('la daga la sustituye', inv.equipado_en(u'mano principal')['nombre'] == 'Dagger')
    mira('la espada sigue en la mochila', inv._busca('Longsword') is not None)
    mira('pero ya no esta equipada', inv._busca('Longsword')['equipado'] is False)
    mira('en cada ranura hay una cosa como mucho',
         sum(1 for o in inv.objetos if o['equipado']) == 1)
    inv.equipa('Chain Mail', u'cuerpo')
    mira('el cuerpo y la mano son ranuras distintas',
         inv.equipado_en(u'cuerpo')['nombre'] == 'Chain Mail'
         and inv.equipado_en(u'mano principal')['nombre'] == 'Dagger')

    # LO EQUIPADO SIGUE PESANDO. Es el error tipico: sacarlo del peso al ponerselo.
    antes = inv.peso()
    inv.desequipa('Chain Mail')
    mira('desequipar no cambia el peso', inv.peso() == antes, '%r %r' % (antes, inv.peso()))

    # --- ida y vuelta a disco
    inv = Inventario()
    inv.mete('Longsword', 2)
    inv.mete(u'Pocion rara', 3, peso_lb=0.5)
    inv.cobra('gp', 30)
    inv.equipa('Longsword', u'mano principal')
    d = inv.a_dict()
    otro = Inventario.de_dict(d)
    mira('el inventario vuelve igual de disco', otro.a_dict() == d)
    mira('y sus cuentas tambien', otro.resumen(kara) == inv.resumen(kara))
    mira('lo equipado sobrevive al disco',
         otro.equipado_en(u'mano principal')['nombre'] == 'Longsword')
    mira('el peso es 2x3 + 3x0,5 + 30/50', otro.peso() == 8.1, '%r' % otro.peso())

    # --- CONTROL POSITIVO
    mira('control: un peso mal sumado se ve', not (otro.peso() == 8.0))

    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        kara = Ficha(u'Kara', nivel=5, caracteristicas={'fue': 16, 'des': 14},
                     armadura='Chain Mail', escudo=True)
        inv = Inventario(monedas={'gp': 120, 'sp': 45})
        inv.mete('Chain Mail')
        inv.mete('Shield')
        inv.mete('Longsword')
        inv.mete('Dagger', 2)
        inv.mete(u'Raciones de un dia', 5, peso_lb=2)
        inv.equipa('Chain Mail', u'cuerpo')
        inv.equipa('Longsword', u'mano principal')
        inv.equipa('Shield', u'mano secundaria')
        r = inv.resumen(kara)
        print(u'Mochila de %s' % kara.nombre)
        for o in inv.objetos:
            marca = u'  [%s]' % o['ranura'] if o['equipado'] else u''
            print(u'  %-22s x%-2d %6.2f lb%s'
                  % (o['nombre'], o['cantidad'], o['peso_lb'] * o['cantidad'], marca))
        print(u'  %-22s      %6.2f lb   (%d monedas, %.2f en oro)'
              % (u'dinero', r['peso_monedas'], inv.cuantas_monedas(), r['en_oro']))
        print(u'\n  peso total %.2f de %g libras   sobran %.2f'
              % (r['peso'], r['capacidad'], r['sobra']))
        print(u'  clase de armadura %d' % kara.ca())
        if r['sobrecargado']:
            print(u'  AVISO: va pasado de peso')
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python inventario.py --ejemplo\n    python inventario.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
