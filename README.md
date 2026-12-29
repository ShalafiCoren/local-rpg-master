# local-rpg-master

A solo tabletop role-playing game in the browser, with a 3D table, real dice and character sheets, where the
game master is a language model running on your own computer. No internet connection and no cloud service.

The game text is in Spanish (Spain). The first adventure is «La campana de abajo» («The bell below»): one
evening, four level-3 adventurers, a hermitage with no bell and a bell that rings under it every night at
three. It is compatible with fifth edition rules (5E) through the SRD 5.2.1.

## What it does

- You play one of four ready-made heroes. The other three, and every enemy, are played by the game.
- Everything with a number is done by code: dice, attacks, damage, spell slots, conditions, carrying
  capacity, line of sight, light and darkness. The model never rolls and never sees a roll.
- The model has two jobs. As **referee** it reads what you type («I look under the altar», «I tell Durn to
  keep watch») and picks an option from a closed list, so it cannot invent objects or exits. As
  **narrator** it tells what already happened, with the dice already resolved, in short streamed lines.
- What your party has not discovered never leaves the server: not to the page and not to the model. The
  narrator is told that a character keeps a secret and on which topic, never the secret itself.
- Without a model the game still works: the adventure text is written by hand, and the referee falls back to
  fixed answers.
- The game saves after every action, can go back to earlier points, writes a readable chronicle, and has a
  «just watch» mode where the four heroes play alone.
- Optional: the narrator can read aloud through any small text-to-speech server you plug in.

## Why it is useful

- It shows a pattern for local models: let the code own the rules and the state, and use the model only to
  pick from closed lists and to narrate facts. Measured while building it: a 27B model asked to keep count
  of some arrows got it right 0 times out of 3.
- The rules engine (`dados`, `ficha`, `reglas`, `inventario`, `combate`, `condiciones`, `magia`, `efectos`,
  `espacio`, `percepcion`, `mundo`, `afinidad`, `partida`) is plain Python with no dependencies, built from
  the SRD tables and checked against them. You can use it without the 3D table.
- A new adventure is a data file: copy `aventura_campana.py` and change its maps, texts, people, fights,
  clues and endings. The engine knows nothing about bells.

## Requirements

- Python 3.10 or newer (tested with 3.12). The game itself uses only the standard library.
- A browser with WebGL 2 for the 3D table.
- For the game master: [llama.cpp](https://github.com/ggml-org/llama.cpp) `llama-server` and an instruct
  model in GGUF format, for example `Qwen2.5-7B-Instruct-Q4_K_M.gguf`. The client was written against
  `llama-server`: it uses `/health`, streaming, JSON-schema answers and two llama.cpp fields (`id_slot`,
  `cache_prompt`). Other OpenAI-compatible servers have not been tried.
- Optional: a text-to-speech server for the voice (see `voz.py` for its two-endpoint contract).
- Optional, only to rebuild data: `pypdf` for `extrae_castellano.py`, and `numpy` plus `Pillow` for
  `herramientas/haz_mesa.py`.

## Installation

```
git clone <this repository>
cd local-rpg-master
```

There is nothing to install for the game. To have a game master, put a GGUF model in `modelos/` (or anywhere
and point `RPG_MODEL` to it) and make sure `llama-server` is on your `PATH` (or set `RPG_LLAMA_SERVER`).

## Usage

```
python juego.py --falso --abre      try it now, with a fake game master and no model
python juego.py --abre              start the game and its own llama-server, then open the browser
python juego.py --url http://127.0.0.1:8080    use a llama-server that is already running
```

The table is at http://127.0.0.1:8793/ . The game only listens on 127.0.0.1 and refuses requests that do
not come from its own page. Close the tab and the game shuts down by itself after 40 seconds, together with
the model server it started (a server you started yourself is never stopped).

Saved games go to `partidas/` next to `juego.py`, one folder per game with its SQLite file and chronicle.

Configuration, all through environment variables (or the matching option of `juego.py`):

| variable | default | what it is |
|---|---|---|
| `RPG_PORT` | `8793` | port of the game page |
| `RPG_DATA` | `partidas/` | folder for saved games (`--datos`) |
| `RPG_LLM_URL` | empty | an OpenAI-compatible server that is already running (`--url`) |
| `RPG_LLAMA_SERVER` | `llama-server` on the `PATH` | the program the game starts when there is no URL |
| `RPG_MODEL` | `modelos/Qwen2.5-7B-Instruct-Q4_K_M.gguf` | the model it loads (`--modelo`) |
| `RPG_MODEL_NAME` | the file name | name shown on the page |
| `RPG_LLM_PORT` | `8794` | port of the game's own server |
| `RPG_LLM_ARGS` | `-ngl 99` | extra arguments for `llama-server` |
| `RPG_CONTEXT` | `16384` | context size |
| `RPG_GPU_MIB` | `0` | GPU memory the model needs; if set, the game checks `nvidia-smi` before starting |
| `RPG_LLM_LOG` | temp folder | where the output of `llama-server` goes |
| `RPG_TTS_URL` / `RPG_TTS_CMD` | empty | a running voice server, or the command that starts one |
| `RPG_TTS_PORT` / `RPG_TTS_VOICE` | `8799` / `narrador` | port and voice name for the voice server |

Other ways in:

```
python mesa.py --juega 7            a whole game played alone, printed in the console
python partida.py --demo            the rules engine on its own, with a short adventure
python dados.py 2d20kh1+5           roll with advantage and see the breakdown
```

## Tests

Every test runs offline: no model, no GPU, no voice and no network. The servers they open use free ports
chosen by the system, and everything they write goes to a temporary folder.

```
python prueba_mesa.py               the whole adventure, the traps and what each side can see
python prueba_juego.py              the game server, used the way the page uses it
python maestro.py --prueba          the referee and the narrator, with the fake model
python motor.py --prueba            the model client, against a fake llama-server
python voz.py --prueba              the voice queue, against a fake voice server
python heroes.py --prueba           the four heroes
python castellano.py --prueba       the official Spanish names
python extrae_srd.py --prueba       the SRD tables, read again from datos/srd521.txt
```

Each rules module has its own: `python dados.py --prueba`, and the same for `ficha`, `reglas`, `inventario`,
`condiciones`, `magia`, `efectos`, `combate`, `espacio`, `percepcion`, `mundo`, `afinidad` and `partida`.
They run twice in a row and fail if the two passes differ, which catches tests that carry state.

`extrae_castellano.py --prueba` needs the Spanish SRD 5.2.1 PDF and its text (`--pdf-es`, `--txt-es`),
which are not included.

## Limitations

- Spanish only: the page, the adventure, the prompts and the rules names.
- One adventure. Writing another one means writing a data file by hand.
- The quality of the narration depends on the model you load. The rules do not.
- The tests pass on Windows. The code avoids Windows-only calls where it starts and stops processes, but
  Linux and macOS were not tried.
- The voice needs an external text-to-speech server; none is included.
- The miniatures are simple toy figures (KayKit). Other sets can be dropped in as
  `web/modelos/figuras_STYLE.glb` with the same mesh names.

## Credits and licenses

The code is MIT (see `LICENSE`). Rules data from the SRD 5.2.1 (CC-BY-4.0), 3D pieces and figures from
KayKit (CC0), fonts under the SIL Open Font License and three.js (MIT). Full list and the required
attribution in `CREDITS.md`:

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

## En español

Un juego de rol en solitario, en el navegador, con mesa en 3D, dados y fichas. El máster es un modelo de
texto que corre en tu propio ordenador. Llevas a uno de los cuatro aventureros y el juego lleva a los demás.

- El código tira los dados y lleva todas las cuentas. El modelo elige de listas cerradas y cuenta lo que ya
  ha pasado; nunca ve una tirada ni un secreto.
- Para probarlo sin modelo: `python juego.py --falso --abre`. Con modelo: `llama-server` en el `PATH` y la
  ruta del GGUF en `RPG_MODEL`, o un servidor en marcha con `--url`.
- Las pruebas no necesitan modelo ni tarjeta: `python prueba_mesa.py`, `python prueba_juego.py` y el
  `--prueba` de cada módulo.
- Las reglas salen del SRD 5.2.1 (CC-BY-4.0); la atribución está arriba y en `CREDITS.md`.
