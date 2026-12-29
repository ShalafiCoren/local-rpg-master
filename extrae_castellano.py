# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES               el diccionario inglés -> castellano con los nombres oficiales del SRD 5.2.1
  lee()                un fichero de texto, entero
  datos()              un JSON de datos/
  renglones()          el PDF en español, renglón a renglón y con la letra de cada trozo (en caché)
  limpia()             quita del texto lo que el PDF lleva y no se ve
  une()                junta renglones y deshace el guion de corte
  texto()              el texto de un renglón
  fraccion()           el valor de desafío, de «1/4» a 0.25
  firma_es()           la firma de una criatura, de la cabecera en español
  fichas_es()          las 336 fichas en español: cabecera y entradas
  firma_en()           la misma firma, de criaturas.json
  une_en()             junta los renglones en inglés
  fichas_en()          las 336 fichas en inglés
  entradas_en()        los rasgos y acciones de un apartado en inglés
  conjuros_es()        los 339 conjuros en español
  firma_conjuro_es()   la firma de un conjuro, del español
  componentes_en()     los componentes que le faltan a conjuros.json
  firma_conjuro_en()   la misma firma, de conjuros.json
  libras()             de kilos a libras
  tabla_armas()        la tabla de armas en español
  armas_en()           armas.json más la cerbatana, que no la trae
  firma_arma_en()      la fila de un arma, de armas.json
  tabla_armaduras()    la tabla de armaduras en español
  firma_armadura_en()  la fila de una armadura, de armaduras.json
  glosario_es()        las entradas del glosario en español
  clave()              una firma, como texto
  por_firma()          empareja por firma: tiene que ser única en los dos lados
  por_aparicion()      empareja palabras: las que salen en los mismos sitios
  sitios()             en qué sitios sale cada palabra
  raiz()               una palabra sin la vocal del género
  parte_tipo()         tipo, tamaño y alineamiento de una ficha
  huella()             las cifras y las palabras de reglas de un texto
  parecido()           cuánto tienen en común dos huellas
  base()               un nombre sin la nota del final
  nota()               las cifras de esa nota
  reparte()            el mejor reparto entre entradas, y su margen
  apartados()          los apartados de una ficha, en los dos idiomas
  casa_entradas()      empareja los rasgos y ataques de cada ficha
  A_MANO               lo que se resolvió leyendo los dos textos, con su porqué
  OTRAS_ACCIONES       las que no son de las doce y salen en combate
  tabla_acciones()     la tabla de las doce acciones, en los dos idiomas
  por_huella()         empareja textos sueltos por su huella
  por_niveles()        empareja escuelas y clases por cómo reparten los conjuros
  dados_de()           los dados de un conjuro
  patron_es()          encuentra una palabra en cualquier género y número
  solo()               deja solo la pareja
  corriente()          de varios nombres españoles, el que más sale
  junta()              el diccionario entero
  CONTROL              las parejas leídas a mano
  roturas()            una firma con una cifra cambiada
  escapes()            lo que se empareja con la firma rota: tiene que ser nada
  seguido()            el texto de pdftotext, sin cortes
  rasgos_de_clase()    los rasgos de nivel 1 a 4 de los cuatro aventureros
  mira_terminos()      cada línea de terminos.md contra los dos documentos
  sin_pareja()         los nombres de los JSON que se quedan sin español
  prueba()             una pasada de todos los controles
  dudas()              lo resuelto a mano y los nombres con varios españoles
  falsos()             los nombres de criaturas.json que no son rasgos
  main()               escribe los dos JSON, o lo que pida la línea de órdenes
---

Los nombres oficiales en castellano del SRD 5.2.1, para la mesa de rol.

CÓMO SE EMPAREJA. Por los datos y no por el parecido de las palabras. Una criatura es su firma
(defensa, vida, dados de vida, velocidad, características y desafío); un conjuro, la suya (nivel,
escuela, clases, componentes, alcance, duración y tiempo); un arma, su fila de la tabla.

EL ORDEN DE LOS RASGOS NO VALE. El documento español ordena por el alfabeto casi todos los apartados:
los rasgos del aboleth empiezan por Amphibious, Eldritch Restoration, y en español por Anfibio, Nube
mucosa. El orden cambia en 108 de los 345 apartados con más de una entrada. Dentro de la ficha se casan
por lo que dicen: bonificador, CD, dados, distancias (30 pies = 9 m), estados, conjuros que lanzan.

LA LETRA DICE QUÉ ES UN NOMBRE. En el PDF los nombres de rasgo van en negrita cursiva y los títulos en
otra letra. Se lee con pypdf (`pip install pypdf`) y se guarda en `srd521_es_renglones.txt`, en la carpeta
temporal, para no repetir 40 segundos cada vez. Si se borra, se vuelve a hacer.

QUÉ ESCRIBE. `castellano.json`, un grupo por cada cosa y dentro {inglés: español}. Un nombre inglés que
cambia según la criatura (Gore es Cornada en unas y Colmillos en otras) lleva ahí el más usado. El de
cada una está en `castellano_fichas.json`: la cabecera oficial de las 336 fichas y sus rasgos. Un nombre
de criaturas.json que no esté en `rasgos` no es un rasgo: es un trozo de texto.

LAS FUENTES. El PDF español del SRD 5.2.1 y ese mismo PDF pasado a texto con `pdftotext` (de poppler), sin `-layout`. Ninguno
viene en el repositorio: se dan con `--pdf-es` y `--txt-es`, o con RPG_SRD_ES_PDF y RPG_SRD_ES_TXT. El texto
inglés es `datos/srd521.txt` (o `--txt-en`) y el caché va donde diga `--cache`.

    python -I extrae_castellano.py --pdf-es ES.pdf --txt-es ES.txt            escribe los dos
    python -I extrae_castellano.py --pdf-es ES.pdf --txt-es ES.txt --prueba   pasa los controles, dos veces seguidas
    python -I extrae_castellano.py ... --dudas    lo que se resolvió leyendo, y los nombres con varios españoles
    python -I extrae_castellano.py ... --falsos   los nombres de criaturas.json que no son un rasgo ni un ataque

Si junto a este fichero hay un `terminos.md`, la prueba mira también cada línea suya contra los dos documentos.
"""

import collections
import functools
import hashlib
import inspect
import itertools
import json
import os
import re
import sys
import tempfile

sys.dont_write_bytecode = True           # la prueba importa banco.py: que no deje .pyc al lado
AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(AQUI, 'datos')
PDF_ES = os.environ.get('RPG_SRD_ES_PDF', '')            # el PDF español del SRD 5.2.1
TXT_ES = os.environ.get('RPG_SRD_ES_TXT', '')            # ese PDF pasado a texto con pdftotext
TXT_EN = os.path.join(DATOS, 'srd521.txt')
CACHE = os.path.join(tempfile.gettempdir(), 'srd521_es_renglones.txt')     # 2 MB que se rehacen solos: fuera del código
SALIDA = os.path.join(AQUI, 'datos', 'castellano.json')
FICHAS = os.path.join(AQUI, 'datos', 'castellano_fichas.json')

MIN = 'a-záéíóúüñ'
MENOS = str.maketrans({'−': '-', '–': '-', '‑': '-'})


# ---------------------------------------------------------------- leer las fuentes

@functools.cache
def lee(ruta):
    with open(ruta, encoding='utf-8') as f:
        return f.read().replace('\r', '').replace('\f', '\n')


def datos(nombre):
    return json.loads(lee(os.path.join(DATOS, nombre + '.json')))


def _lee_pdf(ruta):
    """[(página, [(letra, texto), ...]), ...]. La letra es el tipo y el cuerpo: 'Optima-BoldItalic 9.5'."""
    import pypdf
    sal = []
    for pag, hoja in enumerate(pypdf.PdfReader(ruta).pages, 1):
        renglon = []

        def cierra():
            if any(t.strip() for _, t in renglon):
                sal.append((pag, list(renglon)))
            del renglon[:]

        def visita(texto, cm, tm, letra, cuerpo):
            tipo = str((letra or {}).get('/BaseFont', '')).split('+')[-1].lstrip('/')
            talla = round((cuerpo or 0) * (abs(tm[0]) or abs(tm[1]) or 1), 1)
            for k, trozo in enumerate(texto.replace('\t', ' ').split('\n')):
                if k:
                    cierra()
                if trozo:
                    renglon.append(('%s %g' % (tipo, talla), trozo))

        hoja.extract_text(visitor_text=visita)
        cierra()
    return sal


@functools.cache
def renglones():
    """Lo de `_lee_pdf`, sin los pies de página. Se guarda en disco: la clave lleva el PDF y el código."""
    clave = '# %d %d %s' % (os.path.getsize(PDF_ES), int(os.path.getmtime(PDF_ES)),
                            hashlib.sha1(inspect.getsource(_lee_pdf).encode()).hexdigest()[:12])
    lineas = lee(CACHE).split('\n') if os.path.exists(CACHE) else ['']
    if lineas[0] != clave:
        letras, cuerpo = {}, []
        for pag, l in _lee_pdf(PDF_ES):
            cuerpo.append('\t'.join([str(pag)] + ['%d:%s' % (letras.setdefault(e, len(letras)), t)
                                                  for e, t in l]))
        lineas = [clave, json.dumps(list(letras))] + cuerpo
        with open(CACHE, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lineas))
    letras, sal = json.loads(lineas[1]), []
    pie = re.compile(r'Documento de referencia del sistema 5\.2\.1|^\s*\d{1,3}\s*$')
    for linea in lineas[2:]:
        if not linea:
            continue
        pag, resto = linea.split('\t', 1)
        l = []
        for trozo in resto.split('\t'):
            n, t = trozo.split(':', 1)
            l.append((letras[int(n)], t))
        if pie.search(''.join(t for _, t in l)) and not any(e.startswith(('Cambria', 'Optima')) for e, _ in l):
            continue
        sal.append((int(pag), l))
    return sal


def limpia(t):
    """Quita lo que el PDF lleva y no se ve: el guion blando, el espacio de ancho cero, el espacio duro."""
    return re.sub('[\u00ad\u200b]', '', t).replace('\u00a0', ' ')


def une(trozos):
    """Un texto seguido a partir de renglones, sin el guion con el que se partió la palabra."""
    t = ''
    for q in trozos:
        q = limpia(q)
        if re.search(r'[%s] ?[‑-] ?$' % MIN, t) and re.match(r'\s*[%s]' % MIN, q):
            t = re.sub(r' ?[‑-] ?$', '', t) + q.lstrip()
        else:
            t += ' ' + q
    return re.sub(r'(?<=\d) (?=[,.])', '', re.sub(r'\s+', ' ', t)).strip()      # «CD 17 , una» pierde el hueco


def texto(l):
    return limpia(''.join(t for _, t in l))


# ---------------------------------------------------------------- las fichas, en español

APARTADOS_ES = {'Atributos': 'rasgos', 'Acciones': 'acciones', 'Acciones adicionales': 'adicionales',
                'Reacciones': 'reacciones', 'Acciones legendarias': 'legendarias'}
CAR_ES = ['Fue', 'Des', 'Con', 'Int', 'Sab', 'Car']
CAMPOS_ES = ['Habilidades', 'Resistencias', 'Vulnerabilidades', 'Inmunidades', 'Equipo', 'Sentidos',
             'Idiomas', 'VD']


def fraccion(s):
    """El valor de desafío como lo guarda criaturas.json: '1/4' es 0.25 y 'ninguno' es None."""
    if not s or not s[0].isdigit():
        return None
    a, _, b = s.partition('/')
    return float(a) / float(b or 1)


def firma_es(cab):
    """La firma que sale de la cabecera de una ficha en español. 9 m son 30 pies."""
    f = {'ca': int(re.search(r'CA: (\d+)', cab).group(1))}
    m = re.search(r'PG: (\d+)(?: \((\d+d\d+(?: ?[−+-] ?\d+)?)\))?', cab)
    f['pg'] = int(m.group(1)) if m else None
    f['dados'] = m.group(2).translate(MENOS).replace(' ', '') if m and m.group(2) else None
    m = re.search(r'Velocidad: ([\d,]+) m', cab)
    f['vel'] = round(float(m.group(1).replace(',', '.')) / 0.3)
    f['car'] = tuple(int(re.search(r'\b%s (\d+)' % c, cab, re.I).group(1)) for c in CAR_ES)
    f['vd'] = fraccion(re.search(r'VD: (\S+)', cab).group(1))
    return f


@functools.cache
def fichas_es():
    """Las fichas del documento español, en su orden.

    Cada una: nombre, tipo (el renglón de debajo), firma, campos de la cabecera y entradas, que son
    (apartado, nombre, texto, conjuros que nombra, es subentrada).
    """
    R = renglones()
    es_titulo = lambda k: R[k][1][0][0] == 'GillSans-SemiBold 14.6'
    marcas = [k for k in range(len(R)) if es_titulo(k)]
    sal = []
    for k in marcas:
        fin = k + 1
        while fin < len(R) and not re.match(r'GillSans-SemiBold (14\.6|18|26|12|14)$|Cambria', R[fin][1][0][0]):
            fin += 1
        sal.append(_ficha_es(R[k][0], une([texto(R[k][1])]), [l for _, l in R[k + 1:fin]]))
    return sal


def _ficha_es(pag, nombre, cuerpo):
    cab, entradas, apartado, abierta = [], [], None, False
    for l in cuerpo:
        t = texto(l).strip()
        if l[0][0] == 'GillSans 12' and t in APARTADOS_ES:
            apartado, abierta = APARTADOS_ES[t], False
            continue
        if apartado is None:
            cab.append(l)
            continue
        # el nombre va en negrita cursiva; el de una subentrada (Primer rugido), en negrita
        negra = list(itertools.takewhile(lambda x: x[0].startswith(('Optima-BoldItalic', 'Optima-Bold'))
                                         or not x[1].strip(), l))
        n = limpia(''.join(x[1] for x in negra)).strip()
        sub = bool(n) and all(x[0].startswith('Optima-Bold ') for x in negra if x[1].strip())
        if sub and not re.match(r'[A-ZÁÉÍÓÚÑ][^:]*\.$', n):
            n = ''                       # «A voluntad:», «1-4.» y las palabras en negrita del texto
        resto = limpia(''.join(x[1] for x in l[len(negra):]))
        if n and abierta:                # el nombre seguía en este renglón
            entradas[-1]['nombre'].append(n)
        elif n:
            entradas.append({'apartado': apartado, 'nombre': [n], 'texto': [], 'cursiva': [], 'sub': sub})
        elif not entradas or entradas[-1]['apartado'] != apartado:
            continue                     # el párrafo «Usos de acciones legendarias»
        else:
            resto = texto(l)
        e = entradas[-1]
        abierta = bool(n) and not resto.strip() and not n.endswith('.')
        if resto.strip():
            e['texto'].append(resto)
        e['cursiva'].append(''.join(t if x == 'Optima-Italic 9.5' else '|' for x, t in l))
    k = next(i for i, l in enumerate(cab) if texto(l).startswith('CA:'))
    cabeza = une([texto(l) for l in cab[k:]])
    campos = {}
    for m in re.finditer(r'\b(%s): (.*?)(?= (?:%s): |$)' % ('|'.join(CAMPOS_ES), '|'.join(CAMPOS_ES)), cabeza):
        campos[m.group(1)] = m.group(2).strip()
    for e in entradas:
        e['nombre'] = une(e['nombre']).rstrip('.').strip()
        e['texto'] = une(e['texto']).lstrip('. ')
        e['cursiva'] = [x.strip(' .,;:') for x in une(e['cursiva']).split('|') if x.strip(' .,;:')]
    return {'nombre': nombre, 'pag': pag, 'tipo': une([texto(l) for l in cab[:k]]), 'firma': firma_es(cabeza),
            'campos': campos, 'entradas': entradas}


# ---------------------------------------------------------------- las fichas, en inglés

APARTADOS_EN = {'Traits': 'rasgos', 'Actions': 'acciones', 'Bonus Actions': 'adicionales',
                'Reactions': 'reacciones', 'Legendary Actions': 'legendarias'}
CAMPOS_EN = ['Skills', 'Resistances', 'Vulnerabilities', 'Immunities', 'Gear', 'Senses', 'Languages', 'CR']
PIE_EN = re.compile(r'^\s*(System Reference Document 5\.2\.1\s*\d*|\d{1,3}(\s*System Reference Document 5\.2\.1)?)\s*$')
_PAL = r"[A-Z0-9][\w’'\-]*"
_PART = r'(?:of|the|with|and|to|in|from|a|for|by|or|into|on|as)'
NOMBRE_EN = re.compile(r'^(%s(?:[ \n]+(?:%s|%s))*(?:[ \n]+\([^()]*\))?)\.(?=\s|$)' % (_PAL, _PAL, _PART), re.M)


def firma_en(c):
    """La firma de una criatura de criaturas.json."""
    d = (c['dados_pg'] or '').translate(MENOS).replace(' ', '')
    return {'ca': c['ca'], 'pg': c['pg'], 'dados': d if re.match(r'\d+d\d+', d) else None, 'vel': c['velocidad'],
            'car': tuple(c['atributos'][k]['valor'] for k in ('str', 'dex', 'con', 'int', 'wis', 'cha')),
            'vd': c['cr']}


def une_en(lineas):
    """El texto en inglés seguido, con un salto donde empieza cada renglón y sin palabras partidas."""
    sal = []
    for l in lineas:
        l = l.rstrip()
        if sal and re.search(r'[a-z] ?-$', sal[-1]) and re.match(r'[a-z]', l):
            sal[-1] = re.sub(r' ?-$', '', sal[-1]) + l
        else:
            sal.append(l)
    return '\n'.join(sal)


@functools.cache
def fichas_en():
    """{nombre: {campos, apartados: [(apartado, texto)]}} leído de srd521.txt."""
    L = lee(TXT_EN).split('\n')
    ini = [i for i, l in enumerate(L) if re.match(r'AC \d+', l)
           and any(re.match(r'HP (\d|Half|None)', x) for x in L[i:i + 3])]
    sal = {}
    for k, i in enumerate(ini):
        fin = ini[k + 1] - 2 if k + 1 < len(ini) else len(L)
        cab, partes = [], []
        for l in L[i:fin]:
            if PIE_EN.match(l) or not l.strip():
                continue
            if l.strip() in APARTADOS_EN and APARTADOS_EN[l.strip()] not in [p[0] for p in partes]:
                partes.append((APARTADOS_EN[l.strip()], []))
            elif partes:
                partes[-1][1].append(l)
            else:
                cab.append(l)
        cabeza = re.sub(r'\s+', ' ', une_en(cab))
        campos = {}
        for m in re.finditer(r'\b(%s) (.*?)(?= (?:%s) |$)' % ('|'.join(CAMPOS_EN), '|'.join(CAMPOS_EN)), cabeza):
            campos.setdefault(m.group(1), m.group(2).strip())
        sal[L[i - 2].strip()] = {'tipo': L[i - 1].strip(), 'campos': campos,
                                 'apartados': [(a, une_en(ls)) for a, ls in partes]}
    return sal


LISTA_CONJUROS = re.compile(r'(?:At Will|/Day(?: Each)?):[^.]*$')


def entradas_en(t, cuantas=None):
    """[(nombre, texto)] de un apartado en inglés; con `cuantas`, solo las primeras.

    Un nombre va a principio de renglón, con sus palabras en mayúscula y detrás de un final de frase o de
    una lista de conjuros, que no acaba en punto.
    """
    pos = []
    for m in NOMBRE_EN.finditer(t):
        antes = t[:m.start()].rstrip()
        if (not antes or antes[-1] in '.):”' or LISTA_CONJUROS.search(antes)) and not m.group(1).startswith('DC '):
            pos.append((m.start(), m.end(), re.sub(r'\s+', ' ', m.group(1))))
    pos, sal = pos[:cuantas], []
    for k, (a, b, n) in enumerate(pos):
        fin = pos[k + 1][0] if k + 1 < len(pos) else len(t)
        sal.append((n, re.sub(r'\s+', ' ', t[b:fin]).strip()))
    return sal


# ---------------------------------------------------------------- conjuros, tablas y glosario

ALCANCES = {'Lanzador': 'Self', 'Toque': 'Touch', 'Especial': 'Special', 'Vista': 'Sight', 'Ilimitado': 'Unlimited'}
UNIDADES = {'minuto': 'minute', 'hora': 'hour', 'día': 'day', 'asalto': 'round'}
DURACIONES = {'Instantáneo': 'Instantaneous', 'Especial': 'Special', 'Hasta que sea disipado': 'Until dispelled',
              'Hasta que sea disipado o se active': 'Until dispelled or triggered'}
TIEMPOS = {'Acción adicional': 'Bonus Action', 'Acción': 'Action', 'Reacción': 'Reaction'}


@functools.cache
def conjuros_es():
    """Los conjuros del documento español: nombre, nivel, escuela, clases, los cuatro datos y el texto."""
    R = renglones()
    ini = next(k for k, (_, l) in enumerate(R) if l[0][0] == 'GillSans-SemiBold 18'
               and texto(l).strip() == 'Descripciones de conjuros')
    fin = next(k for k in range(ini, len(R)) if R[k][1][0][0] == 'GillSans-SemiBold 26')
    marcas = []
    for k in range(ini + 1, fin):
        if R[k][1][0][0] == 'GillSans-SemiBold 12' and R[k - 1][1][0][0] != 'GillSans-SemiBold 12':
            j = k
            while R[j][1][0][0] == 'GillSans-SemiBold 12':
                j += 1
            if R[j][1][0][0] == 'Cambria-Italic 10':
                marcas.append((k, j))
    sal = []
    for n, (k, j) in enumerate(marcas):
        tope = marcas[n + 1][0] if n + 1 < len(marcas) else fin
        c = {'nombre': une([texto(l) for _, l in R[k:j]]), 'pag': R[k][0]}
        i = j
        while R[i][1][0][0] == 'Cambria-Italic 10':
            i += 1
        cab = une([texto(l) for _, l in R[j:i]])
        m = re.match(r'(?:(\w+) de nivel (\d)|Truco de (\w+)) \((.*)\)$', cab)
        c['escuela'], c['nivel'] = (m.group(1) or m.group(3)).lower(), int(m.group(2) or 0)
        c['clases'] = tuple(sorted(x.strip() for x in m.group(4).split(',')))
        t = i
        while R[t][1][0][0].startswith(('GillSans', 'Cambria-Bold 10')):     # en Toque helado van en Cambria
            t += 1
        m = re.match(r'Tiempo de lanzamiento: (.*?) Alcance: (.*?) Componentes: (.*?) Duración: (.*)$',
                     une([texto(l) for _, l in R[i:t]]))
        c['tiempo'], c['alcance'], c['componentes'], c['duracion'] = m.groups()
        c['texto'] = une([texto(l) for _, l in R[t:tope]])
        sal.append(c)
    return sal


def firma_conjuro_es(c):
    a = c['alcance']
    m = re.match(r'([\d,]+) (k?)m$', a)
    pies = ALCANCES.get(a) or round(float(m.group(1).replace(',', '.')) * (1000 if m.group(2) else 1) / 0.3)
    m = re.search(r'(\d+) (minuto|hora|día|asalto)', c['duracion'])
    dura = (int(m.group(1)), UNIDADES[m.group(2)], 'hasta' in c['duracion'].lower()) if m else DURACIONES[c['duracion']]
    m = re.match(r'(\d+) (minuto|hora)', c['tiempo'])
    tarda = (int(m.group(1)), UNIDADES[m.group(2)]) if m else next(v for k, v in TIEMPOS.items() if c['tiempo'].startswith(k))
    letras = c['componentes'].split('(')[0]
    return {'nivel': c['nivel'], 'escuela': c['escuela'], 'clases': c['clases'],
            'componentes': tuple(x in letras for x in 'VSM'), 'alcance': pies,
            'concentracion': c['duracion'].startswith('Concentración'), 'duracion': dura,
            'tiempo': tarda, 'ritual': 'ritual' in c['tiempo']}


def componentes_en(nombre):
    """Los componentes de un conjuro en el texto inglés. En 12 el documento dice «Component:», en singular,
    y conjuros.json se quedó sin ellos."""
    m = re.search(r'^%s *\n(?:Level \d|\w+ Cantrip)[^\n]*\n(?:[^\n]*\n){1,6}?Components?: *([^\n]*)' % re.escape(nombre),
                  lee(TXT_EN), re.M)
    return m.group(1).split('(')[0] if m else ''


def firma_conjuro_en(c, escuelas, clases):
    a = c['alcance']
    m = re.match(r'(\d+) (feet|miles?)$', a)
    pies = a if not m else int(m.group(1)) * (1 if m.group(2) == 'feet' else 5000)   # una milla, 1,5 km
    m = re.search(r'(\d+) (minute|hour|day|round)', c['duracion'])
    dura = (int(m.group(1)), m.group(2), 'up to' in c['duracion'].lower()) if m else c['duracion']
    m = re.match(r'(\d+) (minute|hour)', c['tiempo'])
    tarda = (int(m.group(1)), m.group(2)) if m else next(v for v in ('Bonus Action', 'Action', 'Reaction')
                                                         if c['tiempo'].startswith(v))
    letras = (c['componentes'] or componentes_en(c['nombre'])).split('(')[0]
    return {'nivel': c['nivel'], 'escuela': escuelas[c['escuela']],
            'clases': tuple(sorted(clases[x] for x in c['clases'])),
            'componentes': tuple(x in letras for x in 'VSM'), 'alcance': pies,
            'concentracion': c['duracion'].startswith('Concentration'), 'duracion': dura,
            'tiempo': tarda, 'ritual': 'itual' in c['tiempo']}


def _filas(titulo, acaba):
    """Las filas de una tabla: se junta renglón con renglón hasta que la fila acaba como debe."""
    R = renglones()
    k = next(k for k, (_, l) in enumerate(R) if l[0][0] == 'GillSans-SemiBold 10.5' and texto(l).strip() == titulo)
    clase, fila = None, []
    for _, l in R[k + 1:]:
        if l[0][0] == 'GillSans-Italic 9.5':
            clase = une([texto(l)])
        elif l[0][0] == 'GillSans 9.5':
            fila.append(texto(l))
            if re.search(acaba, une(fila)):
                yield clase, une(fila)
                fila = []
        elif l[0][0] != 'GillSans-SemiBold 9.2':
            return


MONEDAS = {'pc': 'cp', 'pp': 'sp', 'pe': 'ep', 'po': 'gp', 'ppt': 'pp'}
PRECIO = r'(?P<peso>[\d,]+ k?g|—) (?P<precio>\d+) (?P<moneda>ppt|pc|pp|pe|po)$'


def libras(s):
    """1 libra son 0,5 kg en este documento; el dardo pesa 125 g."""
    if s == '—':
        return 0.0
    n, u = s.split(' ')
    return round(float(n.replace(',', '.')) * (2 if u == 'kg' else 0.002), 2)


def tabla_armas():
    """[{nombre, firma, tipo, propiedades, maestria}] de la tabla de armas en español."""
    sal = []
    for clase, f in _filas('Armas', PRECIO):
        m = re.match(r'(?P<nombre>\D+?) (?P<dano>\d+(?:d\d+)?) (?P<tipo>\w+) (?P<props>.*) (?P<maestria>[A-Z]\w+) ' + PRECIO, f)
        rango = re.search(r'alcance ([\d,]+)/(\d+)', m.group('props'))
        firma = {'categoria': ('marcial' if 'marcial' in clase else 'simple') + ('_distancia' if 'distancia' in clase else '_cuerpo'),
                 'dano': m.group('dano'), 'versatil': re.findall(r'ersátil \((\w+)\)', m.group('props')),
                 'alcance': tuple(round(float(x.replace(',', '.')) / 0.3) for x in rango.groups()) if rango else None,
                 'peso': libras(m.group('peso')), 'precio': (int(m.group('precio')), MONEDAS[m.group('moneda')])}
        props = [] if m.group('props') == '—' else [x.strip() for x in re.split(r', (?![^(]*\))', m.group('props'))]
        sal.append({'nombre': m.group('nombre'), 'firma': firma, 'tipo': m.group('tipo'), 'propiedades': props,
                    'maestria': m.group('maestria')})
    return sal


def armas_en():
    """Las armas de armas.json, más la que le falta: la cerbatana, que hace 1 de daño y no una tirada."""
    sal = datos('armas')
    m = re.search(r'^Blowgun (1) (Piercing) Ammunition \(Range (\d+/\d+); Needle\), Loading (Vex) (\d+) lb\. (\d+) GP',
                  lee(TXT_EN), re.M)
    if not any(a['nombre'] == 'Blowgun' for a in sal):
        sal.append({'nombre': 'Blowgun', 'categoria': 'marcial_distancia', 'dano': m.group(1), 'tipo_dano': m.group(2),
                    'propiedades': ['Ammunition (Range %s; Needle)' % m.group(3), 'Loading'], 'dominio': m.group(4),
                    'peso_lb': int(m.group(5)), 'precio': int(m.group(6)), 'moneda': 'gp'})
    return sal


def firma_arma_en(a):
    props = ' '.join(a['propiedades'])
    rango = re.search(r'Range (\d+)/(\d+)', props)
    return {'categoria': a['categoria'], 'dano': a['dano'], 'versatil': re.findall(r'Versatile \((\w+)\)', props),
            'alcance': tuple(map(int, rango.groups())) if rango else None, 'peso': round(float(a['peso_lb']), 2),
            'precio': (a['precio'], a['moneda'])}


def tabla_armaduras():
    """[{nombre, firma}] de la tabla de armaduras en español."""
    sal = []
    for clase, f in _filas('Armaduras', PRECIO):
        m = re.match(r'(?P<nombre>\D+?) (?P<mas>\+)?(?P<ca>\d+)(?P<des> \+ modificador por Des)?(?: \(máx\. (?P<tope>\d)\))? '
                     r'(?:—|Fue (?P<fue>\d+)) (?P<sigilo>—|Desventaja) ' + PRECIO, f)
        cat = re.match(r'Armaduras (ligera|media|pesada)|(Escudo)', clase)
        sal.append({'nombre': m.group('nombre'), 'firma': {
            'categoria': (cat.group(1) or cat.group(2)).lower(), 'ca': int(m.group('ca')), 'destreza': bool(m.group('des')),
            'tope': int(m.group('tope') or 0), 'fuerza': int(m.group('fue') or 0), 'sigilo': m.group('sigilo') != '—',
            'peso': libras(m.group('peso')), 'precio': int(m.group('precio'))}})
    return sal


def firma_armadura_en(a):
    return {'categoria': a['categoria'], 'ca': a.get('bono_ca') or a['ca_base'], 'destreza': a['suma_destreza'],
            'tope': a['tope_destreza'] or 0, 'fuerza': a['fuerza_minima'], 'sigilo': a['estorba_sigilo'],
            'peso': round(float(a['peso_lb']), 2), 'precio': a['precio']}


def glosario_es():
    """{entrada: {etiqueta, texto, puntos: [(nombre, texto)]}} del «Glosario de reglas»."""
    R = renglones()
    ini = next(k for k, (_, l) in enumerate(R) if texto(l).strip() == 'Definiciones de las reglas')
    sal, cur = {}, None
    for pag, l in R[ini + 1:]:
        if l[0][0] == 'GillSans-SemiBold 26':
            break
        if l[0][0] == 'GillSans-SemiBold 12':
            m = re.match(r'(.*?)(?: \[(.*)\])?$', une([texto(l)]))
            cur = sal[m.group(1)] = {'etiqueta': m.group(2), 'pag': pag, 'texto': [], 'puntos': []}
        elif cur is not None:
            t = texto(l)
            if l[0][0] == 'Cambria-BoldItalic 10':
                n = limpia(''.join(x for e, x in l if e == 'Cambria-BoldItalic 10')).strip()
                cur['puntos'].append([n, []])
                t = limpia(''.join(x for e, x in l if e != 'Cambria-BoldItalic 10'))
            (cur['puntos'][-1][1] if cur['puntos'] else cur['texto']).append(t)
    for e in sal.values():
        e['texto'] = une(e['texto'])
        e['puntos'] = [(n.rstrip('. '), une(t)) for n, t in e['puntos']]
    return sal


# ---------------------------------------------------------------- emparejar

def clave(firma):
    return firma if isinstance(firma, str) else json.dumps(firma, sort_keys=True, ensure_ascii=False)


def por_firma(A, B):
    """{inglés: español} de dos {nombre: firma}. Solo si la firma es la misma y única en los dos lados."""
    def indice(X):
        d = collections.defaultdict(list)
        for n, f in X.items():
            d[clave(f)].append(n)
        return d
    a, b = indice(A), indice(B)
    return {v[0]: b[k][0] for k, v in a.items() if len(v) == 1 and len(b.get(k, [])) == 1}


def por_aparicion(A, B):
    """{inglés: (español, sitios comunes, sitios de uno, sitios del otro)} de dos {palabra: {sitios}}.

    Dos palabras son la misma si salen en los mismos sitios: cada una tiene que ser la mejor para la otra,
    y sin empate.
    """
    def junto(a, b):
        return len(A[a] & B[b]) / max(1, len(A[a] | B[b]))
    sal = {}
    for a in A:
        notas = sorted(((junto(a, b), b) for b in B), reverse=True)
        nota, b = notas[0]
        if nota and (len(notas) == 1 or notas[1][0] < nota) and max((junto(x, b), x) for x in A)[1] == a:
            sal[a] = (b, len(A[a] & B[b]), len(A[a]), len(B[b]))
    return sal


def sitios(pares):
    """{palabra: {sitios}} a partir de (sitio, palabra)."""
    d = collections.defaultdict(set)
    for donde, que in pares:
        d[que].add(donde)
    return d


def raiz(palabra):
    """La palabra sin la o de género: «envenenado» casa con envenenada y envenenados."""
    return re.sub(r'[oa]$', '', palabra.lower())


_TAM = r'(?:Diminut[oa]|Pequeñ[oa]|Median[oa]|Grande|Enorme|Gargantuesc[oa])'


def parte_tipo(linea):
    """(tipo, tamaño, alineamiento) de «Bestia Mediana o Pequeña, sin alineamiento», en masculino."""
    m = re.match(r'(.*?) (%s(?: o %s| o más pequeñ[oa])?)\b(.*), ([^,()]+)$' % (_TAM, _TAM), linea)
    masc = lambda t: re.sub(r'\b(diminut|pequeñ|median|gargantuesc|malvad|buen|caótic)a\b', r'\1o', t, flags=re.I)
    return m.group(1).lower(), masc(m.group(2)), masc(m.group(4))


# ---------------------------------------------------------------- los rasgos y ataques de cada ficha

# Estas fichas van dentro de un conjuro o de un objeto mágico. En inglés, detrás sigue el texto del libro,
# y del último apartado solo valen tantas entradas como trae el español.
SUELTAS = {'Animated Object', 'Otherworldly Steed', 'Giant Insect', 'Draconic Spirit', 'Avatar of Death'}

# Palabras de reglas que ayudan a reconocer un texto. No deciden ningún nombre del diccionario.
PISTAS = [('Advantage', 'ventaja'), ('Disadvantage', 'desventaja'), ('Darkness', 'oscuridad'),
          ('Bright Light', 'luz brillante'), ('Dim Light', 'luz tenue'), ('sunlight', 'luz del sol'),
          ('Concentration', 'concentración'), ('Bonus Action', 'acción adicional'), ('Reaction', 'reacción'),
          ('teleport', 'teletransport'), ('telepath', 'telep'), ('Opportunity Attack', 'ataques? de oportunidad'),
          ('swim', 'nad(?:a|o|ar|ando)'), ('Fly Speed|flies|Flying', 'vol(?:ar|ando|ador)|vuel[ao]'), ('climb', 'trepa'),
          ('water', 'agua'), ('breathe', 'respira'), ('web', 'telaraña'), ('Difficult Terrain', 'terreno difícil'),
          ('curse', 'maldi'), ('Long Rest', 'descanso largo'), ('Short', 'descanso corto'), ('initiative', 'iniciativa'),
          ('shape-shift|Shapechange', 'cambi\\w* de forma|cambiar de forma|adopta'), ('regain', 'recupera'),
          ('Speed', 'velocidad'), ('Hit Point maximum', 'puntos de golpe máximos'), ('Temporary', 'temporales'),
          ('Emanation', 'emanación'), ('Cone', 'cono'), ('Line', 'línea'), ('Sphere', 'esfera'), ('Cube', 'cubo'),
          ('Resistance', 'resistencia'), ('Immunity', 'inmun'), ('Armor Class|AC', 'CA|clase de armadura'),
          ('ability check', 'prueba de característica'), ('attack roll', 'tiradas? de ataque'), ('spell', 'conjuro'),
          ('Unarmed Strike', 'ataques? sin armas'), ('magic items?', 'objetos? mágicos?'), ('nonmagical', 'no mágico'),
          ('[mM]ovement', 'movimiento'), ('in response', 'en respuesta'), ('first aid', 'primeros auxilios')]


def huella(t, lexico, ingles):
    """Lo que dice un texto y es igual en los dos idiomas: distancias en metros, dados, cifras y palabras."""
    f = collections.Counter()
    t = t.translate(MENOS)
    num = lambda s: float(s.replace(',', '.'))

    def quita(patron, de):
        nonlocal t
        for m in re.finditer(patron, t):
            f[de(m)] += 1
        t = re.sub(patron, ' ', t)
    if ingles:
        quita(r'(\d+)/(\d+) (?:ft|feet)', lambda m: ('rango', num(m[1]) * .3, num(m[2]) * .3))
        quita(r'(\d+)[ -]?(?:feet|foot|ft)\b', lambda m: ('m', round(num(m[1]) * .3, 1)))
        quita(r'(\d+)[ -]?miles?', lambda m: ('m', num(m[1]) * 1500))
        quita(r'(\d+)[ -]inch(?:es)?', lambda m: ('cm', num(m[1]) * 2.5))
    else:
        quita(r'([\d,]+)/([\d,]+) m\b', lambda m: ('rango', num(m[1]), num(m[2])))
        quita(r'(\d+(?:,\d+)?) m\b', lambda m: ('m', round(num(m[1]), 1)))
        quita(r'(\d+(?:,\d+)?) km\b', lambda m: ('m', num(m[1]) * 1000))
        quita(r'(\d+(?:,\d+)?) cm\b', lambda m: ('cm', num(m[1])))
    quita(r'(\d*d\d+)(?: ?([+-]) ?(\d+))?', lambda m: ('dado', m[1], m[2], m[3]))
    quita(r'\d+', lambda m: ('n', int(m[0])))
    for clave, (en, es) in enumerate(lexico):
        n = len(re.findall(r'\b(?:%s)' % en, t)) if ingles else len(re.findall(r'\b(?:%s)' % es, t, re.I))
        if n:
            f[clave] = n
    return f


def parecido(a, b):
    """De 0 a 1: cuánto de lo que dicen dos huellas es común. Dos textos sin nada que contar dan 0,35."""
    todo = sum((a | b).values())
    return sum((a & b).values()) / todo if todo else 0.35


def base(nombre):
    """El nombre sin la nota del final: «Acid Breath (Recharge 5–6)» es Acid Breath."""
    return re.sub(r'\s*\([^()]*\)$', '', nombre)


def nota(nombre):
    """Las cifras de la nota del final; si no lleva ninguna, solo que la hay."""
    m = re.search(r'\(([^()]*)\)$', nombre)
    return (re.findall(r'\d', m.group(1)) or ['nota']) if m else []


def reparte(S):
    """El mejor reparto de una matriz de notas, y el margen de cada pareja: lo que se pierde si se prohíbe."""
    k = len(S)

    def mejor(veto=None):
        tabla = {0: (0.0, ())}
        for i in range(k):
            nueva = {}
            for usados, (v, p) in tabla.items():
                for j in range(k):
                    if not usados >> j & 1 and (i, j) != veto:
                        c = usados | 1 << j
                        w = v + S[i][j]
                        if c not in nueva or w > nueva[c][0]:
                            nueva[c] = (w, p + (j,))
            tabla = nueva
        return max(tabla.values()) if tabla else (-9.0, ())
    v, p = mejor()
    return [(j, v - mejor((i, j))[0]) for i, j in enumerate(p)]


def apartados(en, es, n):
    """[(apartado, entradas en inglés, entradas en español)] de una criatura ya emparejada."""
    por = collections.OrderedDict()
    for e in es['entradas']:
        por.setdefault(e['apartado'], []).append(e)
    textos, sal = dict(en['apartados']), []
    for a, b in por.items():
        ultimo = a == list(por)[-1]
        x = entradas_en(textos.pop(a), len(b) if n in SUELTAS and ultimo else None)
        if len(x) != len(b):
            raise ValueError('%s, %s: %d entradas en inglés y %d en español' % (n, a, len(x), len(b)))
        sal.append((a, x, b))
    if textos and n not in SUELTAS:
        raise ValueError('%s: sobra %s' % (n, list(textos)))
    return sal


def casa_entradas(bloques, lexico, conjuros, a_mano):
    """[(criatura, apartado, inglés, texto, entrada en español, margen)].

    `bloques` es [(criatura, apartado, entradas en inglés, entradas en español)]. Se reparte por la huella
    del texto y la nota del nombre. Después se repite sabiendo ya qué nombres son seguros: si «Rend» es
    «Desgarro» en veinte dragones, eso cuenta en el que falta y en los textos que lo citan. `a_mano` son
    los {inglés: español} leídos, y también cuentan desde la segunda vuelta.

    El margen es el de la primera vuelta, que solo mira los datos de esa ficha: lo que se pierde si esa
    pareja se prohíbe. Si las demás fichas la cambiaron después, vale -1.
    """
    ingles = re.compile(r'\b(%s)\b' % '|'.join(sorted(map(re.escape, conjuros), key=len, reverse=True)))
    alla = {v.lower(): k for k, v in conjuros.items()}
    H, suyos = [], collections.defaultdict(set)
    for n, _, en, es in bloques:
        suyos[n].update(base(q[0]) for q in en)
        a = [huella(t, lexico, True) + collections.Counter(('conjuro', c) for c in ingles.findall(t)) for _, t in en]
        b = [huella(e['texto'], lexico, False)
             + collections.Counter(('conjuro', alla[c.lower()]) for c in e['cursiva'] if c.lower() in alla) for e in es]
        H.append((a, b))
    seguros, primera = {}, None
    while True:
        sal, votos = [], collections.defaultdict(collections.Counter)
        for (n, ap, en, es), (a, b) in zip(bloques, H):
            citas = [(x, seguros[x]) for x in sorted(suyos[n]) if x in seguros]
            a = [f + collections.Counter(('cita', x) for x, _ in citas if x in q[1] and x != base(q[0])) for f, q in zip(a, en)]
            b = [f + collections.Counter(('cita', x) for x, y in citas
                                         if y.lower() in q['texto'].lower() and y != base(q['nombre'])) for f, q in zip(b, es)]
            S = [[parecido(f, g) + (0.5 if nota(q[0]) == nota(r['nombre']) else 0)
                  + (0 if base(q[0]) not in seguros else 0.4 if seguros[base(q[0])] == base(r['nombre']) else -0.2)
                  for g, r in zip(b, es)] for f, q in zip(a, en)]
            for (j, margen), q in zip(reparte(S), en):
                sal.append((n, ap, q[0], q[1], es[j], margen))
                if margen > 0.3:
                    votos[base(q[0])][base(es[j]['nombre'])] += 1
        primera = primera or sal
        antes, seguros = seguros, dict(a_mano)
        for x, v in votos.items():
            (y, c), = v.most_common(1)
            if c >= 0.8 * sum(v.values()):
                seguros.setdefault(x, y)
        if seguros == antes:
            return [f[:5] + (p[5] if p[4] is f[4] else -1,) for f, p in zip(sal, primera)]


# ---------------------------------------------------------------- el diccionario

# Lo que no decide la firma y se resolvió leyendo los dos textos.
A_MANO = {
    ('conjuros', 'Hypnotic Pattern'): (
        'Patrón hipnótico', 'El inglés pone componentes S, M y el español V, S, M: la firma no puede casar. Es el único '
        'conjuro que queda en cada lado, y los dos textos dicen lo mismo: cubo de 9 m, salvación de Sabiduría, hechizado.'),
    ('rasgos', 'Vampire Weakness'): (
        'Debilidad vampírica', 'Texto sin cifras. «The vampire has these weaknesses:» y «El vampiro tiene estas debilidades:».'),
    ('rasgos', 'Forbiddance'): (
        'Prohibición', 'Texto sin cifras. «can’t enter a residence without an invitation» y «no puede entrar en una '
        'residencia sin invitación».'),
    ('rasgos', 'Glare'): (
        'Mirar con furia', 'Sin cifras. El señor de las momias usa ahí Dreadful Glare, que es la Mirada espantosa.'),
    ('rasgos', 'Necrotic Strike'): (
        'Golpe necrótico', 'Sin cifras. Es el ataque con Rotting Fist o Channel Negative Energy: puño putrefacto o '
        'canalizar energía negativa.'),
    ('rasgos', 'Divine Awareness'): (
        'Percepción divina', 'Sin cifras. «knows if it hears a lie» y «reconoce cualquier mentira que escuche».'),
    ('rasgos', 'Reaping Scythe'): (
        'Guadaña segadora', 'Es la ficha del avatar de la muerte: acierto automático, 7 (1d8 + 3) cortante y 4 (1d8) necrótico.'),
}


# No son de las doce acciones con etiqueta, pero salen en combate. Leídas en las páginas 11, 17 y 196.
OTRAS_ACCIONES = {'Bonus Action': 'Acción adicional', 'Reaction': 'Reacción', 'Opportunity Attack': 'Ataque de oportunidad',
                  'Unarmed Strike': 'Ataque sin armas', 'Grapple': 'Agarre', 'Shove': 'Empujón'}


def tabla_acciones():
    """({inglés: resumen}, {español: resumen}) de la tabla de acciones del capítulo «Cómo jugar»."""
    t = lee(TXT_EN)
    nombres = re.findall(r'^(\w+) \[Action\]', t, re.M)
    t = re.search(r'^Attack Attack with.*?(?=^Player characters)', t, re.M | re.S).group(0)
    t = re.sub(r'^Skills\n.*?^Action Summary\n', '', t, flags=re.M | re.S)       # la otra columna, en medio
    en = dict(re.findall(r'^(%s) (.*?)(?=^(?:%s) |\Z)' % ('|'.join(nombres), '|'.join(nombres)), t, re.M | re.S))
    R = renglones()
    k = max(k for k, (p, l) in enumerate(R) if p < 12 and l[0][0] == 'GillSans-SemiBold 10.5' and texto(l).strip() == 'Acciones')
    filas = itertools.takewhile(lambda l: l[0][0] == 'GillSans 9.5', (l for _, l in R[k + 2:]))
    nombres = '|'.join(n for n, e in glosario_es().items() if e['etiqueta'] == 'acción')
    es = dict(re.findall(r'(%s) (?=[A-Z])(.*?)(?= (?:%s) [A-Z]|$)' % (nombres, nombres), une([texto(l) for l in filas])))
    return {n: re.sub(r'\s+', ' ', une_en(x.split('\n'))) for n, x in en.items()}, es


def por_huella(A, B, lexico):
    """{inglés: español} de dos {nombre: texto}: cada uno tiene que ser el más parecido al otro, y sin empate."""
    a = {n: huella(t, lexico, True) for n, t in A.items()}
    b = {n: huella(t, lexico, False) for n, t in B.items()}
    sal = {}
    for n, f in a.items():
        notas = sorted(((parecido(f, g), m) for m, g in b.items()), reverse=True)
        if notas[0][0] > notas[1][0] and max((parecido(g, b[notas[0][1]]), m) for m, g in a.items())[1] == n:
            sal[n] = notas[0][1]
    return sal


def por_niveles(A, B, campo):
    """{inglés: español} de las escuelas o las clases: las que reparten sus conjuros por niveles de la misma forma."""
    def reparto(lista):
        d = collections.defaultdict(collections.Counter)
        for c in lista:
            for x in ([c[campo]] if isinstance(c[campo], str) else c[campo]):
                d[x][c['nivel']] += 1
        return d
    a, b = reparto(A), reparto(B)
    lejos = lambda x, y: sum(((a[x] - b[y]) + (b[y] - a[x])).values())
    cerca = {x: min(b, key=lambda y: lejos(x, y)) for x in a}
    return {x: y for x, y in cerca.items() if min(a, key=lambda z: lejos(z, y)) == x}


def dados_de(t):
    """Los dados de un conjuro, sin el d20, que en inglés va como «D20 Test»."""
    return {re.sub(r'^d', '1d', x) for x in re.findall(r'\d*d(?:4|6|8|10|12|100)\b', t)}


def patron_es(p):
    """El patrón que encuentra una palabra en español en cualquier género y número."""
    return ' '.join(re.escape(raiz(x)) + r'(?:[oa]s?|e?s)?\b' for x in p.split())


def solo(aparicion):
    return {a: b for a, (b, *_) in aparicion.items()}


def corriente(votos):
    """De varios nombres españoles, el que más sale; si empatan, el último por orden alfabético (Amorfo)."""
    return max(votos, key=lambda n: (votos[n], n))


@functools.cache
def junta():
    """(diccionario, detalle): lo que va a castellano.json y lo demás, con las fichas y lo que necesita la prueba."""
    G, D = {}, {}
    js = {c['nombre']: c for c in datos('criaturas')}
    E, F = fichas_en(), {f['nombre']: f for f in fichas_es()}
    D['firmas'] = ({n: clave(firma_en(c)) for n, c in js.items()}, {n: clave(f['firma']) for n, f in F.items()})
    G['criaturas'] = quien = por_firma(*D['firmas'])
    es = {n: F[e] for n, e in quien.items()}
    bloques = [(n,) + b for n in js if n in quien for b in apartados(E[n], es[n], n)]
    propias = [n for n in quien if n not in SUELTAS]

    # palabras sueltas: son la misma si salen en las mismas fichas
    tipo = {n: parte_tipo(f['tipo']) for n, f in es.items()}
    tipos = por_aparicion(sitios((n, js[n]['tipo']) for n in propias), sitios((n, tipo[n][0]) for n in propias))
    tamanos = por_aparicion(sitios((n, js[n]['tamano_texto']) for n in quien), sitios((n, tipo[n][1]) for n in quien))
    alinea = por_aparicion(sitios((n, js[n]['alineamiento'].title()) for n in quien), sitios((n, tipo[n][2]) for n in quien))
    menos = lambda t: t.translate(MENOS).replace(' ', '')
    caracteristicas = por_aparicion(
        sitios(((n, m[2]), m[1]) for n, _, en, _ in bloques for _, t in en
               for m in re.finditer(r'([A-Z][a-z]+) Saving Throw: DC (\d+)', t) if n in propias),
        sitios(((n, m[2]), m[1]) for n, _, _, x in bloques for e in x
               for m in re.finditer(r'Tirada de salvación de ([A-Z]\w+): CD (\d+)', e['texto']) if n in propias))
    danos = por_aparicion(
        sitios(((n, m[1], menos(m[2])), m[3]) for n, _, en, _ in bloques for _, t in en
               for m in re.finditer(r'(\d+) \((\d+d\d+[^)]*)\) (\w+) damage', t) if n in propias),
        sitios(((n, m[1], menos(m[2])), m[3]) for n, _, _, x in bloques for e in x
               for m in re.finditer(r'(\d+) \((\d+d\d+[^)]*)\) de daño (?:de )?(\w+)', e['texto']) if n in propias))
    mas = r'([A-ZÁÉÍÓÚ][^+,;−-]*?) ([+−-]\d+)'
    habilidades = por_aparicion(
        sitios(((n, menos(m[2])), m[1]) for n in quien for m in re.finditer(mas, E[n]['campos'].get('Skills', ''))),
        sitios(((n, menos(m[2])), m[1]) for n in quien for m in re.finditer(mas, es[n]['campos'].get('Habilidades', ''))))
    estados = [n for n, e in glosario_es().items() if e['etiqueta'] == 'estado']
    dice = {n: [E[n]['campos'].get('Immunities', ''), es[n]['campos'].get('Inmunidades', '')] for n in propias}
    for n, _, en, x in bloques:
        if n in dice:
            dice[n][0] += ' ' + ' '.join(t for _, t in en)
            dice[n][1] += ' ' + ' '.join(e['texto'] for e in x)
    condiciones = por_aparicion(
        sitios((n, c['nombre']) for n in dice for c in datos('condiciones') if re.search(r'\b%s\b' % c['nombre'], dice[n][0])),
        sitios((n, c) for n in dice for c in estados if re.search(r'\b' + patron_es(c.lower()), dice[n][1])))
    D['aparicion'] = {'tipos': tipos, 'tamanos': tamanos, 'alineamientos': alinea, 'caracteristicas': caracteristicas,
                      'danos': danos, 'habilidades': habilidades, 'condiciones': condiciones}

    # las dos habilidades que no lleva ninguna criatura salen de la tabla de habilidades, por su característica
    G['habilidades'] = solo(habilidades)
    G['caracteristicas'] = solo(caracteristicas)
    cara = '|'.join(G['caracteristicas'])
    en = dict(re.findall(r'^(\D+?) (%s) ' % cara, re.search(r'^Skill Ability Example.*?^System', lee(TXT_EN), re.M | re.S).group(0), re.M))
    k = next(k for k, (_, l) in enumerate(renglones()) if l[0][0] == 'GillSans-SemiBold 10.5' and texto(l).strip() == 'Habilidades')
    filas = une([texto(l) for _, l in itertools.takewhile(lambda r: r[1][0][0] == 'GillSans 9.5', renglones()[k + 2:])])
    tabla = dict(re.findall(r'(?:^|\. ?)([A-Z][^.]*?) (%s) (?=[A-Z])' % '|'.join(G['caracteristicas'].values()), filas))
    faltan = {n: G['caracteristicas'][c] for n, c in en.items() if n not in G['habilidades']}
    G['habilidades'].update(por_firma(faltan, {n: c for n, c in tabla.items() if n not in G['habilidades'].values()}))
    D['tabla_habilidades'] = (en, tabla)

    # conjuros
    cj, ce = datos('conjuros'), conjuros_es()
    escuelas, clases = por_niveles(cj, ce, 'escuela'), por_niveles(cj, ce, 'clases')
    A = {c['nombre']: firma_conjuro_en(c, escuelas, clases) for c in cj}
    B = {c['nombre']: firma_conjuro_es(c) for c in ce}
    D['conjuros'] = ({n: clave(f) for n, f in A.items()}, {n: clave(f) for n, f in B.items()})
    G['conjuros'] = por_firma(A, B)
    ten = {c['nombre']: '%s %s' % (c['texto'], c['escalado']) for c in cj}
    tes = {c['nombre']: c['texto'] for c in ce}
    D['textos'] = (ten, tes)
    G['conjuros'].update(por_firma({n: clave(f) + str(sorted(dados_de(ten[n]))) for n, f in A.items() if n not in G['conjuros']},
                                   {n: clave(f) + str(sorted(dados_de(tes[n]))) for n, f in B.items()
                                    if n not in G['conjuros'].values()}))
    D['por_dados'] = [n for n in A if n in G['conjuros'] and D['conjuros'][0][n] in
                      [k for k, v in collections.Counter(D['conjuros'][0].values()).items() if v > 1]]

    # armas y armaduras: su fila de la tabla
    en, tabla = armas_en(), tabla_armas()
    D['armas'] = ({a['nombre']: clave(firma_arma_en(a)) for a in en}, {a['nombre']: clave(a['firma']) for a in tabla})
    G['armas'] = por_firma(*D['armas'])
    fila = {a['nombre']: a for a in tabla}
    maestrias = por_aparicion(sitios((a['nombre'], a['dominio']) for a in en if a['nombre'] in G['armas']),
                              sitios((n, fila[m]['maestria']) for n, m in G['armas'].items()))
    # la guja y la alabarda solo se distinguen por la maestría, que ya se sabe por las demás
    D['por_maestria'] = [a['nombre'] for a in en if a['nombre'] not in G['armas']]
    G['armas'].update(por_firma(
        {a['nombre']: clave(firma_arma_en(a)) + maestrias[a['dominio']][0] for a in en if a['nombre'] in D['por_maestria']},
        {a['nombre']: clave(a['firma']) + a['maestria'] for a in tabla if a['nombre'] not in G['armas'].values()}))
    D['armaduras'] = ({a['nombre']: clave(firma_armadura_en(a)) for a in datos('armaduras')},
                      {a['nombre']: clave(a['firma']) for a in tabla_armaduras()})
    G['armaduras'] = por_firma(*D['armaduras'])
    femenino = lambda t: re.sub(r'^(arrojadiz|liger|pesad)o', r'\1a', t.lower()).capitalize()
    ps = [(a['nombre'], p, base(p)) for a in en if a['nombre'] in G['armas'] for p in a['propiedades']]
    qs = [(n, femenino(q), base(femenino(q))) for n, m in G['armas'].items() for q in fila[m]['propiedades']]
    propiedades = por_aparicion(sitios((n, p) for n, p, _ in ps), sitios((n, q) for n, q, _ in qs))
    propiedades.update(por_aparicion(sitios((n, b) for n, _, b in ps), sitios((n, b) for n, _, b in qs)))
    D['aparicion'].update(maestrias=maestrias, propiedades=propiedades)
    for n in list(G['armas']):
        G['armas'].setdefault(re.sub(r'^[A-Z]P ', '', n), G['armas'][n])      # armas.json dice «GP Hand Crossbow»

    # rasgos, acciones y ataques de las fichas
    lexico = [(re.escape(a), patron_es(b)) for g in (danos, caracteristicas, condiciones, habilidades) for a, b in solo(g).items()]
    lexico += [(a, patron_es(b)) for a, b in solo(tipos).items()] + PISTAS
    D['bloques'], D['lexico'] = bloques, lexico
    D['leidos'] = {a: b for (g, a), (b, _) in A_MANO.items() if g == 'rasgos'}
    D['entradas'] = casa_entradas(bloques, lexico, G['conjuros'], D['leidos'])
    votos, golpes = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for n, ap, a, t, e, _ in D['entradas']:
        for x, y in {(a, e['nombre']), (base(a), base(e['nombre']))}:
            votos[x][y] += 1
            if re.match(r'(?:Melee|Ranged|Melee or Ranged) Attack Roll', t):
                golpes[x][y] += 1
    G['rasgos'] = {x: corriente(v) for x, v in votos.items()}
    G['ataques'] = {x: corriente(v) for x, v in golpes.items()}
    D['votos'] = votos
    D['fichas'] = {n: dict(tipo=f['tipo'], **{k.lower(): v for k, v in f['campos'].items()}, rasgos={}) for n, f in es.items()}
    for n, _, a, _, e, _ in D['entradas']:
        D['fichas'][n]['rasgos'][a] = e['nombre']

    en, es_ = tabla_acciones()
    G['acciones'] = por_huella(en, es_, lexico)
    D['acciones'] = (en, es_)
    G['acciones'].update(OTRAS_ACCIONES)

    for (grupo, a), (b, _) in A_MANO.items():
        G[grupo][a] = b
    G.update(danos=solo(danos), condiciones=solo(condiciones), tipos=solo(tipos), tamanos=solo(tamanos),
             escuelas={a: b.capitalize() for a, b in escuelas.items()}, clases={a: b.capitalize() for a, b in clases.items()},
             alineamientos={c['alineamiento']: alinea[c['alineamiento'].title()][0] for c in js.values()},
             propiedades=solo(propiedades), maestrias=solo(maestrias))
    orden = ['criaturas', 'conjuros', 'armas', 'armaduras', 'condiciones', 'ataques', 'danos', 'habilidades', 'caracteristicas',
             'acciones', 'tipos', 'tamanos', 'rasgos', 'escuelas', 'alineamientos', 'clases', 'propiedades', 'maestrias']
    return {g: {a: G[g][a] for a in sorted(G[g])} for g in orden}, D


# ---------------------------------------------------------------- las pruebas

# Leídos a mano en los dos documentos, sin pasar por este programa: cabecera de la ficha, fila de la tabla
# o texto del conjuro y del estado.
CONTROL = {
    'criaturas': {'Skeleton': 'Esqueleto', 'Zombie': 'Zombi', 'Ghoul': 'Gul', 'Wight': 'Tumulario', 'Specter': 'Espectro',
                  'Shadow': 'Sombra', 'Wraith': 'Aparición', 'Goblin Warrior': 'Guerrero goblin', 'Tough': 'Pendenciero'},
    'conjuros': {'Fireball': 'Bola de fuego', 'Cure Wounds': 'Curar heridas', 'Healing Word': 'Palabra de curación',
                 'Magic Missile': 'Proyectil mágico', 'Sacred Flame': 'Llama sagrada', 'Bless': 'Bendición', 'Bane': 'Perdición',
                 'Shield': 'Escudo', 'Guiding Bolt': 'Saeta guía', 'Spare the Dying': 'Piedad con los moribundos'},
    'armas': {'Longsword': 'Espada larga', 'Shortsword': 'Espada corta', 'Greatsword': 'Espadón', 'Mace': 'Maza', 'Rapier': 'Estoque'},
    'armaduras': {'Chain Mail': 'Cota de malla', 'Chain Shirt': 'Camisa de malla', 'Scale Mail': 'Cota de escamas'},
    'condiciones': {'Poisoned': 'Envenenado', 'Prone': 'Derribado', 'Restrained': 'Apresado'},
    'ataques': {'Shortsword': 'Espada corta', 'Slam': 'Golpe', 'Rend': 'Desgarro'},
}
# En el documento son así: dos nombres ingleses con el mismo español, y nombres ingleses con varios españoles.
REPETIDOS = {'Garras': {'Claws', 'Talons'}, 'Desgarrar': {'Rake', 'Shred'}}
VARIOS = {'Amphibious': {'Anfibio', 'Anfibia'}, 'Amorphous': {'Amorfo', 'Amorfa'}, 'Claw': {'Garra', 'Pinza'},
          'Gore': {'Cornada', 'Colmillos', 'Mordisco'}, 'Pack Tactics': {'Atacar en manada', 'Atacar en grupo'}}
TERMINOS = os.path.join(AQUI, 'terminos.md')


def roturas(firma):
    """La firma con una cifra cambiada, una vez por cada cifra que lleva."""
    for m in re.finditer(r'\d', firma):
        yield firma[:m.start()] + str((int(m.group()) + 1) % 10) + firma[m.end():]


def escapes(A, B):
    """Los nombres que se siguen emparejando después de cambiar una cifra de su firma. Tienen que ser cero."""
    return sorted({n for n, f in A.items() for r in roturas(f) if n in por_firma({**A, n: r}, B)})


def seguido(t):
    """El texto de pdftotext sin cortes de palabra ni de renglón, en minúsculas."""
    return re.sub(r'\s+', ' ', re.sub(r' ?[‑-] ?\n\s*(?=[%s])' % MIN, '', limpia(t))).lower()


def rasgos_de_clase(clases):
    """{(clase en inglés, nivel, rasgo)} del texto inglés y {(clase, nivel, rasgo): página} del español, niveles 1 a 4."""
    en, es, quien = set(), {}, None
    for l in lee(TXT_EN).split('\n'):
        m = re.match(r'(?!Level|Bonus|Record)(\w+) (?:Class Features|Subclass:)', l)
        quien = m.group(1) if m else quien
        m = re.match(r'Level ([1-4]): (.*?)\s*$', l)
        if m and quien in clases:
            en.add((quien, int(m.group(1)), m.group(2)))
    for pag, l in renglones():
        t = une([texto(l)])
        quien = t if l[0][0] == 'GillSans-SemiBold 18' else quien
        m = re.match(r'Nivel ([1-4]): (.*)', t)
        if m and l[0][0] == 'GillSans-SemiBold 12' and quien in clases.values():
            es[(quien, int(m.group(1)), m.group(2))] = pag
    return en, es


def mira_terminos(b, G, D):
    """Cada línea de terminos.md contra los dos documentos."""
    t, en = lee(TERMINOS), re.sub(r'\s+', ' ', une_en(lee(TXT_EN).split('\n')))
    paginas = collections.defaultdict(list)
    for p, l in renglones():
        paginas[p].append(texto(l))
    paginas = {p: une(x).lower() for p, x in paginas.items()}
    todo = ' '.join(paginas.values())
    filas = re.findall(r'^\| (.+?) \| (.+?) \| (\d+) \|$', t, re.M)
    for a, c, p in filas:
        x, *abrevia = re.findall(r'[^()]+', c)
        b.mira('terminos: «%s» está en la página %s' % (c, p), x.strip().lower() in paginas[int(p)]
               and all(y.strip().lower() in todo for y in abrevia))
        b.mira('terminos: «%s» está en el texto inglés' % a, all(y.strip() in en for y in re.findall(r'[^()]+', a)))
    b.mira('terminos: las acciones, como en castellano.json',
           {(a, c.lower()) for a, c in G['acciones'].items()} <= {(a, c.lower()) for a, c, _ in filas})
    for q in re.findall(r'«([^»]+)»', t):
        b.mira('terminos: la cita «%s» es literal' % q, q.lower() in todo)
    metros = re.findall(r'^\| ([\d/]+) ft \| ([\d,/]+) m \| ([\d/]+) casillas? \|', t, re.M)
    for pies, m, casillas in metros:
        x = [[float(y.replace(',', '.')) for y in z.split('/')] for z in (pies, m, casillas)]
        b.mira('terminos: %s ft' % pies, [y * .3 for y in x[0]] == x[1] and [y / 5 for y in x[0]] == x[2])
    pares = lambda l: [tuple(x.split(' → ')) for x in l.split(' · ')]
    # rasgos de clase
    clases = {'Fighter': 'Guerrero', 'Rogue': 'Pícaro', 'Cleric': 'Clérigo', 'Wizard': 'Mago'}
    alla = {v: k for k, v in clases.items()}
    ren, res = rasgos_de_clase(clases)
    lineas = [(q, int(n), x) for q, n, l in re.findall(r'^- (\w+) (\d): (.*)$', t, re.M) for x in pares(l)]
    b.mira('terminos: rasgos de clase en inglés, los %d' % len(ren), {(alla[q], n, x[0]) for q, n, x in lineas} == ren)
    b.mira('terminos: rasgos de clase en español, los %d' % len(res), {(q, n, x[1]) for q, n, x in lineas} == set(res))
    # conjuros
    for q, n, cuantos, l in re.findall(r'^- (\w+), (trucos|nivel \d) \((\d+)\): (.*)$', t, re.M):
        nivel = 0 if n == 'trucos' else int(n[-1])
        suyos = {c['nombre']: G['conjuros'][c['nombre']] for c in datos('conjuros') if c['nivel'] == nivel and alla[q] in c['clases']}
        b.mira('terminos: conjuros de %s, %s' % (q, n), dict(pares(l)) == suyos and len(suyos) == int(cuantos))
        lista = {x for c in conjuros_es() if c['nivel'] == nivel and q.lower() in c['clases'] for x in [c['nombre']]}
        b.mira('terminos: la lista de %s, %s, en español' % (q, n), set(suyos.values()) == lista)
    # con «de» o sin «de»
    for d in G['danos'].values():
        con = len(re.findall(r'daño de %s\b' % d, todo))
        sin = len(re.findall(r'daño %s\b' % d, todo))
        b.mira('terminos: «daño %s» como en el documento' % d, (con and not sin and ('daño de %s' % d) in t)
               or (sin and not con and ('daño %s' % d) in t), (con, sin))
    return len(filas) + len(metros) + len(lineas)


def sin_pareja(G):
    """{grupo: [nombres de los JSON que no están en el diccionario]}. Tiene que salir vacío."""
    d = {g: [x['nombre'] for x in datos(g) if x['nombre'] not in G[g]]
         for g in ('criaturas', 'conjuros', 'armas', 'armaduras', 'condiciones')}
    return {g: v for g, v in d.items() if v}


def prueba():
    """Una pasada entera, sin nada guardado de la anterior. Devuelve (fallos, comprobaciones, huella del resultado)."""
    sys.path.insert(0, AQUI)
    from banco import Banco
    for f in (lee, renglones, fichas_es, fichas_en, conjuros_es, junta):
        f.cache_clear()
    b = Banco()
    G, D = junta()
    js = datos('criaturas')

    # 1. cuántos, de cuántos
    totales = [('criaturas', len(js), len(fichas_es())), ('conjuros', len(datos('conjuros')), len(conjuros_es())),
               ('armas', len(D['armas'][0]), len(D['armas'][1])), ('armaduras', len(D['armaduras'][0]), len(D['armaduras'][1])),
               ('condiciones', len(datos('condiciones')), sum(e['etiqueta'] == 'estado' for e in glosario_es().values())),
               ('acciones', len(D['acciones'][0]), len(D['acciones'][1])), ('habilidades', *map(len, D['tabla_habilidades']))]
    for g, en, es in totales:
        n = len(set(G[g].values()) - set(OTRAS_ACCIONES.values()))
        print('%-12s %4d de %d en inglés y %d en español' % (g, n, en, es))
        b.mira('%s: todos emparejados' % g, n == en == es, sin_pareja(G).get(g, ''))
    n, k = len(D['entradas']), len({base(x[2]) for x in D['entradas']})
    b.mira('rasgos: todas las entradas de las 336 fichas', n == sum(len(f['entradas']) for f in fichas_es()))
    b.mira('castellano_fichas.json: cada rasgo, con el nombre de su ficha', all(
        D['fichas'][x[0]]['rasgos'][x[2]] == x[4]['nombre'] for x in D['entradas']))
    b.mira('castellano.json: grupos de nombre a nombre, nada más', all(
        isinstance(c, str) and c for g in G.values() for c in g.values()))
    print('%-12s %4d de %d, con %d nombres distintos; %d son ataques' % (
        'rasgos', n, sum(len(f['entradas']) for f in fichas_es()), k, len({base(x) for x in G['ataques']})))
    print('%-12s %s' % ('y además', ', '.join('%d %s' % (len(G[g]), g) for g in (
        'danos', 'caracteristicas', 'tipos', 'tamanos', 'escuelas', 'alineamientos', 'clases', 'propiedades', 'maestrias'))))

    # 2. todo lo que guardan los JSON tiene su español
    campos = {'Skills': 'habilidades', 'Resistances': 'resistencias', 'Vulnerabilities': 'vulnerabilidades',
              'Immunities': 'inmunidades', 'Gear': 'equipo', 'Senses': 'sentidos', 'Languages': 'idiomas', 'CR': 'vd'}
    sobran = [(c['nombre'], x['nombre']) for c in js for x in c['acciones'] if x['nombre'] not in G['rasgos']]
    print('ojo          criaturas.json trae %d nombres que no son rasgos ni ataques, en %d fichas (--falsos)' % (
        len(set(sobran)), len({n for n, _ in sobran})))
    for c in [c for c in js if c['nombre'] in G['criaturas']]:
        a = [x for x in c['acciones'] if x['nombre'] in G['rasgos']]
        suya = fichas_en()[c['nombre']]['campos']
        b.mira('%s: los mismos campos en la cabecera' % c['nombre'], all((x in suya) == (y in D['fichas'][c['nombre']])
                                                                         for x, y in campos.items()))
        b.mira('%s: tipo, tamaño y alineamiento' % c['nombre'], c['tipo'] in G['tipos'] and c['tamano_texto'] in G['tamanos']
               and c['alineamiento'] in G['alineamientos'])
        b.mira('%s: daño y salvación' % c['nombre'], all((not x['dano'] or x['dano']['tipo'] in G['danos']) and (
            not x['salvacion'] or x['salvacion']['caracteristica'] in G['caracteristicas']) for x in a))
    for a in armas_en():
        b.mira('%s: daño, propiedades y maestría' % a['nombre'], a['tipo_dano'] in G['danos'] and a['dominio'] in G['maestrias']
               and all(p in G['propiedades'] and base(p) in G['propiedades'] for p in a['propiedades']))
    b.mira('cada nombre de los JSON tiene su clave', not sin_pareja(G), sin_pareja(G))

    # 3. repetidos
    for g in G:
        inv = collections.defaultdict(set)
        for a, c in G[g].items():
            inv[c.lower()].add(re.sub(r'^[A-Z]P ', '', a).title())
        iguales = {c.capitalize(): v for c, v in inv.items() if len(v) > 1}
        b.mira('%s: sin españoles repetidos que no lo estén en el documento' % g,
               iguales == (REPETIDOS if g in ('rasgos', 'ataques') else {}), iguales)
    varios = {a: set(v) for a, v in D['votos'].items() if len(v) > 1}
    b.mira('nombres con varios españoles: solo los cinco del documento', varios == VARIOS, varios)

    # 4. los leídos a mano
    for g, v in CONTROL.items():
        for a, c in v.items():
            b.mira('a mano: %s es %s' % (a, c), G[g].get(a) == c, G[g].get(a))

    # 5. con una cifra cambiada no se empareja nada; al revés de orden, los rasgos salen igual
    for g, (A, B) in (('criaturas', D['firmas']), ('conjuros', D['conjuros']), ('armas', D['armas']), ('armaduras', D['armaduras'])):
        f = escapes(A, B)
        print('%-12s cambiando una cifra de la firma, %d pruebas: se empareja %d' % (g, sum(len(list(roturas(x))) for x in A.values()), len(f)))
        b.mira('%s: una cifra cambiada rompe la pareja' % g, not f, f)
    al_reves = casa_entradas([(n, a, en[::-1], es) for n, a, en, es in D['bloques']], D['lexico'], G['conjuros'],
                             D['leidos'])
    b.mira('rasgos: no dependen del orden de la ficha', {(x[0], x[1], x[2], x[4]['nombre']) for x in al_reves}
           == {(x[0], x[1], x[2], x[4]['nombre']) for x in D['entradas']})

    # 6. comprobado por otro camino: los dados de cada conjuro, y la ortografía contra pdftotext
    mal = [a for a, c in G['conjuros'].items() if not dados_de(D['textos'][0][a]) <= dados_de(D['textos'][1][c])]
    b.mira('conjuros: los dados del texto son los mismos', not mal, mal)
    t = seguido(lee(TXT_ES))
    for g in ('criaturas', 'conjuros', 'armas', 'armaduras', 'condiciones', 'acciones', 'rasgos', 'ataques', 'habilidades',
              'tipos', 'danos', 'caracteristicas', 'maestrias'):
        mal = sorted({c for c in G[g].values() if c.lower() not in t or not re.match(r'[\w(][\w ()/:;,–-]*[\w)]$', c) or '  ' in c})
        b.mira('%s: escritos como en el documento' % g, not mal, mal)

    # 7. la página de términos y el fichero que se entrega
    if os.path.exists(TERMINOS):
        print('terminos.md  %d líneas miradas en los dos documentos' % mira_terminos(b, G, D))
    for ruta, x in ((SALIDA, G), (FICHAS, D['fichas'])):
        b.mira('%s es el de estos datos' % os.path.basename(ruta), os.path.exists(ruta) and json.loads(lee(ruta)) == x)
    fallos, total = b.informe()
    return fallos, total, hashlib.sha1(json.dumps([G, D['fichas']], sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- por la línea de órdenes

def dudas():
    """Lo resuelto a mano, con su porqué, y los nombres que ninguna ficha decide solo por sus cifras."""
    G, D = junta()
    for (g, a), (c, porque) in A_MANO.items():
        print('%s: %s = %s. %s' % (g, a, c, porque))
    print('Con la firma repetida, los separan los dados de su texto:', ', '.join(D['por_dados']))
    print('Con la fila repetida, los separa la maestría:', ', '.join(D['por_maestria']))
    mejor = collections.defaultdict(lambda: -9)
    for n, ap, a, t, e, margen in D['entradas']:
        mejor[base(a)] = max(mejor[base(a)], margen)
    print('Sin decidir por las cifras:', ', '.join(sorted(a for a, m in mejor.items() if m < 0.3)))
    for a, v in D['votos'].items():
        if len(v) > 1:
            print('%s, según la ficha: %s' % (a, ', '.join('%s (%d)' % x for x in v.most_common())))


def falsos():
    """Los nombres de criaturas.json que no son un rasgo ni un ataque, y los que faltan."""
    G, D = junta()
    buenos = collections.defaultdict(set)
    for n, _, a, *_ in D['entradas']:
        buenos[n].add(a)
    for c in datos('criaturas'):
        nombres = {x['nombre'] for x in c['acciones']}
        for que, x in (('sobra', nombres - buenos[c['nombre']]), ('falta', buenos[c['nombre']] - nombres)):
            if x:
                print('%s, %s %d: %s' % (c['nombre'], que, len(x), ' | '.join(sorted(x)[:8])))


def opciones(argv):
    """Las rutas de las fuentes que llegan por la línea de órdenes. Devuelve el resto de la orden."""
    global PDF_ES, TXT_ES, TXT_EN, CACHE
    resto, i = [], 0
    while i < len(argv):
        k = argv[i]
        if k in ('--pdf-es', '--txt-es', '--txt-en', '--cache'):
            if i + 1 >= len(argv):
                raise SystemExit('falta la ruta después de ' + k)
            v = argv[i + 1]
            if k == '--pdf-es':
                PDF_ES = v
            elif k == '--txt-es':
                TXT_ES = v
            elif k == '--txt-en':
                TXT_EN = v
            else:
                CACHE = v
            i += 2
        else:
            resto.append(k)
            i += 1
    faltan = [k for k, r in (('--pdf-es', PDF_ES), ('--txt-es', TXT_ES), ('--txt-en', TXT_EN)) if not r or not os.path.isfile(r)]
    if faltan:
        raise SystemExit('faltan las fuentes: %s. Mira el principio de este fichero.' % ', '.join(faltan))
    return resto


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    argv = opciones(sys.argv)
    if '--prueba' in argv:
        sys.path.insert(0, AQUI)
        from banco import corre
        return corre(prueba)
    if '--dudas' in argv:
        return dudas()
    if '--falsos' in argv:
        return falsos()
    G, D = junta()
    if sin_pareja(G):
        print('SIN PAREJA, y no se escribe nada:', sin_pareja(G))
        return 1
    for ruta, x in ((SALIDA, G), (FICHAS, D['fichas'])):
        with open(ruta, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(x, f, ensure_ascii=False, indent=1)
    print(SALIDA + ':', ', '.join('%d %s' % (len(v), g) for g, v in G.items()))
    print(FICHAS + ':', len(D['fichas']), 'fichas')


if __name__ == '__main__':
    raise SystemExit(main())
