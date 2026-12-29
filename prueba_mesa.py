# -*- coding: utf-8 -*-
"""Controles de la mesa: que la aventura se acabe, que se guarde, que no se cuele nada y que nadie haga trampas.

    python prueba_mesa.py            todos, sin modelo y sin tarjeta
    python prueba_mesa.py --mide 48  cuarenta y ocho partidas solas, y las cuentas de cada pelea
"""

import collections
import json
import os
import re
import shutil
import sys
import tempfile
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
import aventura_campana as av                    # noqa: E402
import ia                                        # noqa: E402
import piloto                                    # noqa: E402
from heroes import GRUPO                         # noqa: E402
from mesa import Mesa, diferencia                # noqa: E402
from pelea import NoSePuede                      # noqa: E402

# lo que no puede salir hacia quien juega hasta que se sabe: (cuándo se sabe, lo que no puede salir)
SECRETOS = [
    (lambda s: s.get('p:arce') or s.get('p:nombre'), [u'Arce', 'arce']),
    (lambda s: s.get('p:nombre'), [u'Tobías', 'tobias', 'Tobias']),
    (lambda s: s.get('p:vivo'), [u'Anselmo', 'anselmo']),
    (lambda s: s.get('pasadizo'), [u'pasadizo', u'Pasadizo']),
    (lambda s: s.get('llave'), [u'Abrirla con la llave']),
    (lambda s: s.get('visto:sala:osario'), [u'osario', u'Osario']),
    (lambda s: s.get('visto:sala:capilla'), [u'La capilla']),
    (lambda s: s.get('visto:sala:campana') or s.get('p:nombre'), [u'La sala de la campana', u'El campanero', u'por el pasadizo hasta el final']),
    (lambda s: s.get('cofre'), [u'badajo de bronce']),
    (lambda s: False, [u'aventura_campana', u'Skeleton', u'Wight', u'Specter']),
]


def aplica(v, d):
    """Lo que hace la página con una diferencia. Igual que en `web/red.js`."""
    v = dict(v)
    for k, w in d.items():
        if isinstance(w, dict) and isinstance(v.get(k), dict) and k in ('celdas', 'figs', 'cosas', 'luces', 'sitios', 'cartas'):
            c = dict(v[k])
            for q, x in w.items():
                if x is None:
                    c.pop(q, None)
                else:
                    c[q] = x
            v[k] = c
        else:
            v[k] = w
    return v


class Banco(object):
    def __init__(self):
        self.bien = self.total = 0

    def mira(self, nombre, cond, detalle=u''):
        self.total += 1
        self.bien += bool(cond)
        if not cond:
            print(u'FALLA %s  %s' % (nombre, str(detalle)[:400]))
        return bool(cond)


def igual(a, b):
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def huella(m):
    """Todo lo que una orden puede cambiar."""
    return json.dumps([m.E, [m.pos(i) for i in m.figs], [[m.p.ficha(m.nom(i)).pg, m.p.mochila(m.nom(i)).objetos, m.p.magia.usados.get(m.nom(i))] for i in GRUPO],
                       [m.c(e).pg for e in m.figs if m.P and m.figs[e].get('mal')]], sort_keys=True, ensure_ascii=False, default=str)


def no_puede(m, o):
    """La orden se rechaza y no cambia nada."""
    antes = huella(m)
    try:
        m.haz(o)
    except NoSePuede as e:
        return antes == huella(m) and bool(str(e))
    return False


def partida_vigilada(b, semilla, yo, estilo, modo='heroe'):
    """Una partida entera con un jugador y un máster mirando. Comprueba lo que sale en cada aviso."""
    m, sale, n = Mesa(yo=yo, semilla=semilla, modo=modo), [], [0, 0]
    copia = {}
    colado, distinto, sin_estado = [], [], []

    def oye(e):
        n[0] += 1
        t = json.dumps(e, ensure_ascii=False)
        n[1] += len(t)
        sale.append((e.get('t'), t))
        if 'e' in e:
            copia['v'] = aplica(copia['v'], e['e'])

    def revisa():
        # lo que se cuenta en una orden puede ser justo lo que se acaba de saber: se mira al acabarla
        for sabe, palabras in SECRETOS:
            if not sabe(m.E['si']):
                for que, t in sale:
                    for p in palabras:
                        if p in t:
                            colado.append((p, que, t[max(0, t.find(p) - 60):t.find(p) + 60]))
        del sale[:]
    j = m.oye('jugador', oye)
    foto = json.dumps(m.foto(j), ensure_ascii=False)
    for sabe, palabras in SECRETOS:
        for p in palabras:
            if not sabe(m.E['si']) and p in foto:
                colado.append((p, 'foto', foto[max(0, foto.find(p) - 60):foto.find(p) + 60]))
    copia['v'] = json.loads(foto)['vista']
    p, fallos, al_modelo = piloto.Piloto(m, estilo), 0, []
    for _ in range(400):
        o = p.orden()
        if o is None:
            break
        try:
            m.haz(o)
        except NoSePuede:
            fallos += 1
            if fallos > 25:
                break
        al_modelo += [h for c in m.cuentos for h in c.get('hechos', ())]
        m.cuentos = []
        revisa()
        if not igual(copia['v'], json.loads(json.dumps(m.vista('jugador')))):
            v = json.loads(json.dumps(m.vista('jugador')))
            distinto.append((o, [k for k in v if not igual(v[k], copia['v'].get(k))]))
            copia['v'] = v
        # quien no está a la vista, no sale
        ve = m._mira()[0]
        for i in copia['v']['figs']:
            if m.pos(i) not in ve:
                sin_estado.append((i, m.pos(i)))
    return dict(mesa=m, colado=colado, distinto=distinto, a_oscuras=sin_estado, avisos=n[0], bytes=n[1], fallos=fallos, acaba=m.E['fase'] == 'fin', al_modelo=al_modelo)


def prueba():
    b = Banco()
    t0 = time.time()
    # ---------------------------------------------------------------- partidas enteras
    for k, (yo, estilo) in enumerate([('kara', 'curioso'), ('sombra', 'directo'), ('durn', 'curioso'), ('elio', 'curioso')]):
        r = partida_vigilada(b, 100 + k, yo, estilo)
        b.mira(u'%s acaba la aventura' % yo, r['acaba'], r['mesa'].E['fase'])
        b.mira(u'%s: no se cuela ningún secreto' % yo, not r['colado'], r['colado'][:3])
        b.mira(u'%s: la página tiene lo mismo que el servidor' % yo, not r['distinto'], r['distinto'][:3])
        b.mira(u'%s: nadie a oscuras se ve' % yo, not r['a_oscuras'], r['a_oscuras'][:3])
        b.mira(u'%s: el piloto no pide imposibles' % yo, r['fallos'] == 0, r['fallos'])
        m = r['mesa']
        b.mira(u'%s: sube de nivel' % yo, all(m.p.ficha(m.nom(i)).nivel == 4 for i in GRUPO))
        b.mira(u'%s: los avisos no pesan' % yo, r['bytes'] / r['avisos'] < 4000, r['bytes'] / r['avisos'])
        textos = u' '.join(str(l.get(c, u'')) for l in m.E['relato'] for c in ('m', 's', 't', 'd', 'det'))
        malas = sorted(set(re.findall(r'\b(?:the|with|sword|bow|axe|shield|flame|missile|word|wounds|beam|damage|hit|piercing|slashing|bludgeoning|radiant|necrotic|fire|cold)\b', textos, re.I)))
        b.mira(u'%s: todo en castellano' % yo, not malas, malas)
        malas = sorted(set(re.findall(r'\w*(?:sword|bow|axe|mace|dagger|shield|staff|bolt|flame|wounds|word)\w*', u' '.join(r['al_modelo']), re.I)))
        b.mira(u'%s: y lo que se le cuenta al modelo, también' % yo, len(r['al_modelo']) > 5 and not malas, malas or len(r['al_modelo']))
        b.mira(u'%s: ningún texto a medio rellenar' % yo, not re.search(r'%[sd]|\{\w*\}|None|dict\(', textos), re.findall(r'.{20}(?:%[sd]|\{\w*\}|None|dict\().{20}', textos)[:2])
    # ---------------------------------------------------------------- mirando
    m = Mesa(yo='kara', semilla=7, modo='observa')
    r = piloto.juega(m)
    b.mira(u'se puede solo mirar', r['acaba'], r)
    # ---------------------------------------------------------------- guardar y volver
    d = tempfile.mkdtemp(prefix='rol-mesa-')
    try:
        m = Mesa(carpeta=d, yo='elio', semilla=5)
        p, en_pelea = piloto.Piloto(m), 0
        for _ in range(60):
            o = p.orden()
            if o is None or en_pelea > 3:
                break
            m.haz(o)
            en_pelea += bool(m.P)
        b.mira(u'para a media pelea', bool(m.P), m.E['fase'])
        otra = Mesa(carpeta=d)
        b.mira(u'al abrirla está como estaba', igual(m.vista('jugador'), otra.vista('jugador')), [k for k in m.vista('jugador') if not igual(m.vista('jugador')[k], otra.vista('jugador').get(k))])
        b.mira(u'y también para el máster', igual(m.vista('master'), otra.vista('master')), [k for k in m.vista('master') if not igual(m.vista('master')[k], otra.vista('master').get(k))])
        b.mira(u'con todo el relato', m.E['relato'] == otra.E['relato'])
        r = piloto.juega(otra)
        b.mira(u'y se acaba desde ahí', r['acaba'], r)
        ps = otra.puntos()
        b.mira(u'hay puntos a los que volver', len(ps) > 4 and any(x['clave'] for x in ps), len(ps))
        antes = next(x for x in ps if u'Antes de pelear' in x['que'])
        otra.vuelve(antes['n'])
        b.mira(u'se vuelve a antes de la pelea', not otra.P and otra.E['fase'] == 'explora', otra.E['fase'])
        r = piloto.juega(otra)
        b.mira(u'y se juega de otra manera', r['acaba'], r)
        b.mira(u'los puntos corrientes no se amontonan', len([x for x in otra.puntos() if not x['clave']]) <= 14)
        try:
            otra.vuelve(9999)
            b.mira(u'un punto que no existe', False)
        except NoSePuede:
            b.mira(u'un punto que no existe', True)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # ---------------------------------------------------------------- trampas
    m = Mesa(yo='kara', semilla=3)
    ini = m.pos('kara')
    for nombre, o in (
            (u'una orden que no existe', dict(que='gana')), (u'una orden sin nombre', dict()), (u'una orden con trampa', dict(que='__class__')), (u'una orden de dentro', dict(que='pelea', id='x')),
            (u'salir del mapa', dict(que='ve', x=-5, y=300)), (u'andar sin decir a dónde', dict(que='ve', x='a')), (u'meterse en la pared', dict(que='ve', x=0, y=0)),
            (u'salir por la puerta', dict(que='ve', x=6, y=11)), (u'tocar lo que está en otra zona', dict(que='accion', id='cofre_abrir')),
            (u'subir sin haber bajado', dict(que='accion', id='escalera_final')), (u'descansar sin estar cansado no se niega, pero elegir final sí', dict(que='elige', id='verdad')),
            (u'acabar un turno que no hay', dict(que='acaba')), (u'curar con lo que no se tiene', dict(que='usa', id='pocion', en='kara')), (u'curar a quien no está', dict(que='usa', id='cura', en='bruna')),
            (u'ir por un camino que no se ha visto', dict(que='camino', k=4)), (u'hablar con quien no está', dict(que='hablar', con='sotana'))):
        b.mira(u'no deja %s' % nombre, no_puede(m, o))
    m.haz(dict(que='ve', x=3, y=2))
    b.mira(u'pero andar sí deja', m.pos('kara') == (3, 2) and ini != (3, 2), m.pos('kara'))
    b.mira(u'y los demás van detrás', all(m.cerca(m.pos(i), (3, 2)) <= 4 for i in GRUPO), [m.pos(i) for i in GRUPO])
    b.mira(u'cada uno en su casilla', len(set(m.pos(i) for i in m.figs)) == len(m.figs))
    # ---------------------------------------------------------------- escribir
    m = Mesa(yo='kara', semilla=3)
    b.mira(u'pensar no lo oye nadie', m.escribe('pienso', u'Esto huele mal.') is None and not m.cuentos)
    a = m.escribe('hago', u'Miro debajo de los bancos.')
    b.mira(u'lo que se hace va al árbitro', a['tipo'] == 'hago' and any(x[0] == 'libro_leer' for x in a['cosas']), a)
    b.mira(u'y no le cuenta lo que no se ve', not any('norte' in x[0] or 'cofre' in x[0] for x in a['cosas']))
    m.resuelve(a, dict(que='otra', tirada='percepcion', dificultad='facil', quien='sombra'))
    b.mira(u'el árbitro pide una tirada y sale un dado', any(l.get('t') == u'Percepción de Sombra' for l in m.E['relato']), m.E['relato'][-2:])
    c = [x for x in m.cuentos if x['tipo'] == 'hago']
    b.mira(u'y el máster recibe cómo ha salido', len(c) == 1 and c[0]['sale'] in ('bien', 'mal') and not re.search(r'\d', c[0]['texto']), c)
    m.resuelve(m.escribe('hago', u'Vuelo hasta la luna.'), dict(que='otra', tirada='ninguna', dificultad='imposible'))
    b.mira(u'lo imposible no sale', m.cuentos[-1]['sale'] == 'imposible')
    m.resuelve(m.escribe('hago', u'Me siento.'), None)
    b.mira(u'sin árbitro también se sigue', m.cuentos[-1]['sale'] == 'sin tirar')
    m.resuelve(m.escribe('hago', u'Busco el nombre en el libro.'), dict(que='libro_leer', quien='elio', tirada='', dificultad='normal'))
    b.mira(u'reconoce lo que está escrito', m.E['si'].get('visto:libro_leer'))
    a = m.escribe('digo', u'¿Quién está enterrado ahí abajo?')
    b.mira(u'hablar pregunta por el tema', a['tipo'] == 'habla' and set(a['temas']) == {'vivo', 'abrio'}, a)
    b.mira(u'y no le cuenta el secreto a nadie', u'Anselmo' not in json.dumps(a, ensure_ascii=False) and u'vivo dentro' not in json.dumps(a, ensure_ascii=False), a)
    m.resuelve(a, dict(tema='no existe', tono='preguntar'))
    b.mira(u'un tema inventado no abre nada', not m.E['gente']['bruna']['dichos'])
    for _ in range(12):
        if 'vivo' in m.E['gente']['bruna']['dichos']:
            break
        m.habla(u'Dímelo.', 'vivo')
    b.mira(u'al final lo cuenta, y queda apuntado', m.E['si'].get('p:vivo') and any(u'bisabuelo' in str(l.get('m')) for l in m.E['relato']))
    b.mira(u'a un compañero se le habla por su nombre', m.escribe('digo', u'Durn, ¿tú qué dices?')['tipo'] == 'directo')
    try:
        m.escribe('hago', u'   ')
        b.mira(u'el vacío no vale', False)
    except NoSePuede:
        b.mira(u'el vacío no vale', True)
    # ---------------------------------------------------------------- pelear a mano
    m = Mesa(yo='kara', semilla=12)
    m.haz(dict(que='accion', id='trampilla_bajar'))
    m.haz(dict(que='camino', k=0))
    b.mira(u'al llegar a la nave se para a mirarla', not m.P and m.sala_de(m.pos('kara')) == 'nave', m.pos('kara'))
    b.mira(u'y hay algo que hacer', len(m.sugiere()) > 0, m.sugiere())
    m.haz(dict(que='camino', k=1))
    b.mira(u'la nave empieza la pelea', bool(m.P) and m.P['id'] == 'nave')
    for _ in range(3):
        if m.me_toca():
            break
    v = m.vista('jugador')
    b.mira(u'me toca y se dice', v['turno']['mio'] == 1 and v['turno']['mov'] > 0, v['turno'])
    b.mira(u'los enemigos no enseñan su vida', all('pg' not in f and 'ca' not in f and 'vida' in f for f in v['figs'].values() if f.get('mal')))
    b.mira(u'y al máster sí', all('pg' in f for f in m.vista('master')['figs'].values() if f.get('mal')))
    lejos = max(((x, y) for x in range(6, 15) for y in range(7, 14)), key=lambda q: m.cerca(q, m.pos('kara')) if q not in m.alcance('kara') else -1)
    b.mira(u'no se llega más allá de los pasos', no_puede(m, dict(que='ve', x=lejos[0], y=lejos[1])), lejos)
    b.mira(u'no se pega a un amigo', no_puede(m, dict(que='pelea', id='arma:Longsword', blanco='elio')))
    b.mira(u'no se lanza lo que no se sabe', no_puede(m, dict(que='pelea', id='conjuro:Scorching Ray', blanco='casco1')))
    b.mira(u'no se descansa en mitad', no_puede(m, dict(que='descansa')))
    b.mira(u'no se abre un arcón en mitad', no_puede(m, dict(que='accion', id='arcon_abrir')))
    m.haz(dict(que='pelea', id='esquivar'))
    hechas = m.P['turno'].get('accion')
    b.mira(u'una acción por turno', hechas == 0 or not m.me_toca() or m.P['ronda'] > 1, hechas)
    if m.me_toca() and hechas == 0:
        b.mira(u'y la segunda no', no_puede(m, dict(que='pelea', id='esquivar')))
        m.haz(dict(que='acaba'))
    b.mira(u'al acabar pasa la ronda', not m.P or m.P['ronda'] >= 2, m.P and m.P['ronda'])
    a = m.escribe('hago', u'Le lanzo una vela a la cara') if m.me_toca() else None
    if a:
        b.mira(u'en pelea el árbitro sabe a quién', a['tipo'] == 'pelea' and len(a['blancos']) >= 4)
        m.resuelve(a, dict(que='otra', efecto='estorbar', blanco=a['blancos'][0][0], tirada='juego de manos', dificultad='facil'))
        b.mira(u'una ocurrencia gasta la acción', any(u'Juego de manos' in str(l.get('t')) for l in m.E['relato'][-40:]))
    # ---------------------------------------------------------------- lo que no sale dos veces no se cuenta igual dos veces
    m = Mesa(yo='kara', semilla=3)
    m.tirada = lambda *a, **k: dict(pasa=False)
    for i in ('elio', 'sombra', 'kara'):
        m.haz(dict(que='accion', id='libro_leer', quien=i))
    ls = [l['m'] for l in m.E['relato'] if l.get('m')][-3:]
    b.mira(u'el fallo repetido se dice en corto', len(ls[0]) > 40 and ls[1:] == [u'Sombra tampoco.', u'Tú tampoco.'], ls)
    # ---------------------------------------------------------------- lo que se sugiere
    m, mal, sin_sitio, umbral = Mesa(yo='kara', semilla=8), [], [], []
    p = piloto.Piloto(m)
    b.mira(u'cada sugerencia dice sobre qué es', all(len(r) == 4 and r[3] and r[2] in m._acc and len(r[3]) <= 46 for r in av.RUMBO), [r for r in av.RUMBO if len(r) != 4])
    while m.E['fase'] != 'fin':
        s = m.sugiere()
        if m.E['fase'] == 'explora' and not m.P:
            if len(s) > 4 or not s:
                mal.append((m.E['orden'], s))
            if m._caminos() and not any(x['o']['que'] == 'camino' or x.get('fuerte') for x in s):
                sin_sitio.append((m.E['orden'], [x['t'] for x in s]))
            if m._codigo(*m.pos('kara')) in (8, 9):
                umbral.append((m.E['orden'], m.pos('kara')))
        o = p.orden()
        if o is None:
            break
        m.haz(o)
    b.mira(u'siempre hay algo que hacer, y como mucho cuatro cosas', not mal, mal[:2])
    b.mira(u'y siempre se puede seguir adelante', not sin_sitio, sin_sitio[:2])
    b.mira(u'nadie se queda debajo de una puerta', not umbral, umbral[:3])
    # ---------------------------------------------------------------- la pelea del final
    def hasta_la_campana(semilla, yo='kara'):
        m = Mesa(yo=yo, semilla=semilla)
        p = piloto.Piloto(m, 'directo')
        while not (m.P and m.P['id'] == 'campana'):
            m.haz(p.orden())
        return m, p
    m, p = hasta_la_campana(9)
    jefe = next(e for e in m.figs if m.figs[e].get('jefe'))
    x, y = next(q for q in ((x, y) for x in range(2, 20) for y in range(1, 9)) if m._pisa(q[0], q[1], m._z()) and q not in m.ocupadas())
    m._sale('hueso', x, y, 0)
    b.mira(u'hay más de uno contra quien pelear', len(m.gente('malos')) > 1, m.gente('malos'))
    avisos = []
    m.oye('jugador', avisos.append)
    m.co.dana(m.nom(jefe), 99)
    m._tras_dano(jefe, 99)
    b.mira(u'cae el jefe y se acaba la pelea', m._acaba() and not m.P and m.E['fase'] == 'explora', (m.gente('malos') if m.P else '', m.E['fase']))
    b.mira(u'los que levantó caen a la vez', any(a.get('t') == 'caen' for a in avisos), [a.get('t') for a in avisos])
    m, p = hasta_la_campana(9)
    for x in ('p:nombre', 'p:rito'):
        m.pon_bandera(x)
    while not m.me_toca():
        m.haz(dict(que='acaba'))
    m.P['orden'] = ['kara'] + [i for i in m.P['orden'] if i != 'kara']
    m.P['indice'] = 0
    for i in ('sombra', 'durn', 'elio'):
        b.mira(u'el nombre no lo dice %s por ti' % i, not any(j[2] == 'rito:nombre' for j in ia._jugadas(m, i, m.alcance(i))))
    m.haz(dict(que='pelea', id='rito:nombre'))
    jefe = next(e for e in m.figs if m.figs[e].get('jefe'))
    b.mira(u'al oír su nombre se queda quieto', m.marca(jefe, 'quieto') and m.P['dicho'] == m.P['ronda'], m.P['dicho'])
    m.P['toco'], m.P['turno']['accion'] = m.P['ronda'], 1
    b.mira(u'dos toques en la misma ronda, no', no_puede(m, dict(que='pelea', id='rito:tocar')))
    try:
        r = piloto.juega(Mesa(yo='elio', semilla=1175), 'directo')
        b.mira(u'la partida que no acababa ya acaba', r['acaba'], r)
    except RuntimeError as e:
        b.mira(u'la partida que no acababa ya acaba', False, e)
    # ---------------------------------------------------------------- la diferencia
    x, y = dict(figs=dict(a=1, b=2), n=1), dict(figs=dict(a=1, c=3), n=1)
    b.mira(u'la diferencia lleva lo justo', diferencia(x, y) == dict(figs=dict(c=3, b=None)), diferencia(x, y))
    b.mira(u'y sin cambios, nada', diferencia(x, x) == {})
    b.mira(u'el detector de secretos ve un secreto', any(p in u'Se llamaba Tobías' for _, ps in SECRETOS for p in ps))
    print(u'%d de %d   (%.0f s)' % (b.bien, b.total, time.time() - t0))
    return b.bien == b.total


def mide(n, desde=1):
    """Muchas partidas y las cuentas de cada pelea: rondas, vida que queda y cuántos acaban en el suelo."""
    rondas, vida, suelo, fin, caen, no = [collections.defaultdict(list) for _ in range(3)] + [collections.Counter(), 0, collections.Counter()]
    t0 = time.time()
    for k in range(n):
        m = Mesa(yo=GRUPO[k % 4], semilla=desde + k)
        gana = m._gana

        def g(por_rito=False, m=m, gana=gana):
            pid = m.P['id'] + (' (rito)' if por_rito else '')
            rondas[pid].append(m.P['ronda'])
            suelo[pid].append(sum(not m.en_pie(i) for i in GRUPO))
            fs = [m.p.ficha(m.nom(i)) for i in GRUPO]
            vida[pid].append(sum(max(0, f.pg) for f in fs) / float(sum(f.pg_max for f in fs)))
            return gana(por_rito)
        m._gana = g
        r = piloto.juega(m, ('curioso', 'curioso', 'directo')[k % 3])
        fin[r['final']] += 1
        caen += bool(r['caidas'])
        no[r['fallos']] += 1
    print('%d partidas en %.0f s · caen todos alguna vez: %d · finales: %s' % (n, time.time() - t0, caen, dict(fin)))
    for k in rondas:
        q = len(rondas[k])
        print('%-16s %3d veces · %.1f rondas (máximo %d) · queda %.0f %% de la vida · alguien en el suelo %.0f %%' % (
            k, q, sum(rondas[k]) / float(q), max(rondas[k]), 100 * sum(vida[k]) / q, 100 * sum(x > 0 for x in suelo[k]) / q))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--mide' in sys.argv:
        mide(int(sys.argv[sys.argv.index('--mide') + 1]))
    else:
        sys.exit(0 if prueba() else 1)
