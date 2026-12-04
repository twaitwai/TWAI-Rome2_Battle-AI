# TWAI

Deutsch: [README_de.md](README_de.md)

TWAI is an unofficial mod for Total War: Rome II. Works with vanilla Rome II and with overhaul and unit mods: TWAI reads the unit values from your active mods at every start. Savegame friendly (no new campaign needed). Made for and tested with Divide et Impera (DeI). A Python AI commands the AI army in your battles. It reads the battle state once a second and gives orders to every unit. Optionally Claude (through the Claude Code CLI) makes the battle plan at the start and checks it during the battle.

> Unofficial fan mod. Not affiliated with Creative Assembly, SEGA or the DeI team. TWAI ships no game files and no DeI files. See [NOTICE.md](NOTICE.md).

## Requirements

- Windows
- Total War: Rome II on Steam (with or without mods; developed and tested with Divide et Impera (DeI))
- Python 3.10 or newer (the installer installs it if it is missing, and asks first)
- Optional, only for levels 2 and 3: a Claude subscription and the Claude Code CLI

## Quick start

1. Download the release zip and unzip it. Right click the zip, "Properties", tick "Unblock" first, so Windows does not warn at every button.
2. Double click `1 Install TWAI.bat`. It checks Python (and offers to install it if it is missing), finds the game folder, copies the TWAI pack into the game, builds the unit data once from your installed game and mods (about 1 minute) and offers to install Claude Code (answer `n` to play without Claude – you can also install it now while only playing the Python version, and simply log in with a subscription later whenever you want to use it).
   The TWAI pack is also on the Steam Workshop: [TWAI on the Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3849355481). It is the same pack the installer copies into the game's data folder; the program folder from the zip is needed either way.
3. Double click `2 Start TWAI.bat`. Rome II starts through Steam after you selct your game mode (Python or Claude). Keep the cmd window with TWAI open, it will close after 30 seconds after you close the game automatically. 
4. The Rome II launcher opens automatically (do not open yourself) and open the mod manager. Tick `TWAI_Claude_Rome2` (and DeI if you play DeI). TWAI stands above DeI.
5. Load your campaign and fight. Enjoy!

To remove TWAI, close Rome II and double click `3 Uninstall TWAI.bat`. It lists what TWAI put on your PC and moves it to the recycle bin after you answer `y` (details: [GUIDE.md](GUIDE.md), "Removing TWAI").

## Two ways to play

**Without Claude (level 1).** The Python engine alone leads the army. It is free and needs no login. If Claude Code is missing or not logged in, TWAI starts on level 1 by itself. More: [docs/public/without_claude.md](docs/public/without_claude.md) (German: [ohne_claude.md](docs/public/ohne_claude.md)).

**With Claude (levels 2 and 3).** Claude sets a plan at the start and is asked again during the battle. The engine still gives every order. If Claude fails, the engine plays on alone. More: [docs/public/with_claude.md](docs/public/with_claude.md) (German: [mit_claude.md](docs/public/mit_claude.md)).

## How it works

```mermaid
flowchart LR
    G["Rome II game"] --> L["Lua bridge in the TWAI pack"]
    L -->|"every second"| S["twai_state.txt"]
    S --> T["Python tactician"]
    T --> O["twai_orders.txt"]
    O --> L
    L --> U["Units"]
    C["Claude, levels 2 and 3"] -->|"plan"| T
```

The Lua bridge inside the game writes the battle state to a file once a second and reads orders from another file. The Python tactician decides every second. Claude is a side branch: it gives plans, the engine carries them out. How the decisions flow from the commander down to the single unit: [docs/public/decisions.md](docs/public/decisions.md).

## Battle kinds covered

Field battles, sieges (attack and defence, street fights), village battles, fort battles, river and bridge battles, ambushes and sea battles. Some of these are new and wait for more game tests.

## Status and known limits

- TWAI is a hobby project in active development. Many features are new and still in game tests.
- It commands the AI army of a campaign battle. It does not play the campaign map.
- DeI is not required. The unit values are read from your active mods at every start, and TWAI builds missing unit data from the installed packs by itself. Campaign start through the TWAI pack without DeI is new and not yet game tested.
- Levels 2 and 3 use your Claude usage limits.

## Full guide

Setup, play and troubleshooting in detail: [GUIDE.md](GUIDE.md) (English), [ANLEITUNG.md](ANLEITUNG.md) (German).
