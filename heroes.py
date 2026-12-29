# -*- coding: utf-8 -*-
"""Los cuatro aventureros. Quien juega lleva a uno y a los otros tres los lleva el juego.

Cada ficha sale del documento de reglas (SRD 5.2.1): reparto de características, clase, nivel
3, equipo. Lo que no es una cuenta —cómo habla cada uno, qué se juega aquí— es nuestro, y es lo
que lee el modelo para hacerlos hablar.

Los cuatro son adultos y su edad está escrita. Los nombres del equipo van en inglés porque son
la llave del catálogo; en pantalla los traduce `castellano.py`.

    python heroes.py --prueba
"""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from banco import Banco, corre                                        # noqa: E402
from ficha import Ficha, competencia, modificador                     # noqa: E402

GRUPO = ('kara', 'sombra', 'durn', 'elio')

HEROES = {
    'kara': dict(
        nombre=u'Kara', oficio=u'Guerrera humana', edad=31, ella=1, figura='kara', color='#B5413B', dado_golpe=10,
        ficha=dict(caracteristicas=dict(fue=17, des=13, con=15, int=8, sab=12, car=10),
                   competente_en=[u'Atletismo', u'Intimidacion', u'Percepcion', u'Supervivencia'], salvaciones=['fue', 'con']),
        armadura='Chain Mail', escudo=True, mano='Longsword', lleva=[('Handaxe', 1)], cosas=[(u'Cuerda, 15 metros', 1, 5)], oro=12,
        ca_mas=1, critico_desde=19, ventaja_en=[u'Atletismo'], ventaja_iniciativa=1, dominios=['Longsword', 'Handaxe'],
        recursos=dict(aliento=2, subita=1), sube=('fue', 2),
        es=u'Directa. Habla poco y manda sin levantar la voz. Fue soldado hasta el día en que le ordenaron cerrar una puerta con '
           u'gente dentro.',
        dice=u'Yo abro la puerta. Vosotros contad cuántos hay.',
        juega=u'Delante, con espada y escudo. Aguanta lo que le echen.'),
    'sombra': dict(
        nombre=u'Sombra', oficio=u'Pícara elfa', edad=129, ella=1, figura='lira', color='#3F8A58', dado_golpe=8,
        ficha=dict(caracteristicas=dict(fue=8, des=17, con=14, int=14, sab=12, car=10),
                   competente_en=[u'Sigilo', u'Juego de Manos', u'Percepcion', u'Investigacion', u'Acrobacias', u'Engano'],
                   pericia=[u'Sigilo', u'Juego de Manos'], salvaciones=['des', 'int'], vision_oscuridad=60),
        armadura='Studded Leather Armor', escudo=False, mano='Light Crossbow', lleva=[('Shortsword', 1), ('Dagger', 2)],
        cosas=[(u'Ganzúas', 1, 1)], oro=9, dominios=['Shortsword', 'Light Crossbow'], furtivo='2d6',
        recursos=dict(), sube=('des', 2),
        es=u'Aparenta treinta. Seca y desconfiada. Se fija en lo que los demás pisan. Abre cerraduras porque una vez nadie abrió la suya.',
        dice=u'Si está cerrado, será por algo. Dejadme a mí.',
        juega=u'De lejos y a traición. Abre lo que esté cerrado y ve lo que otros no.'),
    'durn': dict(
        nombre=u'Durn', oficio=u'Clérigo enano', edad=142, ella=0, figura='durn', color='#3F77AD', dado_golpe=8,
        ficha=dict(caracteristicas=dict(fue=13, des=10, con=15, int=8, sab=17, car=12),
                   competente_en=[u'Medicina', u'Religion', u'Perspicacia', u'Persuasion'], salvaciones=['sab', 'car'],
                   vision_oscuridad=120),
        pg_mas=3, hab_mas={u'Religion': 3, u'Arcanos': 3}, armadura='Scale Mail', escudo=True, mano='Handaxe', lleva=[], cosas=[(u'Símbolo sagrado', 1, 1)], oro=8,
        aptitud='sab', resiste=['Poison'],
        conjuros=['Sacred Flame', 'Bless', 'Healing Word', 'Cure Wounds', 'Guiding Bolt', 'Spiritual Weapon'],
        recursos=dict(canalizar=2), sube=('sab', 2),
        es=u'Refunfuña, tutea a los dioses y cuida de todos sin que se note. Lleva un siglo enterrando a los suyos y cree que a los '
           u'muertos se les debe un rato.',
        dice=u'Los muertos no dan problemas. Los da quien los enterró mal.',
        juega=u'Cura, protege y espanta a los muertos.'),
    'elio': dict(
        nombre=u'Elio', oficio=u'Mago humano', edad=28, ella=0, figura='elio', color='#7553B0', dado_golpe=6,
        ficha=dict(caracteristicas=dict(fue=8, des=14, con=14, int=17, sab=12, car=10),
                   competente_en=[u'Arcanos', u'Historia', u'Investigacion', u'Perspicacia'], salvaciones=['int', 'sab']),
        armadura=None, escudo=False, mano='Quarterstaff', lleva=[('Dagger', 1)], cosas=[(u'Libro de conjuros', 1, 3)], oro=14,
        armadura_de_mago=1, aptitud='int',
        conjuros=['Fire Bolt', 'Ray of Frost', 'Magic Missile', 'Burning Hands', 'Shield', 'Mage Armor', 'Scorching Ray', 'Misty Step'],
        recursos=dict(arcana=1), sube=('int', 2),
        es=u'Curioso y nervioso. Habla de más cuando tiene miedo. Se fue de la academia con un libro prestado que no piensa devolver, y '
           u'hasta esta semana no había visto un muerto.',
        dice=u'Lo he leído. No decía nada de los dientes.',
        juega=u'Fuego y saber. Pega más que nadie y cae antes que nadie.'),
}


def pg_de(ident, nivel):
    """La vida a un nivel: el dado entero al 1 y la media de ahí en adelante, más Constitución."""
    h = HEROES[ident]
    con = modificador(h['ficha']['caracteristicas']['con'])
    return h['dado_golpe'] + con + (nivel - 1) * (h['dado_golpe'] // 2 + 1 + con) + (h.get('pg_mas', 0) * nivel) // 3


def crea(ident, nivel=3):
    """La ficha de uno de los cuatro, a su nivel."""
    h = HEROES[ident]
    f = Ficha(h['nombre'], nivel=nivel, pg_max=pg_de(ident, nivel), **h['ficha'])
    return f


def sube(ficha, ident):
    """Un nivel más, con lo que toca a su clase. Devuelve lo que ha cambiado, para contarlo."""
    h = HEROES[ident]
    antes = {'nivel': ficha.nivel, 'pg': ficha.pg_max}
    ficha.nivel += 1
    clave, cuanto = h['sube']
    if ficha.nivel in (4, 8, 12, 16, 19):
        ficha.caracteristicas[clave] = min(20, ficha.caracteristicas[clave] + cuanto)
    ficha.pg_max = pg_de(ident, ficha.nivel)
    ficha.pg = ficha.pg_max
    return dict(antes=antes, nivel=ficha.nivel, pg=ficha.pg_max, clave=clave, valor=ficha.caracteristicas[clave])


def prueba_todo():
    b = Banco()
    mira = b.mira
    mira('son cuatro', len(HEROES) == 4 and set(GRUPO) == set(HEROES))
    for i in GRUPO:
        h, f = HEROES[i], crea(i)
        mira('%s es adulto y su edad está escrita' % h['nombre'], h['edad'] >= 18)
        mira('%s: el reparto es el del documento, 72 más 3' % h['nombre'],
             sum(h['ficha']['caracteristicas'].values()) == 75, '%d' % sum(h['ficha']['caracteristicas'].values()))
        mira('%s tiene cómo hablar y qué decir' % h['nombre'], len(h['es']) > 40 and len(h['dice']) > 10)
        mira('%s nace con la vida entera' % h['nombre'], f.pg == f.pg_max > 15, '%d' % f.pg)
    mira('la vida de cada uno', [crea(i).pg_max for i in GRUPO] == [28, 24, 27, 20], '%r' % [crea(i).pg_max for i in GRUPO])
    s = crea('sombra')
    mira('la pericia cuenta dos veces: Sigilo +7', s.habilidad(u'Sigilo') == 7, '%d' % s.habilidad(u'Sigilo'))
    mira('y sin pericia, una: Percepción +3', s.habilidad(u'Percepcion') == 3)
    mira('la pericia sobrevive a guardar', Ficha.de_dict(s.a_dict()).habilidad(u'Sigilo') == 7)
    k = crea('kara')
    c = sube(k, 'kara')
    mira('al subir a 4, Kara tiene más Fuerza y más vida', (k.nivel, k.caracteristicas['fue'], k.pg_max) == (4, 19, 36), '%r' % c)
    mira('y la competencia no cambia hasta el 5', competencia(4) == 2)
    return b.informe()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(corre(prueba_todo) if '--prueba' in sys.argv else print(__doc__))
