# -*- coding: utf-8 -*-
r"""INDICE

  QUE ES            el ayudante de pruebas que comparten todos los modulos de rol
  Banco             junta casos, los cuenta y los imprime
  corre()           pasa el banco de un modulo DOS veces y compara

---

El ayudante de pruebas, escrito una vez.

POR QUE EXISTE. Cada modulo tenia su propia copia de la funcion `mira`. Tres copias de la
misma cuenta se separan solas: una empieza a contar los avisos, otra deja de imprimir el
detalle, y a partir de ahi los numeros de dos modulos ya no significan lo mismo.

Y LLEVA DENTRO LA REGLA DE PASARLO DOS VECES. Un banco con estado en disco se contamina
a si mismo y la contaminacion va siempre hacia el verde. `corre()` lo pasa dos veces y
falla si las dos pasadas no dan lo mismo.

    from banco import Banco
    b = Banco()
    b.mira('dos y dos son cuatro', 2 + 2 == 4)
    fallos, total = b.informe()
"""

import sys


class Banco(object):
    """Junta comprobaciones y las cuenta. Una instancia por pasada."""

    def __init__(self):
        self.casos = []

    def mira(self, nombre, condicion, detalle=''):
        """Apunta un caso. `detalle` sale solo si falla, y tiene que decir QUE llego."""
        self.casos.append((nombre, bool(condicion), str(detalle)))
        return bool(condicion)

    def informe(self, silencioso=False):
        """Imprime los fallos y devuelve (fallos, total)."""
        fallos = 0
        for nombre, bien, detalle in self.casos:
            if not bien:
                fallos += 1
                if not silencioso:
                    print('  FALLA  %s   %s' % (nombre, detalle))
        if not silencioso:
            print('%d de %d' % (len(self.casos) - fallos, len(self.casos)))
        return fallos, len(self.casos)


def corre(prueba_todo, veces=2):
    """Pasa un banco varias veces y exige el mismo resultado. Devuelve el codigo de salida.

    Si la segunda pasada no da lo mismo que la primera, el banco arrastra estado y sus
    numeros no valen, aunque las dos salgan en verde.
    """
    resultados = []
    for n in range(veces):
        if n:
            print('--- pasada %d' % (n + 1))
        resultados.append(prueba_todo())
    if len(set(resultados)) > 1:
        print('EL BANCO ARRASTRA ESTADO: las pasadas dan %r' % (resultados,))
        return 1
    return 1 if resultados[0][0] else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    b = Banco()
    b.mira('un caso bueno pasa', True)
    b.mira('un caso malo falla', False, 'esto es el control positivo, tiene que salir')
    fallos, total = b.informe()
    print('control del propio banco: %d fallo de %d, y tenia que ser 1'
          % (fallos, total))
    raise SystemExit(0 if fallos == 1 else 1)
