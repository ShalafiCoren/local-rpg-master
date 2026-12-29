# -*- coding: utf-8 -*-
"""Hace la madera de la mesa, `web/modelos/mesa.jpg`, sin ninguna foto: solo ruido y senos.

La mesa la repite cinco por cinco, asi que la textura tiene que casar consigo misma por los bordes. Todo lo que
se suma es periodico en el lado de la imagen: ruido hecho con frecuencias enteras (una FFT inversa con fase al
azar) y vetas que son un seno con un numero entero de vueltas. Con la misma semilla sale el mismo fichero.

    python -I herramientas/haz_mesa.py                 escribe web/modelos/mesa.jpg
    python -I herramientas/haz_mesa.py SALIDA.jpg 7    en otro sitio y con otra semilla

Pide numpy y Pillow. El juego no los necesita: esto se corre una vez.
"""
import os
import sys

import numpy as np
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
LADO = 1024
OSCURO, CLARO = np.array([52., 28., 11.]), np.array([112., 66., 32.])


def ruido(rng, lado, beta, estira):
    """Ruido periodico de espectro 1/f^beta. `estira` > 1 lo alarga a lo ancho, como la fibra de la madera."""
    fy = np.fft.fftfreq(lado)[:, None] * lado
    fx = np.fft.fftfreq(lado)[None, :] * lado
    f = np.sqrt((fx * estira) ** 2 + fy ** 2)
    f[0, 0] = 1.0
    amp = f ** (-beta / 2.0)
    amp[0, 0] = 0.0
    fase = np.exp(2j * np.pi * rng.random((lado, lado)))
    r = np.fft.ifft2(amp * fase).real
    return (r - r.mean()) / (r.std() + 1e-9)


def madera(lado=LADO, semilla=3):
    rng = np.random.default_rng(semilla)
    y = np.arange(lado)[:, None] / float(lado)
    grande = ruido(rng, lado, 3.2, 6.0)                 # las manchas largas de la tabla
    fibra = ruido(rng, lado, 1.6, 14.0)                 # la fibra fina, muy estirada
    vetas = np.sin(2 * np.pi * (23 * y + 0.18 * grande)) # 23 vueltas enteras: casa arriba con abajo
    vetas = (vetas + 1) / 2.0
    v = 0.55 + 0.20 * grande + 0.07 * fibra - 0.30 * vetas ** 6
    v = np.clip(v, 0, 1)
    rgb = OSCURO + (CLARO - OSCURO) * v[..., None]
    rgb *= 1 + 0.02 * ruido(rng, lado, 0.0, 1.0)[..., None]
    return Image.fromarray(np.clip(rgb + .5, 0, 255).astype(np.uint8), 'RGB')


def main(argv):
    salida = argv[1] if len(argv) > 1 else os.path.join(AQUI, '..', 'web', 'modelos', 'mesa.jpg')
    semilla = int(argv[2]) if len(argv) > 2 else 3
    im = madera(semilla=semilla)
    a = np.asarray(im, np.float64)
    borde = max(np.abs(a[0] - a[-1]).mean(), np.abs(a[:, 0] - a[:, -1]).mean())
    dentro = np.abs(a[1:] - a[:-1]).mean()
    im.save(salida, quality=88, optimize=True)
    print('%s  %dx%d  media %s  salto en el borde %.2f (entre filas vecinas %.2f)'
          % (os.path.normpath(salida), im.width, im.height, a.mean((0, 1)).round(1).tolist(), borde, dentro))
    return 0 if borde < 3 * dentro + 1 else 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv))
