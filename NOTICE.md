# NOTICE

TWAI is an unofficial fan mod for Total War: Rome II, made to work with the Divide et Impera (DeI) mod.
It is not made, endorsed or supported by Creative Assembly, SEGA or the DeI team.
You need your own copy of Total War: Rome II. DeI is not required.
"Total War" and "Rome II" are trademarks of their owners.

## What TWAI ships and what it builds on your PC
- TWAI ships no DeI files, no game assets and no values derived from the game or from DeI.
- TWAI builds its unit data, ammunition and building tables, city maps and wall models on your PC from the game
  and the mods you have installed (at install time and again whenever your mod list changes).
- The TWAI pack holds TWAI's own Lua files plus the game's short `all_scripted.lua` loader with one added line.
- `twai_mod/data/schema_rom2.ron` is the Rome II table schema of the RPFM project (Rusted PackFile Manager,
  schema repository rpfm-schemas by Frodo45127), shipped unchanged under the MIT licence, Copyright (c) 2020 Ismael Gutiérrez González
  (full text in `twai_mod/data/schema_rom2.LICENSE`).
  It describes table layouts and holds no game values.

## Licence
MIT licence, see LICENSE. Anyone may use and change TWAI as long as the project is named.
