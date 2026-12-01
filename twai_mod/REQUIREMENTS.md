# What TWAI needs to play (2026-11-20, INST1 29.11.)

`1 Install TWAI.bat` in the TWAI folder installs the Python packages, copies the pack into the game when it is missing (never
overwrites one), pulls the map data when it is missing, installs Claude Code and walks through the login on a yes, puts the logo on the TWAI folder and (on a yes) a TWAI icon on the desktop, and checks the rest. `2 Start TWAI.bat` starts TWAI. The German step-by-step guide is
`ANLEITUNG.md` (part 2). The English one is `GUIDE.md` (part 2).

| Part | Needed for | How to get it |
|---|---|---|
| Total War: Rome II with DeI (Steam Workshop), both active in the mod manager | everything | Steam, start the game once; tick DeI and TWAI_Claude_Rome2 in the mod manager (load order: open owner question) |
| Python 3.10 or newer (`python` on the PATH or the `py` launcher) | everything | python.org, tick "Add python.exe to PATH"; both buttons say so when it is missing (INST1) |
| Python packages in `twai_mod\requirements.txt`: pillow, numpy, opencv-python, dxcam (mss optional) | map images, city maps, fatigue memory read, battle map heights and ground (TERR2a, TERR2c); dxcam, opencv and mss only for the photo of the map preview, which is off since TERR2c (`twai_terrain.PHOTO_ON` False, owner 30.11.): unused at runtime, kept installed | `1 Install TWAI.bat` (the starter also installs pillow, dxcam and opencv when they are missing) |
| Pack `TWAI_Claude_Rome2.pack` in the game's `data` folder, active in the mod manager | the Lua bridge in the battle | `1 Install TWAI.bat` copies the newest copy (twai_mod\pack or the TWAI folder) when the game has none; activate it in the mod manager; never rebuild it without the owner |
| Game folder in `twai_mod\config.json` (`game_dir`) | finding the exchange files | the installer finds it (Steam libraries, Steam folder from the registry) and writes it there; by hand only when that fails |
| City maps `twai_mod\data\twai_karten` (about 130 MB, git-ignored) and wall models `twai_mauer_objekte.zip` | sieges and city models, wall doors | `1 Install TWAI.bat` runs `twai_mapdump.py --felder --walls` (city maps, field tiles and wall models, about 230 MB); reads the game packs, changes nothing |
| Unit data `twai_mod\data\twai_*_<set>.json`, `twai_unitsets.json`, `twai_building_cats.json` (REL2: never shipped) | unit values, ammunition, building categories | `1 Install TWAI.bat` builds it once from the installed game and mods (about 1 minute); TWAI builds it again when the mod list changes (AB1) |
| Claude Code, logged in, paid Claude plan (Pro or Max), optional | levels 2 and 3 only; without it the start button plays level 1 at once (INST1) | `1 Install TWAI.bat` asks, installs it (`irm https://claude.ai/install.ps1 \| iex`), starts `claude auth login` and sends one test question; by hand the same two commands |
| Campaign resume save `%APPDATA%\The Creative Assembly\Rome2\resume\resume` (the game writes it) | battle map frame (TERR2a; without it the defender rule, else no map) | nothing to do |
| Admin right once per start | fatigue memory read (`twai_fatmem.py`, the starter asks) | answer the Windows prompt with yes |

Only for development (not for playing):
- Field battle tiles come with the installer's map dump; they serve the height and river research (karte pages field.9, battle_river).
- Wall door models `twai_mauer_objekte.zip`: since REL2 built by `twai_mapdump.py --walls` (the installer runs it); without it the wall doors are unknown (tests stay as they are).
- Test data and test tools are in git (`twai_dev\tests\testdata`, `testtools`); restore them with `git restore` when they are missing.
