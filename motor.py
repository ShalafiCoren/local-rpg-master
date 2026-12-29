# -*- coding: utf-8 -*-
"""Hablar con el modelo local: en flujo, con salida cerrada, y encenderlo y apagarlo sin molestar a nadie.

El juego habla con un servidor compatible con la API de OpenAI. Está probado con `llama-server`, de llama.cpp,
y usa dos cosas suyas: `/health` y los campos `id_slot` y `cache_prompt`. Hay dos formas de tenerlo:

- UNO QUE YA ESTÁ EN MARCHA. Con `RPG_LLM_URL=http://127.0.0.1:8080` el juego lo usa tal cual y no lo apaga
  al salir: no es suyo.
- UNO PROPIO. Sin `RPG_LLM_URL`, el juego arranca `llama-server` (`RPG_LLAMA_SERVER`) con el modelo de
  `RPG_MODEL`, en su propio puerto (`RPG_LLM_PORT`, el 8794), y lo apaga al salir. Cierra solo el proceso que
  ha abierto él, por su número.

Si el puerto ya lo ocupa otro programa, no arranca nada: lo dice. Si el modelo no cabe o no contesta, la
partida sigue con los textos escritos.

`Falso` contesta sin modelo, con la misma forma: por ahí pasan las pruebas y la página.

    python motor.py --prueba
"""

import http.client
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

WINDOWS = os.name == 'nt'
OCULTO = 0x08000000 if WINDOWS else 0                       # sin ventana de consola
PRIORIDAD = 0x00008000 if WINDOWS else 0                    # por encima de lo normal: el máster no se queda atrás
SIN_PENSAR = ['--jinja', '--chat-template-kwargs', '{"enable_thinking":false}']

# Toda la configuración sale del entorno, con un valor por defecto.
SERVIDOR = os.environ.get('RPG_LLAMA_SERVER') or shutil.which('llama-server') or 'llama-server'
MODELO = os.environ.get('RPG_MODEL') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'modelos', 'Qwen2.5-7B-Instruct-Q4_K_M.gguf')
NOMBRE = os.environ.get('RPG_MODEL_NAME', '')
PUERTO = int(os.environ.get('RPG_LLM_PORT') or 8794)
URL = os.environ.get('RPG_LLM_URL', '').strip()
MAS = shlex.split(os.environ.get('RPG_LLM_ARGS', '-ngl 99'), posix=not WINDOWS)
CONTEXTO = int(os.environ.get('RPG_CONTEXT') or 16384)
MIB = int(os.environ.get('RPG_GPU_MIB') or 0)               # memoria de tarjeta que pide el modelo; 0 = no se mira
REGISTRO = os.environ.get('RPG_LLM_LOG') or os.path.join(tempfile.gettempdir(), 'local-rpg-master-llm.log')


class SinMotor(Exception):
    """El modelo no contesta. La partida sigue: los textos escritos no dependen de él."""


def _pregunta(puerto, ruta, espera=2., host='127.0.0.1'):
    h = http.client.HTTPConnection(host, puerto, timeout=espera)
    try:
        h.request('GET', ruta)
        r = h.getresponse()
        return r.status, r.read()
    finally:
        h.close()


def contesta(puerto, host='127.0.0.1'):
    try:
        return _pregunta(puerto, '/health', host=host)[0] == 200
    except (OSError, http.client.HTTPException):
        return False


def escucha(puerto, host='127.0.0.1'):
    with socket.socket() as s:
        s.settimeout(.3)
        return s.connect_ex((host, puerto)) == 0


def cierra(p):
    """Cierra un proceso que hemos abierto nosotros, con lo que cuelgue de él. Por su número, nunca por su nombre."""
    if p is None or p.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True, creationflags=OCULTO)
    else:
        p.terminate()
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        p.kill()


def lee_url(url):
    """(host, puerto) de una dirección como http://127.0.0.1:8080."""
    u = urllib.parse.urlsplit(url if '//' in url else 'http://' + url)
    return u.hostname or '127.0.0.1', u.port or 80


class Motor(object):
    """Un llama-server. `enciende()` no espera: se mira `estado`: apagado, encendiendo, listo o fallo."""

    def __init__(self, modelo=None, puerto=None, contexto=None, url=None):
        self.modelo, self.contexto = modelo or MODELO, contexto or CONTEXTO
        self.url = URL if url is None else url
        self.host, self.puerto = lee_url(self.url) if self.url else ('127.0.0.1', puerto or PUERTO)
        self.nombre = NOMBRE or (u'el de %s' % self.url if self.url else os.path.splitext(os.path.basename(self.modelo))[0])
        self.proceso, self.estado, self.por_que, self.t0 = None, 'apagado', u'', 0

    # ------------------------------------------------------------------ encender y apagar
    def enciende(self):
        if self.estado in ('encendiendo', 'listo'):
            return
        self.estado, self.por_que, self.t0 = 'encendiendo', u'', time.time()
        threading.Thread(target=self._arranca, daemon=True).start()

    def _arranca(self):
        if self.url:                                                # uno que ya está en marcha: se usa y no se toca
            t0 = time.time()
            while self.estado == 'encendiendo' and time.time() - t0 < 20:
                if contesta(self.puerto, self.host):
                    self.estado = 'listo'
                    return
                time.sleep(.5)
            if self.estado == 'encendiendo':
                self.estado, self.por_que = 'fallo', u'No contesta el servidor de %s.' % self.url
            return
        if escucha(self.puerto):
            self.estado, self.por_que = 'fallo', u'Hay otro programa en el sitio del máster, el puerto %d.' % self.puerto
            return
        if not os.path.exists(self.modelo):
            self.estado, self.por_que = 'fallo', u'Falta el modelo en el disco: %s.' % self.modelo
            return
        libre = tarjeta_libre() if MIB else None
        if libre is not None and libre < MIB - 300:
            self.estado, self.por_que = 'fallo', u'La tarjeta está ocupada con otra cosa y el máster no cabe.'
            return
        orden = [SERVIDOR, '-m', self.modelo, '--host', '127.0.0.1', '--port', str(self.puerto), '-c', str(self.contexto), '-np', '2', '--no-webui'] + MAS + SIN_PENSAR
        try:
            with open(REGISTRO, 'wb') as f:
                self.proceso = subprocess.Popen(orden, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=OCULTO | PRIORIDAD)
        except OSError as e:
            self.estado, self.por_que = 'fallo', u'El máster no arranca: %s.' % e
            return
        while time.time() - self.t0 < 240:
            if self.proceso is None:
                return                                              # lo han apagado mientras encendía
            if self.proceso.poll() is not None:
                self.estado, self.por_que, self.proceso = 'fallo', u'El máster se ha cerrado al arrancar. Suele ser falta de memoria. Mira %s.' % REGISTRO, None
                return
            if contesta(self.puerto):
                self.estado = 'listo'
                return
            time.sleep(.5)
        self.apaga()
        self.estado, self.por_que = 'fallo', u'El máster tarda demasiado en despertar.'

    def apaga(self):
        """Cierra solo lo que ha abierto él, por su número y con lo que cuelgue. Un servidor de fuera no se toca."""
        p, self.proceso = self.proceso, None
        cierra(p)
        self.estado = 'apagado'

    def segundos(self):
        return time.time() - self.t0 if self.estado == 'encendiendo' else 0

    # ------------------------------------------------------------------ hablar
    def flujo(self, mensajes, tope=200, temperatura=.8, ranura=0, esquema=None, para=None, espera=120):
        """Los trozos de la respuesta, según llegan. Si se cierra el generador, el modelo para."""
        c = {'messages': mensajes, 'max_tokens': tope, 'temperature': temperatura, 'top_p': .95, 'min_p': .05, 'stream': True, 'cache_prompt': True,
             'id_slot': ranura, 'chat_template_kwargs': {'enable_thinking': False}}
        if temperatura > .5:
            c.update(dry_multiplier=.5, dry_allowed_length=4)
        if para:
            c['stop'] = para
        if esquema:
            c['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'f', 'strict': True, 'schema': esquema}}
        h = http.client.HTTPConnection(self.host, self.puerto, timeout=espera)
        try:
            try:
                h.request('POST', '/v1/chat/completions', json.dumps(c).encode(), {'Content-Type': 'application/json'})
                r = h.getresponse()
                if r.status != 200:
                    raise SinMotor(u'%d %s' % (r.status, r.read()[:200].decode('utf-8', 'replace')))
                for l in r:
                    if not l.startswith(b'data: '):
                        continue
                    if l.strip() == b'data: [DONE]':
                        break
                    d = json.loads(l[6:])
                    for x in d.get('choices') or []:
                        t = (x.get('delta') or {}).get('content')
                        if t:
                            yield t
            except (OSError, http.client.HTTPException, ValueError) as e:
                raise SinMotor(str(e))
        finally:
            h.close()

    def elige(self, mensajes, esquema, tope=90, ranura=1, espera=40):
        """Una respuesta cerrada: el diccionario, o SinMotor."""
        t = u''.join(self.flujo(mensajes, tope, .1, ranura, esquema, espera=espera))
        try:
            d = json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', t.strip()))
        except ValueError:
            raise SinMotor(u'respuesta sin forma: %r' % t[:80])
        if not isinstance(d, dict):
            raise SinMotor(u'respuesta sin forma')
        return d


def tarjeta_libre():
    """MiB libres en la tarjeta, o None si no se puede saber."""
    try:
        s = subprocess.run(['nvidia-smi', '--query-gpu=memory.free', '--format=csv,noheader,nounits'], capture_output=True, text=True, creationflags=OCULTO, timeout=15).stdout
        return int(s.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


class Falso(object):
    """Un máster de mentira. Contesta con la forma de uno de verdad, sin modelo y sin tarjeta."""

    host, puerto, modelo, nombre, por_que = '127.0.0.1', 0, 'falso', u'de mentira', u''

    def __init__(self, ritmo=.012, enciende=.4):
        self.ritmo, self.tarda, self.estado, self.t0, self.vistos, self.roto = ritmo, enciende, 'apagado', 0, [], False

    def enciende(self):
        if self.estado == 'apagado':
            self.estado, self.t0 = 'encendiendo', time.time()

            def ya():
                time.sleep(self.tarda)
                self.estado = 'listo'
            threading.Thread(target=ya, daemon=True).start()

    def apaga(self):
        self.estado = 'apagado'

    def segundos(self):
        return time.time() - self.t0 if self.estado == 'encendiendo' else 0

    def flujo(self, mensajes, tope=200, temperatura=.8, ranura=0, esquema=None, para=None, espera=0):
        if self.roto:
            raise SinMotor(u'roto a propósito')
        self.vistos.append(mensajes)
        u = mensajes[-1]['content']
        quien = re.search(r'Habla solo (\w+)', u) or re.search(r'Contesta (\w+)', u)
        if quien:
            t = u'%s: —Esto lo dice el máster de mentira, para probar.' % quien.group(1)
        elif u'LO QUE HA PASADO EN LA PELEA' in u:
            t = u'Suena hueso contra hierro. (Lo cuenta el máster de mentira.) El polvo tarda en bajar y nadie se fía de él.\nSombra: —Queda alguno. Siempre queda alguno.'
        else:
            t = u'Lo haces, y la piedra contesta con un eco corto. (Lo cuenta el máster de mentira.) Huele a cera vieja.'
        for p in re.findall(r'\S+\s*', t):
            time.sleep(self.ritmo)
            yield p

    def elige(self, mensajes, esquema, tope=90, ranura=1, espera=0):
        if self.roto:
            raise SinMotor(u'roto a propósito')
        self.vistos.append(mensajes)
        time.sleep(self.ritmo * 12)
        d = {}
        for k, v in esquema['properties'].items():
            d[k] = v['enum'][-1 if k == 'que' else 0] if 'enum' in v else u''
        texto = mensajes[-1]['content'].lower()
        # lo justo para que las pruebas puedan pedir algo y que se note
        for k, v in esquema['properties'].items():
            for x in v.get('enum', ()):
                if k in ('que', 'tema') and x and x.split('_')[0].split(':')[-1] in texto.split('intenta:')[-1]:
                    d[k] = x
        return d



def prueba():
    bien = total = 0

    def mira(n, c, d=''):
        nonlocal bien, total
        total += 1
        bien += bool(c)
        if not c:
            print('FALLA %s  %s' % (n, d))
    # un servidor de mentira que habla como llama.cpp, para probar la lectura de verdad
    from http.server import BaseHTTPRequestHandler, HTTPServer
    pedidos = []

    class H(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header('Content-Length', '2')
            self.end_headers()
            self.wfile.write(b'{}')

        def do_POST(self):
            c = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            pedidos.append(c)
            if c['messages'][-1]['content'] == 'falla':
                self.send_response(500)
                self.send_header('Content-Length', '3')
                self.end_headers()
                self.wfile.write(b'mal')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            ts = [u'{"que":', u'"otra"}'] if 'response_format' in c else [u'Hay ', u'ceniza', u' y niebla.']
            if c['messages'][-1]['content'] == 'basura':
                ts = [u'esto no es ', u'json']
            try:
                for t in ts:
                    self.wfile.write(b'data: ' + json.dumps({'choices': [{'delta': {'content': t}}]}).encode() + b'\n\n')
                self.wfile.write(b'data: [DONE]\n\n')
            except OSError:                             # quien preguntaba ha colgado: es una de las pruebas
                pass
            self.close_connection = True
    s = HTTPServer(('127.0.0.1', 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    m = Motor(puerto=s.server_port, url='')
    m.estado = 'listo'
    mira('vive', contesta(m.puerto))
    mira('lee el flujo', list(m.flujo([{'role': 'user', 'content': 'hola'}])) == [u'Hay ', u'ceniza', u' y niebla.'])
    mira('pide sin pensar y en su ranura', pedidos[-1]['chat_template_kwargs'] == {'enable_thinking': False} and pedidos[-1]['id_slot'] == 0 and pedidos[-1]['cache_prompt'])
    mira('elige con forma', m.elige([{'role': 'user', 'content': 'x'}], {'type': 'object', 'properties': {}}) == {'que': 'otra'})
    mira('y a baja temperatura', pedidos[-1]['temperature'] < .2 and pedidos[-1]['id_slot'] == 1)
    for caso, f in (('un error del servidor', lambda: list(m.flujo([{'role': 'user', 'content': 'falla'}]))),
                    ('una respuesta sin forma', lambda: m.elige([{'role': 'user', 'content': 'basura'}], {'type': 'object', 'properties': {}}))):
        try:
            f()
            mira(caso, False)
        except SinMotor:
            mira(caso, True)
    g = m.flujo([{'role': 'user', 'content': 'hola'}])
    next(g)
    g.close()
    mira('se puede cortar a medias', True)
    # ---------------------------------------------------------------- un servidor de fuera: se usa y no se apaga
    e = Motor(url='http://127.0.0.1:%d' % s.server_port)
    mira('lee la dirección de fuera', (e.host, e.puerto) == ('127.0.0.1', s.server_port), (e.host, e.puerto))
    e.enciende()
    t0 = time.time()
    while e.estado == 'encendiendo' and time.time() - t0 < 5:
        time.sleep(.05)
    mira('el de fuera, si contesta, queda listo', e.estado == 'listo', (e.estado, e.por_que))
    e.apaga()
    mira('y al apagar no se toca', e.estado == 'apagado' and contesta(s.server_port))
    # ---------------------------------------------------------------- uno propio con el puerto ocupado: no arranca nada
    o = Motor(modelo=os.path.abspath(__file__), puerto=s.server_port, url='')
    o.enciende()
    t0 = time.time()
    while o.estado == 'encendiendo' and time.time() - t0 < 5:
        time.sleep(.05)
    mira('con el puerto ocupado no arranca nada', o.estado == 'fallo' and o.proceso is None and str(s.server_port) in o.por_que, (o.estado, o.por_que))
    s.shutdown()
    s.server_close()
    try:
        list(m.flujo([{'role': 'user', 'content': 'hola'}], espera=3))
        mira('sin nadie al otro lado', False)
    except SinMotor:
        mira('sin nadie al otro lado', True)
    # ---------------------------------------------------------------- uno propio sin el modelo en el disco: lo dice
    with socket.socket() as k:
        k.bind(('127.0.0.1', 0))
        libre = k.getsockname()[1]
    n = Motor(modelo=os.path.join(tempfile.gettempdir(), 'no-existe-este-modelo.gguf'), puerto=libre, url='')
    n.enciende()
    t0 = time.time()
    while n.estado == 'encendiendo' and time.time() - t0 < 5:
        time.sleep(.05)
    mira('sin modelo, lo dice', n.estado == 'fallo' and u'Falta el modelo' in n.por_que and n.proceso is None, (n.estado, n.por_que))
    mira('el nombre sale del fichero', n.nombre == 'no-existe-este-modelo', n.nombre)
    f = Falso(ritmo=0, enciende=0)
    f.enciende()
    time.sleep(.1)
    mira('el falso enciende', f.estado == 'listo')
    mira('y contesta', u'mentira' in u''.join(f.flujo([{'role': 'user', 'content': 'hola'}])))
    print('%d de %d' % (bien, total))
    return bien == total


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(0 if prueba() else 1) if '--prueba' in sys.argv else print(__doc__)
