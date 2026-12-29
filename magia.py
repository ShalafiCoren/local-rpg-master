# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            los conjuros del SRD y los huecos que cuestan
  ESCUELAS          las ocho, para validar
  catalogo()        los 339 conjuros, por nombre
  conjuro()         la ficha de uno, o error si no existe
  tabla_de_huecos() la tabla de 20 niveles del documento
  huecos_de()       los huecos que le tocan a un personaje de nivel N
  Magia             quien sabe que conjuro y que huecos le quedan
      .aprende .olvida .sabe .conocidos
      .huecos .gastados .libres .gasta .recupera .descanso_largo
      .puede_lanzar .lanza
      .concentra_en .rompe .aguanta
      .a_dict .de_dict
  cd_de_concentracion()  la CD para aguantar la concentracion tras recibir dano
  cd_de_conjuro()   la dificultad de salvacion de un lanzador
  bono_de_ataque()  el bono al ataque con conjuro
  para_el_master()  el parte de lo que le queda a alguien
  prueba_todo()     los controles
  ejemplo()         una escena para verlo funcionando
  main()
  tabla_de_huecos()  La tabla del documento: 20 filas de 9 columnas.
  cd_de_concentracion() La dificultad para aguantar la concentracion tras recibir dano.
  main()             La linea de ordenes. Reconoce `--prueba`, `--ejemplo`.
---

La magia del SRD 5.2.1.

**LOS 339 CONJUROS SALEN DEL PDF Y LA TABLA DE HUECOS TAMBIEN.** Aqui no hay ni un dato
tecleado: `extrae_srd.conjuros()` y `extrae_srd.huecos()` los sacan del documento y este
modulo solo lleva la cuenta.

**Y LA CUENTA ES EL MOTIVO DE QUE ESTO EXISTA.** Medido contra el 27B de esta maquina: de
arbitro pone bien la dificultad **8 de 8**, y siguiendo unas flechas gastadas acierta
**0 de 3**. Un lanzador con cuatro huecos de nivel 1 los gasta y el modelo no se entera.
Asi que el hueco lo descuenta el codigo, y si no queda, `lanza()` **levanta error** en
vez de devolver un aviso que el modelo pueda ignorar.

**UN TRUCO NO GASTA HUECO.** Es nivel 0 y se lanza siempre. Un conjuro de nivel N se
puede lanzar con un hueco de nivel N o mayor, y entonces se aplica su escalado; nunca con
uno menor.

**LO QUE NO ESTA AQUI, Y SE DICE:** preparar conjuros por clase, la magia de pacto del
brujo, los rituales sin gastar hueco, y la concentracion en el combate. Los datos estan
extraidos —`ritual` y `concentracion` vienen de la ficha de cada conjuro— y las reglas
que los usan todavia no.

    python magia.py --prueba
    python magia.py --ejemplo
    python magia.py Fireball        la ficha de un conjuro
"""

import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
# EL CARGADOR ES EL DE `ficha`, NO UNO PROPIO: tres copias del mismo lector de `datos/` en
# tres modulos se separan solas.
from ficha import Ficha, lee_datos                                    # noqa: E402

ESCUELAS = ('Abjuration', 'Conjuration', 'Divination', 'Enchantment', 'Evocation',
            'Illusion', 'Necromancy', 'Transmutation')

_CONJ = {}
_HUE = []


def catalogo():
    """Los 339 conjuros, por nombre. Se lee una vez."""
    if not _CONJ:
        for c in lee_datos('conjuros'):
            _CONJ[c['nombre']] = c
    return _CONJ


def tabla_de_huecos():
    """La tabla del documento: 20 filas de 9 columnas."""
    if not _HUE:
        _HUE.extend(lee_datos('huecos'))
    return _HUE


def conjuro(nombre):
    c = catalogo().get(nombre)
    if c is None:
        raise ValueError('no existe el conjuro %r en el SRD' % nombre)
    return c


def huecos_de(nivel_personaje):
    """Los huecos que le tocan a un lanzador completo de ese nivel.

    Devuelve un dict {nivel_de_hueco: cuantos}, sin los ceros. Fuera de 1..20 levanta
    error en vez de devolver la fila mas parecida: un nivel 0 o un nivel 25 es un fallo
    de quien llama, y taparlo con la fila de al lado lo esconde.
    """
    if not 1 <= int(nivel_personaje) <= 20:
        raise ValueError('el nivel de personaje va de 1 a 20, no %r' % nivel_personaje)
    fila = [h for h in tabla_de_huecos() if h['nivel'] == int(nivel_personaje)][0]
    return dict((i + 1, n) for i, n in enumerate(fila['huecos']) if n)


def cd_de_concentracion(dano):
    """La dificultad para aguantar la concentracion tras recibir dano.

    Literal del SRD: *"The DC equals 10 or half the damage you take, whichever number is
    higher"*. La mitad se redondea hacia abajo, como todas las divisiones del documento.
    """
    return max(10, int(dano) // 2)


class Magia(object):
    """Lo que sabe y lo que le queda a cada lanzador."""

    def __init__(self):
        self.sabidos = {}        # quien -> [nombres]
        self.nivel = {}          # quien -> nivel de personaje
        self.usados = {}         # quien -> {nivel_de_hueco: gastados}
        # QUIEN ESTA CONCENTRADO EN QUE. El campo `concentracion` venia extraido del SRD
        # desde el primer dia y **no lo miraba nadie**: un lanzador podia tener cinco
        # conjuros de concentracion activos a la vez sin que nada se quejara. Un dato
        # extraido y sin regla detras es un fallo que no da error.
        self.concentrando = {}   # quien -> {'conjuro', 'nivel', 'hueco'}

    # ---------------------------------------------------------------- saber
    def aprende(self, quien, nombre, nivel_personaje=None):
        """Le da un conjuro a alguien. El conjuro tiene que existir en el SRD."""
        conjuro(nombre)                      # que exista, o levanta
        lista = self.sabidos.setdefault(quien, [])
        if nombre not in lista:
            lista.append(nombre)
        if nivel_personaje is not None:
            self.pon_nivel(quien, nivel_personaje)
        return nombre

    def olvida(self, quien, nombre):
        lista = self.sabidos.get(quien, [])
        if nombre in lista:
            lista.remove(nombre)
            return True
        return False

    def sabe(self, quien, nombre):
        return nombre in self.sabidos.get(quien, [])

    def conocidos(self, quien, nivel=None):
        """Lo que sabe, ordenado por nivel y nombre. `nivel` filtra por nivel de conjuro."""
        nombres = self.sabidos.get(quien, [])
        fichas = [conjuro(n) for n in nombres]
        if nivel is not None:
            fichas = [c for c in fichas if c['nivel'] == nivel]
        return sorted(fichas, key=lambda c: (c['nivel'], c['nombre']))

    def pon_nivel(self, quien, nivel_personaje):
        huecos_de(nivel_personaje)           # que sea valido
        self.nivel[quien] = int(nivel_personaje)
        return self.nivel[quien]

    # ---------------------------------------------------------------- huecos
    def huecos(self, quien):
        """Los huecos que tiene en total, por su nivel de personaje."""
        if quien not in self.nivel:
            return {}
        return huecos_de(self.nivel[quien])

    def gastados(self, quien):
        return dict(self.usados.get(quien, {}))

    def libres(self, quien):
        """Lo que le queda, por nivel de hueco. Sin los ceros."""
        tiene = self.huecos(quien)
        usa = self.usados.get(quien, {})
        return dict((n, tiene[n] - usa.get(n, 0)) for n in sorted(tiene)
                    if tiene[n] - usa.get(n, 0) > 0)

    def gasta(self, quien, nivel_hueco):
        """Gasta un hueco. SI NO QUEDA, LEVANTA ERROR.

        No devuelve False ni un aviso: si el hueco no esta, la accion no pasa. Un aviso
        es justo lo que el modelo se salta, y esta cuenta existe porque el modelo no la
        lleva.
        """
        libres = self.libres(quien)
        if libres.get(nivel_hueco, 0) <= 0:
            raise ValueError('a %s no le quedan huecos de nivel %d (le quedan: %s)'
                             % (quien, nivel_hueco,
                                ', '.join('%d x%d' % (k, v)
                                          for k, v in sorted(libres.items())) or 'nada'))
        self.usados.setdefault(quien, {})
        self.usados[quien][nivel_hueco] = self.usados[quien].get(nivel_hueco, 0) + 1
        return self.libres(quien)

    def recupera(self, quien, nivel_hueco, cuantos=1):
        """Devuelve huecos gastados. Nunca deja el contador por debajo de cero."""
        usa = self.usados.setdefault(quien, {})
        usa[nivel_hueco] = max(0, usa.get(nivel_hueco, 0) - int(cuantos))
        return self.libres(quien)

    def descanso_largo(self, quien=None):
        """Un descanso largo devuelve TODOS los huecos. Es la regla del documento."""
        for q in ([quien] if quien else list(self.usados)):
            self.usados[q] = {}
        return True

    # ---------------------------------------------------------------- lanzar
    def puede_lanzar(self, quien, nombre, con_hueco=None):
        """Si puede lanzarlo ahora. Devuelve (si_o_no, motivo).

        El motivo se devuelve SIEMPRE, tambien cuando se puede: es lo que se le enseña
        al master en la pagina, y un motivo que solo aparece al fallar no sirve para
        entender por que si.
        """
        c = conjuro(nombre)
        if not self.sabe(quien, nombre):
            return False, u'%s no conoce %s' % (quien, nombre)
        if c['nivel'] == 0:
            return True, u'%s es un truco: no gasta hueco' % nombre
        pedido = con_hueco if con_hueco is not None else c['nivel']
        if pedido < c['nivel']:
            return False, (u'%s es de nivel %d y no cabe en un hueco de nivel %d'
                           % (nombre, c['nivel'], pedido))
        libres = self.libres(quien)
        if libres.get(pedido, 0) <= 0:
            return False, (u'a %s no le quedan huecos de nivel %d' % (quien, pedido))
        return True, (u'gasta un hueco de nivel %d, y le quedaran %d'
                      % (pedido, libres[pedido] - 1))

    def lanza(self, quien, nombre, con_hueco=None):
        """Lanza un conjuro y descuenta el hueco. Devuelve el parte de lo que pasa.

        LO QUE DEVUELVE ES LA FICHA, NO EL RELATO. El dano, la salvacion y el escalado
        salen tal cual del documento; contarlo es trabajo del modelo.
        """
        c = conjuro(nombre)
        vale, motivo = self.puede_lanzar(quien, nombre, con_hueco)
        if not vale:
            raise ValueError(motivo)
        usado = None
        if c['nivel'] > 0:
            usado = con_hueco if con_hueco is not None else c['nivel']
            self.gasta(quien, usado)
        # SOLO UNO A LA VEZ. El SRD: *"if you cast another spell that requires
        # concentration, you lose concentration on the first spell"*. Se devuelve cual se
        # cayo, porque eso es lo que el modelo tiene que contar.
        cae = None
        if c['concentracion']:
            cae = self.concentrando.get(quien)
            self.concentrando[quien] = {'conjuro': c['nombre'], 'nivel': c['nivel'],
                                        'hueco': usado}
        return {'quien': quien, 'conjuro': c['nombre'], 'nivel': c['nivel'],
                'rompe': (cae or {}).get('conjuro'),
                'escuela': c['escuela'], 'hueco_usado': usado,
                'por_encima': (usado - c['nivel']) if usado else 0,
                'concentracion': c['concentracion'], 'ritual': c['ritual'],
                'tiempo': c['tiempo'], 'alcance': c['alcance'],
                'duracion': c['duracion'],
                'dados': c['dados'], 'salvacion': c['salvacion'],
                'escalado': c['escalado'], 'texto': c['texto'],
                'libres': self.libres(quien), 'motivo': motivo}

    # ------------------------------------------------------------- concentracion
    def concentra_en(self, quien):
        """En que conjuro esta concentrado, o None."""
        return self.concentrando.get(quien)

    def rompe(self, quien, porque=u''):
        """Corta la concentracion. Devuelve lo que se cayo, o None si no habia nada."""
        cae = self.concentrando.pop(quien, None)
        if cae:
            cae = dict(cae, porque=porque)
        return cae

    def aguanta(self, quien, dano, tirada):
        """Decide si se mantiene la concentracion tras recibir `dano`.

        `tirada` es el resultado ya tirado de la salvacion de Constitucion: esta pieza no
        tira dados ni conoce las fichas. La CD la calcula `cd_de_concentracion`.

        Devuelve `{'seguia', 'cd', 'tirada', 'aguanta', 'cae'}`. Si no estaba
        concentrado, `seguia` es False y no pasa nada — y eso se dice, no se calla.
        """
        cual = self.concentrando.get(quien)
        cd = cd_de_concentracion(dano)
        if not cual:
            return {'seguia': False, 'cd': cd, 'tirada': tirada,
                    'aguanta': True, 'cae': None}
        bien = int(tirada) >= cd
        cae = None if bien else self.rompe(quien, u'recibio %d de dano' % int(dano))
        return {'seguia': True, 'cd': cd, 'tirada': int(tirada),
                'aguanta': bien, 'cae': cae}

    # ---------------------------------------------------------------- disco
    def a_dict(self):
        return {'sabidos': dict((q, list(v)) for q, v in self.sabidos.items() if v),
                'nivel': dict(self.nivel),
                'usados': dict((q, dict(v)) for q, v in self.usados.items() if v),
                # LA CONCENTRACION SE GUARDA. Si no, cerrar y abrir la partida cura una
                # sugestion que llevaba diez minutos puesta, sin decir nada.
                'concentrando': dict(self.concentrando)}

    @classmethod
    def de_dict(cls, d):
        m = cls()
        d = d or {}
        m.sabidos = dict((q, list(v)) for q, v in d.get('sabidos', {}).items())
        m.nivel = dict((q, int(v)) for q, v in d.get('nivel', {}).items())
        # las claves de un JSON son texto y los niveles de hueco son numeros. Sin esta
        # conversion, `libres()` no casa y todo el mundo parece tener los huecos llenos.
        m.usados = dict((q, dict((int(k), int(n)) for k, n in v.items()))
                        for q, v in d.get('usados', {}).items())
        m.concentrando = dict((q, dict(v))
                              for q, v in d.get('concentrando', {}).items())
        return m


def cd_de_conjuro(ficha, caracteristica):
    """La dificultad de salvacion contra los conjuros de alguien.

    El documento: 8 + el bono de competencia + el modificador de la caracteristica.
    """
    return 8 + ficha.competencia() + ficha.mod(caracteristica)


def bono_de_ataque(ficha, caracteristica):
    """El bono al ataque con conjuro: competencia mas el modificador."""
    return ficha.competencia() + ficha.mod(caracteristica)


def para_el_master(magia, quien):
    """Lo que le queda a alguien, en una linea por cosa."""
    lineas = []
    libres = magia.libres(quien)
    tiene = magia.huecos(quien)
    if tiene:
        lineas.append(u'huecos: %s' % (u', '.join(
            u'nivel %d %d de %d' % (n, libres.get(n, 0), tiene[n])
            for n in sorted(tiene)) or u'ninguno'))
    trucos = magia.conocidos(quien, nivel=0)
    if trucos:
        lineas.append(u'trucos: %s' % u', '.join(c['nombre'] for c in trucos))
    otros = [c for c in magia.conocidos(quien) if c['nivel'] > 0]
    if otros:
        lineas.append(u'conjuros: %s' % u', '.join(
            u'%s (%d)' % (c['nombre'], c['nivel']) for c in otros))
    return lineas


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira

    cat = catalogo()
    mira('el catalogo trae los 339 conjuros', len(cat) == 339, '%d' % len(cat))
    mira('y Fireball esta', 'Fireball' in cat)
    mira('las escuelas son las ocho del SRD',
         set(c['escuela'] for c in cat.values()) == set(ESCUELAS),
         '%r' % sorted(set(c['escuela'] for c in cat.values())))
    try:
        conjuro('Bola de Fuego Definitiva')
        mira('un conjuro inventado se rechaza', False, 'no fallo')
    except ValueError:
        mira('un conjuro inventado se rechaza', True)

    # --- LA TABLA DE HUECOS
    mira('la tabla tiene 20 niveles', len(tabla_de_huecos()) == 20,
         '%d' % len(tabla_de_huecos()))
    mira('a nivel 1, dos huecos de nivel 1', huecos_de(1) == {1: 2},
         '%r' % huecos_de(1))
    mira('a nivel 5, cuatro de uno, tres de dos y dos de tres',
         huecos_de(5) == {1: 4, 2: 3, 3: 2}, '%r' % huecos_de(5))
    mira('a nivel 20 hay huecos de los nueve niveles',
         sorted(huecos_de(20)) == list(range(1, 10)), '%r' % huecos_de(20))
    for malo in (0, 21, -3):
        try:
            huecos_de(malo)
            mira('el nivel %r se rechaza' % malo, False, 'no fallo')
        except ValueError:
            mira('el nivel %r se rechaza' % malo, True)

    # --- SABER CONJUROS
    m = Magia()
    mira('al empezar no sabe nada', m.conocidos(u'Kara') == [])
    m.aprende(u'Kara', 'Fireball', nivel_personaje=5)
    m.aprende(u'Kara', 'Acid Splash')
    mira('sabe los dos que aprendio', len(m.conocidos(u'Kara')) == 2)
    mira('y estan ordenados por nivel',
         [c['nombre'] for c in m.conocidos(u'Kara')] == ['Acid Splash', 'Fireball'],
         '%r' % [c['nombre'] for c in m.conocidos(u'Kara')])
    mira('el filtro por nivel funciona',
         [c['nombre'] for c in m.conocidos(u'Kara', nivel=0)] == ['Acid Splash'])
    mira('aprender dos veces no lo duplica',
         m.aprende(u'Kara', 'Fireball') and len(m.conocidos(u'Kara')) == 2)
    try:
        m.aprende(u'Kara', 'Rayo Inventado')
        mira('no se puede aprender un conjuro que no existe', False, 'no fallo')
    except ValueError:
        mira('no se puede aprender un conjuro que no existe', True)
    mira('control: Bruno no sabe lo que sabe Kara', not m.sabe(u'Bruno', 'Fireball'))

    # --- LOS HUECOS SE GASTAN, Y ESTA ES LA CUENTA QUE EL MODELO NO LLEVA
    mira('a nivel 5 tiene los huecos de su nivel',
         m.huecos(u'Kara') == {1: 4, 2: 3, 3: 2}, '%r' % m.huecos(u'Kara'))
    r = m.lanza(u'Kara', 'Fireball')
    mira('lanzar Fireball gasta un hueco de nivel 3',
         r['hueco_usado'] == 3 and m.libres(u'Kara')[3] == 1, '%r' % m.libres(u'Kara'))
    mira('y devuelve sus dados del SRD',
         r['dados']['notacion'] == '8d6' and r['dados']['tipo'] == 'Fire',
         '%r' % r['dados'])
    mira('y su salvacion', r['salvacion']['caracteristica'] == 'Dexterity')
    m.lanza(u'Kara', 'Fireball')
    mira('el segundo lo deja sin huecos de nivel 3',
         3 not in m.libres(u'Kara'), '%r' % m.libres(u'Kara'))
    # SIN HUECO NO SE LANZA, Y LEVANTA. Un aviso lo ignora el modelo; un error no.
    try:
        m.lanza(u'Kara', 'Fireball')
        mira('sin huecos, lanzar levanta error', False, 'no fallo')
    except ValueError:
        mira('sin huecos, lanzar levanta error', True)
    vale, motivo = m.puede_lanzar(u'Kara', 'Fireball')
    mira('y el motivo dice por que', not vale and 'huecos de nivel 3' in motivo,
         '%r' % motivo)

    # --- UN HUECO MAS ALTO SIRVE; UNO MAS BAJO NO
    m2 = Magia()
    m2.aprende(u'Bruno', 'Fireball', nivel_personaje=9)
    m2.aprende(u'Bruno', 'Magic Missile')
    m2.aprende(u'Bruno', 'Acid Splash')
    r = m2.lanza(u'Bruno', 'Fireball', con_hueco=5)
    # `libres()` NO DEVUELVE LOS CEROS: un nivel gastado del todo desaparece de la
    # lista, no sale con 0. Quien quiera distinguir «gaste todos» de «nunca tuve» mira
    # `huecos()` al lado, que es lo que hace `para_el_master`.
    mira('Fireball con un hueco de nivel 5 gasta el de 5',
         r['hueco_usado'] == 5 and 5 not in m2.libres(u'Bruno')
         and m2.huecos(u'Bruno')[5] == 1,
         '%r' % m2.libres(u'Bruno'))
    mira('y dice cuantos niveles por encima va', r['por_encima'] == 2,
         '%r' % r['por_encima'])
    mira('y trae el escalado del documento', '1d6' in (r['escalado'] or ''),
         '%r' % r['escalado'])
    vale, motivo = m2.puede_lanzar(u'Bruno', 'Fireball', con_hueco=2)
    mira('un hueco de nivel 2 no cabe para un conjuro de nivel 3',
         not vale and 'no cabe' in motivo, '%r' % motivo)

    # --- LOS TRUCOS NO GASTAN NADA, POR MUCHAS VECES QUE SE LANCEN
    antes = m2.libres(u'Bruno')
    for _ in range(10):
        r = m2.lanza(u'Bruno', 'Acid Splash')
    mira('un truco no gasta hueco', m2.libres(u'Bruno') == antes,
         '%r -> %r' % (antes, m2.libres(u'Bruno')))
    mira('y lo dice en el motivo', 'truco' in r['motivo'], '%r' % r['motivo'])
    mira('control: y su hueco usado es ninguno', r['hueco_usado'] is None)

    # --- NO SE PUEDE LANZAR LO QUE NO SE SABE
    vale, motivo = m2.puede_lanzar(u'Bruno', 'Wish')
    mira('no se puede lanzar lo que no se conoce',
         not vale and 'no conoce' in motivo, '%r' % motivo)

    # --- EL DESCANSO LARGO DEVUELVE TODO
    m2.lanza(u'Bruno', 'Magic Missile')
    mira('antes del descanso falta algo',
         m2.libres(u'Bruno') != m2.huecos(u'Bruno'))
    m2.descanso_largo(u'Bruno')
    mira('el descanso largo devuelve todos los huecos',
         m2.libres(u'Bruno') == m2.huecos(u'Bruno'),
         '%r' % m2.libres(u'Bruno'))

    # --- RECUPERAR UNO SUELTO, SIN PASARSE
    m2.lanza(u'Bruno', 'Magic Missile')
    m2.recupera(u'Bruno', 1)
    mira('recuperar devuelve el hueco',
         m2.libres(u'Bruno') == m2.huecos(u'Bruno'))
    m2.recupera(u'Bruno', 1, cuantos=5)
    mira('y recuperar de mas no da huecos que no existen',
         m2.libres(u'Bruno') == m2.huecos(u'Bruno'),
         '%r' % m2.libres(u'Bruno'))

    # --- IDA Y VUELTA A DICT
    # LAS CLAVES DE UN JSON SON TEXTO. Si los niveles de hueco vuelven como '3' en vez
    # de 3, `libres()` no casa con nada y todo el mundo parece tener los huecos llenos:
    # un fallo que no da error y que ademas cae del lado comodo.
    m3 = Magia()
    m3.aprende(u'Kara', 'Fireball', nivel_personaje=7)
    m3.lanza(u'Kara', 'Fireball')
    d = json.loads(json.dumps(m3.a_dict()))
    otra = Magia.de_dict(d)
    mira('la magia vuelve igual despues de pasar por JSON',
         otra.libres(u'Kara') == m3.libres(u'Kara'),
         '%r contra %r' % (otra.libres(u'Kara'), m3.libres(u'Kara')))
    mira('con lo que sabe', otra.sabe(u'Kara', 'Fireball'))
    mira('y con su nivel', otra.nivel[u'Kara'] == 7)
    mira('control: y el hueco gastado sigue gastado',
         otra.gastados(u'Kara') == {3: 1}, '%r' % otra.gastados(u'Kara'))

    # --- LA DIFICULTAD Y EL BONO
    f = Ficha(u'Kara', nivel=5, caracteristicas={'int': 16})
    mira('la CD de conjuro es 8 + competencia + modificador',
         cd_de_conjuro(f, 'int') == 8 + f.competencia() + f.mod('int'),
         '%r' % cd_de_conjuro(f, 'int'))
    mira('y a nivel 5 con Inteligencia 16 son 14',
         cd_de_conjuro(f, 'int') == 14, '%r' % cd_de_conjuro(f, 'int'))
    mira('el bono de ataque es competencia mas modificador',
         bono_de_ataque(f, 'int') == 6, '%r' % bono_de_ataque(f, 'int'))

    # --- EL PARTE PARA EL MASTER
    lineas = para_el_master(m3, u'Kara')
    mira('el parte dice los huecos que quedan',
         any('huecos' in x for x in lineas), '%r' % lineas)
    mira('y los conjuros que sabe',
         any('Fireball' in x for x in lineas), '%r' % lineas)

    # --- LA CONCENTRACION
    # El campo `concentracion` venia extraido del SRD desde el primer dia y no lo miraba
    # NADIE: un lanzador podia tener cinco conjuros de concentracion a la vez.
    mc = Magia()
    mc.aprende(u'Bruja', 'Hex', nivel_personaje=5)
    mc.aprende(u'Bruja', 'Fly', nivel_personaje=5)
    mc.aprende(u'Bruja', 'Magic Missile', nivel_personaje=5)
    mira('de entrada no se concentra en nada', mc.concentra_en(u'Bruja') is None)
    r1 = mc.lanza(u'Bruja', 'Hex')
    mira('Hex es de concentracion', r1['concentracion'] is True,
         '%r' % r1['concentracion'])
    mira('y queda apuntado',
         (mc.concentra_en(u'Bruja') or {}).get('conjuro') == 'Hex',
         '%r' % mc.concentra_en(u'Bruja'))
    mira('y al lanzarlo no rompe nada, que no habia nada', r1['rompe'] is None)

    r2 = mc.lanza(u'Bruja', 'Fly')
    mira('lanzar otro de concentracion TIRA el anterior', r2['rompe'] == 'Hex',
         '%r' % r2['rompe'])
    mira('y ahora esta en el nuevo',
         (mc.concentra_en(u'Bruja') or {}).get('conjuro') == 'Fly',
         '%r' % mc.concentra_en(u'Bruja'))
    # CONTROL POSITIVO DEL OTRO LADO: un conjuro que NO es de concentracion no la toca.
    r3 = mc.lanza(u'Bruja', 'Magic Missile')
    mira('un conjuro normal no rompe la concentracion', r3['rompe'] is None
         and (mc.concentra_en(u'Bruja') or {}).get('conjuro') == 'Fly',
         '%r / %r' % (r3['rompe'], mc.concentra_en(u'Bruja')))

    # LA CD ES LITERAL DEL SRD: 10, o la mitad del dano, la que sea mayor.
    mira('la CD de 1 de dano es 10', cd_de_concentracion(1) == 10)
    mira('la CD de 20 de dano es 10', cd_de_concentracion(20) == 10)
    mira('la CD de 21 de dano es 10', cd_de_concentracion(21) == 10)
    mira('la CD de 22 de dano es 11', cd_de_concentracion(22) == 11,
         '%d' % cd_de_concentracion(22))
    mira('la CD de 50 de dano es 25', cd_de_concentracion(50) == 25,
         '%d' % cd_de_concentracion(50))

    ok = mc.aguanta(u'Bruja', 10, 14)
    mira('sacando 14 contra CD 10 aguanta', ok['aguanta'] and ok['seguia']
         and ok['cae'] is None, '%r' % ok)
    mal = mc.aguanta(u'Bruja', 40, 12)
    mira('sacando 12 contra CD 20 se cae', not mal['aguanta']
         and mal['cae']['conjuro'] == 'Fly', '%r' % mal)
    mira('y ya no se concentra en nada', mc.concentra_en(u'Bruja') is None)
    nada = mc.aguanta(u'Bruja', 30, 3)
    mira('a quien no se concentra no le pasa nada, y se DICE',
         nada['seguia'] is False and nada['aguanta'] is True, '%r' % nada)

    mc.lanza(u'Bruja', 'Hex')
    mira('romper a mano devuelve lo que se cayo',
         (mc.rompe(u'Bruja', u'se distrajo') or {}).get('conjuro') == 'Hex')
    mira('y romper dos veces devuelve None', mc.rompe(u'Bruja') is None)

    # SOBREVIVE AL DISCO. Sin esto, cerrar la partida cura una sugestion sin decir nada.
    mc.lanza(u'Bruja', 'Fly')
    m4 = Magia.de_dict(json.loads(json.dumps(mc.a_dict())))
    mira('la concentracion sobrevive a guardar y cargar',
         (m4.concentra_en(u'Bruja') or {}).get('conjuro') == 'Fly',
         '%r' % m4.concentra_en(u'Bruja'))

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (1 == 2))
    return b.informe()


def ejemplo():
    m = Magia()
    m.aprende(u'Kara', 'Fireball', nivel_personaje=9)
    m.aprende(u'Kara', 'Magic Missile')
    m.aprende(u'Kara', 'Acid Splash')
    m.aprende(u'Kara', 'Detect Magic')
    print(u'Kara, lanzadora de nivel 9')
    print(u'-' * 64)
    for l in para_el_master(m, u'Kara'):
        print(u'  %s' % l)
    print()
    for nombre, hueco in ((u'Acid Splash', None), (u'Magic Missile', None),
                          (u'Fireball', None), (u'Fireball', 5)):
        vale, motivo = m.puede_lanzar(u'Kara', nombre, hueco)
        print(u'%-16s con hueco %-4s -> %s' % (nombre, hueco or u'el suyo', motivo))
        if vale:
            r = m.lanza(u'Kara', nombre, hueco)
            if r['dados']:
                print(u'    %s de %s' % (r['dados']['notacion'], r['dados']['tipo']))
            if r['por_encima']:
                print(u'    %d nivel(es) por encima: %s'
                      % (r['por_encima'], (r['escalado'] or u'')[:70]))
    print()
    print(u'Le quedan: %r' % m.libres(u'Kara'))
    m.descanso_largo(u'Kara')
    print(u'Tras el descanso largo: %r' % m.libres(u'Kara'))


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        ejemplo()
        return 0
    if len(argv) > 1:
        c = conjuro(argv[1])
        print(u'%s — nivel %d %s%s' % (c['nombre'], c['nivel'], c['escuela'],
                                       u' (ritual)' if c['ritual'] else u''))
        print(u'  %s · %s · %s · %s'
              % (c['tiempo'], c['alcance'], c['componentes'] or u'—', c['duracion']))
        print(u'  clases: %s' % u', '.join(c['clases']))
        print()
        print(u'  %s' % c['texto'])
        if c['escalado']:
            print()
            print(u'  Con un hueco mayor: %s' % c['escalado'])
        return 0
    print(__doc__.strip())
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
