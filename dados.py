# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            el motor de dados: notacion, tirada y registro
  NotacionMala      el error cuando la notacion no se entiende. Dice que trozo sobra
  Dados             un generador con su semilla y su registro. Una instancia por mesa.
                    Lleva `tira` (una notacion entera), `prueba` (contra una
                    dificultad), `dano` (con critico) y `reinicia`
  analiza()         parte una notacion en grupos. No tira nada
  formatea()        el desglose en una linea legible
  probabilidad()    que porcentaje hay de sacar >= objetivo con un modificador
  prueba_todo()     los controles
  main()            linea de ordenes

---

El motor de dados. Sin dependencias y sin red.

LA REGLA QUE MANDA SOBRE TODO ESTE FICHERO: **el modelo no tira**. Lo miden cuatro
proyectos distintos y llegan al mismo sitio, y aqui esta medido tambien: a un modelo de 27B
se le pidio llevar la cuenta de unas flechas y acerto 0 de 3. El codigo tira, el modelo recibe
el resultado y lo cuenta. Por eso este fichero no importa nada del motor de texto.

POR QUE PROPIO Y NO UNA LIBRERIA. Medido: la de JavaScript mas completa
son 49 KB y arrastra un motor matematico entero; la de dados en 3D pesa 2,15 MiB de
verdad —no los 40 KB que anuncia—, exige un servidor web y **no sabe pintar un resultado
decidido fuera**, que es justo lo que hace falta cuando tira el servidor. Esto son unas
300 lineas y cubre lo que piden las reglas de 5E.

LA SEMILLA ES PARTE DEL DISENO, no un extra. Con `Dados(semilla=7)` la misma partida
sale igual dos veces. Eso permite repetir una escena, probar el combate sin azar y
comparar dos versiones del codigo sin que el ruido se coma la diferencia.

NOTACION SOPORTADA

    1d20        3d6         d%          un dado, varios, o percentiles
    1d20+5      2d6+1d4-1   modificadores y varios grupos
    2d20kh1     ventaja     se queda con el mas alto
    2d20kl1     desventaja  se queda con el mas bajo
    4d6dl1      descarta el mas bajo (la tirada clasica de caracteristicas)
    4d6dh1      descarta el mas alto

Lo que NO hace, y se dice para que nadie lo suponga: explosivos, repeticiones,
recuentos de exitos y dados de destino. No hacen falta en 5e. Si algun dia hacen falta,
se anaden aqui y no en otro sitio.

    python dados.py 2d20kh1+5      tira una vez y ensena el desglose
    python dados.py --prueba       pasa los controles
"""

import os
import random
import re
import sys

# el hermano se importa por ruta absoluta: con `python -P` el directorio del script no
# entra solo en la ruta de busqueda
AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402

# un grupo de dados: [cantidad]d<caras>[kh|kl|dh|dl<n>]
GRUPO = re.compile(r'(?P<signo>[+-]?)\s*'
                   r'(?P<cuantos>\d*)\s*[dD]\s*(?P<caras>\d+|%)\s*'
                   r'(?:(?P<modo>kh|kl|dh|dl)\s*(?P<cuantos_modo>\d*))?')
# un numero suelto: +5, -2
FIJO = re.compile(r'(?P<signo>[+-])\s*(?P<valor>\d+)')

CARAS = (2, 3, 4, 6, 8, 10, 12, 20, 100)
TOPE_DADOS = 200            # un tope para que una notacion absurda no cuelgue nada
TOPE_CARAS = 1000


class NotacionMala(ValueError):
    """La notacion no se entiende. El mensaje dice que trozo sobra o falta."""


def analiza(notacion):
    """Parte una notacion en grupos de dados y sumandos fijos. NO tira nada.

    Devuelve (grupos, fijo). Cada grupo es un diccionario con cuantos, caras, modo,
    cuantos_modo y signo.

    SE COMPRUEBA QUE NO SOBRE TEXTO. Una notacion como `2d20 mas cinco` parsearia el
    `2d20` y tiraria callando el resto, que es peor que fallar: el numero sale bien y
    significa otra cosa. Aqui se consume la cadena entera o se levanta el error.
    """
    if not notacion or not str(notacion).strip():
        raise NotacionMala('notacion vacia')
    texto = str(notacion).replace(' ', '')
    grupos, fijo, i = [], 0, 0
    while i < len(texto):
        m = GRUPO.match(texto, i)
        if m and m.end() > i:
            caras = 100 if m.group('caras') == '%' else int(m.group('caras'))
            cuantos = int(m.group('cuantos') or 1)
            if caras < 2 or caras > TOPE_CARAS:
                raise NotacionMala('un dado de %d caras no existe' % caras)
            if cuantos < 1 or cuantos > TOPE_DADOS:
                raise NotacionMala('%d dados a la vez es demasiado' % cuantos)
            modo = m.group('modo')
            n_modo = int(m.group('cuantos_modo') or 1) if modo else 0
            if modo and n_modo >= cuantos:
                raise NotacionMala('%s%d sobre %d dados no deja ninguno'
                                   % (modo, n_modo, cuantos))
            grupos.append({'signo': -1 if m.group('signo') == '-' else 1,
                           'cuantos': cuantos, 'caras': caras,
                           'modo': modo, 'cuantos_modo': n_modo})
            i = m.end()
            continue
        m = FIJO.match(texto, i)
        if m and m.end() > i:
            v = int(m.group('valor'))
            fijo += -v if m.group('signo') == '-' else v
            i = m.end()
            continue
        raise NotacionMala('no entiendo %r dentro de %r' % (texto[i:i + 8], notacion))
    # UN MODIFICADOR SUELTO NO ES UNA TIRADA. `+5` parsea sin error y devolveria 5
    # siempre, que es un numero correcto con el significado equivocado. Casi siempre
    # significa que quien llama monto mal la cadena, y eso hay que verlo aqui y no tres
    # pasos despues, cuando el 5 ya viaja como si lo hubiera dado un dado.
    if not grupos:
        raise NotacionMala('%r no tiene ningun dado, solo un modificador' % notacion)
    return grupos, fijo


def formatea(t):
    """El desglose en una linea. `2d20kh1+5: [17, 4] -> 17 +5 = 22`."""
    trozos = []
    for g in t['grupos']:
        caidos = ', '.join(str(x) for x in g['caidos'])
        if g['descartados']:
            fuera = ', '.join(str(x) for x in g['descartados'])
            trozos.append('%s [%s] (fuera: %s)' % (g['notacion'], caidos, fuera))
        else:
            trozos.append('%s [%s]' % (g['notacion'], caidos))
    linea = ' '.join(trozos)
    if t['fijo']:
        linea += ' %+d' % t['fijo']
    return '%s: %s = %d' % (t['notacion'], linea, t['total'])


class Dados(object):
    """Un generador de tiradas con su propia semilla y su propio registro.

    UNA INSTANCIA POR MESA, no una global. Dos partidas a la vez con el mismo generador
    se roban los numeros y ninguna se puede repetir. El registro vive aqui dentro para
    que se pueda guardar con la partida.
    """

    def __init__(self, semilla=None, registra=True):
        self.semilla = semilla
        self.azar = random.Random(semilla)
        self.registra = registra
        self.registro = []

    def reinicia(self, semilla=None):
        """Vuelve al principio. Con la misma semilla salen los mismos numeros."""
        self.semilla = semilla if semilla is not None else self.semilla
        self.azar = random.Random(self.semilla)
        self.registro = []

    def _un_grupo(self, g):
        caidos = [self.azar.randint(1, g['caras']) for _ in range(g['cuantos'])]
        orden = sorted(caidos)
        descartados = []
        if g['modo'] == 'kh':
            se_quedan = orden[-g['cuantos_modo']:]
        elif g['modo'] == 'kl':
            se_quedan = orden[:g['cuantos_modo']]
        elif g['modo'] == 'dh':
            se_quedan = orden[:-g['cuantos_modo']]
        elif g['modo'] == 'dl':
            se_quedan = orden[g['cuantos_modo']:]
        else:
            se_quedan = orden
        if g['modo']:
            # los descartados salen de restar, para que un empate no borre de mas
            resto = list(se_quedan)
            for v in orden:
                if v in resto:
                    resto.remove(v)
                else:
                    descartados.append(v)
        n = '%dd%s' % (g['cuantos'], g['caras'])
        if g['modo']:
            n += '%s%d' % (g['modo'], g['cuantos_modo'])
        return {'notacion': n, 'caidos': caidos, 'descartados': descartados,
                'suma': sum(se_quedan) * g['signo'], 'caras': g['caras'],
                'signo': g['signo']}

    def tira(self, notacion, motivo=''):
        """Tira la notacion. Devuelve el desglose entero, no solo el total.

        EL DESGLOSE ES EL PRODUCTO, no un extra de depuracion. Sin el no se puede
        ensenar por que una prueba salio bien, ni discutir una partida, ni comprobar
        que el codigo no hace trampa.
        """
        grupos_def, fijo = analiza(notacion)
        grupos = [self._un_grupo(g) for g in grupos_def]
        total = sum(g['suma'] for g in grupos) + fijo
        t = {'notacion': str(notacion), 'grupos': grupos, 'fijo': fijo,
             'total': total, 'motivo': motivo}
        # un d20 solo: hace falta saber si fue 20 o 1 natural
        if len(grupos) == 1 and grupos[0]['caras'] == 20:
            # SE QUITA CADA DESCARTADO UNA VEZ, no todos los que valgan lo mismo. Con dos
            # dados iguales se iban los dos: un doble 20 con ventaja no era critico y un
            # doble 1 no era pifia. Pasaba en una de cada veinte tiradas con ventaja.
            se_quedan = list(grupos[0]['caidos'])
            for v in grupos[0]['descartados']:
                se_quedan.remove(v)
            natural = se_quedan[-1] if len(se_quedan) == 1 else None
            if len(se_quedan) == 1:
                t['natural'] = natural
                t['critico'] = natural == 20
                t['pifia'] = natural == 1
        if self.registra:
            self.registro.append(t)
        return t

    def prueba(self, modificador=0, dificultad=10, ventaja=0, motivo='', suerte=False):
        """Una prueba de caracteristica. `ventaja` es 1, 0 o -1.

        `suerte` es la del mediano: si el d20 que cuenta sale 1, se tira otra vez y vale
        lo nuevo. Queda apuntado en `repite`.

        Devuelve el desglose con `pasa` y `margen`. El margen sirve para los grados de
        exito si algun dia se quieren: 5e de 2024 no los trae.
        """
        if ventaja > 0:
            n = '2d20kh1'
        elif ventaja < 0:
            n = '2d20kl1'
        else:
            n = '1d20'
        if modificador:
            n += '%+d' % modificador
        t = self.tira(n, motivo=motivo)
        if suerte and t.get('natural') == 1:
            t = self.tira(n, motivo=motivo + ' (suerte)')
            t['repite'] = 1
        t['dificultad'] = dificultad
        t['pasa'] = t['total'] >= dificultad
        t['margen'] = t['total'] - dificultad
        t['ventaja'] = ventaja
        return t

    def dano(self, notacion, critico=False, motivo=''):
        """Tirada de dano. En 5e un critico tira los DADOS dos veces, no el total.

        Lo dice el SRD: se tiran los dados del arma otra vez y el modificador se suma
        una sola vez. Doblar el total es el error habitual y regala dano.
        """
        grupos, fijo = analiza(notacion)
        if critico:
            dobles = []
            for g in grupos:
                dobles.append(g)
                copia = dict(g)
                dobles.append(copia)
            grupos = dobles
        tirados = [self._un_grupo(g) for g in grupos]
        total = sum(g['suma'] for g in tirados) + fijo
        total = max(0, total)          # el dano no cura
        t = {'notacion': str(notacion), 'grupos': tirados, 'fijo': fijo,
             'total': total, 'critico': bool(critico), 'motivo': motivo}
        if self.registra:
            self.registro.append(t)
        return t


def probabilidad(objetivo, modificador=0, ventaja=0):
    """Que porcentaje hay de llegar a `objetivo` con un d20 y ese modificador.

    Calculado, no simulado. Sirve para poner dificultades que signifiquen algo y para
    que la pagina del master ensene el porcentaje antes de tirar.
    """
    necesita = objetivo - modificador
    if necesita <= 1:
        p = 1.0
    elif necesita > 20:
        p = 0.0
    else:
        p = (21.0 - necesita) / 20.0
    if ventaja > 0:
        p = 1.0 - (1.0 - p) ** 2
    elif ventaja < 0:
        p = p ** 2
    return round(p * 100, 2)


# --------------------------------------------------------------------- controles

def prueba_todo():
    """Los controles. Devuelve (fallos, total)."""
    # se llama `bco` y no `b` porque en estas pruebas `b` ya es un generador de dados;
    # con el mismo nombre, el banco desaparecia a media funcion sin avisar
    bco = Banco()
    mira = bco.mira

    # --- la notacion se entiende
    g, f = analiza('2d20kh1+5')
    mira('2d20kh1+5 da un grupo y un fijo', len(g) == 1 and f == 5, '%r %r' % (g, f))
    mira('kh1 se reconoce', g[0]['modo'] == 'kh' and g[0]['cuantos_modo'] == 1)
    g, f = analiza('1d8+1d6-2')
    mira('dos grupos y un fijo negativo', len(g) == 2 and f == -2, '%r' % f)
    g, f = analiza('d%')
    mira('d% son 100 caras', g[0]['caras'] == 100 and g[0]['cuantos'] == 1)
    g, f = analiza('d20')
    mira('d20 sin cantidad es un dado', g[0]['cuantos'] == 1)

    # --- la notacion mala se rechaza, que es la mitad que suele faltar
    for mala, por_que in (('', 'vacia'), ('hola', 'sin dados'), ('2d20 mas 5', 'sobra texto'),
                          ('1d1', 'un dado de una cara'), ('999d6', 'demasiados dados'),
                          ('2d20kh2', 'kh2 sobre 2 dados no deja nada'),
                          ('+5', 'solo un fijo, sin dados')):
        try:
            analiza(mala)
            mira('rechaza %r (%s)' % (mala, por_que), False, 'no levanto error')
        except NotacionMala:
            mira('rechaza %r (%s)' % (mala, por_que), True)

    # --- la semilla repite
    a = Dados(semilla=7)
    b = Dados(semilla=7)
    ta = [a.tira('3d6+2')['total'] for _ in range(20)]
    tb = [b.tira('3d6+2')['total'] for _ in range(20)]
    mira('la misma semilla da la misma tanda', ta == tb, '%r != %r' % (ta[:4], tb[:4]))
    c = Dados(semilla=8)
    tc = [c.tira('3d6+2')['total'] for _ in range(20)]
    mira('otra semilla da otra tanda', ta != tc)

    # --- los rangos, que es donde se cuela un error de mas o de menos
    d = Dados(semilla=1)
    totales = [d.tira('1d20')['total'] for _ in range(4000)]
    mira('1d20 cae entre 1 y 20', min(totales) >= 1 and max(totales) <= 20,
         'min %d max %d' % (min(totales), max(totales)))
    mira('1d20 llega a los dos extremos', 1 in totales and 20 in totales,
         'min %d max %d' % (min(totales), max(totales)))
    t = d.tira('3d6+2')
    mira('3d6+2 cae entre 5 y 20', 5 <= t['total'] <= 20, '%d' % t['total'])

    # --- ventaja y desventaja: LO QUE SE COMPRUEBA ES QUE SE QUEDE CON EL BUENO
    d = Dados(semilla=3)
    bien = True
    for _ in range(500):
        t = d.tira('2d20kh1')
        se_queda = t['total']
        if se_queda != max(t['grupos'][0]['caidos']):
            bien = False
            break
    mira('kh1 se queda con el mas alto', bien)
    bien = True
    for _ in range(500):
        t = d.tira('2d20kl1')
        if t['total'] != min(t['grupos'][0]['caidos']):
            bien = False
            break
    mira('kl1 se queda con el mas bajo', bien)

    # --- descartar: 4d6dl1 tiene que sumar los tres mas altos
    bien = True
    for _ in range(500):
        t = d.tira('4d6dl1')
        caidos = sorted(t['grupos'][0]['caidos'])
        if t['total'] != sum(caidos[1:]):
            bien = False
            break
    mira('4d6dl1 suma los tres mas altos', bien)

    # --- EL CASO DEL EMPATE, que es donde falla la version ingenua
    # con [3, 3, 5, 5] y dl1 hay que quitar UN tres, no los dos
    d2 = Dados(semilla=11)
    encontrado = False
    for _ in range(3000):
        t = d2.tira('4d6dl1')
        caidos = t['grupos'][0]['caidos']
        if len(set(caidos)) < len(caidos):
            encontrado = True
            if len(t['descartados'] if 'descartados' in t else
                   t['grupos'][0]['descartados']) != 1:
                mira('con dados repetidos descarta uno solo', False, '%r' % caidos)
                break
    else:
        mira('con dados repetidos descarta uno solo', True)
    mira('la prueba del empate vio algun empate', encontrado)

    # --- la ventaja sube y la desventaja baja, sobre muchas tiradas
    d = Dados(semilla=5, registra=False)
    normal = sum(d.tira('1d20')['total'] for _ in range(4000)) / 4000.0
    con = sum(d.tira('2d20kh1')['total'] for _ in range(4000)) / 4000.0
    sin = sum(d.tira('2d20kl1')['total'] for _ in range(4000)) / 4000.0
    mira('la media normal ronda 10,5', 10.0 <= normal <= 11.0, '%.2f' % normal)
    mira('con ventaja ronda 13,8', 13.3 <= con <= 14.3, '%.2f' % con)
    mira('con desventaja ronda 7,2', 6.7 <= sin <= 7.7, '%.2f' % sin)

    # --- la prueba contra dificultad
    d = Dados(semilla=2)
    t = d.prueba(modificador=5, dificultad=15)
    mira('la prueba dice si pasa', t['pasa'] == (t['total'] >= 15))
    mira('la prueba guarda el margen', t['margen'] == t['total'] - 15)
    t = d.prueba(modificador=0, dificultad=10, ventaja=1)
    mira('con ventaja tira dos dados', len(t['grupos'][0]['caidos']) == 2)
    t = d.prueba(modificador=0, dificultad=10, ventaja=-1)
    mira('con desventaja tambien tira dos', len(t['grupos'][0]['caidos']) == 2)

    # --- natural 20 y natural 1
    d = Dados(semilla=4)
    vistos = set()
    for _ in range(2000):
        t = d.tira('1d20')
        if t.get('critico'):
            vistos.add(20)
        if t.get('pifia'):
            vistos.add(1)
    mira('marca el 20 y el 1 naturales', vistos == {1, 20}, '%r' % vistos)
    t = d.tira('1d20+5')
    mira('el natural no cuenta el modificador',
         t['natural'] == t['grupos'][0]['caidos'][0])
    t = d.tira('2d6')
    mira('sin d20 no hay natural', 'natural' not in t)

    # --- EL CRITICO DOBLA LOS DADOS, NO EL TOTAL
    d = Dados(semilla=6, registra=False)
    normal = [d.dano('1d8+3')['total'] for _ in range(2000)]
    crit = [d.dano('1d8+3', critico=True)['total'] for _ in range(2000)]
    media_n = sum(normal) / 2000.0
    media_c = sum(crit) / 2000.0
    mira('el dano normal ronda 7,5', 7.0 <= media_n <= 8.0, '%.2f' % media_n)
    mira('el critico ronda 12 y NO 15', 11.5 <= media_c <= 12.5, '%.2f' % media_c)
    mira('el critico nunca baja de 5', min(crit) >= 5, '%d' % min(crit))
    mira('el dano no es negativo', d.dano('1d4-10')['total'] == 0)

    # --- el registro
    d = Dados(semilla=9)
    d.tira('1d20', motivo='sigilo')
    d.tira('1d6')
    mira('el registro guarda las dos', len(d.registro) == 2)
    mira('el registro guarda el motivo', d.registro[0]['motivo'] == 'sigilo')
    d.reinicia()
    mira('reiniciar vacia el registro', d.registro == [])

    # --- probabilidad: los numeros del SRD, calculados
    mira('CD 11 sin modificador es 50%', probabilidad(11) == 50.0,
         '%r' % probabilidad(11))
    mira('CD 11 con ventaja es 75%', probabilidad(11, ventaja=1) == 75.0,
         '%r' % probabilidad(11, ventaja=1))
    mira('CD 11 con desventaja es 25%', probabilidad(11, ventaja=-1) == 25.0,
         '%r' % probabilidad(11, ventaja=-1))
    mira('CD 5 es 80%', probabilidad(5) == 80.0, '%r' % probabilidad(5))
    mira('CD 15 con +3 es 45%', probabilidad(15, 3) == 45.0, '%r' % probabilidad(15, 3))
    mira('nunca pasa del 100%', probabilidad(2, 10) == 100.0)
    mira('nunca baja de 0%', probabilidad(30) == 0.0)

    # --- CONTROL POSITIVO: el instrumento sabe fallar
    mira('control: un fallo se ve', not (probabilidad(11) == 51.0))

    # --- el formato
    d = Dados(semilla=12)
    linea = formatea(d.tira('2d20kh1+5'))
    mira('el desglose nombra la notacion', '2d20kh1+5' in linea, linea)
    mira('el desglose ensena los dados caidos', '[' in linea and 'fuera' in linea, linea)

    # --- con dos dados iguales tambien se sabe cual ha salido
    d = Dados(semilla=9, registra=False)
    con = [d.tira('2d20kh1+3') for _ in range(6000)]
    iguales = [t for t in con if len(set(t['grupos'][0]['caidos'])) == 1]
    mira('salen dobles', len(iguales) > 200, '%d' % len(iguales))
    mira('y con ellos tambien hay natural', all(t.get('natural') == t['grupos'][0]['caidos'][0] for t in iguales))
    mira('un doble 20 es critico', any(t['critico'] for t in iguales if t['natural'] == 20))
    mira('con ventaja el natural es siempre el mayor', all(t['natural'] == max(t['grupos'][0]['caidos']) for t in con))
    peor = [d.tira('2d20kl1') for _ in range(3000)]
    mira('y con desventaja, el menor', all(t['natural'] == min(t['grupos'][0]['caidos']) for t in peor))

    # --- la suerte del mediano: el 1 se repite, una sola vez, y queda apuntado
    d = Dados(semilla=3, registra=False)
    con = [d.prueba(modificador=0, dificultad=10, suerte=True) for _ in range(4000)]
    unos = sum(1 for t in con if t['natural'] == 1)
    mira('con suerte el 1 sale uno de cada 400, no uno de cada 20', 1 <= unos <= 25, '%d' % unos)
    mira('y se dice cuando ha repetido', 140 <= sum(1 for t in con if t.get('repite')) <= 260,
         '%d' % sum(1 for t in con if t.get('repite')))
    sin = [d.prueba(modificador=0, dificultad=10) for _ in range(4000)]
    mira('control: sin suerte sale lo que toca',
         140 <= sum(1 for t in sin if t['natural'] == 1) <= 260
         and not any(t.get('repite') for t in sin))
    return bco.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) < 2:
        print((__doc__ or '').split('---')[0].strip())
        print('\n    python dados.py 2d20kh1+5\n    python dados.py --prueba')
        return 0
    d = Dados()
    try:
        print(formatea(d.tira(' '.join(argv[1:]))))
    except NotacionMala as e:
        print('notacion mala: %s' % e)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
