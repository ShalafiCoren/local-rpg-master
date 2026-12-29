# -*- coding: utf-8 -*-
"""Cómo juegan los que no lleva quien juega: los compañeros y los enemigos.

NO HAY MODELO AQUÍ. Elegir a quién pegar es una cuenta, y el modelo falla en las cuentas y tarda.
Se prueban todas las jugadas que las reglas permiten —casilla, qué hacer, a quién— y se hace la que
más vale. El modelo solo cuenta después lo que ha pasado.

Todos pasan por `usa()` y `anda()`, las mismas puertas que quien juega. Un enemigo no puede hacer nada
que a quien juega se le prohíba.

Los valores están en vida: una jugada que quita ocho vale ocho. Lo demás —curar, guardar conjuros,
no meterse en medio— se pasa a esa moneda con los números de `PESO`, que se ajustan jugando cientos
de partidas solas (`prueba_mesa.py --mide`).
"""

from heroes import HEROES
from pelea import CONJUROS, AGUA, POCION, NoSePuede, media

PESO = dict(mata=6., levanta=26., cura=.75, hueco=3.2, encima=4.5, lejos=.25, andar=.05, golpe=1.1, junto=1.2, bendice=9., expulsa=5.5, objeto=3., torpe=.35)


def acierto(bono, ca, ventaja=0):
    p = min(.95, max(.05, (21 + bono - ca) / 20.))
    return 1 - (1 - p) ** 2 if ventaja > 0 else p * p if ventaja < 0 else p


def _dano(m, b, n, tipo):
    c = m.c(b)
    return 0. if tipo in c.inmune else n * (.5 if tipo in c.resiste else 1.) * (2. if tipo in c.debil else 1.)


def _vale_quitar(m, b, n, p=1.):
    """Lo que vale quitarle `n` de vida a `b` con probabilidad `p`: la vida, y un premio si cae."""
    c = m.c(b)
    n = min(n, c.pg + 2)
    peso = 1.15 if m.figs[b].get('jefe') else 1.
    if m.marca(b, 'expulsado'):
        peso = .3                                # el que huye, que huya: pegarle lo trae de vuelta
    if m.marca(b, 'quieto'):
        return -30.                              # y al que escucha no se le toca
    return p * (n * peso + (PESO['mata'] if n >= c.pg else 0.))


def _golpe(m, i, q, b, a):
    """Lo que vale ese ataque desde la casilla `q`."""
    d = m.cerca(q, m.pos(b))
    lejos = a['lejos'] or (bool(a.get('arroja')) and d > a['alcance'][0])
    al = a['alcance'] if a['lejos'] or not lejos else a['arroja']
    if d > al[-1] or not m.se_ve(q, m.pos(b)):
        return None
    v = 0
    if lejos and (len(al) > 1 and d > al[0] or any(m.cerca(q, m.pos(e)) <= 1 and m.puede(e) for e in m.rivales(i))):
        v -= 1
    if m.marca(b, 'esquiva'):
        v -= 1
    if m.marca(b, 'distraido') or m.marca(b, 'guia') or m.marca(i, 'punteria') or m.marca(i, 'escondida') or m.marca(i, 'molesta', sobre=b):
        v += 1
    if m.marca(i, 'debilitado') or m.marca(i, 'duda'):
        v -= 1
    v = max(-1, min(1, v))
    c = m.c(b)
    n = _dano(m, b, media(a['dano']), a['tipo']) + sum(_dano(m, b, media(x[0]), x[1]) for x in a.get('mas', ()))
    h = HEROES.get(i, {})
    if h.get('furtivo') and a.get('sutil') and not m.P['turno'].get('furtivo') and v >= 0 and (
            v > 0 or any(m.cerca(m.pos(j), m.pos(b)) <= 1 and m.puede(j) for j in m.suyos(i) if j != i)):
        n += _dano(m, b, media(h['furtivo']), a['tipo'])
    veces = a['veces'] if i not in HEROES else 1
    return _vale_quitar(m, b, n * veces, acierto(a['bono'] + (2.5 if m.marca(i, 'bendecido') else 0), c.ca(), v))


def _riesgo(m, i, al, q):
    """Lo que cuesta llegar a `q`: los golpes de quien deja atrás."""
    cam, r = m.camino(al, q), 0.
    for a, b in zip(cam, cam[1:]):
        for e in m.quien_pega_al_irse(i, a, b):
            w = m._arma_de_mano(e)
            r += acierto(w['bono'], m.c(i).ca()) * media(w['dano']) * PESO['golpe']
    return r


def _sitio(m, i, q):
    """Lo bien que se está en `q` al acabar: lejos si se pega de lejos, al lado de los suyos si no."""
    cerca = [e for e in m.rivales(i) if m.cerca(q, m.pos(e)) <= 1 and m.puede(e)]
    if i in ('sombra', 'elio') or any(a['lejos'] for a in getattr(m.c(i), 'ataques', [])[:1]):
        return -PESO['encima'] * len(cerca)
    if i == 'durn':
        return -.6 * len(cerca)
    return 0.


def _avanza(m, i, al, a_quien=None):
    """Si no hay a quién pegar, un paso hacia ellos (o hacia quien se diga)."""
    van = [a_quien] if a_quien else m.rivales(i)
    if not van:
        return
    rutas = [r for r in (m.ruta(m.pos(i), m.pos(e), por_otros=i) for e in van) if r]
    if not rutas:
        return
    ruta = min(rutas, key=len)
    for q in reversed(ruta):
        if q in al and q != m.pos(i):
            try:
                m.anda(i, q)
            except NoSePuede:
                pass
            return


def _huye(m, i):
    al = m.alcance(i)
    q = max(al, key=lambda q: (min([m.cerca(q, m.pos(e)) for e in m.rivales(i)] or [0]), -al[q][0]))
    if q != m.pos(i):
        m.linea(dict(s=u'%s retrocede hasta la pared.' % m.el(i, 1)))
        m.anda(i, q)


def _dura(m):
    """Si la pelea es de las que gastan: contra un jefe o contra más de tres."""
    malos = m.rivales('kara') if 'kara' in m.figs else []
    return any(m.figs[e].get('jefe') for e in malos) or sum(m.c(e).pg for e in malos) > 60


def _es_cosa_suya(m, i, ident):
    """El final lo decide quien juega. Mientras su personaje siga en pie, los compañeros no dicen el nombre por él, y le dejan tocar la
    campana si aún le tiene que llegar el turno. Si deja pasar una ronda entera, la tocan ellos."""
    yo, P = m.E['yo'], m.P
    if m.E['modo'] != 'heroe' or i == yo or not m.en_pie(yo):
        return False
    if ident == 'rito:nombre':
        return True
    return P['orden'].index(yo) > P['indice'] and P['ronda'] - (P.get('toco') or P['dicho']) < 2


def _jugadas(m, i, al):
    """Todas las que valen algo: (valor, casilla, opción, a quién)."""
    r, sitio = [], dict((q, _sitio(m, i, q) - _riesgo(m, i, al, q) - PESO['andar'] * al[q][0]) for q in al)
    ops = dict((o['id'], o) for o in m.opciones(i))
    T, dura = m.P['turno'], _dura(m)
    yo = m.pos(i)
    # con armas, desde cualquier casilla a la que llegue
    for a in getattr(m.c(i), 'ataques', []):
        if not T['accion']:
            break
        for q in al:
            for b in m.rivales(i):
                v = _golpe(m, i, q, b, a)
                if v is not None:
                    r.append((v + sitio[q] - (PESO['lejos'] * m.cerca(q, m.pos(b)) if not a['lejos'] else 0), q, 'arma:' + a['id'], b))
    if i not in HEROES:
        return r
    f = m.c(i).ficha
    for ident, o in ops.items():
        if not o['si']:
            continue
        if ident.startswith('conjuro:'):
            con, k = ident[8:], CONJUROS[ident[8:]]
            gasta = PESO['hueco'] * (o.get('nivel') or 0) * (.35 if dura else 1.)
            mod = f.mod(HEROES[i]['aptitud'])
            if k['hace'] == 'cura':
                for j in o['blancos']:
                    c = m.c(j)
                    falta, n = c.ficha.pg_max - c.pg, media(k['dados']) + mod + 3
                    if c.pg <= 0:
                        r.append((PESO['levanta'] + n * .3 - gasta, yo, ident, j))
                    elif c.pg <= c.ficha.pg_max * .4:
                        r.append((min(falta, n) * PESO['cura'] - gasta, yo, ident, j))
            elif k['hace'] == 'bendice':
                van = sum(1 for j in m.suyos(i) if m.cerca(yo, m.pos(j)) <= k['alcance'])
                r.append(((PESO['bendice'] if dura and van >= 3 else 3.) - gasta, yo, ident, None))
            elif k['hace'] == 'salta':
                continue
            elif k['blanco'] == 'enemigo':
                for q in ([yo] if k['hace'] == 'arma' else al):
                    for b in m.rivales(i):
                        d = m.cerca(q, m.pos(b))
                        if d > k['alcance'] or not m.se_ve(q, m.pos(b)):
                            continue
                        n = _dano(m, b, media(k['dano']) + (mod if k['hace'] == 'arma' else 0), k['tipo'])
                        if k['hace'] == 'ataca':
                            encima = any(m.cerca(q, m.pos(e)) <= 1 and m.puede(e) for e in m.rivales(i))
                            v = _vale_quitar(m, b, n * k.get('veces', 1), acierto(f.competencia() + mod, m.c(b).ca(), -1 if encima else 1 if m.marca(b, 'guia') else 0)) + (
                                3. if k.get('marca') == 'guia' else .8 if k.get('marca') else 0.)
                        elif k['hace'] == 'arma':
                            v = _vale_quitar(m, b, n, acierto(f.competencia() + mod, m.c(b).ca())) * (2.4 if dura and not m.marca(i, 'arma_espiritual') else 1.)
                        elif k['hace'] == 'dardos':
                            v = _vale_quitar(m, b, n * k['veces'])
                        elif k['hace'] == 'salva':
                            v = _vale_quitar(m, b, n, 1 - acierto(m.c(b).ficha.salvacion(k['salva']), m.cd(i)))
                        elif q != yo:
                            continue                   # el abanico, solo desde donde está: calcularlo desde cada casilla cuesta y no cambia casi nada
                        else:
                            v = 0.
                            for j in o['cono'].get(b, ()):
                                p = 1 - acierto(m.c(j).ficha.salvacion(k['salva']), m.cd(i))
                                n1 = _dano(m, j, media(k['dano']), k['tipo'])
                                v += (_vale_quitar(m, j, n1, p) + n1 * .5 * (1 - p)) * (1 if j in m.rivales(i) else -2.2)
                        r.append((v - gasta + sitio[q], q, ident, b))
        elif ident == 'expulsar':
            n = [b for b in o['blancos']]
            r.append((PESO['expulsa'] * len(n) * .5 - (0 if dura else 5), yo, ident, None))
        elif ident == 'atender':
            r.extend((12., yo, ident, j) for j in o['blancos'])
        elif ident == 'agua':
            r.extend((_vale_quitar(m, b, 9., .55) - PESO['objeto'] * (.3 if dura else 1.), yo, ident, b) for b in o['blancos'])
        elif ident == 'pocion' and T['adicional']:
            for j in o['blancos']:
                c = m.c(j)
                if c.pg <= 0:
                    r.append((PESO['levanta'] - 2, yo, ident, j))
                elif c.pg <= c.ficha.pg_max * .35:
                    r.append((7 * PESO['cura'] - PESO['objeto'] * .5 + 2, yo, ident, j))
        elif ident == 'aliento':
            r.append((min(8.5, f.pg_max - f.pg) * PESO['cura'] - 2., yo, ident, None))
        elif ident == 'punteria' and T['accion']:
            r.append((3.5 if any(m.se_ve(yo, m.pos(b)) for b in m.rivales(i)) else 0., yo, ident, None))
        elif ident.startswith('rito:'):
            if not _es_cosa_suya(m, i, ident):
                r.append((60., yo, ident, None))
        elif ident == 'subita' and not T['accion']:
            r.append((9. if dura and any(_golpe(m, i, yo, b, a) for b in m.rivales(i) for a in m.c(i).ataques) else 0., yo, ident, None))
    return r


def juega(m, i):
    """Un turno entero. Hace jugadas mientras alguna valga la pena y las reglas dejen."""
    if m.marca(i, 'expulsado'):
        return _huye(m, i)
    if m.marca(i, 'quieto'):
        return None
    for _ in range(7):
        if not m.P or i not in m.figs or not m.en_pie(i) or not m.puede(i):
            return
        al = m.alcance(i)
        js = [j for j in _jugadas(m, i, al) if j[0] > .4]
        if not js:
            break
        v, q, ident, b = max(js, key=lambda j: (round(j[0], 3), -al[j[1]][0], m.p.dados.azar.random()))
        try:
            if q != m.pos(i) and not m.anda(i, q):
                return
            m.usa(i, ident, b)
        except NoSePuede:
            break
        if m.P and not m.P['turno']['accion'] and not m.P['turno']['adicional']:
            break
    if not m.P or i not in m.figs or not m.en_pie(i):
        return
    if m.P['turno']['accion'] and m.P['turno']['mov']:
        _avanza(m, i, m.alcance(i))
        if m.P and m.en_pie(i) and m.P['turno']['accion']:
            js = [j for j in _jugadas(m, i, {m.pos(i): (0, None)}) if j[0] > .4]
            if js:
                v, q, ident, b = max(js, key=lambda j: j[0])
                try:
                    m.usa(i, ident, b)
                except NoSePuede:
                    pass


__all__ = ['juega', 'PESO', 'AGUA', 'POCION']
