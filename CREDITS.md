# Credits and licenses

The code, the adventure «La campana de abajo», the four heroes and the table texture are part of this
project and use the MIT license (see `LICENSE`). Everything else comes from the sources below.

## System Reference Document 5.2.1 (CC-BY-4.0)

The rules data in `datos/` (weapons, armor, creatures, spells, conditions, spell slots, encounter budget,
carrying capacity), the English text in `datos/srd521.txt`, the official Spanish names in
`datos/castellano.json` and `datos/castellano_fichas.json`, and the rules quoted in the code come from the
SRD 5.2.1, in English and in Spanish.

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

Esta obra incluye material procedente del documento de referencia del sistema 5.2.1 (“SRD 5.2.1”) de Wizards of the Coast LLC, disponible en https://www.dndbeyond.com/srd. La licencia sobre el SRD 5.2.1 se concede de acuerdo con la licencia internacional de atribución/reconocimiento 4.0 de Creative Commons, disponible en https://creativecommons.org/licenses/by/4.0/legalcode.

How the data was made: `extrae_srd.py` reads `datos/srd521.txt` (the official PDF converted to text) and
`extrae_castellano.py` pairs every English name with the Spanish one by its numbers, not by how the words
look. Both have their own checks (`--prueba`).

## KayKit (CC0)

The dungeon pieces (`web/modelos/piezas.glb`, `web/modelos/muros.glb`), the miniatures
(`web/modelos/figuras_kaykit.glb`) and the portraits rendered from them (`web/caras/kaykit/`) are made from
the KayKit packs by Kay Lousberg (www.kaylousberg.com), public domain under CC0. Details in
`licenses/KayKit-CC0.txt`.

## Fonts (SIL Open Font License 1.1)

`web/letras.css` embeds subsets of Alegreya (Copyright 2011 The Alegreya Project Authors), Alegreya Sans
(Copyright 2013 The Alegreya Sans Project Authors) and Grenze Gotisch (Copyright 2020 The Grenze Gotisch
Project Authors), cut down to the characters Spanish needs and stored as WOFF. The license texts are in
`licenses/OFL-*.txt`.

## three.js (MIT)

`web/lib/` holds three.js r160 and four of its add-ons (OrbitControls, GLTFLoader, RoomEnvironment,
BufferGeometryUtils). License in `licenses/three.js-LICENSE.txt`.

## Table texture

`web/modelos/mesa.jpg` is generated from noise by `herramientas/haz_mesa.py`. No photo is used.
