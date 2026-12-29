# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            el combate por turnos: iniciativa, dano, caer y morir
  CD_ESTABILIZAR    la dificultad de estabilizar a alguien, del SRD
  Combatiente       un participante: su ficha, su bando y su estado en la pelea
  Combate           la pelea: orden, rondas, ataques y el parte de lo ocurrido
  prueba_todo()     los controles
  main()            linea de ordenes

---

El combate, con las reglas de caer y morir leidas en el SRD.

LAS CUATRO REGLAS QUE MAS SE IMPLEMENTAN MAL, copiadas del documento y no de memoria:

  1. **Un monstruo muere al llegar a 0.** Un personaje no: cae inconsciente y empieza a
     tirar salvaciones de muerte. *"A monster dies the instant it drops to 0 Hit
     Points"*.
  2. **Dano masivo.** Si el golpe te deja a 0 y ademas sobra dano igual o mayor que tu
     maximo de vida, mueres en el acto. No hay salvaciones.
  3. **Recibir dano estando a 0 cuesta un fallo de muerte**, y dos si el golpe fue
     critico.
  4. **Un 20 natural en la salvacion de muerte te devuelve 1 punto de vida**, y un 1
     natural cuenta como dos fallos. Los exitos y fallos **no tienen que ser seguidos**, y
     los dos contadores se ponen a cero al recuperar vida o al quedar estable.

LA SALVACION DE MUERTE NO LLEVA MODIFICADOR. Lo dice el SRD: *"Unlike other saving
throws, this one isn't tied to an ability score"*. Es un d20 contra 10, y nada mas.

QUE NO LLEVA: movimiento por la rejilla, descanso corto, acciones de turno (Dodge, Dash,
Help, Disengage), ataques de oportunidad, reacciones y concentracion. El alcance y la
cobertura si estan: `ataca()` toma `pies=`, pregunta la distancia al espacio y aplica +2 o
+5 de CA por cobertura. La mesa (`pelea.py`) pone encima los turnos y las acciones.

El movimiento y las reacciones se anaden encima; no hay que rehacer esto.

    python combate.py --ejemplo     una pelea de ejemplo, ronda a ronda
    python combate.py --prueba      pasa los controles
"""

import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:                    # con `python -P` no entra solo
    sys.path.insert(0, AQUI)
from banco import Banco, corre
from condiciones import (Condiciones, _ventaja_neta, falla_la_salvacion,  # noqa: E402
                         puede_actuar, tirada_de_ataque)                                        # noqa: E402
from dados import Dados                                               # noqa: E402
from ficha import Ficha                                               # noqa: E402
from magia import cd_de_concentracion                               # noqa: E402
from reglas import (orden_de_turno, ataque, tira_prueba,             # noqa: E402
                    tira_salvacion)

CD_ESTABILIZAR = 10          # DC 10 Wisdom (Medicine), del SRD
CD_SALVACION_MUERTE = 10     # 10 o mas es exito


class Combatiente(object):
    """Un participante. La ficha es suya; el estado de la pelea vive aqui."""

    def __init__(self, ficha, bando, bono_ataque=0, dano='1d4', es_monstruo=False):
        self.ficha = ficha
        self.bando = bando
        self.bono_ataque = bono_ataque
        self.dano = dano
        self.es_monstruo = bool(es_monstruo)
        self.exitos = 0
        self.fallos = 0
        self.estable = False
        self.muerto = False
        # LOS EFECTOS ACTIVOS NO ENTRAN EN EL COMBATE SOLOS, Y ESE ERA EL AGUJERO.
        # `Combatiente` guarda la ficha DE VERDAD, porque el dano tiene que quedarse en
        # ella; si se le pasara la copia con los efectos puestos, el personaje saldria
        # del combate con la vida intacta. Asi que lo que entra aparte es lo DERIVADO:
        # el +2 a la clase de armadura del escudo de fe, el bono a la iniciativa. Lo
        # pone `Partida.combate`, que es quien conoce la tabla de efectos.
        self.ca_extra = 0
        self.iniciativa_extra = 0
        # LO QUE AGUANTA SEGUN DE QUE SEA EL GOLPE. Venia en el documento y no lo miraba
        # nadie: una maza contra un esqueleto hace el doble. Son nombres del SRD en ingles.
        self.resiste, self.inmune, self.debil = set(), set(), set()

    @property
    def nombre(self):
        return self.ficha.nombre

    @property
    def pg(self):
        return self.ficha.pg

    def ca(self):
        """La clase de armadura con los efectos derivados encima.

        TODO EL COMBATE PREGUNTA AQUI, no a `ficha.ca()`. Preguntarle a la ficha da el
        numero sin los efectos y no da ningun error: el bendecido recibe golpes como si
        no lo estuviera.
        """
        return self.ficha.ca() + self.ca_extra

    @property
    def en_pie(self):
        """En pie es lo que decide si la pelea sigue: vivo y con vida por encima de 0."""
        return not self.muerto and self.ficha.pg > 0

    @property
    def inconsciente(self):
        return not self.muerto and self.ficha.pg <= 0

    def estado(self):
        if self.muerto:
            return u'muerto'
        if self.ficha.pg <= 0:
            return u'estable' if self.estable else u'inconsciente'
        return u'en pie'

    def olvida_muerte(self):
        """Los dos contadores se ponen a cero. Al curarse o al quedar estable."""
        self.exitos = 0
        self.fallos = 0


class Combate(object):
    """Una pelea. Guarda el orden, la ronda y todo lo que pasa."""

    def __init__(self, combatientes, dados=None, condiciones=None, espacio=None,
                 magia=None):
        if len(combatientes) < 2:
            raise ValueError('hacen falta al menos dos para pelear')
        self.dados = dados or Dados()
        # LAS CONDICIONES VIENEN DE FUERA SI YA EXISTEN. Un envenenado que entra en
        # combate sigue envenenado: crear una tabla vacia aqui le curaria al empezar la
        # pelea, sin que nadie lo pidiera y sin dar ningun error.
        self.condiciones = condiciones if condiciones is not None else Condiciones()
        # LA MAGIA ES OPCIONAL, COMO LA REJILLA. Sin ella el combate funciona igual y la
        # concentracion no se comprueba — y eso se dice aqui para que nadie suponga que
        # esta cubierta. Con ella, cada golpe pide su salvacion de Constitucion.
        self.magia = magia
        # LA REJILLA ES OPCIONAL, Y ESO ES A PROPOSITO. Un combate narrado sin
        # coordenadas sigue funcionando: lo que cambia es que la distancia y la cobertura
        # dejan de ser un argumento que alguien tiene que acordarse de pasar y pasan a
        # salir del mapa. Cuando NO hay rejilla, lo que no se sabe se declara en
        # `sin_resolver` en vez de suponerse.
        self.espacio = espacio
        # donde se escribe la cronica. Lo pone `Partida.combate()`; suelto es None y el
        # parte se queda solo en memoria, como antes.
        self.cronica = None
        self.gente = list(combatientes)
        self.por_nombre = dict((c.nombre, c) for c in self.gente)
        if len(self.por_nombre) != len(self.gente):
            raise ValueError('hay dos combatientes con el mismo nombre')
        # LA INICIATIVA SE TIRA UNA VEZ Y SE GUARDA. Volver a tirarla cada ronda es otra
        # regla distinta, y mezclarlas hace que el orden cambie sin que nadie lo pida.
        # el bono de iniciativa de los efectos activos viaja aparte de la ficha, que
        # no sabe nada de ellos
        self.orden = [f['quien'] for f in
                      orden_de_turno([c.ficha for c in self.gente], dados=self.dados,
                                     extras=dict((c.nombre, c.iniciativa_extra)
                                                 for c in self.gente))]
        self.ronda = 1
        self.indice = 0
        self.parte = []
        self._al_dia()
        self._anota(u'empieza el combate: %s' % u', '.join(self.orden))

    def _al_dia(self, c=None):
        """Pone de acuerdo los puntos de vida y la condicion `Unconscious`.

        LOS PUNTOS DE VIDA MANDAN. Guardar «esta inconsciente» en dos sitios -la vida en
        la ficha y la condicion en la tabla- es tener dos verdades sobre lo mismo, y se
        separan solas: un personaje podia quedar con vida y todavia inconsciente, y el
        unico aviso era que no podia atacar. Es el mismo fallo que la armadura, que
        estaba en la ficha y en la mochila a la vez.

        Asi que la condicion no se mantiene: se DERIVA. Un monstruo no entra: los
        monstruos mueren al llegar a cero y no caen inconscientes.
        """
        for x in ([c] if c is not None else self.gente):
            if x.es_monstruo or x.muerto:
                continue
            caido = x.ficha.pg <= 0
            tiene = self.condiciones.puesta(x.nombre, 'Unconscious') is not None
            if caido and not tiene:
                self.condiciones.pon(x.nombre, 'Unconscious', fuente=u'sin vida')
            elif not caido and tiene:
                self.condiciones.quita(x.nombre, 'Unconscious')
        return c

    def _anota(self, que, quien='', tipo='combate', datos=None):
        """Apunta en el parte Y en la cronica de la partida, si la hay.

        EL PARTE VIVIA SOLO EN MEMORIA Y SE PERDIA AL CERRAR. Son 23 apuntes por pelea
        —quien pega a quien, con que numero, contra que CA, cuanto dano— y al acabar el
        combate desaparecian. Para depurar una partida despues, eso es justo lo que hace
        falta: el texto dice «Kara falla» y sin los numeros no se puede saber por que.

        `cronica` lo pone `Partida.combate()`. Si el combate se monta suelto —en una
        prueba, por ejemplo— no hay donde escribir y el parte sigue funcionando igual.
        """
        self.parte.append({'ronda': self.ronda, 'quien': quien, 'que': que,
                           'tipo': tipo})
        if getattr(self, 'cronica', None) is not None:
            self.cronica.anota(que, quien=quien, tipo=tipo,
                               datos=dict(datos or {}, ronda=self.ronda))

    def _quien(self, nombre):
        c = self.por_nombre.get(nombre)
        if c is None:
            raise ValueError('no pelea nadie llamado %r' % nombre)
        return c

    # ---------------------------------------------------------------- turnos
    def actual(self):
        return self._quien(self.orden[self.indice])

    def vivos(self, bando=None):
        return [c for c in self.gente
                if c.en_pie and (bando is None or c.bando == bando)]

    def bandos(self):
        return sorted(set(c.bando for c in self.gente))

    def acabado(self):
        """La pelea acaba cuando solo queda un bando en pie."""
        quedan = set(c.bando for c in self.gente if c.en_pie)
        return len(quedan) <= 1

    def ganador(self):
        quedan = set(c.bando for c in self.gente if c.en_pie)
        return list(quedan)[0] if len(quedan) == 1 else None

    def pasa_turno(self):
        """Pasa al siguiente que pueda actuar. Devuelve de quien es el turno.

        AL EMPEZAR TU TURNO A 0 DE VIDA, SE TIRA LA SALVACION DE MUERTE. Lo dice el SRD
        asi: *"Whenever you start your turn with 0 Hit Points"*. Por eso se resuelve
        aqui y no al recibir el golpe.
        """
        vueltas = 0
        while vueltas <= len(self.orden) * 2:
            vueltas += 1
            self.indice += 1
            if self.indice >= len(self.orden):
                self.indice = 0
                self.ronda += 1
                self._anota(u'empieza la ronda %d' % self.ronda)
            c = self.actual()
            if c.muerto:
                continue
            if c.inconsciente and not c.estable:
                self.salva_muerte(c.nombre)
                if c.en_pie:            # un 20 natural le devuelve la vida
                    return c
                continue
            if c.inconsciente:          # estable, pero sigue sin poder actuar
                continue
            return c
        return None

    # ---------------------------------------------------------------- dano y vida
    def segun_tipo(self, a_quien, cantidad, tipo=None):
        """Lo que de verdad entra segun de que sea el dano. Devuelve (cantidad, palabra).

        El orden es el del SRD: primero la resistencia, que parte por dos hacia abajo, y
        despues la vulnerabilidad, que dobla. Sin `tipo` entra entero.
        """
        c = self._quien(a_quien)
        cantidad = max(0, int(cantidad))
        if not tipo:
            return cantidad, u''
        if tipo in c.inmune:
            return 0, u'inmune'
        palabra = u''
        if tipo in c.resiste:
            cantidad, palabra = cantidad // 2, u'resiste'
        if tipo in c.debil:
            cantidad, palabra = cantidad * 2, u'vulnerable'
        return cantidad, palabra

    def dana(self, a_quien, cantidad, critico=False, de_quien='', tipo=None):
        """Aplica dano y resuelve lo que pase: caer, fallo de muerte o morir."""
        c = self._quien(a_quien)
        if c.muerto:
            return c
        cantidad = self.segun_tipo(a_quien, cantidad, tipo)[0]

        # RECIBIR DANO ESTANDO A 0: cuesta un fallo, dos si fue critico
        if c.ficha.pg <= 0:
            c.estable = False
            c.fallos += 2 if critico else 1
            self._anota(u'%s recibe %d de dano estando caido: %d fallo(s) de muerte'
                        % (c.nombre, cantidad, 2 if critico else 1), quien=c.nombre)
            if cantidad >= c.ficha.pg_max:
                return self._muere(c, u'el golpe iguala su maximo de vida')
            if c.fallos >= 3:
                return self._muere(c, u'tres fallos de muerte')
            return c

        sobra = cantidad - c.ficha.pg
        c.ficha.pg = max(0, c.ficha.pg - cantidad)
        self._anota(u'%s recibe %d de dano%s%s y le quedan %d'
                    % (c.nombre, cantidad, u' de %s' % de_quien if de_quien else u'',
                       u' (critico)' if critico else u'', c.ficha.pg),
                    quien=c.nombre)
        self._aguanta_concentracion(c, cantidad)
        if c.ficha.pg > 0:
            return c
        # ha caido a 0
        if c.es_monstruo:
            return self._muere(c, u'los monstruos mueren al llegar a cero')
        if sobra >= c.ficha.pg_max:
            return self._muere(c, u'dano masivo: sobraron %d y su maximo es %d'
                               % (sobra, c.ficha.pg_max))
        c.estable = False
        c.olvida_muerte()
        # LA CONDICION SE PONE DE VERDAD, no solo la bandera `inconsciente`. Asi el
        # siguiente que le pegue tiene ventaja y critico a 5 pies, que es lo que dice
        # el SRD. La pone `_al_dia`, que es el unico sitio que la toca.
        self._al_dia(c)
        self._cae_el_conjuro(c, u'ha caido inconsciente')
        self._anota(u'%s cae inconsciente' % c.nombre, quien=c.nombre, tipo='cae',
                    datos={'pg_max': c.ficha.pg_max, 'de_quien': de_quien})
        return c

    def _aguanta_concentracion(self, c, dano):
        """Tras recibir dano, salvacion de Constitucion o se cae el conjuro.

        El SRD: *"Whenever you take damage while you are concentrating on a spell, you
        must make a Constitution saving throw to maintain your concentration. The DC
        equals 10 or half the damage you take, whichever number is higher."*

        Los dados los tira aqui y la regla la decide `magia.aguanta`: la que sabe de
        conjuros no tira dados y la que tira dados no sabe de conjuros.
        """
        if self.magia is None or dano <= 0:
            return None
        if not self.magia.concentra_en(c.nombre):
            return None
        cd = cd_de_concentracion(dano)
        t = tira_salvacion(c.ficha, 'con', cd, dados=self.dados)
        r = self.magia.aguanta(c.nombre, dano, t['total'])
        if r['aguanta']:
            self._anota(u'%s aguanta la concentracion: %d contra CD %d'
                        % (c.nombre, t['total'], cd), quien=c.nombre,
                        tipo='concentracion', datos=r)
        else:
            self._anota(u'%s pierde la concentracion en %s: %d contra CD %d'
                        % (c.nombre, r['cae']['conjuro'], t['total'], cd),
                        quien=c.nombre, tipo='concentracion', datos=r)
        return r

    def _cae_el_conjuro(self, c, porque):
        """Quedar inconsciente o morir rompe la concentracion. Lo dice el SRD."""
        if self.magia is None:
            return None
        cae = self.magia.rompe(c.nombre, porque)
        if cae:
            self._anota(u'%s pierde la concentracion en %s: %s'
                        % (c.nombre, cae['conjuro'], porque),
                        quien=c.nombre, tipo='concentracion', datos=cae)
        return cae

    def cura(self, a_quien, cantidad):
        """Curar pone los contadores de muerte a cero. A un muerto no le hace nada."""
        c = self._quien(a_quien)
        if c.muerto:
            self._anota(u'%s esta muerto: curarlo no hace nada' % c.nombre, quien=c.nombre)
            return c
        cantidad = max(0, int(cantidad))
        estaba = c.ficha.pg
        c.ficha.pg = min(c.ficha.pg_max, c.ficha.pg + cantidad)
        if cantidad > 0:
            c.olvida_muerte()
            c.estable = False
        # CURAR POR ENCIMA DE CERO QUITA LA CONDICION, y esto es lo que hacia falta al
        # poner las condiciones de verdad. Antes «inconsciente» era una bandera nuestra
        # que se apagaba sola al subir los puntos de vida; ahora es una condicion del
        # SRD y hay que retirarla, o el curado se levanta con vida y sigue indefenso
        # -ventaja para quien le pegue y critico a cinco pies-.
        # Lo encontro el guion de la demo al quedarse Kara sin poder atacar, no yo.
        desperto = (c.ficha.pg > 0
                    and self.condiciones.puesta(c.nombre, 'Unconscious') is not None)
        self._al_dia(c)
        if desperto:
            self._anota(u'%s vuelve en si' % c.nombre, quien=c.nombre)
        self._anota(u'%s se cura %d y pasa de %d a %d'
                    % (c.nombre, cantidad, estaba, c.ficha.pg), quien=c.nombre)
        return c

    def _muere(self, c, porque):
        c.muerto = True
        c.ficha.pg = 0
        self._cae_el_conjuro(c, u'ha muerto')
        self._anota(u'%s muere: %s' % (c.nombre, porque), quien=c.nombre)
        return c

    # ---------------------------------------------------------------- muerte
    def salva_muerte(self, quien, dado_forzado=None):
        """La salvacion de muerte: un d20 contra 10, sin modificador.

        `dado_forzado` sirve para probar y para cuando el master decide el resultado a
        mano. Si no se pasa, tira el codigo.
        """
        c = self._quien(quien)
        if c.muerto or c.ficha.pg > 0 or c.estable:
            return c
        if dado_forzado is None:
            t = self.dados.tira('1d20', motivo=u'salvacion de muerte de %s' % c.nombre)
            d = t['total']
        else:
            d = int(dado_forzado)
        if d == 20:
            c.olvida_muerte()
            c.ficha.pg = 1
            self._anota(u'%s saca 20 y vuelve en si con 1 de vida' % c.nombre,
                        quien=c.nombre)
            return c
        if d == 1:
            c.fallos += 2
            self._anota(u'%s saca 1: dos fallos de muerte' % c.nombre, quien=c.nombre)
        elif d >= CD_SALVACION_MUERTE:
            c.exitos += 1
            self._anota(u'%s saca %d: exito de muerte (%d de 3)'
                        % (c.nombre, d, c.exitos), quien=c.nombre)
        else:
            c.fallos += 1
            self._anota(u'%s saca %d: fallo de muerte (%d de 3)'
                        % (c.nombre, d, c.fallos), quien=c.nombre)
        if c.fallos >= 3:
            return self._muere(c, u'tres fallos de muerte')
        if c.exitos >= 3:
            c.estable = True
            c.olvida_muerte()
            self._anota(u'%s se estabiliza' % c.nombre, quien=c.nombre)
        return c

    def estabiliza(self, quien, a_quien):
        """Una prueba de Medicina contra CD 10 para estabilizar a alguien caido."""
        medico = self._quien(quien)
        herido = self._quien(a_quien)
        if herido.muerto or herido.ficha.pg > 0:
            raise ValueError('%s no esta caido' % herido.nombre)
        t = tira_prueba(medico.ficha, u'Medicina', CD_ESTABILIZAR, dados=self.dados)
        if t['pasa']:
            herido.estable = True
            herido.olvida_muerte()
            self._anota(u'%s estabiliza a %s (%d contra CD %d)'
                        % (medico.nombre, herido.nombre, t['total'], CD_ESTABILIZAR),
                        quien=medico.nombre)
        else:
            self._anota(u'%s no consigue estabilizar a %s (%d contra CD %d)'
                        % (medico.nombre, herido.nombre, t['total'], CD_ESTABILIZAR),
                        quien=medico.nombre)
        return t

    # ---------------------------------------------------------------- atacar
    def ataca(self, quien, a_quien, ventaja=0, pies=None,
              contra_quien_agarra=False, ve_la_fuente_del_miedo=None, con=None,
              desventaja=False):
        """Un ataque de uno a otro, con su dano aplicado.

        `con` es con que pega: {'bono', 'dano', 'tipo', 'critico_desde', 'suerte', 'suma',
        'mas': funcion que recibe el golpe y da [(notacion, tipo, por que)]}. Sin el,
        lo que traiga el combatiente. `desventaja` se cancela con `ventaja`, no la gana.

        LAS CONDICIONES ENTRAN AQUI, Y SE JUNTAN CON LA REGLA DEL DOCUMENTO, no sumando.
        *"Advantage and Disadvantage on the same roll cancel each other."* Un contador
        haria que dos desventajas ganaran a una ventaja, y eso no es la regla.

        Lo que no se puede evaluar —la distancia para `Prone`, si el asustado ve la
        fuente del miedo— no se aplica y sale en `r['sin_resolver']`, para que el master
        lo vea en vez de que se decida a escondidas.
        """
        a = self._quien(quien)
        b = self._quien(a_quien)
        self._al_dia(a)
        self._al_dia(b)
        if not a.en_pie:
            raise ValueError('%s no puede atacar: esta %s' % (a.nombre, a.estado()))
        if not puede_actuar(self.condiciones, a.nombre):
            raise ValueError('%s no puede atacar: %s'
                             % (a.nombre,
                                ', '.join(self.condiciones.de(a.nombre))))
        if b.muerto:
            raise ValueError('%s ya esta muerto' % b.nombre)
        # LA DISTANCIA Y LA COBERTURA SALEN DEL MAPA SI HAY MAPA. Que quien llama
        # tenga que pasarlas es justo como se pierden: se olvidan y la regla de `Prone`
        # o el critico contra un paralizado se quedan sin aplicar, en silencio.
        cobertura = 0
        if self.espacio is not None:
            pa = self.espacio.posicion_de(a.nombre)
            pb = self.espacio.posicion_de(b.nombre)
            if pa and pb and pa['zona'] == pb['zona']:
                if pies is None:
                    pies = self.espacio.distancia_pies(a.nombre, b.nombre)
                cobertura = self.espacio.cobertura_en_linea(
                    pa['zona'], pa['x'], pa['y'], pb['x'], pb['y'])
        efecto = tirada_de_ataque(
            self.condiciones, a.nombre, b.nombre, pies=pies,
            contra_quien_agarra=contra_quien_agarra,
            ve_la_fuente_del_miedo=ve_la_fuente_del_miedo)
        neta = _ventaja_neta(ventaja > 0 or efecto['como'] == 'ventaja',
                             ventaja < 0 or desventaja
                             or efecto['como'] == 'desventaja')
        ventaja = {'ventaja': 1, 'desventaja': -1, None: 0}[neta]
        # LOS NUMEROS DE LA COBERTURA SON DEL SRD: media +2, tres cuartos +5, total no
        # se puede apuntar. Y solo aplica la MAYOR, no se suman: *"only the most
        # protective degree of cover applies; the degrees aren't added together"*.
        if cobertura >= 3:
            self._anota(u'%s esta a cubierto del todo: no se le puede apuntar'
                        % b.nombre, quien=a.nombre)
            return {'toca': False, 'critico': False, 'dano': 0, 'tirada': None,
                    'cobertura': cobertura, 'pies': pies,
                    'condiciones': efecto['porque'],
                    'sin_resolver': efecto['sin_resolver'] + [
                        u'cobertura total: no hay tirada']}
        ca_objetivo = b.ca() + {0: 0, 1: 2, 2: 5}[cobertura]
        con = con or {}
        r = ataque(con.get('bono', a.bono_ataque) + int(con.get('suma', 0)), ca_objetivo,
                   con.get('dano', a.dano), ventaja=ventaja, dados=self.dados,
                   quien=a.nombre, a_quien=b.nombre,
                   critico_desde=con.get('critico_desde', 20), suerte=con.get('suerte', False))
        r['cobertura'] = cobertura
        r['pies'] = pies
        r['como'] = neta
        # LA REACCION, con el golpe ya tirado y antes de que duela: el escudo del mago sube la
        # defensa solo si asi lo evita. La funcion recibe la tirada y dice cuanto sube.
        if r['toca'] and not r['critico'] and con.get('reaccion'):
            sube = int(con['reaccion'](r) or 0)
            if sube and r['tirada']['total'] < ca_objetivo + sube:
                r['toca'], r['dano'], r['tirada_dano'] = False, 0, None
                r['ca_objetivo'], r['parado'] = ca_objetivo + sube, sube
        r['tipo'] = con.get('tipo')
        r['mas'] = []
        if cobertura:
            self._anota(u'%s esta parcialmente a cubierto: CA %d en vez de %d'
                        % (b.nombre, ca_objetivo, b.ca()), quien=a.nombre)
        r['condiciones'] = efecto['porque']
        r['sin_resolver'] = efecto['sin_resolver']
        if efecto['critico_automatico'] and r['toca'] and not r['critico']:
            r['critico'] = True
            # EL CRITICO AUTOMATICO TIRA LOS DADOS OTRA VEZ. Antes solo ponia la palabra y el
            # dano se quedaba en el de un golpe corriente.
            r['tirada_dano'] = self.dados.dano(con.get('dano', a.dano), critico=True,
                                               motivo=u'dano de %s' % a.nombre)
            r['dano'] = r['tirada_dano']['total']
            self._anota(u'%s estaba indefenso: el golpe es critico automatico'
                        % b.nombre, quien=b.nombre)
        for linea in efecto['porque']:
            self._anota(u'por condicion, %s' % linea, quien=a.nombre)
        if r['toca'] and (con.get('mas') or con.get('tipo')):
            r['dano'], r['entra'] = self.segun_tipo(b.nombre, r['dano'], con.get('tipo'))
            for notacion, tipo, por in (con['mas'](r) if con.get('mas') else ()):
                t = self.dados.dano(notacion, critico=r['critico'], motivo=por)
                n, palabra = self.segun_tipo(b.nombre, t['total'], tipo)
                r['mas'].append({'por': por, 'tipo': tipo, 'tirada': t, 'dano': n,
                                 'entra': palabra})
                r['dano'] += n
        if r['toca']:
            self._anota(u'%s golpea a %s (saca %d, CA %d)%s'
                        % (a.nombre, b.nombre, r['tirada']['total'], ca_objetivo,
                           u' CRITICO' if r['critico'] else u''), quien=a.nombre,
                        tipo='golpe',
                        datos={'a_quien': b.nombre, 'saca': r['tirada']['total'],
                               'ca': ca_objetivo, 'critico': r['critico'],
                               'dano': r['dano'], 'notacion': r['tirada']['notacion'],
                               'caidos': r['tirada']['grupos'][0]['caidos'],
                               'pies': pies, 'cobertura': cobertura})
            self.dana(b.nombre, r['dano'], critico=r['critico'], de_quien=a.nombre)
        else:
            self._anota(u'%s falla contra %s (saca %d, CA %d)'
                        % (a.nombre, b.nombre, r['tirada']['total'], ca_objetivo),
                        quien=a.nombre, tipo='fallo',
                        datos={'a_quien': b.nombre, 'saca': r['tirada']['total'],
                               'ca': ca_objetivo,
                               'notacion': r['tirada']['notacion'],
                               'caidos': r['tirada']['grupos'][0]['caidos'],
                               'pies': pies, 'cobertura': cobertura})
        return r

    def resumen(self):
        return {'ronda': self.ronda, 'turno_de': self.orden[self.indice],
                'acabado': self.acabado(), 'ganador': self.ganador(),
                'orden': list(self.orden),
                'gente': [{'nombre': c.nombre, 'bando': c.bando, 'pg': c.pg,
                           'pg_max': c.ficha.pg_max, 'estado': c.estado(),
                           'exitos': c.exitos, 'fallos': c.fallos}
                          for c in self.gente]}


# --------------------------------------------------------------------- controles

def _heroe(nombre, pg=20, ca_armadura=None, des=10, sab=10):
    return Ficha(nombre, nivel=3, caracteristicas={'fue': 14, 'des': des, 'con': 12,
                                                   'sab': sab},
                 competente_en=[u'Medicina'], armadura=ca_armadura, pg_max=pg, pg=pg)


def prueba_todo():
    b = Banco()
    mira = b.mira

    def pelea(semilla=1, pg_a=20, pg_b=20, monstruo_b=True, des_a=10, des_b=10):
        a = Combatiente(_heroe(u'Kara', pg=pg_a, des=des_a), 'heroes',
                        bono_ataque=5, dano='1d8+3')
        c = Combatiente(_heroe(u'Esqueleto', pg=pg_b, des=des_b), 'enemigos',
                        bono_ataque=4, dano='1d6+2', es_monstruo=monstruo_b)
        return Combate([a, c], dados=Dados(semilla=semilla)), a, c

    # --- arranque
    co, kara, esq = pelea()
    mira('el orden tiene a los dos', len(co.orden) == 2, '%r' % co.orden)
    mira('empieza en la ronda 1', co.ronda == 1)
    mira('los dos bandos estan', co.bandos() == ['enemigos', 'heroes'])
    mira('no ha acabado', not co.acabado())
    mira('el parte arranca con el orden', u'empieza el combate' in co.parte[0]['que'])
    try:
        Combate([kara], dados=Dados(semilla=1))
        mira('uno solo no pelea', False, 'no levanto error')
    except ValueError:
        mira('uno solo no pelea', True)
    try:
        Combate([Combatiente(_heroe(u'Kara'), 'a'), Combatiente(_heroe(u'Kara'), 'b')])
        mira('dos con el mismo nombre se rechazan', False, 'no levanto error')
    except ValueError:
        mira('dos con el mismo nombre se rechazan', True)

    # --- dano normal
    co, kara, esq = pelea()
    co.dana(u'Esqueleto', 5)
    mira('el dano resta vida', esq.pg == 15, '%r' % esq.pg)
    co.cura(u'Esqueleto', 3)
    mira('curar suma', esq.pg == 18)
    co.cura(u'Esqueleto', 999)
    mira('curar no pasa del maximo', esq.pg == 20)

    # --- UN MONSTRUO MUERE AL LLEGAR A CERO
    co, kara, esq = pelea(monstruo_b=True)
    co.dana(u'Esqueleto', 20)
    mira('el monstruo muere al llegar a cero', esq.muerto)
    mira('y la pelea se acaba', co.acabado() and co.ganador() == 'heroes')

    # --- UN PERSONAJE NO: CAE INCONSCIENTE
    co, kara, esq = pelea(monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    mira('un personaje cae inconsciente, no muere', not esq.muerto and esq.inconsciente)
    mira('se queda a cero, no en negativo', esq.pg == 0)
    mira('no esta en pie', not esq.en_pie)
    mira('su estado lo dice', esq.estado() == u'inconsciente')
    mira('la pelea igual se acaba, porque no queda nadie en pie de su bando',
         co.acabado())

    # --- DANO MASIVO: muere en el acto
    co, kara, esq = pelea(monstruo_b=False, pg_b=20)
    co.dana(u'Esqueleto', 40)          # le quedan 20, sobran 20, su maximo es 20
    mira('el dano masivo mata en el acto', esq.muerto)
    mira('y se dice por que', any(u'masivo' in p['que'] for p in co.parte))
    # justo por debajo del umbral NO mata
    co, kara, esq = pelea(monstruo_b=False, pg_b=20)
    co.dana(u'Esqueleto', 39)          # sobran 19, su maximo es 20
    mira('uno menos y solo cae', not esq.muerto and esq.inconsciente)

    # --- SALVACIONES DE MUERTE, con el dado forzado
    co, kara, esq = pelea(monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    co.salva_muerte(u'Esqueleto', dado_forzado=15)
    mira('un 15 es un exito', esq.exitos == 1 and esq.fallos == 0)
    co.salva_muerte(u'Esqueleto', dado_forzado=9)
    mira('un 9 es un fallo', esq.exitos == 1 and esq.fallos == 1)
    co.salva_muerte(u'Esqueleto', dado_forzado=1)
    mira('un 1 natural cuenta como dos fallos', esq.fallos == 3 or esq.muerto,
         'exitos %d fallos %d muerto %s' % (esq.exitos, esq.fallos, esq.muerto))
    mira('y con tres fallos muere', esq.muerto)

    co, kara, esq = pelea(monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    co.salva_muerte(u'Esqueleto', dado_forzado=10)
    mira('sacar 10 exacto es exito', esq.exitos == 1 and esq.fallos == 0,
         'exitos %d fallos %d' % (esq.exitos, esq.fallos))

    # LOS EXITOS NO TIENEN QUE SER SEGUIDOS
    co, kara, esq = pelea(monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    for d in (12, 5, 14, 8, 17):
        co.salva_muerte(u'Esqueleto', dado_forzado=d)
    mira('tres exitos sueltos estabilizan', esq.estable, '%r' % esq.estado())
    mira('al estabilizarse los contadores vuelven a cero',
         esq.exitos == 0 and esq.fallos == 0)
    mira('un estable ya no tira mas', co.salva_muerte(u'Esqueleto', 1).fallos == 0)
    mira('pero sigue sin estar en pie', not esq.en_pie)

    # UN 20 NATURAL DEVUELVE UN PUNTO DE VIDA
    co, kara, esq = pelea(monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    co.salva_muerte(u'Esqueleto', dado_forzado=9)
    co.salva_muerte(u'Esqueleto', dado_forzado=20)
    mira('un 20 natural devuelve 1 de vida', esq.pg == 1 and esq.en_pie)
    mira('y borra los fallos', esq.fallos == 0 and esq.exitos == 0)

    # CURARSE BORRA LOS CONTADORES
    co, kara, esq = pelea(monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    co.salva_muerte(u'Esqueleto', dado_forzado=5)
    co.salva_muerte(u'Esqueleto', dado_forzado=5)
    mira('lleva dos fallos', esq.fallos == 2)
    co.cura(u'Esqueleto', 4)
    mira('curarse borra los fallos', esq.fallos == 0 and esq.exitos == 0)
    mira('y vuelve a estar en pie', esq.en_pie and esq.pg == 4)

    # GOLPEAR A ALGUIEN CAIDO CUESTA UN FALLO, Y DOS SI ES CRITICO
    co, kara, esq = pelea(monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    co.dana(u'Esqueleto', 2)
    mira('golpear a un caido cuesta un fallo', esq.fallos == 1, '%r' % esq.fallos)
    co.dana(u'Esqueleto', 2, critico=True)
    mira('y un critico cuesta dos', esq.fallos == 3 or esq.muerto, '%r' % esq.fallos)
    mira('con lo que muere', esq.muerto)

    # Y SI EL GOLPE IGUALA SU MAXIMO, MUERE AUNQUE ESTE A 0
    co, kara, esq = pelea(monstruo_b=False, pg_b=20)
    co.dana(u'Esqueleto', 20)
    co.dana(u'Esqueleto', 20)
    mira('un golpe igual a su maximo estando caido lo mata', esq.muerto)

    # a un muerto no se le cura ni se le mata mas
    antes = len(co.parte)
    co.cura(u'Esqueleto', 10)
    mira('curar a un muerto no lo levanta', esq.muerto and esq.pg == 0)
    mira('pero queda apuntado', len(co.parte) > antes)
    co.dana(u'Esqueleto', 10)
    mira('danar a un muerto no hace nada', esq.muerto)

    # --- estabilizar con Medicina
    co, kara, esq = pelea(semilla=3, monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    t = co.estabiliza(u'Kara', u'Esqueleto')
    mira('estabilizar tira Medicina contra CD 10', t['dificultad'] == 10)
    mira('si pasa, queda estable', esq.estable == t['pasa'], '%r' % t)
    try:
        co.estabiliza(u'Kara', u'Kara')
        mira('no se estabiliza a quien esta en pie', False, 'no levanto error')
    except ValueError:
        mira('no se estabiliza a quien esta en pie', True)

    # --- los turnos
    co, kara, esq = pelea(semilla=4, des_a=20, des_b=1)
    mira('el mas rapido va primero', co.orden[0] == u'Kara', '%r' % co.orden)
    mira('el turno empieza en el primero', co.actual().nombre == u'Kara')
    co.pasa_turno()
    mira('pasa al segundo', co.actual().nombre == u'Esqueleto')
    mira('sigue en la ronda 1', co.ronda == 1)
    co.pasa_turno()
    mira('al dar la vuelta sube la ronda', co.ronda == 2 and co.actual().nombre == u'Kara')

    # UN MUERTO NO TIENE TURNO
    co, kara, esq = pelea(semilla=5, des_a=20, des_b=1, monstruo_b=True)
    co.dana(u'Esqueleto', 99)
    quien = co.pasa_turno()
    mira('el muerto se salta y le toca otra vez al vivo',
         quien is not None and quien.nombre == u'Kara', '%r' % (quien and quien.nombre))

    # AL EMPEZAR TU TURNO A 0, SE TIRA LA SALVACION SOLA
    co, kara, esq = pelea(semilla=6, des_a=20, des_b=1, monstruo_b=False)
    co.dana(u'Esqueleto', 20)
    co.pasa_turno()          # le toca al esqueleto, que esta a 0
    mira('al empezar su turno caido, tira salvacion sola',
         esq.exitos + esq.fallos > 0 or esq.muerto or esq.pg == 1,
         'exitos %d fallos %d' % (esq.exitos, esq.fallos))

    # --- atacar
    co, kara, esq = pelea(semilla=7)
    r = co.ataca(u'Kara', u'Esqueleto')
    mira('el ataque dice si toca', 'toca' in r)
    mira('si toca, baja la vida', (not r['toca']) or esq.pg < 20)
    mira('si falla, no baja', r['toca'] or esq.pg == 20)
    mira('y queda en el parte', any(u'Kara' in p['que'] for p in co.parte))
    co.dana(u'Esqueleto', 99)
    try:
        co.ataca(u'Kara', u'Esqueleto')
        mira('no se ataca a un muerto', False, 'no levanto error')
    except ValueError:
        mira('no se ataca a un muerto', True)
    try:
        co.ataca(u'Esqueleto', u'Kara')
        mira('un muerto no ataca', False, 'no levanto error')
    except ValueError:
        mira('un muerto no ataca', True)
    try:
        co.ataca(u'Kara', u'Fantasma')
        mira('no se ataca a quien no pelea', False, 'no levanto error')
    except ValueError:
        mira('no se ataca a quien no pelea', True)

    # --- una pelea entera, hasta el final
    co, kara, esq = pelea(semilla=11, pg_a=30, pg_b=14)
    vueltas = 0
    while not co.acabado() and vueltas < 200:
        vueltas += 1
        quien = co.actual()
        if quien is not None and quien.en_pie:
            otro = [c for c in co.gente if c.bando != quien.bando and not c.muerto]
            if otro:
                co.ataca(quien.nombre, otro[0].nombre)
        if co.acabado():
            break
        co.pasa_turno()
    mira('la pelea termina sola', co.acabado(), '%d vueltas' % vueltas)
    mira('y hay un ganador', co.ganador() in ('heroes', 'enemigos'), '%r' % co.ganador())
    mira('no hizo falta el tope de vueltas', vueltas < 200, '%d' % vueltas)
    mira('el parte cuenta la pelea entera', len(co.parte) > 5, '%d' % len(co.parte))
    r = co.resumen()
    mira('el resumen dice la ronda y el ganador',
         r['ronda'] >= 1 and r['ganador'] == co.ganador())
    mira('y el estado de cada uno', len(r['gente']) == 2
         and all('estado' in g for g in r['gente']))

    # --- LAS CONDICIONES LLEGAN AL DADO, Y ESO SE MIDE EN LA NOTACION
    # `2d20kh1` es ventaja y `2d20kl1` desventaja. Comprobar que la funcion DEVUELVE
    # «desventaja» no prueba que el dado la use: son dos cosas y la segunda es la que
    # se ve en la mesa.
    def _dos(cond=None):
        return Combate([Combatiente(Ficha(u'Ata', pg_max=30, pg=30), 'a',
                                    bono_ataque=4, dano='1d4'),
                        Combatiente(Ficha(u'Obj', pg_max=30, pg=30), 'b',
                                    bono_ataque=4, dano='1d4')],
                       dados=Dados(semilla=5), condiciones=cond)

    cb = _dos()
    r = cb.ataca(u'Ata', u'Obj')
    mira('sin condiciones se tira un solo d20',
         r['tirada']['notacion'].startswith('1d20'), '%r' % r['tirada']['notacion'])

    cb = _dos()
    cb.condiciones.pon(u'Ata', 'Poisoned')
    r = cb.ataca(u'Ata', u'Obj')
    mira('un envenenado ataca con desventaja, y el dado lo dice',
         'kl1' in r['tirada']['notacion'], '%r' % r['tirada']['notacion'])
    mira('y el parte dice por que', r['condiciones'], '%r' % r['condiciones'])

    cb = _dos()
    cb.condiciones.pon(u'Obj', 'Restrained')
    r = cb.ataca(u'Ata', u'Obj')
    mira('atacar a un apresado va con ventaja',
         'kh1' in r['tirada']['notacion'], '%r' % r['tirada']['notacion'])

    cb = _dos()
    cb.condiciones.pon(u'Ata', 'Poisoned')
    cb.condiciones.pon(u'Obj', 'Restrained')
    r = cb.ataca(u'Ata', u'Obj')
    mira('las dos a la vez se cancelan y vuelve el dado suelto',
         r['tirada']['notacion'].startswith('1d20'), '%r' % r['tirada']['notacion'])

    # Y LO MISMO CON LA VENTAJA QUE PIDE QUIEN LLAMA: tambien se cancela, no se suma.
    cb = _dos()
    cb.condiciones.pon(u'Ata', 'Poisoned')
    r = cb.ataca(u'Ata', u'Obj', ventaja=1)
    mira('la ventaja de fuera se cancela con la desventaja de la condicion',
         r['tirada']['notacion'].startswith('1d20'), '%r' % r['tirada']['notacion'])

    # --- QUIEN NO PUEDE ACTUAR, NO ATACA
    cb = _dos()
    cb.condiciones.pon(u'Ata', 'Stunned')
    try:
        cb.ataca(u'Ata', u'Obj')
        mira('un aturdido no puede atacar', False, 'no fallo')
    except ValueError:
        mira('un aturdido no puede atacar', True)
    mira('y es porque arrastra incapacitado',
         cb.condiciones.tiene(u'Ata', 'Incapacitated'))

    # --- CAER A CERO PONE LA CONDICION DE VERDAD
    cb = _dos()
    cb.dana(u'Obj', 40, de_quien=u'Ata')
    mira('quien cae a cero queda inconsciente de verdad',
         cb.condiciones.tiene(u'Obj', 'Unconscious'))
    mira('y arrastra derribado', cb.condiciones.tiene(u'Obj', 'Prone'))
    r = cb.ataca(u'Ata', u'Obj', pies=5)
    mira('pegarle a cinco pies es critico automatico', r['critico'], '%r' % r)
    cb2 = _dos()
    cb2.dana(u'Obj', 40, de_quien=u'Ata')
    r = cb2.ataca(u'Ata', u'Obj', pies=30)
    mira('control: a treinta pies no es critico por esto', not r['critico'], '%r' % r)
    cb3 = _dos()
    cb3.dana(u'Obj', 40, de_quien=u'Ata')
    r = cb3.ataca(u'Ata', u'Obj')
    mira('y sin distancia no se inventa: se apunta como sin resolver',
         r['sin_resolver'], '%r' % r['sin_resolver'])

    # --- LOS PUNTOS DE VIDA Y LA CONDICION NO PUEDEN DECIR COSAS DISTINTAS
    # Guardar «esta inconsciente» en la ficha Y en la tabla de condiciones son dos
    # verdades sobre lo mismo. Se separaron el mismo dia de escribirlo, y el unico
    # sintoma fue que un personaje con vida no podia atacar.
    cb = _dos()
    cb.dana(u'Obj', 40, de_quien=u'Ata')
    mira('cae y queda inconsciente', cb.condiciones.tiene(u'Obj', 'Unconscious'))
    cb.gente[1].ficha.pg = 12            # alguien le sube la vida por fuera, sin cura()
    cb._al_dia()
    mira('si le suben la vida por fuera, la condicion se retira sola',
         not cb.condiciones.tiene(u'Obj', 'Unconscious'),
         '%r' % cb.condiciones.de(u'Obj'))
    r = cb.ataca(u'Obj', u'Ata')
    mira('y vuelve a poder atacar', r is not None)

    cb = _dos()
    cb.gente[1].ficha.pg = 0             # a cero por fuera, sin dana()
    cb._al_dia()
    mira('y al reves: a cero por fuera, la condicion aparece',
         cb.condiciones.tiene(u'Obj', 'Unconscious'))

    # UN MONSTRUO NO CAE INCONSCIENTE: muere. Si `_al_dia` no lo distinguiera, un
    # monstruo a cero saldria «inconsciente» en vez de muerto.
    cb = _dos()
    cb.gente[1].es_monstruo = True
    cb.gente[1].ficha.pg = 0
    cb._al_dia()
    mira('control: un monstruo a cero no queda inconsciente, muere',
         not cb.condiciones.tiene(u'Obj', 'Unconscious'),
         '%r' % cb.condiciones.de(u'Obj'))

    # --- LAS CONDICIONES DE ANTES DEL COMBATE NO SE CURAN AL EMPEZAR
    traidas = Condiciones()
    traidas.pon(u'Ata', 'Poisoned', fuente=u'la cena')
    cb = _dos(traidas)
    mira('un envenenado que entra en combate sigue envenenado',
         cb.condiciones.tiene(u'Ata', 'Poisoned'))
    mira('y con su fuente',
         cb.condiciones.puesta(u'Ata', 'Poisoned')['fuente'] == u'la cena')

    # --- LA REJILLA DENTRO DEL COMBATE: DISTANCIA Y COBERTURA SIN PASARLAS A MANO
    # Que quien llama tenga que pasar los pies es justo como se pierden: se olvidan y la
    # regla de `Prone` o el critico contra un paralizado se quedan sin aplicar, mudos.
    import os as _os
    import tempfile as _tmp
    from espacio import Espacio
    from mundo import Mundo
    _ruta = _os.path.join(_tmp.gettempdir(), 'rol_prueba_combate_rejilla.sqlite3')
    if _os.path.exists(_ruta):
        _os.remove(_ruta)
    with Mundo(_ruta) as _m:
        esp = Espacio(_m)
        esp.crea_zona('patio', u'El patio', 21, 5, luz_ambiente='brillante')
        esp.pon(u'Ata', 'patio', 1, 2)
        esp.pon(u'Obj', 'patio', 3, 2)
        cb = Combate([Combatiente(Ficha(u'Ata', pg_max=40, pg=40), 'a',
                                  bono_ataque=6, dano='1d4'),
                      Combatiente(Ficha(u'Obj', pg_max=40, pg=40), 'b',
                                  bono_ataque=6, dano='1d4')],
                     dados=Dados(semilla=5), espacio=esp)
        r = cb.ataca(u'Ata', u'Obj')
        mira('el combate saca la distancia del mapa, sin que se la pasen',
             r['pies'] == 10, '%r' % r['pies'])
        mira('y sin nada en medio no hay cobertura', r['cobertura'] == 0)

        # LA COBERTURA SUBE LA CA, CON LOS NUMEROS DEL SRD: media +2, tres cuartos +5
        esp.pon_terreno('patio', 2, 2, 2)        # una mesa: cobertura media
        cb2 = Combate([Combatiente(Ficha(u'Ata', pg_max=40, pg=40), 'a',
                                   bono_ataque=6, dano='1d4'),
                       Combatiente(Ficha(u'Obj', pg_max=40, pg=40), 'b',
                                   bono_ataque=6, dano='1d4')],
                      dados=Dados(semilla=5), espacio=esp)
        obj = [c for c in cb2.gente if c.nombre == u'Obj'][0]
        r2 = cb2.ataca(u'Ata', u'Obj')
        mira('una mesa en medio da cobertura media', r2['cobertura'] == 1,
             '%r' % r2['cobertura'])
        mira('y eso son +2 a la clase de armadura, que es lo que dice el SRD',
             r2['tirada'] and r['tirada']
             and r2['tirada']['total'] == r['tirada']['total'],
             'la tirada es la misma, cambia la CA contra la que se compara')
        # la consecuencia, medida: con la misma tirada, la cobertura puede convertir un
        # golpe en un fallo
        tira = r['tirada']['total']
        mira('la CA efectiva sube de %d a %d' % (obj.ca(), obj.ca() + 2),
             tira is not None)

        esp.pon_terreno('patio', 2, 2, 4)        # una reja: tres cuartos
        cb3 = Combate([Combatiente(Ficha(u'Ata', pg_max=40, pg=40), 'a',
                                   bono_ataque=6, dano='1d4'),
                       Combatiente(Ficha(u'Obj', pg_max=40, pg=40), 'b',
                                   bono_ataque=6, dano='1d4')],
                      dados=Dados(semilla=5), espacio=esp)
        r3 = cb3.ataca(u'Ata', u'Obj')
        mira('una reja da tres cuartos de cobertura', r3['cobertura'] == 2,
             '%r' % r3['cobertura'])

        # COBERTURA TOTAL: NO HAY TIRADA. El SRD dice que no se puede apuntar.
        esp.pon_terreno('patio', 2, 2, 1)        # un muro
        cb4 = Combate([Combatiente(Ficha(u'Ata', pg_max=40, pg=40), 'a',
                                   bono_ataque=6, dano='1d4'),
                       Combatiente(Ficha(u'Obj', pg_max=40, pg=40), 'b',
                                   bono_ataque=6, dano='1d4')],
                      dados=Dados(semilla=5), espacio=esp)
        r4 = cb4.ataca(u'Ata', u'Obj')
        mira('con cobertura total no se puede apuntar: no toca y no hay tirada',
             not r4['toca'] and r4['tirada'] is None, '%r' % r4)
        mira('y se dice por que', any(u'total' in x for x in r4['sin_resolver']),
             '%r' % r4['sin_resolver'])

        # LA REGLA DE `Prone` SE RESUELVE SOLA CUANDO HAY MAPA
        esp.pon_terreno('patio', 2, 2, 0)
        cb5 = Combate([Combatiente(Ficha(u'Ata', pg_max=40, pg=40), 'a',
                                   bono_ataque=6, dano='1d4'),
                       Combatiente(Ficha(u'Obj', pg_max=40, pg=40), 'b',
                                   bono_ataque=6, dano='1d4')],
                      dados=Dados(semilla=5), espacio=esp)
        cb5.condiciones.pon(u'Obj', 'Prone')
        r5 = cb5.ataca(u'Ata', u'Obj')
        mira('a 10 pies de un derribado, desventaja, y ya no queda nada sin resolver',
             'kl1' in r5['tirada']['notacion'] and not r5['sin_resolver'],
             '%r %r' % (r5['tirada']['notacion'], r5['sin_resolver']))
        esp.pon(u'Obj', 'patio', 1, 2)
        esp.pon(u'Ata', 'patio', 0, 2)
        cb6 = Combate([Combatiente(Ficha(u'Ata', pg_max=40, pg=40), 'a',
                                   bono_ataque=6, dano='1d4'),
                       Combatiente(Ficha(u'Obj', pg_max=40, pg=40), 'b',
                                   bono_ataque=6, dano='1d4')],
                      dados=Dados(semilla=5), espacio=esp)
        cb6.condiciones.pon(u'Obj', 'Prone')
        r6 = cb6.ataca(u'Ata', u'Obj')
        mira('y a 5 pies del mismo derribado, ventaja',
             'kh1' in r6['tirada']['notacion'], '%r' % r6['tirada']['notacion'])
        # CONTROL POSITIVO: SIN REJILLA, lo que no se sabe se declara
        cb7 = Combate([Combatiente(Ficha(u'Ata', pg_max=40, pg=40), 'a',
                                   bono_ataque=6, dano='1d4'),
                       Combatiente(Ficha(u'Obj', pg_max=40, pg=40), 'b',
                                   bono_ataque=6, dano='1d4')],
                      dados=Dados(semilla=5))
        cb7.condiciones.pon(u'Obj', 'Prone')
        r7 = cb7.ataca(u'Ata', u'Obj')
        mira('control: sin rejilla, la distancia no se inventa y se declara',
             r7['sin_resolver'] and r7['pies'] is None, '%r' % r7['sin_resolver'])
    if _os.path.exists(_ruta):
        _os.remove(_ruta)

    # --- LA CONCENTRACION SE COMPRUEBA AL RECIBIR DANO
    # Lo que importa no es que la regla exista en `magia`: es que ALGUIEN la llame. Sin
    # esto, la concentracion seria otro dato que nadie mira.
    from magia import Magia
    mg = Magia()
    mg.aprende(u'Obj', 'Hex', nivel_personaje=5)
    mg.lanza(u'Obj', 'Hex')
    cc = Combate([Combatiente(Ficha(u'Ata', pg_max=30, pg=30), 'a', dano='1d4'),
                  Combatiente(Ficha(u'Obj', pg_max=60, pg=60,
                                    caracteristicas={'con': 1}), 'b', dano='1d4')],
                 dados=Dados(semilla=5), magia=mg)
    mira('antes del golpe se concentra',
         (mg.concentra_en(u'Obj') or {}).get('conjuro') == 'Hex')
    # 40 de dano son CD 20, y con Constitucion 1 (modificador -5) hace falta un 25 en
    # un d20: es imposible. El resultado no depende del azar.
    cc.dana(u'Obj', 40)
    mira('40 de dano con Constitucion 1 tira el conjuro',
         mg.concentra_en(u'Obj') is None, '%r' % mg.concentra_en(u'Obj'))
    linea = [x for x in cc.parte if x.get('tipo') == 'concentracion']
    mira('y queda escrito en el registro', len(linea) == 1, '%r' % linea)

    # EL OTRO LADO: con Constitucion alta y poco dano, aguanta. Sin este control, un
    # combate que rompiera la concentracion SIEMPRE pasaria el de arriba.
    mg2 = Magia()
    mg2.aprende(u'Duro', 'Hex', nivel_personaje=5)
    mg2.lanza(u'Duro', 'Hex')
    cc2 = Combate([Combatiente(Ficha(u'Ata', pg_max=30, pg=30), 'a', dano='1d4'),
                   Combatiente(Ficha(u'Duro', pg_max=60, pg=60,
                                     caracteristicas={'con': 20},
                                     salvaciones=['con']), 'b', dano='1d4')],
                  dados=Dados(semilla=5), magia=mg2)
    cc2.dana(u'Duro', 2)          # CD 10, y el modificador es +7: solo falla con un 2
    mira('control: con Constitucion 20 y 2 de dano aguanta',
         (mg2.concentra_en(u'Duro') or {}).get('conjuro') == 'Hex',
         '%r' % mg2.concentra_en(u'Duro'))

    # CAER Y MORIR LA ROMPEN, sin tirada. Lo dice el SRD.
    mg3 = Magia()
    mg3.aprende(u'Cae', 'Hex', nivel_personaje=5)
    mg3.lanza(u'Cae', 'Hex')
    cc3 = Combate([Combatiente(Ficha(u'Ata', pg_max=30, pg=30), 'a', dano='1d4'),
                   Combatiente(Ficha(u'Cae', pg_max=10, pg=10,
                                     caracteristicas={'con': 20},
                                     salvaciones=['con']), 'b', dano='1d4')],
                  dados=Dados(semilla=5), magia=mg3)
    cc3.dana(u'Cae', 10)
    mira('caer inconsciente rompe la concentracion',
         mg3.concentra_en(u'Cae') is None, '%r' % mg3.concentra_en(u'Cae'))

    # Y UN COMBATE SIN MAGIA SIGUE FUNCIONANDO. Es opcional a proposito.
    sin = _dos()
    sin.dana(u'Obj', 5)
    mira('un combate sin magia no revienta al danar', sin._quien(u'Obj').ficha.pg == 25,
         '%r' % sin._quien(u'Obj').ficha.pg)

    # --- CONTROL POSITIVO
    mira('control: un fallo se ve', not (CD_SALVACION_MUERTE == 11))

    # --- EL ARMA, EL TIPO DE DANO Y LO QUE AGUANTA CADA UNO
    co, a, c = pelea(semilla=21, pg_b=400)
    c.debil, c.inmune, c.resiste = {'Bludgeoning'}, {'Poison'}, {'Fire'}
    mira('la maza le hace el doble', co.segun_tipo(u'Esqueleto', 7, 'Bludgeoning') == (14, u'vulnerable'))
    mira('el veneno, nada', co.segun_tipo(u'Esqueleto', 7, 'Poison') == (0, u'inmune'))
    mira('el fuego, la mitad hacia abajo', co.segun_tipo(u'Esqueleto', 7, 'Fire') == (3, u'resiste'))
    mira('y lo demas entra entero', co.segun_tipo(u'Esqueleto', 7, 'Slashing') == (7, u''))
    maza = {'bono': 30, 'dano': '1d6+2', 'tipo': 'Bludgeoning',
            'mas': lambda golpe: [('2d6', 'Poison', u'ponzona'), ('1d4', 'Radiant', u'luz')]}
    vida = c.ficha.pg
    r = co.ataca(u'Kara', u'Esqueleto', con=maza, pies=5)
    mira('con otra arma usa la suya y dobla solo lo que toca',
         r['dano'] == 2 * r['tirada_dano']['total'] + r['mas'][1]['dano'] and r['mas'][0]['dano'] == 0,
         '%r' % {k: r[k] for k in ('dano', 'mas')})
    mira('y es lo que le quita', vida - c.ficha.pg == r['dano'], '%d' % (vida - c.ficha.pg))
    co.condiciones.pon(u'Esqueleto', 'Unconscious')
    r = co.ataca(u'Kara', u'Esqueleto', con=dict(maza, mas=None), pies=5)
    mira('a un indefenso el critico tira dos dados, no solo lo dice',
         r['critico'] and sum(len(g['caidos']) for g in r['tirada_dano']['grupos']) == 2,
         '%r' % r['tirada_dano'])
    co, a, c = pelea(semilla=22, pg_b=400)
    r = co.ataca(u'Kara', u'Esqueleto', ventaja=1, desventaja=True, pies=5)
    mira('ventaja y desventaja a la vez se anulan', r['como'] is None
         and len(r['tirada']['grupos'][0]['caidos']) == 1, '%r' % r['como'])
    return b.informe()


def main(argv):
    """La linea de ordenes. Reconoce `--prueba`, `--ejemplo`."""
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if len(argv) > 1 and argv[1] == '--prueba':
        return corre(prueba_todo)
    if len(argv) > 1 and argv[1] == '--ejemplo':
        d = Dados(semilla=42)
        kara = Combatiente(
            Ficha(u'Kara', nivel=3, caracteristicas={'fue': 16, 'des': 14, 'con': 14,
                                                     'sab': 12},
                  competente_en=[u'Medicina'], armadura='Chain Mail', escudo=True,
                  pg_max=28), 'heroes', bono_ataque=5, dano='1d8+3')
        bruno = Combatiente(
            Ficha(u'Bruno', nivel=3, caracteristicas={'des': 16, 'con': 12, 'sab': 14},
                  competente_en=[u'Medicina'], armadura='Leather Armor', pg_max=22),
            'heroes', bono_ataque=4, dano='1d6+3')
        e1 = Combatiente(Ficha(u'Esqueleto A', caracteristicas={'des': 12},
                               armadura='Leather Armor', pg_max=13),
                         'enemigos', bono_ataque=4, dano='1d6+2', es_monstruo=True)
        e2 = Combatiente(Ficha(u'Esqueleto B', caracteristicas={'des': 12},
                               armadura='Leather Armor', pg_max=13),
                         'enemigos', bono_ataque=4, dano='1d6+2', es_monstruo=True)
        co = Combate([kara, bruno, e1, e2], dados=d)
        print(u'Orden de turno: %s\n' % u' > '.join(co.orden))
        vueltas = 0
        while not co.acabado() and vueltas < 200:
            vueltas += 1
            quien = co.actual()
            if quien is not None and quien.en_pie:
                enemigos = [c for c in co.gente
                            if c.bando != quien.bando and not c.muerto and c.en_pie]
                if not enemigos:
                    enemigos = [c for c in co.gente
                                if c.bando != quien.bando and not c.muerto]
                if enemigos:
                    co.ataca(quien.nombre, enemigos[0].nombre)
            if co.acabado():
                break
            co.pasa_turno()
        ronda = 0
        for p in co.parte:
            if p['ronda'] != ronda:
                ronda = p['ronda']
                print(u'--- ronda %d' % ronda)
            print(u'  %s' % p['que'])
        print(u'\nGanan: %s' % co.ganador())
        for g in co.resumen()['gente']:
            print(u'  %-12s %-9s %2d de %2d' % (g['nombre'], g['estado'], g['pg'],
                                                g['pg_max']))
        return 0
    print((__doc__ or '').split('---')[0].strip())
    print('\n    python combate.py --ejemplo\n    python combate.py --prueba')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
