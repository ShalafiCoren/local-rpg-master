# -*- coding: utf-8 -*-
"""La voz del máster: lee en alto lo que cuenta. Es opcional: sin voz, el juego sigue por escrito.

El juego no trae ningún motor de voz. Habla con un servidor pequeño que cumpla este contrato:

    GET  /health                   200 y un JSON con {"voz": NOMBRE}
    POST /gen  {"text": "..."}     el audio de ese texto, en WAV

Hay dos formas de tenerlo, como con el modelo de texto:

- UNO QUE YA ESTÁ EN MARCHA: `RPG_TTS_URL=http://127.0.0.1:8799`. Se usa y no se apaga al salir.
- UNO PROPIO: `RPG_TTS_CMD` es la orden que lo arranca. El juego le pasa en el entorno `VOZ_PUERTO`,
  `VOZ_NOMBRE` y `VOZ_VIGILA` (el puerto del juego, para que se apague solo si el juego se cierra), y al
  salir lo cierra por su número. Cuenta como lista cuando `/health` contesta con su nombre.

Sin ninguna de las dos, el estado es «no hay» y la página no enseña el botón de la voz.

    python voz.py --prueba
"""

import http.client
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from motor import OCULTO, WINDOWS, cierra                 # noqa: E402  cerrar un proceso se escribe una vez

POR_DEBAJO = 0x00004000 if WINDOWS else 0                 # la voz no le quita procesador a la partida
MANDATO = os.environ.get('RPG_TTS_CMD', '').strip()
URL = os.environ.get('RPG_TTS_URL', '').strip()
PUERTO = int(os.environ.get('RPG_TTS_PORT') or 8799)
NOMBRE = os.environ.get('RPG_TTS_VOICE') or 'narrador'
CABEN = 24                                                # frases esperando: si se juntan más, las primeras ya no vienen a cuento


def frases(texto, tope=230):
    """En trozos que se puedan ir diciendo: el primero corto, para que empiece antes."""
    r, act = [], u''
    for f in re.findall(u'[^.!?…]+[.!?…»"]*\\s*', texto):
        if act and len(act) + len(f) > (90 if not r else tope):
            r.append(act.strip())
            act = u''
        act += f
    if act.strip():
        r.append(act.strip())
    return r or ([texto.strip()] if texto.strip() else [])


class Voz(object):
    """Una cola de cosas que decir. `avisa(n, k, lote)` cuando el trozo k de la línea n ya se puede oír.

    El lote es la orden de la partida a la que responde esa línea. Cuando llega algo de un lote nuevo, lo
    viejo que aún no se ha dicho se tira: si quien juega ya ha hecho otra cosa, el máster no sigue con lo de antes.
    """

    def __init__(self, vigila, avisa, puerto=None, nombre=None, mandato=None, url=None):
        self.vigila, self.avisa, self.nombre = vigila, avisa, nombre or NOMBRE
        self.url = URL if url is None else url
        self.mandato = shlex.split(MANDATO if mandato is None else mandato, posix=not WINDOWS)
        if self.url:
            u = urllib.parse.urlsplit(self.url if '//' in self.url else 'http://' + self.url)
            self.host, self.puerto = u.hostname or '127.0.0.1', u.port or 80
        else:
            self.host, self.puerto = '127.0.0.1', puerto or PUERTO
        self.hay_voz = bool(self.url or self.mandato)
        self.proceso, self.estado, self.cola, self.sonidos = None, 'apagada' if self.hay_voz else 'no hay', [], {}
        self.hay, self.candado, self.vive = threading.Event(), threading.Lock(), True
        threading.Thread(target=self._bucle, daemon=True).start()

    def enciende(self):
        if not self.hay_voz or self.estado in ('encendiendo', 'lista'):
            return
        self.estado = 'encendiendo'
        if self.mandato:
            env = dict(os.environ, VOZ_PUERTO=str(self.puerto), VOZ_NOMBRE=self.nombre, VOZ_VIGILA=str(self.vigila), PYTHONIOENCODING='utf-8')
            try:
                self.proceso = subprocess.Popen(self.mandato, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                                creationflags=OCULTO | POR_DEBAJO)
            except OSError:
                self.estado = 'fallo'
                return
        threading.Thread(target=self._espera, daemon=True).start()

    def _espera(self):
        t0 = time.time()
        while time.time() - t0 < 90 and (self.url or (self.proceso and self.proceso.poll() is None)):
            try:
                h = http.client.HTTPConnection(self.host, self.puerto, timeout=60)
                h.request('GET', '/health')
                r = h.getresponse()
                d = json.loads(r.read() or b'{}')
                h.close()
                if r.status == 200 and (self.url or d.get('voz') == self.nombre):
                    self.estado = 'lista'
                    self.hay.set()
                    return
            except (OSError, ValueError, http.client.HTTPException):
                pass
            time.sleep(.5)
        self.apaga()
        self.estado = 'fallo'

    def apaga(self):
        """Cierra solo lo que ha abierto ella. Un servidor de fuera no se toca."""
        p, self.proceso = self.proceso, None
        cierra(p)
        self.estado = 'apagada' if self.hay_voz else 'no hay'
        with self.candado:
            self.cola = []

    def di(self, n, texto, lote=0):
        """A la cola. Mientras se enciende también se guarda, para que el principio no se pierda."""
        if self.estado in ('lista', 'encendiendo'):
            with self.candado:
                self.cola = [x for x in self.cola if x[3] >= lote] + [(n, k, t, lote) for k, t in enumerate(frases(texto))]
                del self.cola[:-CABEN]
            self.hay.set()

    def calla(self):
        with self.candado:
            self.cola = []

    def saca(self, n, k):
        return self.sonidos.get((n, k))

    def _bucle(self):
        while self.vive:
            self.hay.wait(2)
            self.hay.clear()
            while True:
                with self.candado:
                    x = self.cola.pop(0) if self.cola and self.estado == 'lista' else None
                if x is None:
                    break
                try:
                    h = http.client.HTTPConnection(self.host, self.puerto, timeout=60)
                    h.request('POST', '/gen', json.dumps(dict(text=x[2])).encode(), {'Content-Type': 'application/json'})
                    r = h.getresponse()
                    b = r.read()
                    h.close()
                    if r.status == 200 and b[:4] == b'RIFF':
                        self.sonidos[x[:2]] = b
                        while len(self.sonidos) > 60:
                            self.sonidos.pop(next(iter(self.sonidos)))
                        self.avisa(x[0], x[1], x[3])
                except (OSError, http.client.HTTPException):
                    if self.proceso and self.proceso.poll() is not None:
                        self.estado = 'fallo'


def prueba():
    bien = total = 0

    def mira(n, c, d=''):
        nonlocal bien, total
        total += 1
        bien += bool(c)
        if not c:
            print('FALLA %s  %s' % (n, d))
    t = u'Son las dos y media. La ermita huele a cera y a lana mojada. Hay bancos viejos, un altar con tres velas y, en un rincón, una cuerda de campana. Bruna no se sienta. —Doscientas —dice.'
    f = frases(t)
    mira('no se pierde nada', u' '.join(f) == t, f)
    mira('empieza por algo corto', len(f[0]) <= 90 and len(f) >= 2, [len(x) for x in f])
    mira('una frase sola', frases(u'Hola') == [u'Hola'])
    mira('nada', frases(u'  ') == [])
    sin = Voz(8793, lambda *a: None, mandato='', url='')
    mira('sin configurar no hay voz', sin.estado == 'no hay')
    sin.enciende()
    mira('y encender no hace nada', sin.estado == 'no hay' and sin.proceso is None)
    sin.vive = False
    v = Voz(8793, lambda *a: None, mandato='', url='http://127.0.0.1:9')
    v.di(1, u'hola')
    mira('apagada no guarda cola', v.cola == [] and v.saca(1, 0) is None)
    v.estado = 'encendiendo'
    v.di(1, u'Uno. Y otra frase de la primera orden, que es un poco más larga para que no quepa en el mismo trozo que la otra.', 0)
    v.di(2, u'Dos.', 0)
    time.sleep(2.3)                                       # más de lo que tarda en dar una vuelta: encendiéndose no se pierde nada
    mira('mientras se enciende, espera', [x[0] for x in v.cola] == [1, 1, 2], v.cola)
    v.di(3, u'Tres.', 4)
    mira('lo de una orden nueva quita lo de la vieja', [x[0] for x in v.cola] == [3], v.cola)
    for n in range(40):
        v.di(10 + n, u'Otra.', 4)
    mira('la cola no crece sin fin', len(v.cola) == CABEN and v.cola[-1][0] == 49, len(v.cola))
    v.estado, v.vive = 'apagada', False
    # ---------------------------------------------------------------- un servidor de voz de mentira, con el contrato de arriba
    from http.server import BaseHTTPRequestHandler, HTTPServer
    pedidos = []

    class H(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def _manda(self, b, tipo):
            self.send_response(200)
            self.send_header('Content-Type', tipo)
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            self._manda(json.dumps({'voz': 'prueba'}).encode(), 'application/json')

        def do_POST(self):
            pedidos.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self._manda(b'RIFF' + b'\0' * 40, 'audio/wav')
    s = HTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    oidos = []
    w = Voz(8793, lambda *a: oidos.append(a), mandato='', url='http://127.0.0.1:%d' % s.server_port)
    w.enciende()
    t0 = time.time()
    while w.estado != 'lista' and time.time() - t0 < 10:
        time.sleep(.05)
    mira('la de fuera, si contesta, queda lista', w.estado == 'lista', w.estado)
    w.di(7, u'Hola. Esto se dice.', 1)
    t0 = time.time()
    while len(oidos) < 1 and time.time() - t0 < 10:
        time.sleep(.05)
    mira('pide el audio y avisa', oidos and oidos[0] == (7, 0, 1) and pedidos and pedidos[0]['text'] == u'Hola. Esto se dice.', (oidos, pedidos))
    mira('y lo guarda para la página', (w.saca(7, 0) or b'')[:4] == b'RIFF')
    w.apaga()
    mira('al apagar, la de fuera no se toca', w.estado == 'apagada' and w.proceso is None)
    w.vive = False
    s.shutdown()
    s.server_close()
    print('%d de %d' % (bien, total))
    return bien == total


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(0 if prueba() else 1) if '--prueba' in sys.argv else print(__doc__)
