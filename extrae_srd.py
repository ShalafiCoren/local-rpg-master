# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            saca tablas del SRD 5.2.1 a JSON, leyendo el PDF convertido
  texto()           el SRD convertido a texto, de disco
  numero()          `1,500` son mil quinientos y `7.5` son siete y medio
  arma_fila()       parte una fila de la tabla de armaduras
  armaduras()       la tabla entera, comprobada
  armas()           las 37 armas, con dano, propiedades, peso y precio
  criaturas()       las fichas de criatura, y cuales se quedaron sin desafio
  presupuesto()     el presupuesto de encuentro por nivel y dificultad
  capacidad()       la tabla de capacidad de carga por tamano
  prueba_todo()     los controles
  main()            escribe datos\armaduras.json y datos\capacidad.json
  huecos()           La tabla de huecos de conjuro por nivel de personaje. 20 filas de 9 columnas.
  conjuros()         Los 339 conjuros del SRD. Devuelve la lista.
  condiciones()      Las 15 condiciones del SRD, con su texto y lo que significan en numeros.
---

Saca del SRD las tablas que hacen falta para la ficha.

POR QUE SE EXTRAE Y NO SE ESCRIBE A MANO. Copiar trece filas de un PDF a un fichero de
Python es media hora y un error tipografico que nadie ve hasta que una armadura da la
clase equivocada. El texto del SRD esta en disco; se lee de ahi, y el control comprueba
contra valores que se pueden mirar en el PDF.

LA FUENTE. `datos\srd521.txt` es el PDF oficial `SRD_CC_v5.2.1.pdf` pasado a texto. El
PDF se publica bajo Creative Commons Attribution 4.0. La atribucion obligatoria va en
`README.md` y en `CREDITS.md`, y tiene que viajar con cualquier cosa que se publique.

CUIDADO CON EL TEXTO DE UN PDF. Las columnas salen pegadas y los guiones de corte de
linea parten palabras. Por eso cada fila se valida: si una no casa el patron, se cuenta
y el control falla. Un extractor que se salta filas en silencio da una tabla a medias
que parece completa.

    python extrae_srd.py                     escribe los JSON de datos/
    python extrae_srd.py --prueba            pasa los controles
    python extrae_srd.py --srd OTRO.txt      lee el SRD de otro fichero de texto
"""

import io
import json
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402

SRD = os.path.join(AQUI, 'datos', 'srd521.txt')
DESTINO = os.path.join(AQUI, 'datos')

# la tabla empieza en su cabecera y acaba donde empieza la seccion de herramientas
INICIO_ARM = 'Armor Armor Class (AC) Strength Stealth Weight Cost'
FIN_ARM = 'System Reference Document'

# Padded Armor 11 + Dex modifier — Disadvantage 8 lb. 5 GP
FILA = re.compile(
    r'^(?P<nombre>[A-Z][A-Za-z\' ]+?)\s+'
    r'(?P<ca>\d+)'
    r'(?P<dex>\s*\+\s*Dex modifier(?:\s*\(max\s*(?P<tope>\d+)\))?)?\s+'
    r'(?P<fuerza>—|Str\s*\d+)\s+'
    r'(?P<sigilo>—|Disadvantage)\s+'
    r'(?P<peso>[\d.,]+)\s*lb\.\s+'
    r'(?P<precio>[\d.,]+)\s*(?P<moneda>GP|SP|CP)\s*$')

# Shield +2 — — 6 lb. 10 GP
ESCUDO = re.compile(r'^Shield\s+\+(?P<bono>\d+)\s+—\s+—\s+'
                    r'(?P<peso>[\d.,]+)\s*lb\.\s+(?P<precio>[\d.,]+)\s*GP\s*$')

CATEGORIAS = {'Light Armor': 'ligera', 'Medium Armor': 'media', 'Heavy Armor': 'pesada'}

# Small/Medium Str. x 15 lb.  ->  el multiplicador por tamano
CAPACIDAD = re.compile(r'^(?P<tamano>Tiny|Small/Medium|Large|Huge|Gargantuan)\s+'
                       r'Str\.\s*[x×]\s*(?P<carga>[\d.]+)\s*lb\.\s+'
                       r'Str\.\s*[x×]\s*(?P<arrastre>[\d.]+)\s*lb\.\s*$')

TAMANOS = {'Tiny': 'diminuto', 'Small/Medium': 'pequeno_mediano', 'Large': 'grande',
           'Huge': 'enorme', 'Gargantuan': 'gargantuesco'}


def texto():
    return io.open(SRD, encoding='utf-8', errors='replace').read()


def numero(s):
    """`1,500` son mil quinientos y `7.5` son siete y medio. En el SRD la coma agrupa."""
    s = s.replace(',', '')
    return float(s) if '.' in s else int(s)


def arma_fila(linea, categoria):
    """Una fila de armadura, o None si no casa."""
    m = FILA.match(linea.strip())
    if not m:
        return None
    fuerza = m.group('fuerza')
    return {
        'nombre': m.group('nombre').strip(),
        'categoria': categoria,
        'ca_base': int(m.group('ca')),
        'suma_destreza': bool(m.group('dex')),
        'tope_destreza': int(m.group('tope')) if m.group('tope') else None,
        'fuerza_minima': int(fuerza.split()[1]) if fuerza.startswith('Str') else 0,
        'estorba_sigilo': m.group('sigilo') == 'Disadvantage',
        'peso_lb': numero(m.group('peso')),
        'precio': numero(m.group('precio')),
        'moneda': m.group('moneda').lower(),
    }


def armaduras(t=None):
    """(lista, lineas_sin_casar). La segunda mitad es la que hace honesta la primera."""
    t = t if t is not None else texto()
    i = t.find(INICIO_ARM)
    if i < 0:
        raise SystemExit('no encuentro la cabecera de la tabla de armaduras')
    j = t.find(FIN_ARM, i)
    bloque = t[i + len(INICIO_ARM):j]
    salida, sin_casar, categoria = [], [], None
    for linea in bloque.split('\n'):
        linea = linea.strip()
        if not linea:
            continue
        cabecera = [v for k, v in CATEGORIAS.items() if linea.startswith(k)]
        if cabecera:
            categoria = cabecera[0]
            continue
        if linea.startswith('Shield ('):
            categoria = 'escudo'
            continue
        m = ESCUDO.match(linea)
        if m:
            salida.append({'nombre': 'Shield', 'categoria': 'escudo',
                           'ca_base': 0, 'bono_ca': int(m.group('bono')),
                           'suma_destreza': False, 'tope_destreza': None,
                           'fuerza_minima': 0, 'estorba_sigilo': False,
                           'peso_lb': numero(m.group('peso')),
                           'precio': numero(m.group('precio')), 'moneda': 'gp'})
            continue
        fila = arma_fila(linea, categoria)
        if fila:
            salida.append(fila)
        else:
            sin_casar.append(linea)
    return salida, sin_casar


DOMINIOS = ('Nick', 'Vex', 'Sap', 'Topple', 'Push', 'Slow', 'Graze', 'Cleave')

ANCLA_CRIATURA = 'MOD SAVE MOD SAVE MOD SAVE'
MENOS = u'−'          # el PDF usa el signo menos de verdad, no el guion del teclado

# EL SIGNO ES OPCIONAL A PROPOSITO. El dragon blanco joven sale en el PDF como
# `Int 6 -2 2`: a la salvacion se le perdio el `+` al convertir. Exigiendo el signo, esa
# ficha se quedaba con cinco atributos de seis y el extractor la descartaba entera, en
# silencio. Un numero sin signo se lee como positivo.
ATRIBUTO = re.compile(r'(?P<cual>Str|Dex|Con|Int|Wis|Cha)\s+(?P<valor>\d+)\s+'
                      r'(?P<mod>[+-]?\d+)\s+(?P<salva>[+-]?\d+)', re.I)
LINEA_AC = re.compile(r'^AC\s+(?P<ca>\d+)')
# LA VIDA NO SIEMPRE ES UN NUMERO. El Avatar de la Muerte dice «HP Half the HP maximum
# of its summoner». Se guarda el texto tal cual en vez de descartar la ficha entera: un
# dato raro que existe vale mas que un hueco silencioso.
LINEA_HP = re.compile(r'^HP\s+(?P<pg>\d+)(?:\s*\((?P<dados>[^)]*)\)?)?')
LINEA_HP_TEXTO = re.compile(r'^HP\s+(?P<texto>\D.+)$')
LINEA_VEL = re.compile(r'^Speed\s+(?P<vel>\d+)\s*ft')
# EL TAMANO PUEDE SER DOS. `Medium or Small Humanoid, Neutral` sale 28 veces y
# `Huge or Smaller Construct` una. Con el tamano de una sola palabra, el `or` se leia
# como el TIPO de la criatura: 37 de 336 salieron con `tipo = "or"`. Se guarda el texto
# entero en `tamano_texto` y la primera palabra, que es la que manda para la carga, en
# `tamano`.
_TAM = r'Tiny|Small|Medium|Large|Huge|Gargantuan'
LINEA_TIPO = re.compile(r'^(?P<tamano>(?:%s)(?:\s+or\s+(?:%s|larger|smaller))?)\s+'
                        r'(?P<tipo>[A-Z][a-z]+)' % (_TAM, _TAM), re.I)
# La cabecera COMPLETA, con su alineamiento, sirve para saber donde acaba una ficha y
# empieza la siguiente. La de arriba sola casa tambien con prosa de las acciones
# —«Huge or smaller creature within 5 feet of it»— y partiria las fichas donde no toca.
CABECERA_FICHA = re.compile(r'^(?:%s)(?:\s+or\s+(?:%s|larger|smaller))?\s+'
                            r'[A-Z][a-z]+(?:\s*\([^)]*\))?,\s*'
                            r'[A-Za-z][A-Za-z ]{2,24}$' % (_TAM, _TAM), re.I)

SECCIONES = {'Traits': 'rasgos', 'Actions': 'acciones',
             'Bonus Actions': 'extra', 'Reactions': 'reacciones',
             'Legendary Actions': 'legendarias'}
# `Rend. Melee Attack Roll: +7 , reach 5 ft. Hit: 14 (2d8 + 5) Slashing damage.`
NOMBRE_ACCION = re.compile(r'^(?P<nombre>[A-Z][^.]{0,48})\.\s+(?P<resto>.*)$')
ATAQUE = re.compile(r'(?P<clase>Melee or Ranged|Melee|Ranged)\s+Attack\s+Roll:\s*'
                    r'(?P<bono>[+-]\s*\d+)')
ALCANCE = re.compile(r'(?:reach|range)\s+(?P<alcance>[\d/]+)\s*(?:ft|feet)')
IMPACTO = re.compile(r'Hit:\s*(?P<media>\d+)\s*\((?P<dados>[^)]+)\)\s*'
                     r'(?P<dano>[A-Z][a-z]+)\s+damage')
SALVACION = re.compile(r'(?P<cual>Strength|Dexterity|Constitution|Intelligence|'
                       r'Wisdom|Charisma)\s+Saving\s+Throw:\s*DC\s*(?P<cd>\d+)')
FALLO = re.compile(r'Failure:\s*(?P<media>\d+)\s*\((?P<dados>[^)]+)\)\s*'
                   r'(?P<dano>[A-Z][a-z]+)\s+damage')
CUANTOS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6}
MULTI = re.compile(r'makes\s+(?P<cuantos>one|two|three|four|five|six)\s+'
                   r'(?P<cual>[A-Z][\w\' -]*?)\s+attacks?', re.I)
LINEA_CR = re.compile(r'^CR\s+(?P<cr>[\d/]+|None|—)\s*(?:\(XP\s*(?P<xp>[\d,]+)'
                      r'(?:[^)]*PB\s*(?P<pb>[+-]\d+))?)?')

CLAVE_SUELTA = re.compile(r'^(Skills|Gear|Senses|Languages|Immunities|Resistances|'
                          r'Vulnerabilities|Traits)\s+(.*)$')

TAMANOS_CR = {'Tiny': 'diminuto', 'Small': 'pequeno', 'Medium': 'mediano',
              'Large': 'grande', 'Huge': 'enorme', 'Gargantuan': 'gargantuesco'}


def _cr_a_numero(s):
    """`1/4` son 0,25 y `5` son 5. `None` o raya devuelven None."""
    if s in (None, 'None', u'—'):
        return None
    if '/' in s:
        a, bb = s.split('/')
        return round(float(a) / float(bb), 4)
    return float(s)


def _junta(lineas):
    """Une las lineas de un bloque y pega las que el PDF partio a mitad de frase.

    EL PDF PARTE DENTRO DE LOS PARENTESIS: `Hit: 14 (2d8 
+ 5) Slashing damage.`. Si se
    leen sueltas, el dado sale `2d8` y se pierde el `+ 5`. Se unen todas y luego se corta
    por los puntos que abren una accion nueva, que es donde se puede cortar sin romper.
    """
    return _sin_cortes(re.sub(r'\s+', ' ', ' '.join(x.strip() for x in lineas)).strip())


_PALABRAS = set()


def _sin_cortes(t):
    """Pega las palabras que el PDF partio con guion al final de la linea: `Ne- crotic`.

    Se pega si la palabra entera sale en otro sitio del documento; si no, el guion era suyo
    y solo sobra el espacio (`two- or`). Sin esto, el segundo dano del tumulario y los
    ataques del caballero no se leian: 43 de 180 multiataques y parte de 123 danos.
    """
    if not _PALABRAS:
        _PALABRAS.update(re.findall(r'[A-Za-z]{3,}', texto()))

    def une(m):
        junta = m.group(1) + m.group(2)
        if junta in _PALABRAS or junta.lower() in _PALABRAS:
            return junta
        return m.group(0)
    return re.sub(r'\b([A-Za-z]+)- ([a-z]+)', une, t)


def _dados(t):
    """`1d4–1` lleva un guion largo del PDF y los dados no lo entienden. Aqui es un menos."""
    return re.sub('[\u2010-\u2015\u2212]', '-', t).replace(' ', '')


MAS_DANO = re.compile(r'\s*(?:,\s*)?plus\s+(?P<media>\d+)\s*\((?P<dados>[^)]+)\)\s*'
                      r'(?P<dano>[A-Z][a-z]+)\s+damage')
CADA_UNO = re.compile(r'(?:makes|and|or)\s+(?P<cuantos>one|two|three|four|five|six)\s+'
                      r'(?P<cual>[A-Z][\w\' -]*?)\s+attacks?\b')
A_ELEGIR = re.compile(r'(?P<cuantos>two|three|four|five|six)\s+(?:other\s+)?attacks?,\s+'
                      r'using\s+(?P<cual>[^.]*?)(?:\s+in any combination|\.)')


def _multiataque(texto_ma, acciones):
    """De la frase del multiataque, cuantas veces puede usar cada ataque: {nombre: veces}.

    Dos formas: «makes two attacks, using A or B in any combination», donde cada uno puede
    salir las dos veces, y «makes one Bite attack and two Claw attacks», donde cada uno
    lleva su numero. Los nombres se buscan entre los ataques que la criatura tiene de verdad.
    """
    suyos = [a['nombre'] for a in acciones if a['dano'] and a['seccion'] == 'acciones']
    limpio = lambda n: re.sub(r'\s*\(.*$', '', n)
    dichos = {}
    for m in CADA_UNO.finditer(texto_ma):
        for n in suyos:
            if re.search(r'\b%s\b' % re.escape(limpio(n)), m.group('cual')):
                dichos[n] = CUANTOS[m.group('cuantos').lower()]
    for m in A_ELEGIR.finditer(texto_ma):
        for n in suyos:
            if n not in dichos and re.search(r'\b%s\b' % re.escape(limpio(n)),
                                             m.group('cual')):
                dichos[n] = CUANTOS[m.group('cuantos').lower()]
    return dichos


def _lee_acciones(cuerpo):
    """Las acciones de una ficha. `cuerpo` son las lineas entre el desafio y la siguiente.

    Devuelve (lista de acciones, multiataque). Cada accion lleva su seccion, su nombre,
    su texto, y lo que se pueda leer en numeros: el ataque, el dano y la salvacion.

    LO QUE NO SE PUEDE LEER SE QUEDA EN None Y EL TEXTO SIGUE AHI. Una accion sin ataque
    —«The dragon uses Spellcasting»— no es un fallo: es una accion que no pega. Rellenar
    ese hueco con un `1d6` inventado es lo que hacia que un osobuho pegara 8,5 por turno
    en vez de 28.
    """
    acciones, multi, seccion, actual = [], {}, None, None
    trozos = []
    for linea in cuerpo:
        s = linea.strip()
        if not s:
            continue
        if s in SECCIONES:
            if actual:
                trozos.append((seccion, actual))
            seccion, actual = SECCIONES[s], None
            continue
        if seccion is None:
            continue
        m = NOMBRE_ACCION.match(s)
        # una linea que empieza por «Nombre. » abre una accion; el resto la continua
        if m and not s[0].islower():
            if actual:
                trozos.append((seccion, actual))
            actual = [m.group('nombre').strip(), m.group('resto')]
        elif actual:
            actual.append(s)
    if actual:
        trozos.append((seccion, actual))

    for seccion, partes in trozos:
        nombre, texto = partes[0], _junta(partes[1:])
        a = {'seccion': seccion, 'nombre': nombre, 'texto': texto,
             'ataque': None, 'dano': None, 'salvacion': None}
        ma = ATAQUE.search(texto)
        if ma:
            mal = ALCANCE.search(texto)
            a['ataque'] = {'clase': ma.group('clase'),
                           'bono': int(ma.group('bono').replace(' ', '')),
                           'alcance_pies': mal.group('alcance') if mal else None}
        mi = IMPACTO.search(texto) or FALLO.search(texto)
        if mi:
            a['dano'] = {'media': int(mi.group('media')),
                         'dados': _dados(mi.group('dados')),
                         'tipo': mi.group('dano')}
            # EL SEGUNDO DANO, que se quedaba en el texto: «plus 4 (1d8) Necrotic damage»
            sigue, mas = MAS_DANO.match(texto, mi.end()), []
            while sigue:
                mas.append({'media': int(sigue.group('media')),
                            'dados': _dados(sigue.group('dados')),
                            'tipo': sigue.group('dano')})
                sigue = MAS_DANO.match(texto, sigue.end())
            if mas:
                a['dano']['mas'] = mas
        ms = SALVACION.search(texto)
        if ms:
            a['salvacion'] = {'caracteristica': ms.group('cual'),
                              'cd': int(ms.group('cd'))}
        mm = MULTI.search(texto)
        if mm:
            multi[mm.group('cual').strip()] = CUANTOS[mm.group('cuantos').lower()]
        acciones.append(a)
    for a in acciones:
        if a['nombre'] == 'Multiattack':
            leido = _multiataque(a['texto'], acciones)
            if leido:
                multi = leido
    return acciones, multi


MARCA_CONDICION = re.compile(r'^(?P<n>\w[\w ]*?)\s*\[Condition\]\s*$')
# Una entrada del glosario: sin sangria, corta, sin punto final, y puede llevar su
# etiqueta entre corchetes —`[Condition]`, `[Attitude]`, `[Action]`—. LA ETIQUETA HAY
# QUE ADMITIRLA ENTERA: con solo `[Condition]`, «Incapacitated» se comia las dos
# entradas siguientes y salia con 41 lineas en vez de 9.
ENTRADA_GLOSARIO = re.compile(r'^[A-Z][A-Za-z\u2019 /-]{1,38}(\s*\[[A-Za-z ]+\])?$')
# Un efecto es una linea SANGRADA que empieza por `Etiqueta. `
# LOS DIGITOS HACEN FALTA EN LA ETIQUETA. Sin ellos, `Speed 0.` y
# `D20 Tests Affected.` no casan, y seis condiciones de quince salian con un
# efecto de menos: Exhaustion, Grappled, Paralyzed, Petrified, Restrained y
# Unconscious. Las banderas si salian bien, porque se buscan sobre el texto
# entero, asi que la lista corta no rompia nada y por eso no se veia.
EFECTO = re.compile(
    r'^\s+(?P<etiqueta>[A-Z][A-Za-z0-9\u2019 ]{1,44})\.\s+(?P<resto>.+)$')
# EL PIE LLEVA LA VERSION DETRAS: `System Reference Document 5.2.1`, no solo el
# titulo. Exigiendo la linea exacta, el pie se colaba dentro del texto de la
# condicion partida por el salto de pagina. Lo encontro el control, no yo.
PIE_PAGINA = re.compile(
    r'^\s*(System Reference Document[\d. ]*|\d+)\s*$')

# LO QUE SE BUSCA EN EL TEXTO, LITERAL. Cada bandera es una frase del documento, no una
# regla que yo recuerde. Si la frase no esta, la bandera es falsa: no se rellena el hueco.
FRASES = (
    ('ataques_contra_ventaja', 'Attack rolls against you have Advantage'),
    ('ataques_contra_desventaja', 'Attack rolls against you have Disadvantage'),
    ('mis_ataques_ventaja', 'your attack rolls have Advantage'),
    ('velocidad_cero', 'Your Speed is 0'),
    ('incapacitado', 'You have the Incapacitated'),
    ('critico_a_cinco_pies', 'is a Critical Hit if the attacker is within 5 feet'),
    ('sin_concentracion', 'Your Concentration is broken'),
    ('no_puede_actuar', 'You can\u2019t take any action'),
)

# EL MISMO EFECTO ESCRITO DE DOS FORMAS, Y BUSCANDO UNA SOLA SE ESCAPAN CUATRO.
# «your attack rolls have Disadvantage» sale en Blinded y Restrained. Poisoned, Prone,
# Frightened y Grappled dicen lo mismo del reves: «You have Disadvantage on attack
# rolls». Con una sola forma, cuatro condiciones de quince salian sin penalizacion.
MI_DESVENTAJA = re.compile(
    r'(your attack rolls have Disadvantage'
    r'|You have Disadvantage on (?:ability checks and )?attack rolls'
    r'|You have Disadvantage on attack rolls and ability checks)')
# Y DOS DE ESAS CUATRO LLEVAN UNA CONDICION DENTRO DE LA MISMA FRASE. Frightened solo
# penaliza «while the source of fear is within line of sight», y Grappled solo «against
# any target other than the grappler». Aplanarlas seria inventar una regla mas dura que
# la del documento, asi que la salvedad se guarda y la bandera lisa se queda en falso.
SALVEDAD = re.compile(r'\b(while|unless|against any target other than)\b', re.I)
# «You automatically fail Strength and Dexterity saving throws»
FALLA_SALVACION = re.compile(r'automatically fail ([A-Za-z ]+?) saving throws')
CARACT_INGLES = {'strength': 'fue', 'dexterity': 'des', 'constitution': 'con',
                 'intelligence': 'int', 'wisdom': 'sab', 'charisma': 'car'}


def _pega_guiones(lineas):
    """Junta las lineas de un bloque deshaciendo los cortes de palabra del PDF.

    El PDF parte palabras al final de renglon y deja el guion suelto: `experi -\nence`
    y tambien `num-\nber`. Sin esto, el texto sale con «experi - ence» dentro y las
    frases que busco no casan nunca — un fallo que no da error, solo acierta menos.
    """
    crudo = []
    for s in lineas:
        if PIE_PAGINA.match(s):        # el numero de pagina se cuela dentro del bloque
            continue
        crudo.append(s.rstrip())
    texto = '\n'.join(crudo)
    texto = re.sub(r'(\w)\s*-\s*\n\s*(\w)', r'\1\2', texto)   # palabra cortada
    return re.sub(r'\s+', ' ', texto.replace('\n', ' ')).strip()


# --- los huecos de conjuro -------------------------------------------------------
CABECERA_HUECOS = 'Level 1 2 3 4 5 6 7 8 9'
FILA_HUECOS = re.compile(r'^(?P<nivel>\d{1,2})\s+(?P<resto>[\d\u2014\- ]+)$')


def huecos(t=None):
    """La tabla de huecos de conjuro por nivel de personaje. 20 filas de 9 columnas.

    ES LA TABLA DEL LANZADOR COMPLETO, la que el documento llama «Multiclass
    Spellcaster: Spell Slots per Spell Level». La raya larga significa cero.

    Esta cuenta es justo la que el modelo no sabe llevar —medido: 0 de 3 siguiendo unas
    flechas gastadas—, asi que tiene que estar en el codigo y salir del documento.
    """
    t = t if t is not None else texto()
    lineas = [x.strip() for x in t.split('\n')]
    try:
        i = lineas.index(CABECERA_HUECOS)
    except ValueError:
        return []
    tabla = []
    for j in range(i + 1, len(lineas)):
        m = FILA_HUECOS.match(lineas[j])
        if not m:
            break
        celdas = m.group('resto').split()
        if len(celdas) != 9:
            break
        tabla.append({'nivel': int(m.group('nivel')),
                      'huecos': [0 if c in (MENOS, '-', u'\u2014') else int(c)
                                 for c in celdas]})
        if len(tabla) == 20:
            break
    return tabla


# --- los conjuros -----------------------------------------------------------------
# EL ANCLA ES `Casting Time:`, que sale exactamente una vez por conjuro. Desde ahi se
# lee hacia atras la cabecera y el nombre, y hacia delante el resto de las claves y el
# cuerpo.
CABECERA_CONJURO = re.compile(
    r'^(?:Level (?P<nivel>\d+)\s+(?P<esc1>[A-Z][a-z]+)'
    r'|(?P<esc2>[A-Z][a-z]+)\s+Cantrip)'
    r'\s*\((?P<clases>[^)]*)')
CLAVE_CONJURO = re.compile(r'^(Casting Time|Range|Components|Duration):\s*(.*)$')
# CUANDO UN VALOR SIGUE EN LA LINEA DE ABAJO, Y CUANDO NO. Medido sobre el documento:
#   Casting Time  339 valores ·  9 cortados
#   Range         339 valores ·  0
#   Components    327 valores · 49    <- casi todos por el parentesis del material
#   Duration      347 valores ·  2
# La primera version seguia leyendo hasta la clave siguiente, y como `Duration` es la
# ultima, se comia el cuerpo entero del conjuro: la duracion de Fireball salia como
# «Instantaneous A bright streak flashes from you...». No daba ningun error.
# La regla es que el valor continua SOLO SI esta incompleto: guion de palabra partida,
# conjuncion o preposicion colgando, o parentesis sin cerrar.
COLA_CORTADA = re.compile(
    r'(-|\b(or|and|a|the|to|you|are|when|which|of|in|up|than|for)\b)$')


def _esta_cortado(valor):
    """Si este valor se quedo a medias en el salto de linea."""
    return bool(COLA_CORTADA.search(valor.strip())
                or valor.count('(') != valor.count(')'))
CLAVES_ES = {'Casting Time': 'tiempo', 'Range': 'alcance',
             'Components': 'componentes', 'Duration': 'duracion'}
ESCALADO = re.compile(r'^\s+(Using a Higher-Level Spell Slot|Cantrip Upgrade)\.\s*(.*)$')
SALVACION_CONJURO = re.compile(
    r'(Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma) saving throw')
DADOS_CONJURO = re.compile(r'(\d+d\d+(?:\s*\+\s*\d+)?)\s+(?P<tipo>[A-Z][a-z]+) damage')

# EL PDF ROMPE UN NOMBRE DE 339, Y SOLO UNO. `Acid Splash` sale como `Acid SplASh`
# porque la versalita se convierte mal. Se repara por su nombre, no con una regla
# general: una regla que arregle mayusculas sueltas tocaria nombres que estan bien.
NOMBRES_ROTOS = {'Acid SplASh': 'Acid Splash'}


def conjuros(t=None):
    """Los 339 conjuros del SRD. Devuelve la lista.

    De cada uno salen el nombre, el nivel —0 es truco—, la escuela, las clases que lo
    tienen, las cuatro claves de la ficha, el cuerpo y el parrafo de escalado.

    **LO QUE SE DEDUCE VA MARCADO APARTE.** `dados` y `salvacion` salen de buscar en el
    cuerpo, no de un campo del documento, asi que van con su frase al lado para que se
    pueda comprobar. La concentracion y el ritual SI son datos del documento: uno esta
    en `Duration` y el otro en la cabecera.
    """
    t = t if t is not None else texto()
    t = t.replace(MENOS, '-')
    lineas = t.split('\n')
    anclas = [i for i, l in enumerate(lineas)
              if l.strip().startswith('Casting Time:')]
    cabeceras = {}
    for i in anclas:
        for j in (i - 1, i - 2, i - 3):
            if j >= 0 and CABECERA_CONJURO.match(lineas[j].strip()):
                cabeceras[i] = j
                break

    salida = []
    for k, i in enumerate(anclas):
        cab = cabeceras.get(i)
        if cab is None:
            continue
        m = CABECERA_CONJURO.match(lineas[cab].strip())
        nombre = lineas[cab - 1].strip()
        nombre = NOMBRES_ROTOS.get(nombre, nombre)
        # las clases pueden seguir en la linea de abajo: `(Bard, Druid, Sorcerer,
        # Warlock, \nWizard)`
        clases_txt = m.group('clases')
        if ')' not in lineas[cab]:
            clases_txt += ' ' + lineas[cab + 1].split(')')[0]
        c = {'nombre': nombre,
             'nivel': int(m.group('nivel')) if m.group('nivel') else 0,
             'escuela': m.group('esc1') or m.group('esc2'),
             'ritual': False,        # se lee del tiempo de lanzamiento, ver abajo
             'clases': [x.strip() for x in clases_txt.split(',') if x.strip()],
             'tiempo': None, 'alcance': None, 'componentes': None, 'duracion': None,
             'escalado': None}

        # EL FINAL DEL BLOQUE TIENE DOS CANDIDATOS Y MANDA EL QUE LLEGUE ANTES.
        # El obvio es el conjuro siguiente. El otro es una FICHA DE CRIATURA: entre dos
        # conjuros el documento mete la ficha de lo que se invoca —`Otherworldly Steed`,
        # `Giant Insect`, `Summon Dragon`—, y sin pararse ahi el escalado de Fireball se
        # comia 1.464 caracteres de estadisticas de un caballo celestial. Salia en el
        # ejemplo, no en ningun contador: el texto se lee bien hasta que alguien mira el
        # final.
        siguiente = cabeceras.get(anclas[k + 1]) if k + 1 < len(anclas) else None
        fin = (siguiente - 1) if siguiente else min(len(lineas), i + 90)
        for j in range(i + 1, fin):
            if lineas[j].strip() == ANCLA_CRIATURA:
                fin = max(i + 1, j - 6)     # su nombre y su cabecera van antes
                break

        cuerpo, escalado, en_escalado = [], [], False
        for j in range(i, fin):
            s = lineas[j]
            if PIE_PAGINA.match(s):
                continue
            mk = CLAVE_CONJURO.match(s.strip())
            if mk and c[CLAVES_ES[mk.group(1)]] is None:
                # EL VALOR PUEDE SEGUIR EN LA LINEA DE ABAJO. Nueve de 339 se parten:
                # «Bonus Action, which you take immedi -», «Action (Overgrowth) or».
                # Cortando por la linea, el tiempo de lanzamiento sale a medias y no da
                # ningun error. El valor acaba donde empieza la clave siguiente.
                trozos = [mk.group(2)]
                for j2 in range(j + 1, min(fin, j + 4)):
                    if not _esta_cortado(_pega_guiones(trozos)):
                        break
                    s2 = lineas[j2].strip()
                    if not s2 or CLAVE_CONJURO.match(s2) or PIE_PAGINA.match(s2):
                        break
                    trozos.append(s2)
                c[CLAVES_ES[mk.group(1)]] = _pega_guiones(trozos)
                continue
            me = ESCALADO.match(s.rstrip())
            if me:
                en_escalado = True
                escalado.append(me.group(2))
                continue
            (escalado if en_escalado else cuerpo).append(s)
        c['texto'] = _pega_guiones(cuerpo)
        c['escalado'] = _pega_guiones(escalado) or None

        # EL RITUAL VA EN EL TIEMPO DE LANZAMIENTO: «Action or Ritual», «1 minute or
        # Ritual». Yo lo busque primero en la cabecera y salieron CERO rituales de 339,
        # que es imposible y es lo que lo destapo. En las tablas de la clase se marca
        # con una `R`, y en la ficha del conjuro con esa coletilla.
        c['ritual'] = bool(c['tiempo'] and 'Ritual' in c['tiempo'])

        # LA CONCENTRACION ES UN DATO, NO UNA DEDUCCION: va escrita en `Duration`.
        c['concentracion'] = bool(c['duracion']
                                  and 'Concentration' in c['duracion'])
        # las componentes, separadas: V, S, M y el material entre parentesis
        comp = c['componentes'] or ''
        c['verbal'] = bool(re.search(r'\bV\b', comp))
        c['somatica'] = bool(re.search(r'\bS\b', comp))
        c['material'] = bool(re.search(r'\bM\b', comp))
        mm = re.search(r'\(([^)]*)\)', comp)
        c['material_texto'] = mm.group(1) if mm else None

        # --- lo DEDUCIDO, con su frase al lado
        ms = SALVACION_CONJURO.search(c['texto'])
        c['salvacion'] = {'caracteristica': ms.group(1),
                          'frase': _frase_de(c['texto'], ms.start())} if ms else None
        md = DADOS_CONJURO.search(c['texto'])
        c['dados'] = {'notacion': md.group(1).replace(' ', ''),
                      'tipo': md.group('tipo'),
                      'frase': _frase_de(c['texto'], md.start())} if md else None
        salida.append(c)
    return salida


def _frase_de(texto_entero, pos):
    """La frase que contiene la posicion `pos`. Sirve para ver la salvedad de un efecto.

    Una bandera leida de media frase miente: «You have Disadvantage on attack rolls» es
    absoluto en Poisoned y lleva un «against any target other than the grappler» detras
    en Grappled. La salvedad va en la MISMA frase, asi que se corta por puntos.
    """
    ini = texto_entero.rfind('. ', 0, pos)
    ini = 0 if ini < 0 else ini + 2
    fin = texto_entero.find('. ', pos)
    fin = len(texto_entero) if fin < 0 else fin + 1
    return texto_entero[ini:fin].strip()


def condiciones(t=None):
    """Las 15 condiciones del SRD, con su texto y lo que significan en numeros.

    SON QUINCE, Y LA QUE SE OLVIDA ES «Deafened». El documento las marca con
    `[Condition]` detras del nombre, asi que no hay que reconocerlas: se leen.

    De cada una salen tres cosas: el texto entero, la lista de efectos con su etiqueta,
    y unas banderas. **Las banderas son frases literales del documento**, buscadas tal
    cual. Lo que el documento no diga con esas palabras se queda en falso.
    """
    t = t if t is not None else texto()
    lineas = t.split('\n')
    salida = []
    for i, l in enumerate(lineas):
        s = l.strip()
        if not s.endswith('[Condition]'):
            continue
        m = MARCA_CONDICION.match(s)
        if not m:
            continue
        fin = len(lineas)
        for j in range(i + 2, min(len(lineas), i + 60)):
            x = lineas[j]
            if x and not x.startswith(' ') and ENTRADA_GLOSARIO.match(x.strip()) \
                    and not x.strip().endswith('.'):
                fin = j
                break
        bloque = lineas[i + 1:fin]
        entero = _pega_guiones(bloque)

        # los efectos, cada uno con su etiqueta
        efectos, actual = [], None
        for x in bloque:
            if PIE_PAGINA.match(x):
                continue
            me = EFECTO.match(x.rstrip())
            if me:
                if actual:
                    efectos.append(actual)
                actual = {'etiqueta': me.group('etiqueta').strip(),
                          'lineas': [me.group('resto')]}
            elif actual is not None:
                actual['lineas'].append(x)
        if actual:
            efectos.append(actual)
        efectos = [{'etiqueta': e['etiqueta'], 'texto': _pega_guiones(e['lineas'])}
                   for e in efectos]

        c = {'nombre': m.group('n').strip(), 'texto': entero, 'efectos': efectos}
        for clave, frase in FRASES:
            c[clave] = frase in entero

        # mis ataques con desventaja, en sus dos formas y con su salvedad si la lleva
        c['mis_ataques_desventaja'] = False
        c['mis_ataques_desventaja_si'] = None
        md = MI_DESVENTAJA.search(entero)
        if md:
            frase = _frase_de(entero, md.start())
            if SALVEDAD.search(frase):
                c['mis_ataques_desventaja_si'] = frase
            else:
                c['mis_ataques_desventaja'] = True

        # EL ATAQUE CONTRA PRONE DEPENDE DE LA DISTANCIA, Y AQUI NO HAY DISTANCIA.
        # «An attack roll against you has Advantage if the attacker is within 5 feet of
        # you. Otherwise, that attack roll has Disadvantage.» El mundo es un grafo de
        # habitaciones, asi que esto no se puede evaluar. Se declara en vez de elegir
        # una de las dos por mi cuenta.
        c['contra_mi_depende_distancia'] = (
            'has Advantage if the attacker is within 5 feet' in entero)

        # Exhaustion es la unica con un numero que crece por nivel
        mp = re.search(r'the roll is reduced by (\d+) times your Exhaustion level',
                       entero)
        c['penaliza_d20_por_nivel'] = int(mp.group(1)) if mp else 0
        mv = re.search(r'Speed is reduced by a number of feet equal to (\d+) times',
                       entero)
        c['reduce_velocidad_por_nivel'] = int(mv.group(1)) if mv else 0
        c['acumulable'] = 'This condition is cumulative' in entero

        mf = FALLA_SALVACION.search(entero)
        c['falla_salvaciones'] = []
        if mf:
            for palabra in re.split(r'\s+and\s+|,\s*', mf.group(1)):
                corta = CARACT_INGLES.get(palabra.strip().lower())
                if corta:
                    c['falla_salvaciones'].append(corta)
        salida.append(c)
    return salida


def criaturas(t=None):
    """Las fichas de criatura del SRD. Devuelve (lista, sin_cr).

    EL ANCLA ES LA LINEA `MOD SAVE MOD SAVE MOD SAVE`, que sale una vez por ficha y no
    aparece en ningun otro sitio del documento. Desde ahi se lee hacia atras —velocidad,
    vida, clase de armadura, tipo y nombre— y hacia delante —los seis atributos y el
    valor de desafio—.

    LA SEGUNDA MITAD DE LA DEVOLUCION ES LA QUE HACE HONESTA A LA PRIMERA. `sin_cr` son
    las fichas a las que no se les pudo leer el desafio. Devolverlas calladas daria una
    lista completa con agujeros dentro.
    """
    t = t if t is not None else texto()
    t = t.replace(MENOS, '-')
    lineas = t.split('\n')
    salida, sin_cr = [], []
    for i, linea in enumerate(lineas):
        if linea.strip() != ANCLA_CRIATURA:
            continue
        c = {'velocidad': None, 'ca': None, 'pg': None, 'pg_texto': None,
             'dados_pg': None,
             'tamano': None, 'tamano_texto': None, 'tipo': None,
             'alineamiento': None, 'nombre': None, 'acciones': [], 'multiataque': {},
             'cr': None, 'xp': None, 'competencia': None, 'extras': {}}
        # --- hacia atras
        for j in range(i - 1, max(-1, i - 10), -1):
            s = lineas[j].strip()
            if c['velocidad'] is None and LINEA_VEL.match(s):
                c['velocidad'] = int(LINEA_VEL.match(s).group('vel'))
                continue
            if c['pg'] is None and c['pg_texto'] is None:
                m = LINEA_HP.match(s)
                if m:
                    c['pg'] = int(m.group('pg'))
                    c['dados_pg'] = (m.group('dados') or '').strip() or None
                    continue
                mt = LINEA_HP_TEXTO.match(s)
                if mt:
                    c['pg_texto'] = mt.group('texto').strip()
                    continue
            if c['ca'] is None and LINEA_AC.match(s):
                c['ca'] = int(LINEA_AC.match(s).group('ca'))
                continue
            if c['tamano'] is None and LINEA_TIPO.match(s):
                m = LINEA_TIPO.match(s)
                entero = m.group('tamano').strip()
                c['tamano_texto'] = entero
                c['tamano'] = TAMANOS_CR[entero.split()[0].title()]
                c['tipo'] = m.group('tipo')
                if ',' in s:
                    c['alineamiento'] = s.split(',')[-1].strip()
                # el nombre es la linea de justo antes
                if j > 0:
                    c['nombre'] = lineas[j - 1].strip()
                break
        # --- hacia delante
        atributos = {}
        fin_cabecera = None
        for j in range(i + 1, min(len(lineas), i + 16)):
            s = lineas[j].strip()
            for m in ATRIBUTO.finditer(s):
                atributos[m.group('cual').lower()] = {
                    'valor': int(m.group('valor')),
                    'mod': int(m.group('mod')),
                    'salvacion': int(m.group('salva'))}
            mcr = LINEA_CR.match(s)
            if mcr:
                c['cr'] = _cr_a_numero(mcr.group('cr'))
                c['xp'] = numero(mcr.group('xp')) if mcr.group('xp') else None
                c['competencia'] = int(mcr.group('pb')) if mcr.group('pb') else None
                fin_cabecera = j
                break
            mk = CLAVE_SUELTA.match(s)
            if mk:
                c['extras'][mk.group(1).lower()] = mk.group(2).strip()
        c['atributos'] = atributos

        # --- las acciones, desde el desafio hasta la ficha siguiente
        # EL FINAL DEL BLOQUE SE BUSCA POR DOS CAMINOS y manda el que llegue antes. La
        # cabecera completa de la ficha siguiente es el bueno; 8 de 336 se parten por un
        # salto de pagina y no casan, y para esas manda el ancla siguiente. Sin el
        # segundo, una ficha se comeria las acciones de la de abajo.
        if fin_cabecera is not None:
            tope = len(lineas)
            for j in range(fin_cabecera + 1, len(lineas)):
                if CABECERA_FICHA.match(lineas[j].strip()):
                    tope = j - 1          # la linea de antes es el nombre
                    break
                if lineas[j].strip() == ANCLA_CRIATURA:
                    tope = max(fin_cabecera + 1, j - 6)
                    break
            c['acciones'], c['multiataque'] = _lee_acciones(
                lineas[fin_cabecera + 1:tope])
        if c['nombre'] and c['ca'] is not None and len(atributos) == 6 \
                and (c['pg'] is not None or c['pg_texto']):
            if c['cr'] is None:
                sin_cr.append(c['nombre'])
            salida.append(c)
    return salida, sin_cr

# Dagger 1d4 Piercing Finesse, Light, Thrown (Range 20/60) Nick 1 lb. 2 GP
ARMA = re.compile(
    r'(?P<nombre>[A-Z][A-Za-z, ]*?)\s+'
    r'(?P<dados>\d+d\d+)\s+'
    r'(?P<tipo>Bludgeoning|Piercing|Slashing)\s+'
    r'(?P<props>.*?)\s+'
    r'(?P<dominio>' + '|'.join(DOMINIOS) + r')\s+'
    r'(?P<peso>[\d/]+\s*lb\.|—)\s+'
    r'(?P<precio>[\d,]+)\s+(?P<moneda>GP|SP|CP)')

CATEGORIAS_ARMA = {
    'Simple Melee Weapons': 'simple_cuerpo',
    'Simple Ranged Weapons': 'simple_distancia',
    'Martial Melee Weapons': 'marcial_cuerpo',
    'Martial Ranged Weapons': 'marcial_distancia',
}


def _peso_arma(s):
    """`1 lb.` son 1; `1/4 lb.` son 0,25; `—` son 0."""
    s = s.replace('lb.', '').strip()
    if s == '—' or not s:
        return 0.0
    if '/' in s:
        a, b = s.split('/')
        return round(float(a) / float(b), 3)
    return numero(s)


def armas(t=None):
    """La tabla de armas. Devuelve la lista, con su categoria.

    ESTA TABLA SE PARSEA SOBRE EL TEXTO JUNTO, NO LINEA A LINEA. Las propiedades de un
    arma pueden ocupar dos o tres lineas en el PDF —la ballesta ligera es el caso— y una
    lectura por lineas se dejaria esas filas fuera sin decir nada. El ancla del patron es
    el nombre del dominio, que sale de una lista cerrada de ocho.
    """
    t = t if t is not None else texto()
    i = t.find('Name Damage Properties Mastery Weight Cost')
    if i < 0:
        raise SystemExit('no encuentro la cabecera de la tabla de armas')
    j = t.find('Weapon Properties', i + 10)
    bloque = t[i:j if j > i else i + 6000]
    # se marcan las cabeceras de categoria antes de juntar las lineas
    for cab in CATEGORIAS_ARMA:
        bloque = bloque.replace(cab, '@@%s@@' % cab)
    bloque = ' '.join(bloque.split('\n'))
    salida, categoria = [], None
    for trozo in bloque.split('@@'):
        if trozo.strip() in CATEGORIAS_ARMA:
            categoria = CATEGORIAS_ARMA[trozo.strip()]
            continue
        if categoria is None:
            continue
        for m in ARMA.finditer(trozo):
            props = m.group('props').strip()
            salida.append({
                'nombre': m.group('nombre').strip(),
                'categoria': categoria,
                'dano': m.group('dados'),
                'tipo_dano': m.group('tipo'),
                'propiedades': [] if props in ('', '—') else
                               [p.strip() for p in re.split(r',(?![^()]*\))', props)],
                'dominio': m.group('dominio'),
                'peso_lb': _peso_arma(m.group('peso')),
                'precio': numero(m.group('precio')),
                'moneda': m.group('moneda').lower(),
            })
    return salida


def presupuesto(t=None):
    """La tabla de presupuesto de encuentro por nivel. 20 filas, tres dificultades.

    ESTA REGLA ESTA EN EL SRD LIBRE DE 2024 Y NO EN EL DE 2014. Con ella, montar un
    encuentro es una multiplicacion y una resta: se elige dificultad, se multiplica por
    cuantos personajes hay y se gasta en criaturas sin pasarse.

    EL PDF PARTE UN NUMERO. La fila del nivel 17 sale como `11,70 0`, con un espacio
    dentro. Se repara con una regla estrecha —si una fila da cinco numeros y el ultimo
    es de una sola cifra, se pega al anterior— y el control comprueba que cada columna
    crece con el nivel, que es lo que se rompe si la reparacion pega mal.
    """
    t = t if t is not None else texto()
    i = t.find('Low Moderate High')
    if i < 0:
        raise SystemExit('no encuentro la tabla de presupuesto de encuentro')
    salida = {}
    for linea in t[i:i + 900].split('\n')[1:]:
        piezas = linea.replace(',', '').split()
        if len(piezas) == 5 and len(piezas[4]) == 1:
            piezas = piezas[:3] + [piezas[3] + piezas[4]]
        if len(piezas) != 4 or not all(p.isdigit() for p in piezas):
            if salida:
                break
            continue
        nivel, bajo, medio, alto = (int(p) for p in piezas)
        if not 1 <= nivel <= 20:
            break
        salida[nivel] = {'baja': bajo, 'media': medio, 'alta': alto}
    return salida


def capacidad(t=None):
    """El multiplicador de carga y de arrastre por tamano de criatura."""
    t = t if t is not None else texto()
    i = t.find('Creature Size Carry Drag/Lift/Push')
    if i < 0:
        raise SystemExit('no encuentro la tabla de capacidad de carga')
    salida = {}
    for linea in t[i:i + 400].split('\n')[1:]:
        m = CAPACIDAD.match(linea.strip())
        if m:
            salida[TAMANOS[m.group('tamano')]] = {
                'carga': numero(m.group('carga')),
                'arrastre': numero(m.group('arrastre'))}
        elif salida:
            break
    return salida


# --------------------------------------------------------------------- controles

def prueba_todo():
    b = Banco()
    mira = b.mira

    t = texto()
    mira('el texto del SRD esta en disco', len(t) > 1000000, '%d caracteres' % len(t))

    lista, sin_casar = armaduras(t)
    por_nombre = dict((a['nombre'], a) for a in lista)

    # EL SRD 5.2.1 TRAE 12 ARMADURAS Y UN ESCUDO: 3 ligeras, 5 medias y 4 pesadas son 12.
    # Un 13 escrito de memoria es el error tipico que este control desmiente.
    mira('salen 13 filas (12 armaduras y el escudo)', len(lista) == 13,
         '%d: %r' % (len(lista), [a['nombre'] for a in lista]))
    mira('ninguna linea se queda sin casar', not sin_casar, '%r' % sin_casar)

    # valores que se pueden comprobar abriendo el PDF
    cm = por_nombre.get('Chain Mail', {})
    mira('Chain Mail: CA 16, 55 lb, 75 gp, Fuerza 13',
         cm.get('ca_base') == 16 and cm.get('peso_lb') == 55
         and cm.get('precio') == 75 and cm.get('fuerza_minima') == 13, '%r' % cm)
    mira('Chain Mail no suma Destreza', cm.get('suma_destreza') is False)
    mira('Chain Mail estorba el sigilo', cm.get('estorba_sigilo') is True)

    lc = por_nombre.get('Leather Armor', {})
    mira('Leather: CA 11 + Destreza sin tope',
         lc.get('ca_base') == 11 and lc.get('suma_destreza')
         and lc.get('tope_destreza') is None, '%r' % lc)
    mira('Leather no estorba el sigilo', lc.get('estorba_sigilo') is False)

    bp = por_nombre.get('Breastplate', {})
    mira('Breastplate: CA 14 + Destreza con tope 2',
         bp.get('ca_base') == 14 and bp.get('tope_destreza') == 2, '%r' % bp)

    pl = por_nombre.get('Plate Armor', {})
    mira('Plate: CA 18, 65 lb, 1.500 gp',
         pl.get('ca_base') == 18 and pl.get('peso_lb') == 65
         and pl.get('precio') == 1500, '%r' % pl)

    es = por_nombre.get('Shield', {})
    mira('el escudo da +2 y pesa 6 lb',
         es.get('bono_ca') == 2 and es.get('peso_lb') == 6, '%r' % es)

    mira('hay tres ligeras', len([a for a in lista if a['categoria'] == 'ligera']) == 3)
    mira('hay cinco medias', len([a for a in lista if a['categoria'] == 'media']) == 5)
    mira('hay cuatro pesadas', len([a for a in lista if a['categoria'] == 'pesada']) == 4)

    # CONTROL POSITIVO: el patron sabe rechazar
    mira('control: una fila inventada no casa', arma_fila('Armadura Falsa', 'ligera') is None)
    mira('control: una fila a medias no casa',
         arma_fila('Ring Mail 14 — Disadvantage 40 lb.', 'pesada') is None)

    cap = capacidad(t)
    mira('la capacidad trae los cinco tamanos', len(cap) == 5, '%r' % cap)
    mira('mediano lleva Fuerza x 15',
         cap.get('pequeno_mediano', {}).get('carga') == 15, '%r' % cap.get('pequeno_mediano'))
    mira('mediano arrastra Fuerza x 30',
         cap.get('pequeno_mediano', {}).get('arrastre') == 30)
    mira('diminuto lleva Fuerza x 7,5',
         cap.get('diminuto', {}).get('carga') == 7.5, '%r' % cap.get('diminuto'))
    mira('gargantuesco lleva Fuerza x 120',
         cap.get('gargantuesco', {}).get('carga') == 120)

    # LA SOBRECARGA NO ESTA EN 5.2.1, y conviene que quede escrito con su medida
    mira('«Encumbered» no aparece en el SRD 5.2.1', 'Encumbered' not in t,
         'aparece %d veces' % t.count('Encumbered'))

    # --- armas
    arm = armas(t)
    por_arma = dict((a['nombre'], a) for a in arm)
    reparto = {}
    for a in arm:
        reparto[a['categoria']] = reparto.get(a['categoria'], 0) + 1
    mira('salen 37 armas', len(arm) == 37, '%d' % len(arm))
    mira('el reparto por categoria es 10, 4, 18 y 5',
         reparto == {'simple_cuerpo': 10, 'simple_distancia': 4,
                     'marcial_cuerpo': 18, 'marcial_distancia': 5}, '%r' % reparto)
    da = por_arma.get('Dagger', {})
    mira('la daga: 1d4 perforante, 1 lb, 2 gp',
         da.get('dano') == '1d4' and da.get('tipo_dano') == 'Piercing'
         and da.get('peso_lb') == 1 and da.get('precio') == 2, '%r' % da)
    mira('la daga tiene tres propiedades', len(da.get('propiedades', [])) == 3,
         '%r' % da.get('propiedades'))
    mira('el alcance no parte la propiedad en dos',
         'Thrown (Range 20/60)' in da.get('propiedades', []), '%r' % da.get('propiedades'))
    # LA FILA QUE OCUPA TRES LINEAS EN EL PDF
    bal = por_arma.get('Light Crossbow', {})
    mira('la ballesta ligera sale, y su fila ocupa tres lineas en el PDF',
         bal.get('dano') == '1d8' and bal.get('precio') == 25, '%r' % bal)
    mira('y conserva sus tres propiedades', len(bal.get('propiedades', [])) == 3,
         '%r' % bal.get('propiedades'))
    # los dos pesos raros
    mira('la honda no pesa (el PDF pone una raya)',
         por_arma.get('Sling', {}).get('peso_lb') == 0, '%r' % por_arma.get('Sling'))
    mira('el dardo pesa un cuarto de libra',
         por_arma.get('Dart', {}).get('peso_lb') == 0.25, '%r' % por_arma.get('Dart'))
    mira('todas tienen dados de dano',
         all(re.match(r'^\d+d\d+$', a['dano']) for a in arm))
    mira('todas cuestan algo', all(a['precio'] > 0 for a in arm))
    mira('todas tienen un dominio de la lista',
         all(a['dominio'] in DOMINIOS for a in arm))
    mira('control: una linea inventada no casa como arma',
         not list(ARMA.finditer('Espada Falsa 9d9 Magico Brillante Nick 3 lb. 5 GP')))

    # --- criaturas
    cri, sin_cr = criaturas(t)
    por_cri = dict((c['nombre'], c) for c in cri)
    mira('salen las 336 fichas de criatura', len(cri) == 336, '%d' % len(cri))
    mira('todas tienen los seis atributos',
         all(len(c['atributos']) == 6 for c in cri),
         '%r' % [c['nombre'] for c in cri if len(c['atributos']) != 6][:3])
    mira('todas tienen clase de armadura', all(c['ca'] for c in cri))
    # UNA NO TIENE VIDA NUMERICA, Y ES CORRECTO: el SRD dice que son la mitad de los
    # puntos de quien la invoca. Aqui asegure «todas tienen vida» y el control lo negó.
    sin_numero = [c['nombre'] for c in cri if c['pg'] is None]
    mira('todas menos una traen la vida en numero', len(sin_numero) == 1,
         '%r' % sin_numero)
    mira('y esa una guarda el texto del SRD',
         sin_numero == ['Avatar of Death']
         and por_cri['Avatar of Death']['pg_texto'].startswith('Half the HP'),
         '%r' % (sin_numero and por_cri.get(sin_numero[0], {}).get('pg_texto')))
    mira('los atributos caen entre 1 y 30',
         all(1 <= a['valor'] <= 30 for c in cri for a in c['atributos'].values()))

    gw = por_cri.get('Goblin Warrior', {})
    mira('el goblin guerrero: CA 15, 10 de vida, velocidad 30',
         gw.get('ca') == 15 and gw.get('pg') == 10 and gw.get('velocidad') == 30,
         '%r' % gw)
    mira('su desafio es 1/4 y vale 50 de experiencia',
         gw.get('cr') == 0.25 and gw.get('xp') == 50,
         'cr %r xp %r' % (gw.get('cr'), gw.get('xp')))
    mira('y sus atributos', gw.get('atributos', {}).get('dex', {}).get('valor') == 15)
    mira('el goblin es pequeno y de tipo Fey',
         gw.get('tamano') == 'pequeno' and gw.get('tipo') == 'Fey')

    # LA FICHA QUE EL PDF ESCRIBE CON UN SIGNO DE MENOS
    wd = por_cri.get('Young White Dragon', {})
    mira('el dragon blanco joven entra, aunque al PDF se le caiga un signo',
         len(wd.get('atributos', {})) == 6, '%r' % sorted(wd.get('atributos', {})))
    mira('y su Inteligencia es 6',
         wd.get('atributos', {}).get('int', {}).get('valor') == 6,
         '%r' % wd.get('atributos', {}).get('int'))

    mira('el desafio va de 0 a 30',
         min(c['cr'] for c in cri if c['cr'] is not None) == 0
         and max(c['cr'] for c in cri if c['cr'] is not None) == 30)
    # LAS CINCO SIN DESAFIO SON DE VERDAD SIN DESAFIO, no un fallo del lector
    mira('cinco fichas no traen desafio, y son las de invocacion',
         len(sin_cr) == 5, '%r' % sin_cr)
    mira('y estan nombradas, no escondidas',
         'Animated Object' in sin_cr and 'Avatar of Death' in sin_cr, '%r' % sin_cr)
    mira('control: una criatura inventada no esta', 'Quimera de Cristal' not in por_cri)

    # --- EL TAMANO PUEDE LLEVAR UN «or» DENTRO
    # 37 de 336 salian con `tipo = "or"` porque el tamano se leia de una sola palabra.
    mira('ninguna criatura tiene «or» por tipo',
         not [c['nombre'] for c in cri if c['tipo'] == 'or'],
         '%r' % [c['nombre'] for c in cri if c['tipo'] == 'or'][:4])
    mira('el tipo siempre empieza por mayuscula y es una palabra',
         all(c['tipo'] and c['tipo'][0].isupper() and ' ' not in c['tipo'] for c in cri))
    dobles = [c for c in cri if c['tamano_texto'] and ' or ' in c['tamano_texto']]
    mira('y los tamanos dobles se guardan enteros', len(dobles) >= 20,
         '%d: %r' % (len(dobles), [c['tamano_texto'] for c in dobles[:2]]))
    mira('con el primer tamano como el que manda para la carga',
         all(c['tamano'] in TAMANOS_CR.values() for c in cri))

    # --- LAS ACCIONES, QUE ERAN EL AGUJERO GRANDE
    # Sin ellas, `partida.enemigo()` inventaba `1d6` para todo el mundo: un osobuho
    # pegaba 8,5 por turno en vez de los 28 que dice su ficha.
    con_acc = [c for c in cri if c['acciones']]
    mira('casi todas las fichas traen acciones', len(con_acc) >= 330,
         '%d de %d' % (len(con_acc), len(cri)))
    ow = por_cri.get('Owlbear', {})
    mira('el osobuho hace dos ataques de Rend', ow.get('multiataque') == {'Rend': 2},
         '%r' % ow.get('multiataque'))
    # LOS QUE ANTES NO SE LEIAN, fijos aqui: 43 multiataques en blanco, los
    # dragones con un Rend en vez de tres, y el segundo dano de 122 ataques perdido.
    por = dict((c['nombre'], c) for c in cri)
    for quien, toca in (('Knight', {'Greatsword': 2, 'Heavy Crossbow': 2}),
                        ('Wight', {'Necrotic Sword': 2, 'Necrotic Bow': 2}),
                        ('Adult Black Dragon', {'Rend': 3}),
                        ('Unicorn', {'Hooves': 1, 'Radiant Horn': 1}),
                        ('Tarrasque', {'Bite': 1, 'Claw': 3, 'Tail': 3})):
        mira('%s: multiataque' % quien, por[quien]['multiataque'] == toca,
             '%r' % por[quien]['multiataque'])
    sin = [c['nombre'] for c in cri if not c['multiataque']
           and any(a['nombre'] == 'Multiattack' for a in c['acciones'])]
    mira('quedan doce sin leer, los que el documento parte o deja a otra cuenta',
         len(sin) <= 12, '%d: %r' % (len(sin), sin))
    espada = [a for a in por['Wight']['acciones'] if a['nombre'] == 'Necrotic Sword'][0]
    mira('la espada del tumulario lleva su dano necrotico',
         espada['dano'].get('mas') == [{'media': 4, 'dados': '1d8', 'tipo': 'Necrotic'}],
         '%r' % espada['dano'])
    mira('control: una palabra con guion suyo no se pega',
         _sin_cortes('two- or three-sided Ne- crotic') == 'two- or three-sided Necrotic',
         _sin_cortes('two- or three-sided Ne- crotic'))
    rend = [a for a in ow.get('acciones', []) if a['nombre'] == 'Rend']
    mira('y su Rend es +7 de ataque a 5 pies',
         rend and rend[0]['ataque'] == {'clase': 'Melee', 'bono': 7,
                                        'alcance_pies': '5'},
         '%r' % (rend and rend[0]['ataque']))
    mira('y pega 2d8+5 de dano cortante',
         rend and rend[0]['dano'] == {'media': 14, 'dados': '2d8+5',
                                      'tipo': 'Slashing'},
         '%r' % (rend and rend[0]['dano']))
    mira('o sea 28 por turno, que es lo que dice el SRD',
         rend and rend[0]['dano']['media'] * ow['multiataque']['Rend'] == 28)

    # UNA ACCION SIN ATAQUE SE QUEDA SIN DANO, Y ESO ES LO CORRECTO. Un Multiattack no
    # pega: dice cuantas veces se pega. Rellenarlo con un dado inventado es el fallo.
    mult = [a for a in ow.get('acciones', []) if a['nombre'] == 'Multiattack']
    mira('control: Multiattack no tiene ataque ni dano propios',
         mult and mult[0]['ataque'] is None and mult[0]['dano'] is None,
         '%r' % (mult and mult[0]))
    mira('control: ninguna accion trae dano sin decir de que tipo',
         all(a['dano']['tipo'] for c in cri for a in c['acciones'] if a['dano']))
    mira('control: ningun bono de ataque pasa de +20',
         all(abs(a['ataque']['bono']) <= 20 for c in cri for a in c['acciones']
             if a['ataque']),
         '%r' % [(c['nombre'], a['nombre'], a['ataque']['bono']) for c in cri
                 for a in c['acciones'] if a['ataque']
                 and abs(a['ataque']['bono']) > 20][:3])
    con_salva = [a for c in cri for a in c['acciones'] if a['salvacion']]
    mira('hay acciones que piden salvacion en vez de tirar al ataque',
         len(con_salva) >= 50, '%d' % len(con_salva))
    mira('y su dificultad cae entre 8 y 30',
         all(8 <= a['salvacion']['cd'] <= 30 for a in con_salva))
    mira('las secciones son solo las cinco del SRD',
         set(a['seccion'] for c in cri for a in c['acciones'])
         <= set(SECCIONES.values()),
         '%r' % sorted(set(a['seccion'] for c in cri for a in c['acciones'])))

    # --- LAS 15 CONDICIONES
    cond = condiciones(t)
    por_cond = dict((c['nombre'], c) for c in cond)
    # SON QUINCE Y NO CATORCE. La que se olvida es Deafened, y no hace falta acordarse:
    # el documento las marca con `[Condition]` detras del nombre.
    mira('salen las 15 condiciones', len(cond) == 15, '%d' % len(cond))
    mira('y estan las quince por su nombre',
         sorted(por_cond) == ['Blinded', 'Charmed', 'Deafened', 'Exhaustion',
                              'Frightened', 'Grappled', 'Incapacitated', 'Invisible',
                              'Paralyzed', 'Petrified', 'Poisoned', 'Prone',
                              'Restrained', 'Stunned', 'Unconscious'],
         '%r' % sorted(por_cond))
    mira('incluida Deafened, que es la que se olvida', 'Deafened' in por_cond)
    mira('todas traen texto', all(len(c['texto']) > 40 for c in cond))
    mira('y todas traen al menos un efecto con etiqueta',
         all(c['efectos'] for c in cond),
         '%r' % [c['nombre'] for c in cond if not c['efectos']])

    # EL PDF PARTE PALABRAS Y DEJA EL GUION SUELTO. Si no se pegan, el texto lleva
    # «experi - ence» dentro y ninguna de las frases que busco casa nunca.
    mira('las palabras partidas por el PDF quedan pegadas',
         all(' - ' not in c['texto'] for c in cond),
         '%r' % [c['nombre'] for c in cond if ' - ' in c['texto']][:3])
    mira('y el numero de pagina no se cuela en el texto',
         all('System Reference Document' not in c['texto'] for c in cond))

    # LAS ETIQUETAS CON NUMERO DENTRO. Sin digitos en el patron, `Speed 0` y
    # `D20 Tests Affected` se perdian y seis condiciones salian con un efecto de menos.
    mira('Paralyzed trae sus cinco efectos, con Speed 0 dentro',
         [e['etiqueta'] for e in por_cond['Paralyzed']['efectos']]
         == ['Incapacitated', 'Speed 0', 'Saving Throws Affected', 'Attacks Affected',
             'Automatic Critical Hits'],
         '%r' % [e['etiqueta'] for e in por_cond['Paralyzed']['efectos']])
    mira('y Exhaustion los suyos, con D20 Tests Affected',
         'D20 Tests Affected'
         in [e['etiqueta'] for e in por_cond['Exhaustion']['efectos']],
         '%r' % [e['etiqueta'] for e in por_cond['Exhaustion']['efectos']])

    # LOS NUMEROS DE CADA UNA, LEIDOS DEL DOCUMENTO
    mira('Blinded: ventaja contra ti y desventaja para ti',
         por_cond['Blinded']['ataques_contra_ventaja']
         and por_cond['Blinded']['mis_ataques_desventaja'])
    mira('Invisible es justo lo contrario',
         por_cond['Invisible']['ataques_contra_desventaja']
         and por_cond['Invisible']['mis_ataques_ventaja'])
    mira('Paralyzed falla las salvaciones de Fuerza y Destreza',
         por_cond['Paralyzed']['falla_salvaciones'] == ['fue', 'des'],
         '%r' % por_cond['Paralyzed']['falla_salvaciones'])
    mira('y da critico automatico a cinco pies',
         por_cond['Paralyzed']['critico_a_cinco_pies'])
    mira('cinco condiciones dejan la velocidad a cero',
         sorted(c['nombre'] for c in cond if c['velocidad_cero'])
         == ['Grappled', 'Paralyzed', 'Petrified', 'Restrained', 'Unconscious'],
         '%r' % sorted(c['nombre'] for c in cond if c['velocidad_cero']))
    mira('Exhaustion quita 2 al d20 y 5 pies por nivel',
         por_cond['Exhaustion']['penaliza_d20_por_nivel'] == 2
         and por_cond['Exhaustion']['reduce_velocidad_por_nivel'] == 5,
         '%r' % por_cond['Exhaustion'])
    mira('y es la unica acumulable',
         [c['nombre'] for c in cond if c['acumulable']] == ['Exhaustion'],
         '%r' % [c['nombre'] for c in cond if c['acumulable']])

    # EL MISMO EFECTO ESCRITO DE DOS FORMAS
    mira('Poisoned penaliza mis ataques, aunque lo diga del reves',
         por_cond['Poisoned']['mis_ataques_desventaja'])
    mira('y Prone tambien', por_cond['Prone']['mis_ataques_desventaja'])
    # LAS DOS CONDICIONALES NO SE APLANAN. Aplicarlas siempre seria inventar una regla
    # mas dura que la del SRD.
    mira('Frightened solo penaliza si ve la fuente, y se guarda la salvedad',
         not por_cond['Frightened']['mis_ataques_desventaja']
         and 'within line of sight'
         in (por_cond['Frightened']['mis_ataques_desventaja_si'] or ''),
         '%r' % por_cond['Frightened']['mis_ataques_desventaja_si'])
    mira('Grappled solo contra quien no le agarra',
         not por_cond['Grappled']['mis_ataques_desventaja']
         and 'other than the grappler'
         in (por_cond['Grappled']['mis_ataques_desventaja_si'] or ''),
         '%r' % por_cond['Grappled']['mis_ataques_desventaja_si'])

    # LO QUE NO SE PUEDE EVALUAR SE DECLARA, NO SE ELIGE
    mira('Prone depende de la distancia, y se dice',
         por_cond['Prone']['contra_mi_depende_distancia'])
    mira('control: y es la unica que depende de la distancia',
         [c['nombre'] for c in cond if c['contra_mi_depende_distancia']] == ['Prone'],
         '%r' % [c['nombre'] for c in cond if c['contra_mi_depende_distancia']])
    mira('control: Charmed y Deafened no tocan los ataques',
         not any((por_cond[n]['ataques_contra_ventaja']
                  or por_cond[n]['mis_ataques_desventaja'])
                 for n in ('Charmed', 'Deafened')))

    # --- LOS 339 CONJUROS
    conj = conjuros(t)
    por_conj = dict((c['nombre'], c) for c in conj)
    mira('salen los 339 conjuros', len(conj) == 339, '%d' % len(conj))
    mira('y ninguno se repite', len(por_conj) == 339, '%d' % len(por_conj))
    mira('27 son trucos', sum(1 for c in conj if c['nivel'] == 0) == 27,
         '%d' % sum(1 for c in conj if c['nivel'] == 0))
    mira('y los niveles van de 0 a 9',
         sorted(set(c['nivel'] for c in conj)) == list(range(10)),
         '%r' % sorted(set(c['nivel'] for c in conj)))
    mira('las ocho escuelas y nada mas',
         sorted(set(c['escuela'] for c in conj))
         == ['Abjuration', 'Conjuration', 'Divination', 'Enchantment', 'Evocation',
             'Illusion', 'Necromancy', 'Transmutation'],
         '%r' % sorted(set(c['escuela'] for c in conj)))
    mira('todos traen las cuatro claves de la ficha',
         all(c['tiempo'] and c['alcance'] and c['duracion'] for c in conj),
         '%r' % [c['nombre'] for c in conj
                 if not (c['tiempo'] and c['alcance'] and c['duracion'])][:3])
    # EL UMBRAL DE 40 CARACTERES ME LO INVENTE, Y EL CONTROL MARCO UN CONJURO BUENO.
    # `False Life` dice entero: «You gain 2d4 + 4 Temporary Hit Points.», 38 caracteres.
    # Lo que se afirma es que ninguno se queda VACIO, y el mas corto se enseña al lado
    # para que el numero se vea en vez de quedar escondido en un umbral.
    corto = min(conj, key=lambda c: len(c['texto']))
    mira('ningun conjuro se queda sin cuerpo',
         all(c['texto'].strip() for c in conj),
         '%r' % [c['nombre'] for c in conj if not c['texto'].strip()][:3])
    mira('y el mas corto sigue siendo una frase entera',
         len(corto['texto']) >= 20 and corto['texto'].endswith('.'),
         '%s: %r' % (corto['nombre'], corto['texto']))
    mira('todos tienen al menos una clase que los lanza',
         all(c['clases'] for c in conj),
         '%r' % [c['nombre'] for c in conj if not c['clases']][:3])

    # NINGUN VALOR SE QUEDA A MEDIAS, Y ESTE ES EL CONTROL QUE ENCONTRO EL FALLO.
    # Mi primera version leia hasta la clave siguiente; como `Duration` es la ultima, se
    # comia el cuerpo entero: la duracion de Fireball salia «Instantaneous A bright
    # streak flashes from you...». No daba error ninguno.
    cortados = [(c['nombre'], k) for c in conj
                for k in ('tiempo', 'alcance', 'componentes', 'duracion')
                if c[k] and _esta_cortado(c[k])]
    mira('ningun valor de la ficha se queda cortado', not cortados,
         '%d: %r' % (len(cortados), cortados[:3]))
    mira('y ninguna duracion se come el cuerpo del conjuro',
         all(len(c['duracion']) < 80 for c in conj),
         '%r' % [(c['nombre'], c['duracion'][:40]) for c in conj
                 if len(c['duracion']) >= 80][:2])

    # EL RITUAL VA EN EL TIEMPO, NO EN LA CABECERA. Buscandolo en la cabecera salieron
    # CERO de 339, que es imposible; ese cero es lo que lo destapo.
    mira('29 conjuros se pueden lanzar como ritual',
         sum(1 for c in conj if c['ritual']) == 29,
         '%d' % sum(1 for c in conj if c['ritual']))
    mira('y todos los rituales lo dicen en su tiempo de lanzamiento',
         all('Ritual' in c['tiempo'] for c in conj if c['ritual']))
    mira('133 piden concentracion',
         sum(1 for c in conj if c['concentracion']) == 133,
         '%d' % sum(1 for c in conj if c['concentracion']))
    mira('y la concentracion sale de la duracion, no de una suposicion',
         all('Concentration' in c['duracion'] for c in conj if c['concentracion']))

    # EL UNICO NOMBRE QUE EL PDF ROMPE, DE 339
    mira('el nombre que el PDF rompe se repara', 'Acid Splash' in por_conj,
         '%r' % [n for n in por_conj if 'plAS' in n or 'SplASh' in n])
    mira('control: y no queda ningun nombre con versalita rota',
         not [n for n in por_conj if re.search(r'[a-z][A-Z]{2}', n)],
         '%r' % [n for n in por_conj if re.search(r'[a-z][A-Z]{2}', n)][:3])

    fb = por_conj.get('Fireball', {})
    mira('Fireball es de nivel 3 y de Evocacion',
         fb.get('nivel') == 3 and fb.get('escuela') == 'Evocation', '%r' % fb.get('nivel'))
    mira('a 150 pies y con componente material',
         fb.get('alcance') == '150 feet' and fb.get('material'),
         '%r' % fb.get('alcance'))
    mira('su material es el guano de murcielago y el azufre',
         fb.get('material_texto') == 'a ball of bat guano and sulfur',
         '%r' % fb.get('material_texto'))
    mira('pega 8d6 de fuego',
         fb.get('dados', {}) and fb['dados']['notacion'] == '8d6'
         and fb['dados']['tipo'] == 'Fire', '%r' % fb.get('dados'))
    mira('y pide salvacion de Destreza',
         fb.get('salvacion', {}) and fb['salvacion']['caracteristica'] == 'Dexterity',
         '%r' % fb.get('salvacion'))
    mira('y sube 1d6 por nivel de espacio',
         '1d6' in (fb.get('escalado') or ''), '%r' % fb.get('escalado'))

    dm = por_conj.get('Detect Magic', {})
    mira('Detect Magic es ritual y pide concentracion',
         dm.get('ritual') and dm.get('concentracion'), '%r' % dm.get('tiempo'))
    mira('y lo lanzan las ocho clases', len(dm.get('clases', [])) == 8,
         '%r' % dm.get('clases'))

    # LO DEDUCIDO VA CON SU FRASE AL LADO, para poder comprobarlo contra el documento
    # LA NOTACION SE GUARDA SIN ESPACIOS Y EL DOCUMENTO LOS PONE: `7d8 + 30`. Comparar
    # una contra la otra tal cual marcaba en rojo a Disintegrate, Finger of Death y
    # Magic Missile, que estan bien. El fallo era del control, no del dato.
    def _sin_espacios(s):
        return re.sub(r'\s+', '', s or '')
    fuera = [c['nombre'] for c in conj if c['dados']
             and _sin_espacios(c['dados']['notacion'])
             not in _sin_espacios(c['dados']['frase'])]
    mira('los dados deducidos traen la frase de donde salen', not fuera,
         '%d: %r' % (len(fuera), fuera[:3]))
    mira('y las salvaciones tambien',
         all(c['salvacion']['caracteristica'] in c['salvacion']['frase']
             for c in conj if c['salvacion']))
    # NINGUN CONJURO SE COME LA FICHA DE LA CRIATURA QUE INVOCA.
    # Entre dos conjuros el documento mete la ficha de lo invocado. Sin parar ahi, el
    # escalado de Fireball arrastraba 1.464 caracteres del `Otherworldly Steed`: AC, HP,
    # atributos y acciones de un caballo celestial metidos en una bola de fuego. Ningun
    # contador lo vio; salio al mirar la salida del ejemplo.
    # EL MARCADOR ES `MOD SAVE`, QUE NO SALE EN PROSA. Mi primer filtro miraba tambien
    # «Passive Perception» y marcaba a `Enthrall`, que la nombra con todo el derecho.
    sucios = [c['nombre'] for c in conj
              if ANCLA_CRIATURA in (c['escalado'] or '') + c['texto']]
    mira('ningun conjuro arrastra una ficha de criatura', not sucios,
         '%d: %r' % (len(sucios), sucios[:3]))
    mas_largo = max(conj, key=lambda c: len(c['escalado'] or ''))
    mira('y el escalado mas largo sigue siendo un parrafo',
         len(mas_largo['escalado'] or '') < 500,
         '%s: %d' % (mas_largo['nombre'], len(mas_largo['escalado'] or '')))
    fbe = por_conj['Fireball']['escalado']
    mira('el de Fireball es una sola frase',
         fbe == 'The damage increases by 1d6 for each spell slot level above 3.',
         '%r' % fbe)

    mira('control: un conjuro inventado no esta', 'Magic Missile Supreme' not in por_conj)
    mira('control: y uno que si existe, si', 'Magic Missile' in por_conj)

    # --- LOS HUECOS DE CONJURO
    hue = huecos(t)
    por_nivel = dict((h['nivel'], h['huecos']) for h in hue)
    mira('la tabla de huecos trae los 20 niveles', len(hue) == 20, '%d' % len(hue))
    mira('y cada fila tiene nueve columnas',
         all(len(h['huecos']) == 9 for h in hue))
    mira('a nivel 1 hay dos huecos de nivel 1 y nada mas',
         por_nivel.get(1) == [2, 0, 0, 0, 0, 0, 0, 0, 0], '%r' % por_nivel.get(1))
    mira('a nivel 5, cuatro de uno, tres de dos y dos de tres',
         por_nivel.get(5) == [4, 3, 2, 0, 0, 0, 0, 0, 0], '%r' % por_nivel.get(5))
    mira('a nivel 20, la fila entera del SRD',
         por_nivel.get(20) == [4, 3, 3, 3, 3, 2, 2, 1, 1], '%r' % por_nivel.get(20))
    # LA RAYA LARGA DEL PDF ES UN CERO, NO UN FALLO DE LECTURA. Si se colara como texto,
    # la tabla saldria con menos columnas y el recuento de arriba lo veria.
    mira('la raya larga se lee como cero',
         por_nivel.get(1)[1] == 0 and por_nivel.get(3)[2] == 0)
    # NINGUNA COLUMNA BAJA AL SUBIR DE NIVEL. Es lo que se rompe si una fila se pega mal.
    baja = [(n, k) for k in range(9) for n in range(2, 21)
            if por_nivel[n][k] < por_nivel[n - 1][k]]
    mira('ninguna columna baja al subir de nivel', not baja, '%r' % baja[:3])
    mira('control: nadie tiene huecos de nivel 9 antes del 17',
         all(por_nivel[n][8] == 0 for n in range(1, 17)))
    mira('control: y a partir del 17 si', por_nivel[17][8] == 1)

    # --- presupuesto de encuentro
    pre = presupuesto(t)
    mira('el presupuesto trae los 20 niveles', len(pre) == 20, '%r' % sorted(pre))
    mira('van del 1 al 20', sorted(pre) == list(range(1, 21)))
    mira('nivel 1 es 50/75/100', pre.get(1) == {'baja': 50, 'media': 75, 'alta': 100},
         '%r' % pre.get(1))
    mira('nivel 5 es 500/750/1100',
         pre.get(5) == {'baja': 500, 'media': 750, 'alta': 1100}, '%r' % pre.get(5))
    mira('nivel 20 es 6400/13200/22000',
         pre.get(20) == {'baja': 6400, 'media': 13200, 'alta': 22000}, '%r' % pre.get(20))
    # EL NUMERO QUE EL PDF PARTE: nivel 17, dificultad alta
    mira('el numero partido del nivel 17 se recompone a 11.700',
         pre.get(17, {}).get('alta') == 11700, '%r' % pre.get(17))
    # y el control que vigila la reparacion: cada columna crece con el nivel
    crece = all(pre[n][d] < pre[n + 1][d]
                for n in range(1, 20) for d in ('baja', 'media', 'alta'))
    mira('cada columna crece con el nivel', crece)
    mira('alta > media > baja en todas las filas',
         all(f['alta'] > f['media'] > f['baja'] for f in pre.values()))

    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba` y `--srd RUTA`."""
    global SRD
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--srd' in argv:
        i = argv.index('--srd')
        if i + 1 >= len(argv):
            raise SystemExit('falta la ruta del texto despues de --srd')
        SRD, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    t = texto()
    lista, sin_casar = armaduras(t)
    if sin_casar:
        print('AVISO: %d lineas de la tabla no casaron: %r' % (len(sin_casar), sin_casar))
    cap = capacidad(t)
    pre = presupuesto(t)
    arm = armas(t)
    cri, sin_cr = criaturas(t)
    cond = condiciones(t)
    conj = conjuros(t)
    hue = huecos(t)
    if sin_cr:
        print('aviso: %d fichas sin valor de desafio: %s'
              % (len(sin_cr), ', '.join(sin_cr)))
    for nombre, dato in (('armaduras', lista), ('armas', arm),
                         ('criaturas', cri), ('condiciones', cond),
                         ('conjuros', conj),
                         ('huecos', hue),
                         ('capacidad', cap), ('presupuesto', pre)):
        ruta = os.path.join(DESTINO, nombre + '.json')
        io.open(ruta, 'w', encoding='utf-8', newline='\n').write(
            json.dumps(dato, ensure_ascii=False, indent=1))
        print('escrito %s' % ruta)
    print('%d armaduras y %d tamanos' % (len(lista), len(cap)))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
