# -*- coding: utf-8 -*-
"""El juego encendido: sirve la mesa, enciende al máster y su voz, y se apaga solo al cerrar la pestaña.

    python juego.py                          la mesa en http://127.0.0.1:8793/
    python juego.py --abre                   y la abre en el navegador
    python juego.py --falso                  con un máster de mentira, sin modelo y sin tarjeta
    python juego.py --modelo RUTA.gguf       con otro modelo (o RPG_MODEL)
    python juego.py --url http://127.0.0.1:8080     con un servidor que ya está en marcha (o RPG_LLM_URL)

Las partidas van a `partidas/`, junto a este fichero, o a la carpeta de RPG_DATA o de `--datos`.

Solo escucha en este PC, y comprueba en cada petición que viene de su propia página: una web abierta
en otra pestaña no puede mandar órdenes a la partida.

LO QUE VIAJA. La página recibe una foto de lo que se ve y, a partir de ahí, un aviso por cada cosa
que pasa con lo que cambia. No pregunta nunca «¿hay algo nuevo?». Las órdenes van por otro camino, y
un «no se puede» vuelve con el motivo escrito para quien juega.
"""

import argparse
import json
import mimetypes
import os
import queue
import re
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from heroes import GRUPO, HEROES                         # noqa: E402
from maestro import Maestro, cronica                     # noqa: E402
from mesa import Mesa                                    # noqa: E402
from motor import Falso, Motor                          # noqa: E402
from pelea import NoSePuede                              # noqa: E402
from piloto import Piloto                                # noqa: E402
from voz import Voz                                      # noqa: E402

PUERTO = int(os.environ.get('RPG_PORT') or 8793)
DATOS = os.environ.get('RPG_DATA') or os.path.join(AQUI, 'partidas')
FALLOS = os.path.join(DATOS, 'fallos.log')                 # lo cambia `Juego` a su propia carpeta
WEB = os.path.join(AQUI, 'web')
SIN_NADIE = 40                                            # segundos sin ninguna página abierta y se apaga
TIPOS = {'.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.html': 'text/html', '.glb': 'model/gltf-binary', '.json': 'application/json',
         '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.mp3': 'audio/mpeg', '.wav': 'audio/wav'}


class Cliente(object):
    """Una página abierta."""

    def __init__(self, para):
        self.para, self.cola, self.oye = para, queue.Queue(), None


class Juego(object):

    def __init__(self, datos=DATOS, motor=None, voz=True, puerto=PUERTO):
        global FALLOS
        FALLOS = os.path.join(datos, 'fallos.log')
        self.datos, self.candado, self.clientes = datos, threading.RLock(), []
        self.motor, self.mesa, self.maestro, self.piloto, self.id = motor or Motor(), None, None, None, None
        self.ultimo, self.para_todo, self.alguna_vez = time.time(), threading.Event(), False
        self.voz = Voz(puerto, self._suena) if voz else None
        self.habla, self.dormir, self.pidiendo = False, 0, threading.Lock()
        os.makedirs(datos, exist_ok=True)
        threading.Thread(target=self._vigila_motor, daemon=True).start()

    # ------------------------------------------------------------------ el máster
    def despierta(self):
        self.motor.enciende()

    def _vigila_motor(self):
        antes = None
        while not self.para_todo.is_set():
            e = (self.motor.estado, self.motor.por_que, self.voz.estado if self.voz else '')
            if e != antes:
                listo = e[0] == 'listo' and (not antes or antes[0] != 'listo')
                antes = e
                self.a_todos(dict(t='motor', **self.estado_motor()))
                if listo and self.maestro:
                    self.maestro.despierta()
            self.para_todo.wait(.3)

    def estado_motor(self):
        return dict(estado=self.motor.estado, por_que=self.motor.por_que, modelo=getattr(self.motor, 'nombre', u'de mentira'), voz=self.voz.estado if self.voz else 'no hay')

    # ------------------------------------------------------------------ las partidas
    def _ruta(self, ident):
        if not re.match(r'^[0-9]{8}-[0-9]{6}(-\d+)?$', ident or ''):
            raise NoSePuede(u'Esa partida no existe.')
        return os.path.join(self.datos, ident)

    def lista(self):
        r = []
        for d in sorted(os.listdir(self.datos), reverse=True):
            f = os.path.join(self.datos, d, 'ficha.json')
            if os.path.exists(f) and os.path.exists(os.path.join(self.datos, d, 'partida.sqlite3')):
                try:
                    with open(f, encoding='utf-8') as g:
                        r.append(dict(json.load(g), id=d))
                except ValueError:
                    pass
        return r[:30]

    def nueva(self, yo, modo):
        if yo not in GRUPO or modo not in ('heroe', 'observa', 'narra'):
            raise NoSePuede(u'Elige a uno de los cuatro.')
        ident = base = time.strftime('%Y%m%d-%H%M%S')
        n = 1
        while os.path.exists(os.path.join(self.datos, ident)):
            n += 1
            ident = '%s-%d' % (base, n)
        with self.candado:
            m = Mesa(carpeta=os.path.join(self.datos, ident), yo=yo, modo=modo)
            m.guarda()
            self._pon(m, ident)
            self._di_el_principio()

    def abre(self, ident):
        with self.candado:
            if ident == self.id:
                return
            d = self._ruta(ident)
            if not os.path.exists(os.path.join(d, 'partida.sqlite3')):
                raise NoSePuede(u'Esa partida no existe.')
            self._pon(Mesa(carpeta=d), ident)

    def _pon(self, m, ident):
        self.cierra_mesa()
        self.mesa, self.id = m, ident
        self.maestro = Maestro(m, self.motor, self.candado, os.path.join(m.carpeta, 'tiempos.jsonl'))
        m.hay_master = lambda: self.motor.estado == 'listo'
        self.piloto = Piloto(m)
        self.despierta()
        m.oye('jugador', self._lee)
        self.maestro.empieza()
        self._ficha()
        for c in self.clientes:
            self._engancha(c)
        self.maestro.despierta()

    def cierra_mesa(self):
        with self.candado:
            if self.voz:
                self.voz.calla()
            if self.mesa:
                self.maestro.para()
                self._ficha()
                self.mesa.guarda()
            for c in self.clientes:
                c.oye = None
            self.mesa = self.maestro = self.id = None

    def _ficha(self):
        """Lo que se enseña en la lista, para no abrir la partida entera."""
        m = self.mesa
        s = m.av.SALAS.get(m.sala_de(m.pos(m.E['yo'])) or '', {})
        f = os.path.join(m.carpeta, 'ficha.json')
        with open(f + '.tmp', 'w', encoding='utf-8') as g:
            json.dump(dict(titulo=m.av.TITULO, yo=m.E['yo'], modo=m.E['modo'], donde=s.get('nombre', u''), cuando=time.time(), acabada=m.E['fase'] == 'fin',
                           final=(m.E.get('final') or {}).get('nombre', u''), ordenes=m.E['orden']), g, ensure_ascii=False)
        os.replace(f + '.tmp', f)

    # ------------------------------------------------------------------ quien mira
    def _engancha(self, c):
        """Con el candado puesto: la foto y, a partir de ella, los avisos. Así no se pierde ninguno por medio."""
        c.oye = self.mesa.oye(c.para, c.cola.put)
        c.cola.put(dict(t='foto', id=self.id, **self.mesa.foto(c.oye)))

    def llega(self, para):
        c = Cliente(para)
        with self.candado:
            self.clientes.append(c)
            self.alguna_vez, self.ultimo = True, time.time()
            c.cola.put(dict(t='motor', **self.estado_motor()))
            if self.mesa:
                self._engancha(c)
            else:
                c.cola.put(dict(t='portada'))
        return c

    def se_va(self, c):
        with self.candado:
            if c in self.clientes:
                self.clientes.remove(c)
            if self.mesa and c.oye:
                self.mesa.deja_de_oir(c.oye)
            self.ultimo = time.time()

    def a_todos(self, e):
        for c in list(self.clientes):
            c.cola.put(e)

    # ------------------------------------------------------------------ la voz
    def _lee(self, e):
        """Lo que cuenta el máster, en voz alta, y lo que dice la gente que lleva él. Los dados y los avisos no se leen."""
        if not self.voz:
            return
        if e.get('t') == 'vuelta':
            self.voz.calla()
        elif self.habla and e.get('t') == 'linea':
            self._di(e['l'])

    def _di(self, l):
        t = l.get('m') or (l.get('d') if not l.get('t') and l.get('q') not in GRUPO else None)
        if t:
            self.voz.di(l['n_'], t, self.mesa.E['orden'])

    def _suena(self, n, k, lote):
        self.a_todos(dict(t='voz', n=n, k=k, o=lote))

    def pon_voz(self, si):
        self.habla = bool(si)
        if self.voz:
            self.voz.enciende() if si else self.voz.calla()

    def _di_el_principio(self):
        """Una partida nueva empieza con el máster contándola: esas líneas ya estaban escritas antes de que nadie escuchara."""
        if self.voz and self.habla:
            for l in self.mesa.E['relato']:
                self._di(l)

    # ------------------------------------------------------------------ jugar
    def haz(self, o):
        with self.candado:
            m = self._mesa()
            if o.get('que') == 'sigue':
                if m.E['modo'] == 'heroe':
                    raise NoSePuede(u'Aquí decides tú.')
                o = self.piloto.orden()
                if o is None:
                    raise NoSePuede(u'La aventura ha acabado.' if m.E['fase'] == 'fin' else u'No se les ocurre nada más.')
            elif o.get('que') == 'texto':
                return self.texto(o.get('modo'), o.get('texto'))
            elif m.E['modo'] != 'heroe' and o.get('que') != 'elige':
                raise NoSePuede(u'Hoy juegan ellos solos.')
            m.haz(o)
            self._ficha()
            self.maestro.despierta()

    def _mesa(self):
        if not self.mesa:
            raise NoSePuede(u'No hay ninguna partida abierta.')
        return self.mesa

    def texto(self, modo, texto):
        """Dos tiempos: preguntar al árbitro sin parar la mesa y, con lo que diga, hacerlo."""
        if not self.pidiendo.acquire(False):
            raise NoSePuede(u'El máster está leyendo lo anterior.')
        try:
            with self.candado:
                m, M = self._mesa(), self.maestro
                if modo not in ('digo', 'hago', 'pienso', 'master'):
                    raise NoSePuede(u'¿Lo dices, lo haces, lo piensas o me preguntas a mí?')
                pide = m.escribe(modo, texto)
                if pide is None or pide['tipo'] == 'directo':
                    if pide:
                        m.haz(pide['orden'])
                    m.emite(dict(t='listo'))
                    m.guarda()
                    M.despierta()
                    self.pidiendo.release()
                    return
                m.emite(dict(t='piensa', on=1, de='arbitro'), estado=False)
            threading.Thread(target=self._resuelve, args=(m, M, pide), daemon=True).start()
        except BaseException:
            self.pidiendo.release()
            raise

    def _resuelve(self, m, M, pide):
        vez = m.vez
        try:
            f = M.arbitra(pide)
            with self.candado:
                if self.mesa is not m or m.vez != vez:          # mientras lo pensaba se ha cerrado la partida o se ha vuelto atrás
                    return
                m.emite(dict(t='piensa', on=0), estado=False)
                try:
                    m.resuelve(pide, f)
                except NoSePuede as e:
                    m.emite(dict(t='no', por=str(e)), estado=False)
                m.emite(dict(t='listo'))
                m.guarda()
                self._ficha()
                M.despierta()
        finally:
            self.pidiendo.release()

    def cronica(self):
        with self.candado:
            m = self._mesa()
            t = cronica(m)
        f = os.path.join(m.carpeta, 'cronica.md')
        with open(f, 'w', encoding='utf-8') as g:
            g.write(t)
        return t

    # ------------------------------------------------------------------ apagar
    def apaga(self):
        if self.para_todo.is_set():
            return
        self.para_todo.set()
        self.cierra_mesa()
        for c in self.clientes:
            c.cola.put(None)
        self.motor.apaga()
        if self.voz:
            self.voz.vive = False
            self.voz.apaga()


class Pide(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    juego = None                                                    # lo pone `servidor()`

    def log_message(self, *a):
        pass

    def log_error(self, *a):
        pass

    def _de_casa(self):
        """La petición viene de nuestra página: el nombre del sitio y el origen son este PC."""
        yo = ('127.0.0.1:%d' % self.server.server_port, 'localhost:%d' % self.server.server_port)
        o = self.headers.get('Origin')
        return self.headers.get('Host') in yo and (o is None or o in tuple('http://' + x for x in yo)) and self.headers.get('Sec-Fetch-Site', 'same-origin') in ('same-origin', 'none')

    def _manda(self, codigo, cuerpo, tipo='application/json; charset=utf-8', **mas):
        b = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo, ensure_ascii=False).encode('utf-8')
        self.send_response(codigo)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data: blob:; font-src 'self' data:; style-src 'self' 'unsafe-inline'; connect-src 'self' blob:; media-src 'self' blob:; frame-ancestors 'none'")
        for k, v in mas.items():
            self.send_header(k.replace('_', '-'), v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(b)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        J = self.juego
        if not self._de_casa():
            return self._manda(403, dict(no=u'Solo desde este PC.'))
        ruta, _, q = self.path.partition('?')
        try:
            if ruta in ('/', '/master'):
                return self._fichero('index.html')
            if ruta == '/api/eventos':
                return self._eventos('master' if 'para=master' in q else 'jugador')
            if ruta == '/api/estado':
                return self._manda(200, dict(juego='rol', id=J.id, motor=J.estado_motor(), paginas=len(J.clientes)))
            if ruta == '/api/portada':
                import aventura_campana as av
                return self._manda(200, dict(titulo=av.TITULO, subtitulo=av.SUBTITULO, sinopsis=av.SINOPSIS, partidas=J.lista(), estilos=estilos(), heroes=[
                    dict(id=i, n=h['nombre'], f=h['figura'], oficio=h['oficio'], edad=h['edad'], color=h['color'], dice=h['dice'], juega=h['juega'], ella=h['ella']) for i, h in HEROES.items()]))
            if ruta == '/api/puntos':
                with J.candado:
                    return self._manda(200, J._mesa().puntos())
            if ruta == '/api/cronica':
                return self._manda(200, J.cronica().encode('utf-8'), 'text/plain; charset=utf-8')
            m = re.match(r'^/api/voz/(\d+)/(\d+)$', ruta)
            if m:
                b = J.voz.saca(int(m.group(1)), int(m.group(2))) if J.voz else None
                return self._manda(200, b, 'audio/wav', Cache_Control='no-store') if b else self._manda(404, dict(no=u'Ya no está.'))
            return self._fichero(ruta.lstrip('/'))
        except NoSePuede as e:
            self._manda(200, dict(no=str(e)))
        except (ConnectionError, TimeoutError):
            pass

    def _fichero(self, nombre):
        r = os.path.realpath(os.path.join(WEB, nombre.replace('/', os.sep)))
        dentro = os.path.commonpath([r, os.path.realpath(WEB)]) == os.path.realpath(WEB)
        cara = re.match(r'^caras/[a-z]+/([a-z_]+\.webp)$', nombre)
        if dentro and cara and not os.path.isfile(r):                # a un estilo le falta esa cara: mejor la de juguete que un hueco
            r = os.path.join(os.path.realpath(WEB), 'caras', 'kaykit', cara.group(1))
        if not dentro or not os.path.isfile(r):
            return self._manda(404, dict(no=u'No está.'))
        s = os.stat(r)
        marca = '"%x-%x"' % (int(s.st_mtime), s.st_size)
        if self.headers.get('If-None-Match') == marca:
            self.send_response(304)
            self.send_header('ETag', marca)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        with open(r, 'rb') as f:
            t = TIPOS.get(os.path.splitext(r)[1].lower()) or mimetypes.guess_type(r)[0] or 'application/octet-stream'
            self._manda(200, f.read(), t + ('; charset=utf-8' if t.startswith('text') else ''), ETag=marca, Cache_Control='no-cache')

    def _eventos(self, para):
        J = self.juego
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.close_connection = True
        c = J.llega(para)
        try:
            while True:
                try:
                    e = c.cola.get(timeout=4)
                except queue.Empty:
                    self.wfile.write(b': sigo aqui\n\n')
                    self.wfile.flush()
                    continue
                if e is None:
                    break
                self.wfile.write(b'data: ' + json.dumps(e, ensure_ascii=False).encode('utf-8') + b'\n\n')
                self.wfile.flush()
        except OSError:
            pass
        finally:
            J.se_va(c)

    def do_POST(self):
        J = self.juego
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = -1
        if not self._de_casa() or n < 0 or n > 65536 or not (self.headers.get('Content-Type') or '').startswith('application/json'):
            self.close_connection = True
            return self._manda(403, dict(no=u'Solo desde la página del juego.'))
        try:
            o = json.loads(self.rfile.read(n).decode('utf-8') or '{}')
            if not isinstance(o, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            return self._manda(400, dict(no=u'No entiendo eso.'))
        try:
            r = None
            if self.path == '/api/haz':
                r = J.haz(o)
            elif self.path == '/api/nueva':
                r = J.nueva(o.get('yo'), o.get('modo') or 'heroe')
            elif self.path == '/api/abre':
                r = J.abre(o.get('id'))
            elif self.path == '/api/portada':
                J.cierra_mesa()
                J.a_todos(dict(t='portada'))
            elif self.path == '/api/vuelve':
                with J.candado:
                    J._mesa().vuelve(o.get('n') if isinstance(o.get('n'), int) else -1)
            elif self.path == '/api/voz':
                J.pon_voz(o.get('si'))
            elif self.path == '/api/despierta':
                J.despierta()
            elif self.path == '/api/apaga':
                self._manda(200, dict(ok=1))
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            else:
                return self._manda(404, dict(no=u'No está.'))
            self._manda(200, dict(ok=1, **(r or {})))
        except NoSePuede as e:
            self._manda(200, dict(no=str(e)))
        except (ConnectionError, TimeoutError):
            pass
        except Exception:
            registro(traceback.format_exc())
            self._manda(500, dict(no=u'Algo se ha roto por dentro. La partida está guardada en el paso anterior.'))


def estilos():
    """Los juegos de figuras que hay: uno por fichero `figuras_ESTILO.glb`. Los de juguete solo salen mientras no haya otros."""
    hay = sorted(x[8:-4] for x in os.listdir(os.path.join(WEB, 'modelos')) if x.startswith('figuras_') and x.endswith('.glb'))
    return [x for x in hay if x != 'kaykit'] or ['kaykit']


def registro(t):
    """Lo que falla por dentro. Lleva el fallo, no lo que se ha escrito en la partida."""
    try:
        with open(FALLOS, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S\n') + t + '\n')
    except OSError:
        pass


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False                                     # en Windows, con esto a True, dos programas comparten puerto y nadie avisa

    def handle_error(self, *a):
        if not isinstance(sys.exc_info()[1], OSError):
            registro(traceback.format_exc())


def servidor(juego, puerto=PUERTO):
    return Servidor(('127.0.0.1', puerto), type('Pide_', (Pide,), dict(juego=juego)))


def sirve(juego, puerto=PUERTO, sin_nadie=SIN_NADIE):
    """Atiende hasta que no quede ninguna página abierta."""
    s = servidor(juego, puerto)

    def vigila():
        while not juego.para_todo.wait(1):
            if not juego.clientes and time.time() - juego.ultimo > (sin_nadie if juego.alguna_vez else max(sin_nadie, 120)):
                s.shutdown()
                return
    threading.Thread(target=vigila, daemon=True).start()
    try:
        s.serve_forever(.2)
    finally:
        juego.apaga()
        s.server_close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--puerto', type=int, default=PUERTO)
    p.add_argument('--datos', default=DATOS)
    p.add_argument('--falso', action='store_true', help='un máster de mentira, sin modelo')
    p.add_argument('--modelo', default=None, help='el modelo GGUF que arranca el juego; por defecto, RPG_MODEL')
    p.add_argument('--url', default=None, help='un servidor compatible con OpenAI que ya está en marcha; por defecto, RPG_LLM_URL')
    p.add_argument('--sin-voz', action='store_true')
    p.add_argument('--sin-nadie', type=int, default=SIN_NADIE)
    p.add_argument('--abre', action='store_true', help='abre la mesa en el navegador')
    a = p.parse_args()
    j = Juego(a.datos, Falso(ritmo=.03) if a.falso else Motor(a.modelo, url=a.url), voz=not a.sin_voz, puerto=a.puerto)
    url = 'http://127.0.0.1:%d/' % a.puerto
    print('La mesa: %s' % url, flush=True)
    if a.abre:
        import webbrowser
        threading.Timer(.6, webbrowser.open, (url,)).start()
    sirve(j, a.puerto, a.sin_nadie)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
