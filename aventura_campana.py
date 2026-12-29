# -*- coding: utf-8 -*-
"""«La campana de abajo»: una aventura de una tarde para cuatro aventureros de nivel 3.

ESTO SON DATOS, NO UN PROGRAMA. Los lee `mesa.py`, que pone las reglas. Para escribir otra
aventura se copia este fichero y se cambia lo de dentro; el motor no sabe nada de campanas.

LOS TEXTOS ESTÁN ESCRITOS A MANO, y salen tal cual en cuanto se entra en un sitio o se toca
algo: no hay que esperar al modelo y no se inventa nada. El modelo cuenta lo que no se puede
escribir de antemano: lo que el jugador teclea, las conversaciones, las peleas y lo que
sueltan los compañeros.

Cómo se lee:

    ZONAS     el plano de cada mapa. `#` roca · `.` suelo · `o` columna · `+` puerta cerrada ·
              `'` puerta abierta · `s` pasadizo sin descubrir, que se ve como pared
    SALAS     trozos con nombre. `texto` se cuenta la primera vez que se pisa
    COSAS     lo que hay. Con `n` se puede tocar, y `acc` dice qué se hace con ello
    GENTE     con quién se puede hablar: qué cuenta, qué se calla y qué hace falta para sacárselo
    PELEAS    quién sale, dónde y cuándo
    PISTAS    lo que el grupo va sabiendo
    FINALES   uno por cada forma de acabarla

Una condición es una lista de banderas: `'nave_limpia !ataud'` pide la primera y que no esté la
segunda. `tiene:Palanca` mira la mochila del grupo. Las pistas también son banderas.
"""


def A(ident, t, texto=None, **k):
    """Una acción. `tira` es (habilidad, dificultad); sin ella sale siempre. `bien` y `mal`, lo
    que pasa; `texto` solo es lo mismo que `bien`."""
    d = dict(id=ident, t=t, **k)
    if texto is not None:
        d['bien'] = R(texto, **d.pop('luego', {}))
    return d


def R(texto, **k):
    """Lo que pasa: `pon` banderas, `da` objetos, `oro`, `ruido` campanadas, `pelea`, `abre`
    casillas, `va` a otra zona, `comenta` (quién, de qué)."""
    return dict(texto=texto, **k)


TITULO = u'La campana de abajo'
SUBTITULO = u'Una noche en Valdehondo'
NIVEL = 3
SINOPSIS = (u'Cada noche, a las tres, suena una campana debajo de la ermita de Valdehondo. La ermita '
            u'no tiene campana desde hace cien años. Bruna, la sacristana, os paga por callarla.')
INTRO = [
    u'Valdehondo tiene catorce casas, un rebaño y una ermita sin campana. La quitaron hace cien '
    u'años y nadie os dice por qué.',
    u'Hace nueve noches que suena una. A las tres. Debajo del suelo.',
    u'Bruna, la sacristana, os ha prometido doscientas monedas de oro por callarla. Es más dinero '
    u'del que hay en el pueblo, y eso tampoco os lo explica.']
EMPIEZA = dict(zona='ermita', sitio=[(6, 6), (5, 7), (7, 7), (6, 8)], mira=0)

ZONAS = {
    'ermita': dict(
        nombre=u'La ermita de Valdehondo', suelo='madera',
        plano=['#############',
               '#...........#',
               '#...........#',
               '#...........#',
               '#...........#',
               '#...........#',
               '#...........#',
               '#...........#',
               '#...........#',
               '#...........#',
               '#...........#',
               '######+######'],
        cerradas={(6, 11): u'Ahí fuera hay barro, frío y ninguna respuesta. Lo que habéis venido a '
                           u'buscar está debajo.'},
        luces=[(4, 1, 'n', 6), (8, 1, 'n', 6), (1, 8, 'o', 5), (11, 8, 'e', 5)]),
    'cripta': dict(
        nombre=u'La cripta', suelo='losa', tierra=[(1, 1, 4, 6)],
        plano=['#####################',
               '#####...........#####',
               '#...............#####',
               '#.###...........#####',
               '#.###...........#####',
               '#.###...........#####',
               '#s########+##########',
               '#....#.........#....#',
               '#....#.o.....o.#....#',
               '#....#.........#....#',
               "#....'.........+....#",
               '#....#.........#....#',
               '#....#.o.....o.#....#',
               '######.........######',
               '##########.##########',
               '########.....########',
               '########.....########',
               '########.....########',
               '#####################'],
        # la del norte no se abre andando: hace falta la llave, maña o fuerza
        cerradas={(10, 6): u'La puerta del norte no se mueve. La juntura está sellada con plomo.'},
        luces=[(6, 9, 'o', 6), (14, 11, 'e', 6), (8, 16, 'o', 5), (2, 7, 'n', 5), (18, 8, 's', 5),
               (6, 1, 'n', 6), (14, 1, 'n', 6), (1, 4, 'o', 3)]),
}

SALAS = {
    'ermita': dict(zona='ermita', cajas=[(1, 1, 11, 10)], nombre=u'La ermita', rotulo=(6, -.35),
        breve=u'La ermita de Valdehondo, de noche. Bancos viejos, un altar con tres velas, una cuerda '
              u'de campana cortada y una trampilla en el suelo.',
        texto=u'Son las dos y media. La ermita huele a cera y a lana mojada. Hay bancos viejos, un altar '
              u'con tres velas y, en un rincón, una cuerda de campana que sube hasta un hueco vacío. '
              u'Bruna no se sienta. Mira la trampilla del suelo como se mira a un perro que ya ha mordido.'),
    'escalera': dict(zona='cripta', cajas=[(8, 15, 12, 17), (10, 14, 10, 14)], nombre=u'La escalera',
        rotulo=(5.6, 16.6),
        breve=u'El pie de la escalera. Un farol encendido, un barril, unas cajas y un pasillo estrecho '
              u'al norte.',
        texto=u'Veinte peldaños. Abajo, el aire es de otra estación. Hay un barril, unas cajas y un farol '
              u'encendido que nadie ha dicho haber bajado. Al norte sigue un pasillo en el que solo cabe '
              u'uno.'),
    'nave': dict(zona='cripta', cajas=[(6, 7, 14, 13)], nombre=u'La nave de los nichos', corto=u'La nave',
        rotulo=(6.05, 14.78), da_miedo=1,
        breve=u'La nave de los nichos: cuatro columnas, nichos en las paredes, dos ataúdes y dos '
              u'estandartes rojos. Al norte, una puerta sellada con plomo. Al este, otra puerta. Al '
              u'oeste, un hueco que da a un osario.',
        texto=u'La escalera acaba en una nave de piedra que huele a cera vieja. Cuatro columnas sujetan '
              u'el techo y las paredes están llenas de nichos, cada uno con su nombre y su hueco. En medio '
              u'hay dos ataúdes. Uno tiene la tapa corrida.'),
    'osario': dict(zona='cripta', cajas=[(1, 7, 4, 12), (5, 10, 5, 10)], nombre=u'El osario',
        rotulo=(3.55, 6.33),
        breve=u'El osario: huesos hasta la cintura, calaveras vueltas hacia la pared, un arcón y un '
              u'montón del que asoma una mano cerrada.',
        texto=u'Huesos hasta la cintura, ordenados por tamaños. Las calaveras miran todas a la pared, como '
              u'si las hubieran castigado. Al fondo hay un arcón. Y de un montón asoma una mano cerrada, '
              u'con algo de hierro dentro.'),
    'capilla': dict(zona='cripta', cajas=[(16, 7, 19, 12), (15, 10, 15, 10)], nombre=u'La capilla',
        rotulo=(18, 6.3), segura=1,
        breve=u'Una capilla pequeña y sin polvo: bancos, un altar con un libro abierto y un cofre con '
              u'herrajes de oro.',
        texto=u'Una capilla pequeña, con bancos para los que ya no se sientan. Aquí no hay polvo. Delante '
              u'del altar, de espaldas, hay un hombre con sotana que no da sombra. En el altar, un libro '
              u'abierto. A un lado, un cofre con herrajes de oro.'),
    'pasadizo': dict(zona='cripta', cajas=[(1, 2, 4, 6)], nombre=u'El pasadizo', rotulo=(1.5, 1.25),
        breve=u'Un pasadizo estrecho que rodea la cripta por detrás. Al fondo roza una cuerda.',
        texto=u'El pasadizo es estrecho y va hacia el norte, por detrás de todo. Al fondo se oye una '
              u'cuerda que roza contra una viga, una vez y otra, con la paciencia de una mula de noria.'),
    'campana': dict(zona='cripta', cajas=[(5, 1, 15, 5), (10, 6, 10, 6)], nombre=u'La sala de la campana', corto=u'La campana',
        rotulo=(10.5, .25),
        breve=u'La sala de la campana: una campana enorme, sin badajo, colgada de una viga, y un surco '
              u'en el suelo hecho por unos pies descalzos.',
        texto=u'La campana es más grande que la puerta: la bajaron antes de levantar la pared. Cuelga de '
              u'una viga y no tiene badajo. Debajo, un hombre seco tira de una cuerda que no existe, '
              u'descalzo, dentro del surco que han hecho sus propios pies. No os mira. Está contando.'),
}

# t pieza que se dibuja · x, y centro en casillas · a giro · o casillas que tapa · n nombre si se puede
# tocar · g artículo · acc lo que se puede hacer · abierto bandera que la dibuja abierta · si cuándo está
COSAS = {
    'ermita': [
        dict(t='altar', x=6, y=1.2, a=0, o=[(6, 1)], id='altar', n=u'El altar', acc=[
            A('altar_mirar', u'Mirar el altar',
              u'Tres velas y dos frascos de agua bendita. Bruna asiente antes de que nadie pregunte: '
              u'os los podéis llevar.', una=1, luego=dict(da=[(u'Agua bendita', 2)])),
            A('altar_rezar', u'Preguntarle a Durn cómo se despide a un campanero', si='!p:rito',
              solo='durn', cabeza=1, tira=(u'Religion', 'normal'),
              bien=R(u'Durn se rasca la barba. A un minero se le deja el pico. A un campanero se le toca '
                     u'por él: tres toques, y al tercero se dice su nombre. Eso lo sabe cualquiera, '
                     u'gruñe, y se queda mirando la cuerda cortada.', pon=['p:rito']),
              mal=R(u'Durn se rasca la barba. Algo de tres toques, o de treinta. Los humanos, gruñe, lo '
                    u'complicáis todo hasta para morirse.'))]),
        dict(t='mesa', x=2, y=2, a=0, o=[(2, 2)], id='libro', n=u'El libro de entierros', encima='libro',
             acc=[A('libro_leer', u'Buscar el invierno de la fiebre', si='!p:arce',
                    tira=(u'Investigacion', 'normal'), cabeza=1,
                    bien=R(u'El invierno de la fiebre ocupa dos páginas: veintitrés nombres con la misma '
                           u'letra apretada. El veinticuatro está raspado con un cuchillo. Al trasluz '
                           u'todavía se lee: «T. Arce, campanero».', pon=['p:arce', 'p:raspado'],
                           comenta=(u'elio', u'el nombre raspado del libro')),
                    mal=R(u'Veintitrés nombres del invierno de la fiebre, con la misma letra apretada. '
                          u'Después hay un renglón raspado con un cuchillo. Quien lo hizo apretó con '
                          u'rabia: no se lee nada.', pon=['p:raspado'])),
                  A('libro_leido', u'Volver a mirar el libro', si='p:arce',
                    texto=u'El renglón veinticuatro sigue raspado. «T. Arce, campanero».')]),
        dict(t='cuerda', x=10, y=1, a=0, o=[(10, 1)], id='cuerda', n=u'La cuerda de la campana', g=u'la',
             acc=[A('cuerda_mirar', u'Mirar la cuerda',
                    u'No se rompió. La cortaron de un tajo, a la altura de un hombre, y alguien hizo luego '
                    u'un nudo muy arriba para que nadie alcanzara el cabo.', luego=dict(pon=['p:cuerda']))]),
        dict(t='trampilla', x=9, y=4, a=0, o=[(9, 4)], id='trampilla', n=u'La trampilla', g=u'la', acc=[
            A('trampilla_mirar', u'Mirarla por debajo',
              u'Roble y hierro, con los clavos arrancados hace poco. Bruna levanta la tapa un palmo para '
              u'que mires. Hay arañazos en la madera. Son de uñas. Y están en la cara de dentro.',
              luego=dict(pon=['p:aranazos'], comenta=(u'sombra', u'los arañazos de uñas por dentro')),
              si='!p:aranazos'),
            A('trampilla_bajar', u'Bajar a la cripta', u'La tapa cae a un lado. Bajáis en fila.',
              va=1, fuerte=1, si='!acabada', luego=dict(va=('cripta', [(10, 16), (9, 16), (11, 16), (10, 17)], 0)))]),
        dict(t='capilla', x=1.1, y=5, a=90, o=[(1, 5)]),
        dict(t='velas', x=5, y=1, a=0), dict(t='velas', x=7, y=1.1, a=90),
        dict(t='farol', x=10.2, y=3, a=20), dict(t='barrilete', x=11, y=10, a=0),
        dict(t='cajas', x=1.1, y=10, a=10, o=[(1, 10)]),
        dict(t='banco', x=3, y=6, a=0, o=[(3, 6)]), dict(t='banco', x=9, y=6.6, a=0, o=[(9, 7)]),
        dict(t='banco', x=3, y=8.3, a=0, o=[(3, 8)]), dict(t='banco', x=9, y=9, a=0, o=[(9, 9)]),
    ],
    'cripta': [
        dict(t='ataud', x=8, y=9.5, a=0, o=[(8, 9), (8, 10)], id='ataud_vacio', abierto=1,
             n=u'El ataúd abierto', acc=[
                 A('vacio_mirar', u'Mirar dentro',
                   u'Vacío. El forro está roto y los clavos miran hacia fuera. Nadie abrió esto. Salió.',
                   luego=dict(comenta=(u'sombra', u'un ataúd abierto desde dentro')), una=1)]),
        dict(t='ataud', x=12, y=9.5, a=180, o=[(12, 9), (12, 10)], id='ataud', abierto='ataud_abierto',
             n=u'El ataúd cerrado', acc=[
                 A('ataud_abrir', u'Levantar la tapa', si='!ataud_abierto', tira=(u'Atletismo', 'normal'),
                   ventaja='tiene:Palanca', cabeza=1,
                   bien=R(u'La tapa cede con un quejido. Dentro hay un caballero de otro siglo con las manos '
                          u'cruzadas sobre un amuleto de plata. No se levanta. Casi parece que lo ofrezca.',
                          pon=['ataud_abierto'], da=[(u'Amuleto de plata', 1)]),
                   mal=R(u'La tapa no se mueve ni un dedo. Al otro lado, algo se ha acomodado.'))]),
        dict(t='estandarte', x=8, y=7, a=0),
        dict(t='estandarte', x=12, y=7, a=0, id='estandartes', n=u'Los estandartes', g=u'los', acc=[
            A('estandarte_leer', u'Leer lo que hay bordado', si='!lema', tira=(u'Historia', 'normal'), cabeza=1,
              bien=R(u'Es la cofradía de los campaneros. Bajo una cuerda bordada pone: «Por quien llega, uno. '
                     u'Por quien se casa, dos. Por quien se va, tres y su nombre».', pon=['lema', 'p:rito'],
                     comenta=(u'durn', u'el lema de los campaneros')),
              mal=R(u'Una cuerda bordada y unas letras que la polilla se ha comido. Se lee «tres». El resto, '
                    u'a saber.'))]),
        dict(t='nicho', x=6, y=8, a=90, id='nichos', n=u'Los nichos', g=u'los', solo2d=1, acc=[
            A('nichos_mirar', u'Mirar los nichos de cerca',
              u'Faltan los que acaban de levantarse. Los demás duermen. En el polvo del suelo hay un camino '
              u'de pies descalzos que va y viene de la puerta del norte. Lo han pisado tanto que es un surco.',
              luego=dict(pon=['p:surco']))]),
        dict(t='puerta_sellada', x=10, y=6, a=0, id='norte', n=u'La puerta del norte', g=u'la', si='!norte_abierta',
             acc=[
                 A('norte_llave', u'Abrirla con la llave de hierro', si='tiene:Llave de hierro', fuerte=1,
                   texto=u'La llave entra y el plomo salta en una tira larga, como una costura. La puerta gira '
                         u'sin ruido. Detrás no hay aire de cien años: huele a sudor y a bronce caliente.',
                   luego=dict(pon=['norte_abierta'], abre=[(10, 6)])),
                 A('norte_escuchar', u'Pegar la oreja', tira=(u'Percepcion', 'facil'), cabeza=1, si='!oido_norte',
                   bien=R(u'Hay alguien al otro lado. Respira despacio y entre dientes, como quien lleva una '
                          u'cuenta y no quiere perderla. Y la juntura está sellada con plomo. Desde este lado.',
                          pon=['oido_norte', 'p:plomo']),
                   mal=R(u'Tu propia sangre y poco más.')),
                 A('norte_ganzua', u'Abrir el cierre con ganzúas', solo='sombra', tira=(u'Juego de Manos', 'dificil'),
                   si='!tiene:Llave de hierro', cabeza=1,
                   bien=R(u'Sombra raspa el plomo con la uña, mete dos ganzúas y se queda quieta un rato largo. '
                          u'Clic. La puerta gira sin ruido. Huele a sudor y a bronce caliente.',
                          pon=['norte_abierta'], abre=[(10, 6)]),
                   mal=R(u'La ganzúa se parte dentro. El ruido es pequeño, pero al otro lado alguien deja de '
                         u'contar. Y la campana suena.', ruido=1)),
                 A('norte_fuerza', u'Echarla abajo', tira=(u'Atletismo', 'dificil'), ventaja='tiene:Palanca',
                   bien=R(u'El plomo se rasga y la puerta entra en la sala de la campana antes que tú. Si había '
                          u'alguien durmiendo en esta cripta, ya no.', pon=['norte_abierta', 'a_golpes'],
                          abre=[(10, 6)], ruido=1),
                   mal=R(u'La puerta te devuelve el golpe hasta los dientes. No cede. Al otro lado, la campana '
                         u'contesta.', ruido=1))]),
        dict(t='costillas', x=9.1, y=7.3, a=30), dict(t='calavera', x=13.8, y=12.9, a=220),
        dict(t='hueso_a', x=13.1, y=13.2, a=70), dict(t='hueso_c', x=6.4, y=11.2, a=15),
        dict(t='calavera_vela', x=6.1, y=13.1, a=135), dict(t='velas', x=14.2, y=7.1, a=200),
        dict(t='escombro', x=14.2, y=13.35, a=90, solo2d=1),
        dict(t='escalera', x=10, y=17.4, a=180, id='escalera', n=u'La escalera', g=u'la', acc=[
            A('escalera_subir', u'Subir a la ermita', u'Subís los veinte peldaños.', si='!acabada', va=1,
              luego=dict(va=('ermita', [(8, 5), (7, 6), (8, 6), (7, 5)], 0))),
            A('escalera_final', u'Subir a contárselo a Bruna', u'Subís los veinte peldaños. Esta vez nadie los '
              u'cuenta.', si='acabada', va=1, fuerte=1, luego=dict(va=('ermita', [(8, 5), (7, 6), (8, 6), (7, 5)], 0)))]),
        dict(t='barril', x=8.1, y=15.1, a=0, o=[(8, 15)], id='barril', n=u'El barril y las cajas', acc=[
            A('barril_mirar', u'Registrar el barril y las cajas',
              u'Mantas comidas, clavos sueltos y una palanca de hierro. Y, envueltas en un trapo limpio, dos '
              u'pociones de curación. Quien las dejó aquí tenía prisa por no estar.', una=1,
              luego=dict(da=[(u'Palanca', 1), (u'Poción de curación', 2)]))]),
        dict(t='cajas', x=12, y=15.1, a=10, o=[(12, 15)]), dict(t='barrilete', x=8.2, y=17.1, a=0),
        dict(t='farol', x=12.3, y=17.2, a=30, id='farol', n=u'El farol encendido', acc=[
            A('farol_mirar', u'Mirar el aceite',
              u'Le queda la mitad del aceite. Un farol así dura una noche. Lleva encendido horas, no años.',
              luego=dict(pon=['p:farol'], comenta=(u'sombra', u'quién ha bajado antes que ellos')), si='!p:farol')]),
        dict(t='costillas', x=1.3, y=8.2, a=60), dict(t='calavera', x=1.4, y=9.2, a=90),
        dict(t='calavera', x=1.9, y=7.3, a=20, id='calaveras', n=u'Las calaveras', g=u'las', acc=[
            A('calaveras_mirar', u'Averiguar qué miran', si='!pasadizo', tira=(u'Investigacion', 'normal'), cabeza=1,
              bien=R(u'Miran todas al mismo sitio: la esquina del norte. Allí el aire sale frío. Empujas y un '
                     u'trozo de pared gira sobre un gozne. Detrás hay un pasadizo.', pon=['pasadizo'], abre=[(1, 6)]),
              mal=R(u'Cien calaveras, y ninguna quiere opinar.'))]),
        dict(t='hueso_a', x=2.2, y=8.7, a=40), dict(t='hueso_b', x=1.2, y=10.2, a=100),
        dict(t='arcon', x=1.1, y=12, a=90, o=[(1, 12)], id='arcon', abierto='arcon', n=u'El arcón', acc=[
            A('arcon_abrir', u'Abrir el arcón',
              u'No tiene cerrojo. Dentro hay un sudario bien doblado, treinta y ocho monedas de oro y una '
              u'poción de curación.', una=1, luego=dict(pon=['arcon'], oro=38, da=[(u'Poción de curación', 1)]))]),
        dict(t='calavera_vela', x=4.2, y=7.2, a=200),
        dict(t='costillas', x=3.1, y=9.1, a=200, id='mano', n=u'La mano cerrada', g=u'la', encima='llave',
             encima_si='!llave', acc=[
                 A('mano_abrir', u'Abrirle los dedos', si='!llave', tira=(u'Juego de Manos', 'normal'),
                   bien=R(u'Dedo a dedo. La mano se abre y suelta una llave de hierro, larga como un puñal. No se '
                          u'mueve nada más.', pon=['llave'], da=[(u'Llave de hierro', 1)]),
                   mal=R(u'La llave sale. Y la mano te agarra la muñeca. El montón entero se pone de pie.',
                         pon=['llave'], da=[(u'Llave de hierro', 1)], pelea='osario'))]),
        dict(t='hueso_c', x=3.2, y=12.2, a=10),
        dict(t='altar', x=18, y=7.3, a=0, o=[(18, 7)], id='diario', n=u'El libro del altar', encima='libro', acc=[
            A('diario_leer', u'Leer el libro', si='!p:nombre', pide='!anselmo_vigila',
              no=R(u'El hombre se pone entre el libro y tú. De cerca se le ve el altar a través. Ya no parece un '
                   u'cura.', pelea='anselmo'),
              texto=u'«Invierno de la fiebre. Bajó a tocar por los muertos, como siempre, y yo tuve miedo y cerré. '
                    u'Se llamaba Tobías Arce. Tocó tres días. Al cuarto bajé de noche y le quité el badajo a la '
                    u'campana, porque la seguía oyendo. Nadie ha tocado por él. Son tres toques y el nombre. No soy '
                    u'capaz». Lo demás está mojado.',
              luego=dict(pon=['p:nombre', 'p:rito', 'p:vivo', 'p:badajo'],
                         comenta=(u'durn', u'lo que Anselmo dejó escrito'))),
            A('diario_leido', u'Volver a leerlo', si='p:nombre',
              texto=u'«Se llamaba Tobías Arce. Son tres toques y el nombre».')]),
        dict(t='banco', x=17, y=10.2, a=0), dict(t='banco', x=17, y=11.6, a=0), dict(t='banco', x=19, y=11.6, a=0),
        dict(t='cofre_oro', x=19.1, y=9, a=-90, o=[(19, 9)], id='cofre', abierto='cofre', n=u'El cofre', acc=[
            A('cofre_abrir', u'Abrir el cofre', si='!cofre anselmo_en_paz',
              texto=u'La llave estaba puesta. Nadie había mirado. Dentro hay ciento veinte monedas de oro y, '
                    u'envuelto en terciopelo, un badajo de bronce del tamaño de un antebrazo. Todavía está tibio.',
              luego=dict(pon=['cofre'], oro=120, da=[(u'Badajo de bronce', 1)])),
            A('cofre_ganzua', u'Abrir el cierre con ganzúas', si='!cofre !anselmo_en_paz', solo='sombra', cabeza=1,
              pide='!anselmo_vigila', no=R(u'El hombre de la sotana gira la cabeza sin girar los hombros. Las '
                                           u'velas se apagan.', pelea='anselmo'),
              tira=(u'Juego de Manos', 'normal'),
              bien=R(u'El cierre salta a la segunda. Ciento veinte monedas de oro y, envuelto en terciopelo, un '
                     u'badajo de bronce del tamaño de un antebrazo. Todavía está tibio.', pon=['cofre'], oro=120,
                     da=[(u'Badajo de bronce', 1)]),
              mal=R(u'El cierre se ríe de las ganzúas con un ruidito seco.')),
            A('cofre_fuerza', u'Reventar el cierre', si='!cofre !anselmo_en_paz', tira=(u'Atletismo', 'normal'),
              ventaja='tiene:Palanca', pide='!anselmo_vigila',
              no=R(u'El hombre de la sotana gira la cabeza sin girar los hombros. Las velas se apagan.', pelea='anselmo'),
              bien=R(u'El herraje sale con media tapa. Ciento veinte monedas de oro y, envuelto en terciopelo, un '
                     u'badajo de bronce del tamaño de un antebrazo. Todavía está tibio.', pon=['cofre'], oro=120,
                     da=[(u'Badajo de bronce', 1)], ruido=1),
              mal=R(u'El cofre aguanta y el golpe se oye en toda la cripta. A lo lejos, la campana contesta.',
                    ruido=1))]),
        dict(t='capilla', x=16.1, y=7.1, a=0),
        dict(t='campana', x=10, y=2.5, a=0, o=[(10, 2), (10, 3), (9, 2), (11, 2)], id='campana', n=u'La campana',
             g=u'la', acc=[
                 A('campana_mirar', u'Leer lo que hay grabado', si='!p:rito !en_pelea',
                   texto=u'En el borde, con letra de fundidor: «Por quien llega, uno. Por quien se casa, dos. Por '
                         u'quien se va, tres y su nombre».', luego=dict(pon=['p:rito'])),
                 A('campana_mirar2', u'Mirar la campana', si='p:rito !en_pelea',
                   texto=u'Bronce verde y una grieta de luz en el borde. Dentro, donde iba el badajo, hay un gancho '
                         u'vacío.')]),
        dict(t='tumba', x=6.2, y=1.2, a=0, o=[(6, 1)]), dict(t='tumba', x=14, y=1.2, a=0, o=[(14, 1)]),
        dict(t='calavera_vela', x=8.1, y=4.1, a=10), dict(t='calavera_vela', x=12.1, y=4.1, a=-10),
        dict(t='velas', x=9, y=5.1, a=0), dict(t='velas', x=11, y=5.1, a=90),
    ],
}

GENTE = {
    'bruna': dict(
        nombre=u'Bruna', oficio=u'la sacristana', figura='bruna', color='#9A7B4F', zona='ermita', x=8, y=3, mira=200,
        edad=63, es=u'63 años, manos de campo. Habla poco y seco, y trata de tú. Tiene miedo y no quiere que se le '
                    u'note. Si le preguntan de más, se pone a ordenar algo que ya estaba ordenado.',
        sabe=[u'La campana suena cada noche a las tres desde hace nueve noches.',
              u'La campana de la ermita está abajo, en la cripta: la bajaron hace cien años, el invierno de la fiebre.',
              u'Abajo están enterrados los de antes. Desde aquel invierno no baja nadie.',
              u'Paga doscientas monedas de oro, casi todo lo que ha ahorrado en su vida.',
              u'No quiere que el pueblo se entere de esto.'],
        calla=[
            dict(id='vivo', tema=u'quién está enterrado abajo, el nombre raspado, los arañazos o por qué quitaron la campana',
                 t=u'Su bisabuelo Anselmo cerró la trampilla con el campanero vivo dentro. Su familia lo sabe desde '
                   u'entonces y nadie lo ha contado.', dificultad='normal', ventaja=['p:aranazos', 'p:raspado', 'p:arce'],
                 bien=u'Bruna se sienta por primera vez. —Mi bisabuelo cerró esa trampilla con un hombre dentro —dice—. '
                      u'Vivo. Lo sabe mi familia, y ahora vosotros.', pregunta=u'¿Quién arañó la trampilla por dentro?',
                 si='p:aranazos', o=u'¿Por qué quitaron la campana?'),
            dict(id='abrio', tema=u'quién ha abierto la trampilla, los clavos arrancados o el farol encendido',
                 t=u'La trampilla la abrió ella hace nueve noches. Quería rezarle al campanero y le faltó valor en el '
                   u'último peldaño. El farol es suyo. Desde esa noche suena la campana.',
                 dificultad='normal', ventaja=['p:farol', 'p:vivo'],
                 bien=u'—La abrí yo —dice Bruna, y lo dice mirando el suelo—. Hace nueve noches. Quería rezarle. En el '
                      u'último peldaño se me acabó el valor, y ahí se quedó el farol.',
                 pregunta=u'El farol de abajo es tuyo, ¿verdad?', si='p:farol', o=u'¿Quién ha arrancado los clavos?')],
        niega=u'Bruna se pone a enderezar un banco que ya estaba derecho. —He dicho lo que hay —dice.',
        saluda=u'—Doscientas —dice Bruna—. Cuando se calle.',
        suelta=[u'—¿Qué es exactamente lo que suena?', u'—¿Cuánto hace que no baja nadie?']),
    'sotana': dict(
        nombre=u'El hombre de la sotana', luego=('p:vivo', u'Anselmo'), oficio=u'un cura que no da sombra', g='el', figura='sacristan', fantasma=1, color='#7FA8B8', zona='cripta',
        x=18, y=8, mira=0, si='!anselmo_en_paz !anselmo_caido', edad=71,
        es=u'El fantasma de un sacristán que murió hace cien años. Se parece a Bruna en la boca. Voz de quien lleva mucho '
           u'sin usarla. Repite «no se abre». Le puede la culpa y no quiere decir el nombre del hombre al que encerró.',
        sabe=[u'La puerta del norte no se abre. La selló él.',
              u'Fuera había fiebre, y tenía que hacer algo.',
              u'Guarda el libro del altar y no quiere que nadie lo lea.'],
        calla=[
            dict(id='nombre', tema=u'cómo se llamaba el campanero, qué hizo Anselmo, su culpa o cómo se despide a un campanero',
                 t=u'El campanero se llamaba Tobías Arce. Anselmo lo encerró vivo por miedo a la fiebre. Tobías tocó tres días. '
                   u'Al cuarto, Anselmo le quitó el badajo a la campana. Nadie tocó por él: son tres toques y su nombre.',
                 dificultad='normal', ventaja=['p:vivo', 'p:arce', 'p:abrio', 'p:aranazos'],
                 bien=u'—Se llamaba Tobías Arce —dice, y al decirlo se le arruga la cara entera—. Tocó tres días. Al cuarto le '
                      u'quité el badajo a la campana, porque la seguía oyendo. Nadie tocó por él. Tres toques y el nombre. Eso '
                      u'era todo lo que había que hacer. Se aparta del altar. Donde estaba no queda ni el frío.',
                 pon=['p:nombre', 'p:rito', 'p:vivo', 'p:badajo', 'anselmo_en_paz'],
                 pregunta=u'Tu biznieta me ha contado lo que hiciste. ¿Cómo se llamaba?', si='p:vivo',
                 o=u'¿Qué hay detrás de esa puerta?')],
        niega=u'—No se abre —repite el hombre, más alto. Las velas del altar se encogen.',
        saluda=u'El hombre se vuelve. La boca es la de Bruna. —No se abre —dice—. Esa puerta no se abre.',
        paciencia=2, pierde=u'—No se abre. No se abre. ¡No se abre! Y la sotana se le hincha sin que haya viento.', pelea='anselmo',
        suelta=[u'—¿Quién eres?', u'—¿Qué escribiste en ese libro?']),
}

PELEAS = {
    'nave': dict(
        sala='nave', caja=(6, 7, 14, 11), ruido=1, nombre=u'Los que duermen en la nave',
        texto=u'Entonces suena. No arriba: delante, detrás de la puerta del norte. Una campana da las tres, y con cada golpe '
              u'salta el polvo del suelo. Algo araña la piedra. De los nichos salen los enterrados, con su ropa de domingo. El '
              u'del casco golpea el escudo dos veces, como quien llama a una puerta.',
        malos=[('casco', 9, 8, 180), ('hueso', 6, 9, 90), ('sudario', 14, 12, 270), ('arquero', 13, 7, 200), ('hueso', 7, 13, 60)],
        gana=u'El último se deshace de pie. Queda el eco y un casco que da vueltas en el suelo, cada vez más despacio.',
        pon=['nave_limpia'], comenta=(u'sombra', u'la primera pelea, recién acabada')),
    'osario': dict(
        nombre=u'El montón de huesos', malos=[('hueso', 2, 8, 135), ('sudario', 2, 10, 60)],
        gana=u'Los huesos caen donde estaban, más o menos ordenados. Uno diría que por costumbre.', pon=['osario_limpio']),
    'anselmo': dict(
        nombre=u'El hombre de la sotana', malos=[('espectro', 18, 8, 0)], quita_gente='sotana',
        gana=u'La sotana cae vacía y, antes de tocar el suelo, ya no hay sotana. Queda una llave pequeña junto al cofre, y el '
             u'libro abierto por la misma página.', pon=['anselmo_caido']),
    'campana': dict(
        sala='campana', nombre=u'El campanero', jefe='campanero',
        texto=u'—Uno —dice, y la campana suena sin que nadie la toque. Lo notas en las muelas. A los lados, dos tumbas se abren '
              u'como si alguien hubiera llamado con los nudillos.',
        malos=[('campanero', 10, 4, 180), ('escudo', 7, 3, 150), ('hueso', 13, 3, 210)],
        refuerzo=dict(cada=2, tope=4, maximo=5, quien='hueso', sitios=[(6, 2), (14, 2), (5, 4), (15, 4), (8, 1), (12, 1)],
                      texto=u'La campana suena otra vez, y otra tumba se abre.'),
        gana=u'El campanero cae de rodillas en su surco. —Uno —empieza, y no llega a dos. La campana se raja de arriba abajo. El '
             u'silencio que viene después no es de los que descansan.',
        pon=['acabada', 'por_la_fuerza']),
}

# Las piezas de los malos: ficha del documento, cómo se llama aquí y qué miniatura lleva
MALOS = {
    # 20 es lo más que dan sus dados (2d8 + 4): los que mandan aguantan más
    'casco': dict(srd='Skeleton', nombre=u'Esqueleto del casco', g='el', figura='esqueleto_guerrero', usa=['Shortsword'], arma=u'un hacha', pg=20),
    'escudo': dict(srd='Skeleton', nombre=u'Esqueleto del escudo', g='el', figura='esqueleto_guerrero', usa=['Shortsword'], arma=u'un hacha', pg=20),
    'hueso': dict(srd='Skeleton', nombre=u'Esqueleto', g='el', figura='esqueleto', usa=['Shortsword'], arma=u'una hoja mellada'),
    'sudario': dict(srd='Skeleton', nombre=u'Esqueleto del sudario', g='el', figura='esqueleto', usa=['Shortsword'], arma=u'una hoja mellada'),
    'arquero': dict(srd='Skeleton', nombre=u'Esqueleto ballestero', g='el', figura='esqueleto_arquero', usa=['Shortbow', 'Shortsword'], arma=u'una ballesta'),
    'espectro': dict(srd='Specter', nombre=u'El hombre de la sotana', luego=('p:vivo', u'Anselmo'), g='el', figura='sacristan', fantasma=1, arma=u'las manos, que no pesan'),
    'campanero': dict(srd='Wight', nombre=u'El campanero', luego=('dicho', u'Tobías Arce'), g='el', figura='campanero', escala=1.14, usa=['Necrotic Sword', 'Necrotic Bow'], arma=u'la cuerda',
                   # el segundo golpe del documento es un arco; aquí es la campana, que se oye en toda la sala
                   llama={'Necrotic Sword': u'el gancho', 'Necrotic Bow': u'la campana'}),
}

# LA OTRA FORMA DE ACABARLA. Con el nombre y el rito, en la pelea salen dos cosas que hacer.
RITO = dict(
    pelea='campana', jefe='campanero', pide='p:nombre p:rito', cosa='campana', toques=3, objeto=u'Badajo de bronce',
    tira=(u'Atletismo', 'facil'),
    nombre=u'Decir su nombre', tocar=u'Tocar la campana por él',
    dicho=u'—Tobías Arce. La cuerda que no existe se para. El campanero gira la cabeza, como quien oye a alguien en otra '
          u'habitación, y no levanta más el gancho.',
    toque=[u'Uno. El bronce suena grave y limpio. A los huesos les entra la duda.',
           u'Dos. El campanero suelta la cuerda y se mira las manos.',
           u'Tres. Y el nombre. Tobías Arce cierra los ojos. Lo que quedaba de él se posa en el suelo despacio, como la ceniza '
           u'cuando se para el viento. Los demás se tumban donde están, con cuidado de no molestar.'],
    ahora=u'Ahora, tres toques por él. Uno por ronda: entre uno y otro, el bronce se tiene que callar. Y que nadie le ponga la mano encima.',
    suena=u'La campana aún suena. Hay que dejar que se calle: el siguiente toque, en la otra ronda.',
    falla=u'El golpe resbala en el bronce y sale un ruido de cazo. No vale.',
    pon=['acabada', 'por_el_rito'])

PISTAS = {
    'p:raspado': u'En el libro de entierros hay un nombre raspado, el último del invierno de la fiebre.',
    'p:arce': u'El nombre raspado del libro es «T. Arce, campanero».',
    'p:aranazos': u'La trampilla tiene arañazos de uñas por dentro.',
    'p:cuerda': u'La cuerda de la campana no se rompió: la cortaron.',
    'p:farol': u'El farol de la escalera lleva encendido unas horas. Alguien ha bajado hace poco.',
    'p:surco': u'Unos pies descalzos han ido y venido tanto a la puerta del norte que han hecho surco.',
    'p:plomo': u'La puerta del norte está sellada con plomo por fuera, y al otro lado hay alguien.',
    'p:vivo': u'Anselmo, el bisabuelo de Bruna, encerró vivo al campanero.',
    'p:abrio': u'Bruna abrió la trampilla hace nueve noches. Desde entonces suena.',
    'p:rito': u'A un campanero se le despide con tres toques y su nombre.',
    'p:nombre': u'El campanero se llamaba Tobías Arce.',
    'p:badajo': u'Anselmo le quitó el badajo a la campana. Y aun así suena.',
}

# En lo que uno se fija cuando mira bien y le sale: cosas que ya están escritas y todavía no se han tocado.
# Así una buena ocurrencia lleva siempre a algo de verdad, y el máster no tiene que inventarse un premio.
OJO = {
    'ermita': [
        ('!p:aranazos', u'La trampilla tiene los clavos arrancados hace poco, y la madera está más gastada por debajo que por arriba.'),
        ('!p:cuerda', u'La cuerda de la campana acaba en un corte limpio, no en un hilacho.'),
        ('!p:raspado', u'El libro de entierros se abre solo por una página, de tanto que la han mirado.')],
    'escalera': [
        ('!p:farol', u'El farol encendido no tiene polvo encima. Todo lo demás, sí.'),
        ('!visto:barril_mirar', u'Detrás del barril asoma un trapo limpio.')],
    'nave': [
        ('nave_limpia !p:surco', u'En el polvo hay huellas de pies descalzos que van y vienen de la puerta del norte.'),
        ('nave_limpia !lema', u'El estandarte de la derecha tiene letras bordadas.'),
        ('nave_limpia !ataud_abierto', u'La tapa del ataúd cerrado no ajusta. Con una palanca saldría.'),
        ('nave_limpia !visto:sala:osario', u'Por el hueco del oeste sale olor a hueso viejo.')],
    'osario': [
        ('!pasadizo', u'Las calaveras miran todas a la esquina del norte, y de esa esquina viene aire frío.'),
        ('!llave', u'Entre los huesos asoma una mano cerrada con algo de hierro dentro.')],
    'capilla': [
        ('!p:nombre', u'El libro del altar está escrito a mano y tiene la última hoja mojada.'),
        ('!cofre', u'El cofre tiene la llave puesta.')],
    'pasadizo': [('!visto:sala:campana', u'Al fondo, alguien cuenta en voz baja.')],
}

# Lo que conviene hacer ahora, por orden. Sale en botones: nadie se queda sin saber por dónde seguir.
# El último es el rótulo del botón: ahí no se ve sobre qué cosa es, así que la nombra.
RUMBO = [
    ('acabada', 'cripta', 'escalera_final', u'Subir a contárselo a Bruna'),
    ('!visto:trampilla_mirar', 'ermita', 'trampilla_mirar', u'Mirar la trampilla por debajo'),
    ('!visto:libro_leer', 'ermita', 'libro_leer', u'Hojear el libro de entierros'),
    ('!visto:altar_mirar', 'ermita', 'altar_mirar', u'Mirar el altar'),
    ('!acabada', 'ermita', 'trampilla_bajar', u'Bajar a la cripta'),
    ('!visto:barril_mirar', 'cripta', 'barril_mirar', u'Registrar el barril y las cajas'),
    ('!visto:farol_mirar', 'cripta', 'farol_mirar', u'Mirar el farol encendido'),
    ('visto:sala:osario !llave', 'cripta', 'mano_abrir', u'Abrir la mano cerrada'),
    ('visto:sala:osario !pasadizo', 'cripta', 'calaveras_mirar', u'Averiguar qué miran las calaveras'),
    ('visto:sala:osario !arcon', 'cripta', 'arcon_abrir', u'Abrir el arcón'),
    ('visto:sala:capilla !p:nombre', 'cripta', 'diario_leer', u'Leer el libro del altar'),
    ('!cofre anselmo_en_paz', 'cripta', 'cofre_abrir', u'Abrir el cofre'),
    ('!cofre anselmo_caido', 'cripta', 'cofre_fuerza', u'Reventar el cierre del cofre'),
    ('nave_limpia !norte_abierta !acabada', 'cripta', 'norte_llave', u'Abrir la puerta del norte con la llave'),
    ('nave_limpia !ataud_abierto', 'cripta', 'ataud_abrir', u'Levantar la tapa del ataúd cerrado'),
    ('nave_limpia !lema', 'cripta', 'estandarte_leer', u'Leer los estandartes'),
    ('nave_limpia !norte_abierta !acabada !tiene:Llave de hierro', 'cripta', 'norte_escuchar', u'Pegar la oreja a la puerta del norte'),
]
# y los sitios por los que se sigue, con una casilla a la que ir
CAMINO = [
    ('!visto:sala:nave', 'cripta', u'Seguir por el pasillo', (10, 10)),
    ('visto:sala:nave !nave_limpia', 'cripta', u'Acercarse a los ataúdes', (10, 10)),
    ('nave_limpia !visto:sala:osario', 'cripta', u'Entrar en el hueco del oeste', (4, 10)),
    ('nave_limpia !visto:sala:capilla', 'cripta', u'Abrir la puerta del este', (16, 10)),
    ('pasadizo !visto:sala:pasadizo !acabada', 'cripta', u'Entrar en el pasadizo', (1, 5)),
    ('visto:sala:pasadizo !acabada', 'cripta', u'Seguir por el pasadizo hasta el final', (6, 2)),
    ('norte_abierta !acabada', 'cripta', u'Entrar en la sala de la campana', (10, 5)),
]

CAIDOS = dict(
    texto=u'Te despiertas en un banco de la ermita, con una manta que huele a oveja. Bruna os ha subido a los cuatro, uno a uno, '
          u'y no quiere contar lo que ha visto al hacerlo. Ha pasado un día entero. Faltan la mitad de las monedas: vendas, dice. '
          u'Abajo, la campana ha vuelto a sonar.',
    zona='ermita', sitio=[(6, 6), (5, 7), (7, 7), (6, 8)])

DESCANSO = dict(
    primero=u'Una hora en los bancos de la capilla. Nadie habla mucho. Durn reparte pan, y el pan ayuda.',
    otro=u'Otra hora. A mitad, la campana suena, y esta vez parece que lo hace por vosotros.')

VUELTA = dict(
    texto=u'La ermita está igual y se oye distinta. Es la primera noche en diez en que el silencio no espera nada. Bruna está de '
          u'pie, donde la dejasteis. —¿Ya está? —dice.',
    # (cuál, cómo se dice, qué hay que saber para decirlo así, y cómo se dice si no se sabe)
    elige=[('verdad', u'Contarle quién era y cómo murió', 'p:vivo', u'Contarle lo que habéis visto abajo'), ('silencio', u'Decirle solo que ya no sonará', '', u'')], oro=200)

FINALES = {
    ('por_el_rito', 'verdad'): dict(nombre=u'Tres toques y un nombre', texto=[
        u'Bruna escucha de pie. Cuando acabas, coge el libro de entierros, moja la pluma y escribe encima de lo raspado, con '
        u'letra grande: «Tobías Arce, campanero».',
        u'El domingo suben la campana a la torre entre todo el pueblo. La primera vez toca tres. Desde entonces, en Valdehondo '
        u'nadie se despierta a las tres.']),
    ('por_el_rito', 'silencio'): dict(nombre=u'Lo que no se pregunta', texto=[
        u'Bruna paga y no pregunta, que es su manera de preguntar. El pueblo duerme.',
        u'En el libro de entierros, el último renglón sigue raspado. Cada vez que Bruna pasa por delante pone la mano encima, y no '
        u'sabría decir por qué.']),
    ('por_la_fuerza', 'verdad'): dict(nombre=u'La campana rajada', texto=[
        u'Bruna baja al día siguiente, sola, con una manta. Lo entierra al lado de los otros veintitrés.',
        u'La campana está rajada y no volverá a sonar. Pero algunas noches, a las tres, el pueblo entero se despierta a la vez, y '
        u'nadie sabe qué esperaba oír.']),
    ('por_la_fuerza', 'silencio'): dict(nombre=u'Clavos nuevos', texto=[
        u'Bruna paga y cierra la trampilla con clavos nuevos. La misma madera y el mismo martillo.',
        u'Al iros veis que ha puesto la mano plana encima, como quien comprueba que nada empuja. A las tres de la noche siguiente '
        u'no suena nada. Valdehondo tarda en dormirse.']),
}
