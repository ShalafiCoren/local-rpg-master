# -*- coding: utf-8 -*-
"""Controles del servidor del juego: por la red, como lo usa la página, con el máster de mentira.

    python prueba_juego.py
"""

import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from juego import Juego, servidor, sirve                # noqa: E402
from motor import Falso                                 # noqa: E402
from prueba_mesa import SECRETOS, aplica                # noqa: E402


class Pagina(object):
    """Lo que hace la página: escuchar, aplicar lo que cambia y mandar órdenes."""

    def __init__(self, puerto, para='jugador'):
        self.puerto, self.avisos, self.v, self.bytes, self.relato = puerto, [], None, 0, []
        self.h = http.client.HTTPConnection('127.0.0.1', puerto, timeout=60)
        self.h.request('GET', '/api/eventos?para=' + para, headers={'Host': '127.0.0.1:%d' % puerto})
        self.r = self.h.getresponse()
        threading.Thread(target=self._lee, daemon=True).start()

    def _lee(self):
        try:
            for l in self.r:
                self.bytes += len(l)
                if l.startswith(b'data: '):
                    e = json.loads(l[6:])
                    if e.get('t') == 'foto':
                        self.v, self.relato = e['vista'], e['relato']
                    elif 'e' in e and self.v is not None:
                        self.v = aplica(self.v, e['e'])
                    if e.get('t') == 'linea':
                        self.relato.append(e['l'])
                    self.avisos.append(e)
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            pass

    def espera(self, f, plazo=12):
        t0 = time.time()
        while time.time() - t0 < plazo:
            if f():
                return True
            time.sleep(.02)
        return False

    def cierra(self):
        try:
            import socket
            self.r.fp.raw._sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass
        self.h.close()


def pide(puerto, metodo, ruta, cuerpo=None, **cab):
    h = http.client.HTTPConnection('127.0.0.1', puerto, timeout=30)
    c = {'Host': '127.0.0.1:%d' % puerto}
    if cuerpo is not None:
        c['Content-Type'] = 'application/json'
    c.update((k.replace('_', '-'), v) for k, v in cab.items())
    h.request(metodo, ruta, None if cuerpo is None else (cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()), c)
    r = h.getresponse()
    b = r.read()
    h.close()
    try:
        return r.status, json.loads(b)
    except ValueError:
        return r.status, b


def prueba():
    bien = total = 0

    def mira(n, c, d=u''):
        nonlocal bien, total
        total += 1
        bien += bool(c)
        if not c:
            print(u'FALLA %s  %s' % (n, str(d)[:500]))
        return c
    d = tempfile.mkdtemp(prefix='rol-juego-')
    f = Falso(ritmo=.001, enciende=.2)
    j = Juego(d, f, voz=False)
    s = servidor(j, 0)
    P = s.server_port
    threading.Thread(target=s.serve_forever, args=(.05,), daemon=True).start()
    try:
        # -------------------------------------------------------- la puerta
        mira(u'la página sale', pide(P, 'GET', '/')[0] == 200)
        for r in ('/../juego.py', '/..%5Cjuego.py', '/%2e%2e/juego.py', '/C:/Windows/win.ini', '/../../../Windows/win.ini', '/nada.js'):
            mira(u'no sirve %s' % r, pide(P, 'GET', r)[0] == 404)
        a, b_ = pide(P, 'GET', '/caras/otro/kara.webp'), pide(P, 'GET', '/caras/kaykit/kara.webp')
        mira(u'si a un estilo le falta una cara, sale la de juguete', a[0] == b_[0] == 200 and len(a[1]) > 1000, a[0])
        mira(u'una cara que no hay en ninguno, no', pide(P, 'GET', '/caras/otro/nadie.webp')[0] == 404)
        mira(u'otro sitio no entra', pide(P, 'GET', '/api/estado', Host='malo.example')[0] == 403)
        mira(u'ni otra página abierta', pide(P, 'POST', '/api/nueva', dict(yo='kara'), Origin='http://malo.example')[0] == 403)
        mira(u'ni un formulario', pide(P, 'POST', '/api/nueva', b'yo=kara', Content_Type='application/x-www-form-urlencoded')[0] == 403)
        mira(u'ni lo que el navegador dice que viene de fuera', pide(P, 'POST', '/api/haz', dict(que='sigue'), Sec_Fetch_Site='cross-site')[0] == 403)
        mira(u'lo que no es una orden', pide(P, 'POST', '/api/haz', b'[1,2]')[0] == 400 and pide(P, 'POST', '/api/haz', b'{roto')[0] == 400)
        mira(u'sin partida lo dice', 'no' in pide(P, 'POST', '/api/haz', dict(que='ve', x=1, y=1))[1])
        mira(u'una partida con trampa', 'no' in pide(P, 'POST', '/api/abre', dict(id='..\\..\\x'))[1])
        mira(u'un héroe que no está', 'no' in pide(P, 'POST', '/api/nueva', dict(yo='gandalf'))[1])
        po = pide(P, 'GET', '/api/portada')[1]
        mira(u'la portada trae a los cuatro', len(po['heroes']) == 4 and po['partidas'] == [] and u'Valdehondo' in po['sinopsis'])
        # -------------------------------------------------------- empezar
        g = Pagina(P)
        mira(u'sin partida, portada', g.espera(lambda: any(e['t'] == 'portada' for e in g.avisos)))
        mira(u'empieza', pide(P, 'POST', '/api/nueva', dict(yo='kara'))[1].get('ok'))
        mira(u'llega la foto', g.espera(lambda: g.v) and g.v['yo'] == 'kara' and len(g.relato) >= 4, g.avisos[-1:])
        pide(P, 'POST', '/api/despierta', {})
        mira(u'el máster despierta y se dice', g.espera(lambda: any(e['t'] == 'motor' and e['estado'] == 'listo' for e in g.avisos)))
        w = Pagina(P, 'master')
        mira(u'el máster también mira', w.espera(lambda: w.v and 'master' in w.v))
        mira(u'y ve más que el jugador', w.v and len(w.v['celdas']) >= len(g.v['celdas']) and 'master' not in g.v)
        # -------------------------------------------------------- jugar
        mira(u'anda', pide(P, 'POST', '/api/haz', dict(que='ve', x=3, y=3))[1].get('ok') and g.espera(lambda: [g.v['figs']['kara'][k] for k in 'xy'] == [3, 3]))
        r = pide(P, 'POST', '/api/haz', dict(que='ve', x=0, y=0))[1]
        mira(u'un no se puede viene explicado', r.get('no') and r['no'][0].isupper(), r)
        n = len(g.relato)
        mira(u'escribe lo que hace', pide(P, 'POST', '/api/haz', dict(que='texto', modo='hago', texto=u'Miro el techo.'))[1].get('ok'))
        mira(u'y el máster lo cuenta', g.espera(lambda: any(u'mentira' in str(l.get('m')) for l in g.relato[n:])), g.relato[n:])
        mira(u'según llega', sum(e['t'] == 'va' for e in g.avisos) > 5)
        mira(u'dice', pide(P, 'POST', '/api/haz', dict(que='texto', modo='digo', texto=u'Durn, ¿qué te parece esto?'))[1].get('ok'))
        mira(u'y Durn contesta', g.espera(lambda: any(l.get('q') == 'durn' and l.get('d') for l in g.relato)), g.relato[-3:])
        mira(u'un modo que no hay', 'no' in pide(P, 'POST', '/api/haz', dict(que='texto', modo='x', texto=u'a'))[1])
        mira(u'ni en la vista ni en los avisos se cuela nada', not [p for sabe, ps in SECRETOS if not sabe(j.mesa.E['si']) for p in ps for e in g.avisos if p in json.dumps(e, ensure_ascii=False)])
        # -------------------------------------------------------- dos a la vez no se pisan
        ls = [threading.Thread(target=pide, args=(P, 'POST', '/api/haz', dict(que='ve', x=x, y=y))) for x, y in ((3, 4), (4, 4), (5, 5), (2, 5), (6, 6), (7, 8))]
        [t.start() for t in ls]
        [t.join() for t in ls]
        time.sleep(.4)
        mira(u'seis órdenes de golpe y cada uno en su casilla', len(set((x['x'], x['y']) for x in g.v['figs'].values())) == len(g.v['figs']))
        mira(u'y la página igual que el servidor', json.dumps(g.v, sort_keys=True) == json.dumps(json.loads(json.dumps(j.mesa.vista('jugador'))), sort_keys=True))
        # -------------------------------------------------------- la voz: qué se lee y qué no
        class Muda(object):
            estado, dice = 'lista', []

            def di(self, n, t, lote=0):
                self.dice.append(t)

            def calla(self):
                self.dice.append('(calla)')

            def enciende(self):
                pass

            def apaga(self):
                pass
        j.voz, j.habla = Muda(), True
        with j.candado:
            j.mesa.linea(dict(m=u'Huele a cera.'))
            j.mesa.linea(dict(q='bruna', d=u'Nueve noches.'))
            j.mesa.linea(dict(q='durn', d=u'Ya.'))
            j.mesa.linea(dict(t=u'Kara mira', d=u'Lo ve', q='kara', bien=1))
            j.mesa.linea(dict(s=u'Un aviso.'))
        mira(u'lee al máster y a Bruna, y a nadie más', Muda.dice == [u'Huele a cera.', u'Nueve noches.'], Muda.dice)
        pide(P, 'POST', '/api/voz', dict(si=False))
        with j.candado:
            j.mesa.linea(dict(m=u'Esto no.'))
        mira(u'al callarlo, se calla', Muda.dice[-1] == '(calla)', Muda.dice)
        j.voz = None
        # -------------------------------------------------------- guardar, cerrar y seguir
        ident = j.id
        a, relato = json.dumps(j.mesa.vista('jugador'), sort_keys=True), len(j.mesa.E['relato'])
        pide(P, 'POST', '/api/portada', {})
        mira(u'vuelve a la portada', g.espera(lambda: g.avisos[-1]['t'] == 'portada'))
        ps = pide(P, 'GET', '/api/portada')[1]['partidas']
        mira(u'y la partida está en la lista', len(ps) == 1 and ps[0]['id'] == ident and ps[0]['donde'] == u'La ermita', ps)
        mira(u'se abre', pide(P, 'POST', '/api/abre', dict(id=ident))[1].get('ok'))
        mira(u'como estaba', json.dumps(j.mesa.vista('jugador'), sort_keys=True) == a and len(j.mesa.E['relato']) == relato)
        pt = pide(P, 'GET', '/api/puntos')[1]
        mira(u'hay puntos', len(pt) >= 1 and pt[-1]['que'] == u'El principio', pt)
        n = len(g.avisos)
        mira(u'vuelve al principio', pide(P, 'POST', '/api/vuelve', dict(n=pt[-1]['n']))[1].get('ok') and g.espera(lambda: any(e.get('t') == 'vuelta' and 'vista' in e for e in g.avisos[n:])), [e['t'] for e in g.avisos[n:]])
        mira(u'la crónica se puede leer', u'Valdehondo' in pide(P, 'GET', '/api/cronica')[1].decode('utf-8'))
        # -------------------------------------------------------- solo mirar
        pide(P, 'POST', '/api/portada', {})
        pide(P, 'POST', '/api/nueva', dict(yo='durn', modo='observa'))
        mira(u'mirando no se manda', 'no' in pide(P, 'POST', '/api/haz', dict(que='ve', x=3, y=3))[1])
        mira(u'pero la partida anda sola', all(pide(P, 'POST', '/api/haz', dict(que='sigue'))[1].get('ok') for _ in range(6)) and j.mesa.E['orden'] == 6)
        # -------------------------------------------------------- el máster se cae
        f.roto = True
        pide(P, 'POST', '/api/portada', {})
        pide(P, 'POST', '/api/nueva', dict(yo='elio'))
        g.espera(lambda: g.v and g.v['yo'] == 'elio')
        n = len(g.relato)
        mira(u'sin máster se sigue jugando', pide(P, 'POST', '/api/haz', dict(que='texto', modo='hago', texto=u'Miro el techo.'))[1].get('ok') and
             g.espera(lambda: any(l.get('m') == u'Lo haces. Todo sigue como estaba.' for l in g.relato)), g.relato[n:])
        g.cierra()
        w.cierra()
        mira(u'una página que se va no deja rastro', g.espera(lambda: not j.clientes, 12), len(j.clientes))
    finally:
        s.shutdown()
        j.apaga()
        s.server_close()
        shutil.rmtree(d, ignore_errors=True)
    # ------------------------------------------------------------ se apaga solo
    d = tempfile.mkdtemp(prefix='rol-juego-')
    import socket
    with socket.socket() as k:
        k.bind(('127.0.0.1', 0))
        P = k.getsockname()[1]
    j = Juego(d, Falso(ritmo=0, enciende=0), voz=False)
    t = threading.Thread(target=sirve, args=(j, P, 2), daemon=True)
    t.start()
    time.sleep(.5)
    g = Pagina(P)
    time.sleep(3.5)
    mira(u'con la página abierta no se apaga', t.is_alive())
    g.cierra()
    t.join(14)
    mira(u'al cerrarla, sí', not t.is_alive())
    shutil.rmtree(d, ignore_errors=True)
    print(u'%d de %d' % (bien, total))
    return bien == total


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(0 if prueba() else 1)
