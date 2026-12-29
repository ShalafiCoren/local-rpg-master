# NOTAS: local-rpg-master

Copia limpia del juego de rol con máster local, lista para subir a GitHub más adelante. No se ha publicado nada.
El original no se ha modificado.

## Ficheros incluidos y excluidos

La copia tiene 91 ficheros y ocupa 10,3 MiB.

**Incluidos**

| qué | cuántos | motivo |
|---|---|---|
| juego de mesa: `juego`, `mesa`, `pelea`, `ia`, `aventura_campana`, `heroes`, `maestro`, `motor`, `voz`, `piloto`, `castellano` | 11 `.py` | es el juego que se abre en el navegador |
| motor de reglas: `dados`, `ficha`, `reglas`, `inventario`, `espacio`, `combate`, `condiciones`, `magia`, `efectos`, `percepcion`, `mundo`, `afinidad`, `partida`, `banco` | 14 `.py` | el juego los importa |
| pruebas: `prueba_mesa`, `prueba_juego` | 2 `.py` | prueban la mesa y el servidor sin modelo |
| extractores: `extrae_srd`, `extrae_castellano` | 2 `.py` | dicen de dónde sale cada dato del SRD y lo comprueban |
| `datos/` | 11 | tablas del SRD 5.2.1, su texto inglés y los nombres españoles oficiales |
| `web/` | 40 | la página, la mesa 3D, three.js r160, las letras, las piezas y figuras KayKit y 22 caras |
| `herramientas/haz_mesa.py` | 1 | genera la madera de la mesa sin fotos |
| `licenses/` | 5 | licencias de three.js, de las tres letras y nota de KayKit |
| `LICENSE`, `README.md`, `CREDITS.md`, `NOTAS.md`, `.gitignore` | 5 | nuevos |

**Excluidos**

| qué | motivo |
|---|---|
| `servidor.py`, `narrador.py`, `cronica.py`, `retratos.py`, `zona_personajes.py`, `escenario.py` | versión anterior; el juego no los importa |
| `genera_mapa.py`, `pinta_iso.py`, `tmx.py`, `mira_web.py`, `prueba_web.py`, `tortura.py`, `tortura_web.py`, `que_falta.html` | versión anterior; el juego no los importa |
| `abre.py`, `Rol.vbs`, `Juego de rol.lnk`, `icono.ico` | lanzador de Windows atado a esta máquina; lo sustituye `juego.py --abre` |
| `LEEME.md`, `LEEME-reglas.md` | documentación interna con rutas y anécdotas; la sustituye `README.md` |
| `web/modelos/mesa.jpg` original | textura sin origen documentado; la sustituye una textura propia |
| `__pycache__` | compilados |
| partidas guardadas y carpetas de trabajo | datos de uso; no se copian ni se leen |

El grafo de imports se comprobó con `grep` sobre cada `.py`. Ningún fichero de la copia importa un excluido.

## Qué se cambió

**Configuración.** Todo sale del entorno, con prefijo `RPG_` y valor por defecto. La tabla está en el README.

- `motor.py`: el modelo sale de `RPG_MODEL`. El ejemplo es `Qwen2.5-7B-Instruct-Q4_K_M.gguf`, en `modelos/`.
- `motor.py`: la orden es `RPG_LLAMA_SERVER`, o `llama-server` del `PATH`. Antes era una ruta fija de la máquina.
- `motor.py`: con `RPG_LLM_URL` usa un servidor que ya está en marcha y no lo apaga al salir.
- `motor.py`: se quitó la lista de los cuatro modelos de la máquina, con sus nombres y rutas.
- `motor.py`: se quitó la cola de la tarjeta, que dependía de un programa de la máquina.
- `motor.py`: mira el puerto antes de arrancar. Si está ocupado, no arranca nada y lo dice.
- `motor.py`: cierra su proceso por PID. En Windows usa `taskkill /T`; en los demás sistemas, `terminate`.
- `voz.py`: la voz es opcional. Habla con cualquier servidor que cumpla `GET /health` y `POST /gen`.
- `voz.py`: se configura con `RPG_TTS_URL` o `RPG_TTS_CMD`. Sin ninguna, la página no enseña el botón.
- `juego.py`: `RPG_PORT`, `RPG_DATA`, `--url`, `--modelo` con ruta y `--abre`, que abre el navegador.
- `juego.py`: las partidas van a `partidas/` y el registro de fallos va dentro de esa carpeta.
- `juego.py`: los estilos de figuras salen de los ficheros `figuras_*.glb` que haya, sin nombres fijos.
- `extrae_srd.py`: nueva opción `--srd RUTA`.
- `extrae_castellano.py`: el PDF y el texto españoles llegan por `--pdf-es` y `--txt-es`, o por el entorno.
- `extrae_castellano.py`: el caché va a la carpeta temporal o a `--cache`.

**Recursos.**

- `web/modelos/mesa.jpg` es nueva. La genera `herramientas/haz_mesa.py` con ruido periódico y la semilla 3.
- La textura nueva casa por los bordes: el salto del borde es 2,43 y entre filas vecinas, 2,56.
- `web/mesa.js`: el panel de créditos nombra también las letras y three.js.
- `web/mesa.js`: la tabla de estilos solo nombra «De juguete». Los demás estilos salen con su nombre de fichero.

**Comentarios y textos.**

- Se quitaron el nombre del usuario, sus frases, las fechas y los enlaces a memorias internas.
- Se quitaron las referencias a agentes, hooks y otros programas de la máquina.
- Las anécdotas en primera persona pasaron a texto técnico neutro. La explicación de cada comentario se conserva.
- «D&D 5e» pasó a «5E», que es la forma que permite el SRD.
- En las pruebas de `partida.py`, la etiqueta de jugador con el nombre del usuario pasó a `'jugador'`.
- En el ejemplo de `afinidad.py`, el personaje con el nombre del usuario pasó a «Tomás».
- La palabra de control `Kurokami` pasó a `Nombrequenoexiste`, en `castellano.py`.
- El monstruo de control `Beholder`, que no está en el SRD, pasó a `Quimera de Cristal`.
- La URL de prueba `/caras/adultas/` pasó a `/caras/otro/`, en `prueba_juego.py`.
- `datos/srd521.txt` pasó de CRLF a LF. Era el único fichero con CRLF.

## Pruebas

Todas se lanzaron desde la carpeta de la copia, con `python -I` y prioridad baja.
Cada prueba se ejecutó dos veces seguidas. Las de reglas, además, pasan dos veces por dentro.

| orden | 1.ª ejecución | 2.ª ejecución |
|---|---|---|
| `python -I banco.py` (control del propio banco) | 1 de 2, salida 0 | 1 de 2, salida 0 |
| `python -I dados.py --prueba` | 57 de 57 | 57 de 57 |
| `python -I ficha.py --prueba` | 41 de 41 | 41 de 41 |
| `python -I reglas.py --prueba` | 52 de 52 | 52 de 52 |
| `python -I inventario.py --prueba` | 43 de 43 | 43 de 43 |
| `python -I condiciones.py --prueba` | 61 de 61 | 61 de 61 |
| `python -I magia.py --prueba` | 66 de 66 | 66 de 66 |
| `python -I efectos.py --prueba` | 60 de 60 | 60 de 60 |
| `python -I combate.py --prueba` | 110 de 110 | 110 de 110 |
| `python -I espacio.py --prueba` | 99 de 99 | 99 de 99 |
| `python -I percepcion.py --prueba` | 80 de 80 | 80 de 80 |
| `python -I mundo.py --prueba` | 65 de 65 | 65 de 65 |
| `python -I afinidad.py --prueba` | 53 de 53 | 53 de 53 |
| `python -I partida.py --prueba` | 169 de 169 | 169 de 169 |
| `python -I heroes.py --prueba` | 23 de 23 | 23 de 23 |
| `python -I castellano.py --prueba` | 15 de 15 | 15 de 15 |
| `python -I extrae_srd.py --prueba` | 146 de 146 | 146 de 146 |
| `python -I maestro.py --prueba` | 36 de 36 | 36 de 36 |
| `python -I motor.py --prueba` | 17 de 17 | 17 de 17 |
| `python -I voz.py --prueba` | 14 de 14 | 14 de 14 |
| `python -I prueba_mesa.py` | 117 de 117 | 117 de 117 |
| `python -I prueba_juego.py` | 50 de 50 | 50 de 50 |
| `python -I extrae_castellano.py --pdf-es ... --txt-es ... --cache ... --prueba` | 1130 de 1130 | 1130 de 1130 |
| `python -I herramientas/haz_mesa.py SALIDA.jpg 3` | igual a la incluida | igual a la incluida |

- `extrae_castellano.py` leyó el PDF y el texto españoles de la máquina, solo para leer. El caché fue al scratchpad.
- Esa prueba confirma que `castellano.json` y `castellano_fichas.json` salen tal cual del SRD oficial.
- Las pruebas no dejaron ningún fichero en la copia. Se comparó la lista de ficheros antes y después.
- También se probaron `python -I mesa.py --juega 7`, `python -I partida.py --demo` y `python -I dados.py 2d20kh1+5`.
- El verificador dice LIMPIA.

**No se lanzó**, por las normas del encargo:

- El modelo local real con `llama-server`. `motor.py` se probó contra un servidor falso.
- Un servidor de voz real. `voz.py` se probó contra un servidor falso con el mismo contrato.
- La página en un navegador. El servidor se probó por HTTP, como lo usa la página.

## Dudas abiertas

- **La textura original de la mesa.** Su nombre apunta a Poly Haven, que es CC0. No consta en ningún sitio. Si se confirma, puede volver.
- **El texto del SRD.** `datos/srd521.txt` son 1,4 MB del SRD inglés. La licencia permite incluirlo. Sin él, `extrae_srd.py` pide `--srd`.
- **El cliente del modelo.** Usa dos campos propios de llama.cpp. No se ha probado con otros servidores compatibles con OpenAI.
- **Otros sistemas.** Las rutas de arranque y cierre ya no dependen de Windows. No se ha probado en Linux ni en macOS.
- **Idioma.** La página, la aventura y los avisos del máster solo están en castellano.
- **El SRD pide no añadir más atribuciones a Wizards.** README y CREDITS llevan solo el párrafo oficial y la fórmula «5E».
- **Las letras.** Van recortadas al castellano. La licencia OFL lo permite, y ninguna declara un nombre reservado.
