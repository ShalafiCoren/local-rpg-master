# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            las reglas de juego: pruebas, iniciativa, ataque y encuentros
  DIFICULTADES          la tabla de dificultades con nombre, para no inventar numeros
  tabla_presupuesto()   la tabla del SRD, de disco, cacheada
  catalogo_criaturas()  las 336 fichas del SRD, por nombre
  monta_encuentro()     elige criaturas que quepan en el presupuesto
  tira_prueba()         una prueba de habilidad contra una dificultad
  tira_salvacion()      una tirada de salvacion
  orden_de_turno()      la iniciativa de un grupo, con los empates resueltos
  ataque()              un ataque: si toca, si es critico y cuanto dano hace
  presupuesto_encuentro()  cuantos puntos de experiencia gastar en un encuentro
  cabe_en()             que criaturas caben en un presupuesto

  LOS NOMBRES DICEN DE QUE CAPA SON. `Ficha.iniciativa()` devuelve el modificador y
  `orden_de_turno()` tira los dados; `Ficha.salvacion()` da el numero y
  `tira_salvacion()` la tira. Con el mismo nombre en las dos capas, llamar a la que no
  es devuelve un numero correcto con otro significado.
  prueba_todo()     los controles
  main()            linea de ordenes

---

Las reglas, que son la capa que junta la ficha con los dados.

AQUI NO ENTRA EL MODELO. Esta es la parte que el codigo decide y que el modelo solo
cuenta. Medido en esta maquina: el 27B pone bien la dificultad de una situacion (8 de 8
preguntando solo como arbitro) y NO sabe llevar una cuenta (0 de 3 siguiendo unas
flechas gastadas). Asi que la dificultad se le puede preguntar y el resultado no.

LA TABLA DE DIFICULTADES EXISTE PARA QUE NADIE SE INVENTE UN NUMERO. El modelo elige un
nombre de la tabla —facil, normal, dificil— y el codigo pone la cifra. Un umbral que me
saco yo no vale, y uno que se saca el modelo tampoco.

QUE NO LLEVA, dicho para que no se suponga: acciones por turno, movimiento, alcance,
cobertura, conjuros y estados. Eso es el combate entero y necesita el mapa. Con lo que
hay se resuelve una prueba, se ordena un turno, se pega y se monta un encuentro con el
presupuesto del SRD.

    python reglas.py --ejemplo     una escena de ejemplo, con sus tiradas
    python reglas.py --prueba      pasa los controles
"""

import io
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
from dados import Dados                                               # noqa: E402
from ficha import Ficha, POR_HABILIDAD, CLAVES                        # noqa: E402

DATOS = os.path.join(AQUI, 'datos')

# LAS DIFICULTADES DEL SRD, con su nombre. El modelo elige el nombre, no el numero.
DIFICULTADES = [
    ('muy facil', 5),
    ('facil', 10),
    ('normal', 15),
    ('dificil', 20),
    ('muy dificil', 25),
    ('casi imposible', 30),
]
POR_DIFICULTAD = dict(DIFICULTADES)
# `media` era el nombre de la misma casilla en `presupuesto_encuentro`, y quien lo usaba en
# una prueba se llevaba un error. Vale para las dos; en la tabla sigue saliendo `normal`.
POR_DIFICULTAD['media'] = POR_DIFICULTAD['normal']

_presupuesto = {}
_criaturas = {}


def tabla_presupuesto():
    if not _presupuesto:
        ruta = os.path.join(DATOS, 'presupuesto.json')
        if not os.path.exists(ruta):
            raise SystemExit('falta %s. Corre antes: python extrae_srd.py' % ruta)
        crudo = json.load(io.open(ruta, encoding='utf-8'))
        _presupuesto.update((int(k), v) for k, v in crudo.items())
    return _presupuesto


def _cd(dificultad):
    """Acepta un nombre de la tabla o un numero. Un nombre inventado no pasa."""
    if isinstance(dificultad, str):
        if dificultad not in POR_DIFICULTAD:
            raise ValueError('dificultad desconocida: %r. Las que hay: %s'
                             % (dificultad, ', '.join(n for n, _ in DIFICULTADES)))
        return POR_DIFICULTAD[dificultad]
    return int(dificultad)


def tira_prueba(personaje, habilidad, dificultad, ventaja=0, dados=None, suma=0,
                suerte=False):
    """Una prueba de habilidad. Devuelve el desglose entero, no un si o un no.

    `suma` es lo que viene de fuera de la ficha, ya tirado: una bendicion, el cansancio.
    """
    if habilidad not in POR_HABILIDAD:
        raise ValueError('habilidad desconocida: %r' % habilidad)
    d = dados or Dados()
    cd = _cd(dificultad)
    t = d.prueba(modificador=personaje.habilidad(habilidad) + int(suma), dificultad=cd,
                 ventaja=ventaja, motivo=u'%s: %s' % (personaje.nombre, habilidad),
                 suerte=suerte)
    t['suma'] = int(suma)
    t['quien'] = personaje.nombre
    t['habilidad'] = habilidad
    t['modificador'] = personaje.habilidad(habilidad)
    return t


def tira_salvacion(personaje, caracteristica, dificultad, ventaja=0, dados=None, suma=0,
                   suerte=False):
    """Una tirada de salvacion contra una dificultad."""
    if caracteristica not in CLAVES:
        raise ValueError('caracteristica desconocida: %r' % caracteristica)
    d = dados or Dados()
    cd = _cd(dificultad)
    t = d.prueba(modificador=personaje.salvacion(caracteristica) + int(suma),
                 dificultad=cd, ventaja=ventaja,
                 motivo=u'%s: salvacion de %s' % (personaje.nombre, caracteristica),
                 suerte=suerte)
    t['suma'] = int(suma)
    t['modificador'] = personaje.salvacion(caracteristica)
    t['quien'] = personaje.nombre
    t['salvacion'] = caracteristica
    return t


def orden_de_turno(participantes, dados=None, extras=None):
    """El orden de turno. Devuelve una lista ordenada, de mas rapido a mas lento.

    LOS EMPATES SE RESUELVEN Y SE DICE COMO. El SRD deja el desempate al master, asi
    que aqui se fija: primero la tirada, luego el modificador de Destreza, y si aun
    empatan, una tirada de desempate que queda escrita. Sin una regla fija, dos partidas
    con la misma semilla saldrian en distinto orden y no se podrian repetir.

    `extras` es {nombre: bono} y sirve para lo que NO esta en la ficha: el bono a la
    iniciativa de un efecto activo. Va como argumento y no leyendo la tabla de efectos
    porque `reglas` no sabe que existen los efectos, y no tiene por que saberlo.
    """
    d = dados or Dados()
    extras = extras or {}
    filas = []
    for p in participantes:
        bono = p.iniciativa() + int(extras.get(p.nombre, 0))
        t = d.tira('1d20%+d' % bono if bono else '1d20',
                   motivo=u'iniciativa de %s' % p.nombre)
        filas.append({'quien': p.nombre, 'ficha': p, 'total': t['total'],
                      'dado': t['grupos'][0]['caidos'][0],
                      'destreza': bono, 'desempate': 0})
    # el desempate solo se tira entre los que de verdad empatan
    llaves = {}
    for f in filas:
        llaves.setdefault((f['total'], f['destreza']), []).append(f)
    for grupo in llaves.values():
        if len(grupo) > 1:
            for f in grupo:
                f['desempate'] = d.tira('1d20', motivo=u'desempate')['total']
    filas.sort(key=lambda f: (f['total'], f['destreza'], f['desempate']), reverse=True)
    for i, f in enumerate(filas, 1):
        f['puesto'] = i
    return filas


def ataque(bono_ataque, ca_objetivo, dano, ventaja=0, dados=None, quien='', a_quien='',
           critico_desde=20, suerte=False):
    """Un ataque. Devuelve si toca, si es critico y cuanto dano hace.

    DOS REGLAS QUE NO DEPENDEN DEL NUMERO TOTAL: un 20 natural toca siempre y es
    critico; un 1 natural falla siempre, por alto que sea el bono. Se comprueban sobre
    el dado, no sobre la suma. `critico_desde` lo baja a 19 el guerrero campeon.
    """
    d = dados or Dados()
    n = '2d20kh1' if ventaja > 0 else ('2d20kl1' if ventaja < 0 else '1d20')
    if bono_ataque:
        n += '%+d' % bono_ataque
    t = d.tira(n, motivo=u'ataque de %s' % quien if quien else 'ataque')
    if suerte and t.get('natural') == 1:
        t = d.tira(n, motivo=u'ataque de %s (suerte)' % quien)
    natural = t.get('natural')
    critico = natural is not None and natural >= min(20, critico_desde)
    pifia = natural == 1
    toca = critico or (not pifia and t['total'] >= ca_objetivo)
    r = {'quien': quien, 'a_quien': a_quien, 'tirada': t, 'natural': natural,
         'critico': critico, 'pifia': pifia, 'toca': toca,
         'ca_objetivo': ca_objetivo, 'dano': 0, 'tirada_dano': None}
    if toca:
        td = d.dano(dano, critico=critico, motivo=u'dano de %s' % quien)
        r['dano'] = td['total']
        r['tirada_dano'] = td
    return r


def presupuesto_encuentro(nivel, cuantos, dificultad='media'):
    """Los puntos de experiencia que gastar en un encuentro.

    La regla del SRD 2024, en tres pasos: eliges dificultad, miras el presupuesto por
    personaje y lo multiplicas por cuantos son. Sin multiplicadores por numero de
    monstruos, que es lo que tenia la version de 2014 y complicaba la cuenta.
    """
    if dificultad not in ('baja', 'media', 'alta'):
        raise ValueError('la dificultad de un encuentro es baja, media o alta: %r'
                         % dificultad)
    nivel = max(1, min(20, int(nivel)))
    cuantos = max(1, int(cuantos))
    return tabla_presupuesto()[nivel][dificultad] * cuantos


def catalogo_criaturas():
    """Las 336 fichas del SRD, por nombre. Se lee una vez."""
    if not _criaturas:
        ruta = os.path.join(DATOS, 'criaturas.json')
        if not os.path.exists(ruta):
            raise SystemExit('falta %s. Corre antes: python extrae_srd.py' % ruta)
        for c in json.load(io.open(ruta, encoding='utf-8')):
            _criaturas[c['nombre']] = c
    return _criaturas


def monta_encuentro(nivel, cuantos, dificultad='media', entre=None, tope=8, azar=None):
    """Elige criaturas del SRD que quepan en el presupuesto. Devuelve (lista, sobra).

    `entre` limita a una lista de nombres; si no se dice, valen todas las que tengan
    experiencia. `tope` es cuantas criaturas como maximo, para que un presupuesto grande
    no saque cuarenta ratas.

    GASTA DE MAS CARO A MAS BARATO, que es lo que dice el SRD: *"Spend as much of your XP
    budget as you can without going over"*. Con `azar` puesto, baraja antes, y asi dos
    encuentros del mismo presupuesto no salen iguales.
    """
    presupuesto = presupuesto_encuentro(nivel, cuantos, dificultad)
    cat = catalogo_criaturas()
    nombres = list(entre) if entre else list(cat)
    posibles = [(n, cat[n]['xp']) for n in nombres
                if n in cat and cat[n].get('xp')]
    if not posibles:
        return [], presupuesto
    if azar is not None:
        azar.azar.shuffle(posibles)
    posibles.sort(key=lambda c: -c[1])
    elegidas, resto = [], presupuesto
    for nombre, coste in posibles:
        while coste <= resto and len(elegidas) < tope:
            elegidas.append(nombre)
            resto -= coste
        if len(elegidas) >= tope:
            break
    return elegidas, resto


def cabe_en(xp, criaturas):
    """Que se puede meter en un presupuesto. `criaturas` es [(nombre, xp), ...].

    Devuelve (elegidas, sobra). Gasta lo mas caro primero, que es lo que dice el SRD:
    gastar todo lo que se pueda sin pasarse.
    """
    elegidas, resto = [], int(xp)
    for nombre, coste in sorted(criaturas, key=lambda c: -c[1]):
        while coste <= resto:
            elegidas.append(nombre)
            resto -= coste
    return elegidas, resto


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira

    kara = Ficha(u'Kara', nivel=5,
                 caracteristicas={'fue': 16, 'des': 14, 'con': 15,
                                  'int': 10, 'sab': 12, 'car': 8},
                 competente_en=[u'Atletismo', u'Percepcion'],
                 salvaciones=['fue', 'con'], armadura='Chain Mail', escudo=True)
    lento = Ficha(u'Bruno', caracteristicas={'des': 6})
    rapido = Ficha(u'Vera', caracteristicas={'des': 20})

    # --- las dificultades salen de la tabla
    mira('normal es 15', _cd('normal') == 15)
    mira('un numero pasa tal cual', _cd(17) == 17)
    try:
        _cd('imposibilisimo')
        mira('una dificultad inventada se rechaza', False, 'no levanto error')
    except ValueError:
        mira('una dificultad inventada se rechaza', True)
    mira('hay seis dificultades con nombre', len(DIFICULTADES) == 6)

    # --- prueba de habilidad
    d = Dados(semilla=1)
    t = tira_prueba(kara, u'Atletismo', 'normal', dados=d)
    mira('la prueba usa el modificador de la habilidad', t['modificador'] == 6,
         '%r' % t['modificador'])
    mira('la prueba compara contra 15', t['dificultad'] == 15)
    mira('la prueba dice quien tira', t['quien'] == u'Kara')
    mira('pasa si el total llega', t['pasa'] == (t['total'] >= 15))
    try:
        tira_prueba(kara, u'Nadar', 'normal')
        mira('una habilidad inventada se rechaza', False, 'no levanto error')
    except ValueError:
        mira('una habilidad inventada se rechaza', True)

    # --- la ventaja sube la proporcion de exitos, sobre muchas tiradas
    d = Dados(semilla=2, registra=False)
    sin_v = sum(1 for _ in range(3000)
                if tira_prueba(kara, u'Acrobacias', 'dificil', dados=d)['pasa'])
    con_v = sum(1 for _ in range(3000)
                if tira_prueba(kara, u'Acrobacias', 'dificil', ventaja=1, dados=d)['pasa'])
    mira('con ventaja se pasa mas', con_v > sin_v * 1.3, '%d contra %d' % (con_v, sin_v))

    # --- salvaciones
    d = Dados(semilla=3)
    t = tira_salvacion(kara, 'con', 'facil', dados=d)
    mira('la salvacion de Constitucion usa competencia', t['total'] - t['natural'] == 5,
         '%r' % t)
    try:
        tira_salvacion(kara, 'zzz', 10)
        mira('una salvacion inventada se rechaza', False, 'no levanto error')
    except ValueError:
        mira('una salvacion inventada se rechaza', True)

    # --- iniciativa
    d = Dados(semilla=4)
    orden = orden_de_turno([kara, lento, rapido], dados=d)
    mira('la iniciativa devuelve a los tres', len(orden) == 3)
    mira('viene ordenada de mayor a menor',
         all(orden[i]['total'] >= orden[i + 1]['total'] for i in range(len(orden) - 1)),
         '%r' % [(f['quien'], f['total']) for f in orden])
    mira('cada uno lleva su puesto', [f['puesto'] for f in orden] == [1, 2, 3])
    mira('el total es el dado mas la Destreza',
         all(f['total'] == f['dado'] + f['destreza'] for f in orden))

    # LA MISMA SEMILLA DA EL MISMO ORDEN. Sin esto una partida no se puede repetir.
    o1 = [f['quien'] for f in orden_de_turno([kara, lento, rapido], dados=Dados(semilla=9))]
    o2 = [f['quien'] for f in orden_de_turno([kara, lento, rapido], dados=Dados(semilla=9))]
    mira('la misma semilla da el mismo orden', o1 == o2, '%r vs %r' % (o1, o2))

    # con muchas tiradas, el rapido tiene que ir delante mas veces que el lento
    d = Dados(semilla=5, registra=False)
    delante = 0
    for _ in range(600):
        o = orden_de_turno([rapido, lento], dados=d)
        if o[0]['quien'] == u'Vera':
            delante += 1
    mira('quien tiene mas Destreza va delante mas veces', delante > 420,
         '%d de 600' % delante)

    # --- ataque
    d = Dados(semilla=6)
    r = ataque(5, 15, '1d8+3', dados=d, quien=u'Kara', a_quien=u'esqueleto')
    mira('el ataque dice a quien', r['a_quien'] == u'esqueleto')
    mira('si no toca no hay dano', r['toca'] or r['dano'] == 0)
    mira('si toca hay dano', (not r['toca']) or r['dano'] > 0)

    # el 20 natural toca SIEMPRE, aunque la CA sea absurda
    d = Dados(semilla=7, registra=False)
    vistos = {'critico': 0, 'pifia': 0, 'toca_con_20': 0, 'falla_con_1': 0}
    for _ in range(4000):
        r = ataque(0, 99, '1d4', dados=d)
        if r['critico']:
            vistos['critico'] += 1
            if r['toca']:
                vistos['toca_con_20'] += 1
    mira('con CA 99 solo toca el 20 natural',
         vistos['critico'] > 0 and vistos['critico'] == vistos['toca_con_20'],
         '%r' % vistos)
    for _ in range(4000):
        r = ataque(50, 5, '1d4', dados=d)
        if r['pifia']:
            vistos['pifia'] += 1
            if not r['toca']:
                vistos['falla_con_1'] += 1
    mira('con bono +50 el 1 natural falla igual',
         vistos['pifia'] > 0 and vistos['pifia'] == vistos['falla_con_1'], '%r' % vistos)

    # el critico dobla los dados: con 1d8+3, un critico nunca baja de 5
    d = Dados(semilla=8, registra=False)
    criticos = []
    for _ in range(6000):
        r = ataque(30, 5, '1d8+3', dados=d)
        if r['critico']:
            criticos.append(r['dano'])
    mira('hubo criticos que mirar', len(criticos) > 100, '%d' % len(criticos))
    mira('un critico de 1d8+3 va de 5 a 19',
         criticos and min(criticos) >= 5 and max(criticos) <= 19,
         'min %r max %r' % (min(criticos or [0]), max(criticos or [0])))

    # --- presupuesto de encuentro
    mira('cuatro de nivel 1, dificultad baja, son 200 XP',
         presupuesto_encuentro(1, 4, 'baja') == 200, '%r' % presupuesto_encuentro(1, 4, 'baja'))
    mira('cuatro de nivel 5, dificultad alta, son 4.400',
         presupuesto_encuentro(5, 4, 'alta') == 4400, '%r' % presupuesto_encuentro(5, 4, 'alta'))
    mira('uno de nivel 20, dificultad alta, son 22.000',
         presupuesto_encuentro(20, 1, 'alta') == 22000)
    try:
        presupuesto_encuentro(1, 4, 'imposible')
        mira('una dificultad de encuentro inventada se rechaza', False, 'no fallo')
    except ValueError:
        mira('una dificultad de encuentro inventada se rechaza', True)

    # el ejemplo del propio SRD: 200 XP compran un bugbear (200) o seis ratas (25)
    elegidas, sobra = cabe_en(200, [(u'bugbear', 200), (u'rata gigante', 25)])
    mira('200 XP compran un bugbear y no sobra nada',
         elegidas == [u'bugbear'] and sobra == 0, '%r %r' % (elegidas, sobra))
    elegidas, sobra = cabe_en(200, [(u'rata gigante', 25)])
    mira('200 XP compran ocho ratas de 25',
         len(elegidas) == 8 and sobra == 0, '%r %r' % (len(elegidas), sobra))
    elegidas, sobra = cabe_en(90, [(u'lobo', 50), (u'rata', 25)])
    mira('nunca se pasa del presupuesto', sobra >= 0 and sobra == 15,
         '%r %r' % (elegidas, sobra))

    # --- montar un encuentro con criaturas de verdad
    cat = catalogo_criaturas()
    mira('el catalogo trae 336 criaturas', len(cat) == 336, '%d' % len(cat))
    mira('el goblin guerrero vale 50 de experiencia',
         cat['Goblin Warrior']['xp'] == 50)

    elegidas, sobra = monta_encuentro(1, 4, 'baja', entre=[u'Goblin Warrior'])
    mira('200 XP compran cuatro goblins', elegidas == [u'Goblin Warrior'] * 4,
         '%r' % elegidas)
    mira('y no sobra nada', sobra == 0)

    elegidas, sobra = monta_encuentro(5, 4, 'alta')
    coste = sum(cat[n]['xp'] for n in elegidas)
    mira('un encuentro de nivel 5 no se pasa del presupuesto',
         coste <= presupuesto_encuentro(5, 4, 'alta'),
         '%d de %d' % (coste, presupuesto_encuentro(5, 4, 'alta')))
    mira('y gasta algo', coste > 0)
    mira('el resto cuadra con lo gastado',
         sobra == presupuesto_encuentro(5, 4, 'alta') - coste)
    mira('no saca mas del tope', len(elegidas) <= 8, '%d' % len(elegidas))

    elegidas, _ = monta_encuentro(20, 4, 'alta', tope=3)
    mira('el tope de tres se respeta', len(elegidas) <= 3, '%d' % len(elegidas))
    elegidas, sobra = monta_encuentro(1, 1, 'baja', entre=[u'Tarrasque'])
    mira('si nada cabe, no se mete nada', elegidas == [] and sobra == 50,
         '%r %r' % (elegidas, sobra))
    elegidas, _ = monta_encuentro(1, 4, 'baja', entre=[u'No Existe'])
    mira('una criatura que no existe no rompe nada', elegidas == [])

    # con azar, dos encuentros del mismo presupuesto no salen siempre iguales
    uno = monta_encuentro(10, 4, 'media', azar=Dados(semilla=1))[0]
    otro = monta_encuentro(10, 4, 'media', azar=Dados(semilla=77))[0]
    mira('con semillas distintas salen encuentros distintos', uno != otro,
         '%r vs %r' % (uno[:3], otro[:3]))

    # --- CONTROL POSITIVO
    mira('control: un numero mal puesto se ve', not (presupuesto_encuentro(1, 4, 'baja') == 201))

    # --- lo que viene de fuera de la ficha, y el critico del campeon
    mira('media y normal son la misma dificultad', _cd('media') == _cd('normal') == 15)
    mira('y no sale dos veces en la tabla', len(DIFICULTADES) == 6)
    d = Dados(semilla=11)
    t = tira_prueba(kara, u'Atletismo', 'normal', dados=d, suma=4)
    mira('lo que suma de fuera cuenta y se ve',
         t['total'] == t['natural'] + 6 + 4 and t['suma'] == 4 and t['modificador'] == 6)
    t = tira_salvacion(kara, 'des', 'normal', dados=d, suma=-2)
    mira('y lo que resta, tambien', t['total'] == t['natural'] + 2 - 2)
    d = Dados(semilla=12, registra=False)
    desde19 = [ataque(5, 30, '1d8', dados=d, critico_desde=19) for _ in range(3000)]
    mira('desde 19, un 19 es critico y toca aunque no llegue',
         all(r['critico'] and r['toca'] for r in desde19 if r['natural'] == 19))
    mira('y un 18 no', not any(r['critico'] for r in desde19 if r['natural'] == 18))
    mira('salen el doble de criticos', 230 <= sum(r['critico'] for r in desde19) <= 370,
         '%d de 3000' % sum(r['critico'] for r in desde19))
    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        d = Dados(semilla=20)
        kara = Ficha(u'Kara', nivel=5,
                     caracteristicas={'fue': 16, 'des': 14, 'con': 15,
                                      'int': 10, 'sab': 12, 'car': 8},
                     competente_en=[u'Atletismo', u'Percepcion'],
                     salvaciones=['fue', 'con'], armadura='Chain Mail', escudo=True)
        bruno = Ficha(u'Bruno', nivel=5, caracteristicas={'fue': 12, 'des': 16,
                                                          'con': 12, 'sab': 14},
                      competente_en=[u'Sigilo', u'Percepcion'],
                      armadura='Leather Armor')
        print(u'La puerta esta atrancada. Kara empuja.')
        t = tira_prueba(kara, u'Atletismo', 'normal', dados=d)
        print(u'  Atletismo %+d contra CD %d -> %d   %s'
              % (t['modificador'], t['dificultad'], t['total'],
                 u'ABRE' if t['pasa'] else u'no cede'))
        print(u'\nDentro hay dos esqueletos. Orden de turno:')
        for f in orden_de_turno([kara, bruno], dados=d):
            print(u'  %d. %-6s %2d  (dado %2d, Destreza %+d)'
                  % (f['puesto'], f['quien'], f['total'], f['dado'], f['destreza']))
        print(u'\nKara ataca al primero (CA 13):')
        r = ataque(7, 13, '1d8+3', dados=d, quien=u'Kara', a_quien=u'esqueleto')
        print(u'  saca %d natural, total %d  ->  %s'
              % (r['natural'], r['tirada']['total'],
                 u'CRITICO' if r['critico'] else (u'toca' if r['toca'] else u'falla')))
        if r['toca']:
            print(u'  dano %d' % r['dano'])
        print(u'\nPresupuesto para dos personajes de nivel 5:')
        for dif in ('baja', 'media', 'alta'):
            print(u'  %-6s %5d XP' % (dif, presupuesto_encuentro(5, 2, dif)))
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python reglas.py --ejemplo\n    python reglas.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
