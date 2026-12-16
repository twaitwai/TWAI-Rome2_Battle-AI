# Guide: play TWAI and keep building it with Claude Code

TWAI commands the AI army in Rome 2 battles. Works with vanilla Rome II and with overhaul and unit mods (unit values are read from your active mods at every start), savegame friendly, made for and tested with Divide et Impera (DeI). Python decides every second. On levels 2 and 3, Claude makes the plan. This file is for the owner and for anyone who wants to play TWAI on another PC.

## Part 1: Backup

Git only saves the code. These things are **not** in Git and need their own copy:
- the pack `TWAI_Claude_Rome2.pack` in the game's `data` folder,
- your saved games (`%APPDATA%\The Creative Assembly\Rome2\save_games`),
- the built unit data in `TWAI_Rome2\twai_mod\data` (`twai_units_*.json`).

How to make the copy (before every bigger update, before a new pack, before new mods):
1. Close Rome 2.
2. In Windows Explorer, copy the `TWAI_Rome2` folder and the pack file.
3. Paste them on another drive or in `Documents`, with the date in the name, for example `twai_KOPIE_2026-11-18`.
4. Do not touch this copy again. It is your emergency button.

## Part 2: Set up once (new PC)

**What you need:**
- Total War: Rome II on Steam. DeI is not required: TWAI reads the unit values from your active mods at every start and builds missing unit data from the installed packs by itself. Developed and tested with **Divide et Impera (DeI)**. Campaign start through the TWAI pack without DeI is new and not yet game tested.
- Python 3.10 or newer (free). The installer installs it if it is missing (it asks first).
- TWAI: the release zip. The pack file `TWAI_Claude_Rome2.pack` is inside it, next to it the mod manager picture `TWAI_Claude_Rome2.png`.
- Only for levels 2 and 3: Claude Code and a paid Claude plan (Pro or Max). **Without Claude you play level 1.** It is the same download, you do not need a separate version.

> TWAI is an unofficial mod that works with Rome II with or without mods, and with DeI and DeI submods. It does not ship any DeI files. Mod manager order: TWAI above DeI.

**Steps:**
1. **Rome 2 (and DeI if you play DeI):** Install Rome 2 through Steam. If you play DeI, subscribe to it in the Steam Workshop. Start the game once and close it again.
2. **Python (by hand only if needed):** If Python is missing, step 5 asks "Install now?" and installs it with winget for your user. To do it by hand: download Python 3 from https://www.python.org/downloads/ and run it. At the bottom, tick "Add python.exe to PATH", then click "Install Now". If you like PowerShell: `winget install -e --id Python.Python.3.12`.
3. **Unpack TWAI:** Put the `TWAI_Rome2` folder anywhere, for example in `Documents`. If it came as a ZIP from the internet: before unpacking, right click the ZIP, "Properties", tick "Unblock", OK. Otherwise Windows warns you at every button.
4. **The pack:** It is in the release zip (`TWAI_Rome2\twai_mod\pack\`). The installer copies it into the game. Only if it is missing there, put `TWAI_Claude_Rome2.pack` into that folder.
5. **Installer:** Double click `1 Install TWAI.bat`. It
   - checks Python (if it is missing, it asks "Install now?" and installs it with winget, otherwise it tells you what to do),
   - installs the Python packages,
   - looks for the game folder (also in other Steam libraries) and writes it into `twai_mod\config.json`,
   - builds the pack from your own game files (it fits your game version and campaigns) and copies it into the game's `data` folder. A different, older pack there is replaced under the same name (the old one is kept as `TWAI_Claude_Rome2.pack.bak_<date>`, one backup only). If Rome II is still running it says so: close the game and run the installer again. Also copies the picture `TWAI_Claude_Rome2.png`, so the mod manager shows the TWAI picture,
   - pulls the map data out of the game once (a few minutes, about 230 MB),
   - builds the unit data once from your installed game and mods (about 1 minute; TWAI ships no game or DeI values),
   - asks whether it should install Claude Code. Without Claude: type `n` and press Enter. This is not an error,
   - gives the folder the TWAI logo and asks about a desktop icon,
   - shows a list at the end: `OK` is there, `MISSING` is missing (with a hint), `missing (optional)` may be missing.

   If Windows shows "Windows protected your PC": click "More info", then "Run anyway".
6. **Mod manager:** Start Rome 2 through Steam. In the launcher, open the mod manager and tick **TWAI_Claude_Rome2** (and **DeI** if you play DeI).

   Order: **TWAI_Claude_Rome2 above DeI** (TWAI stands higher in the list).
7. **Claude Code (levels 2 and 3 only):** The installer asks "Install Claude Code now?". Type `y` and press Enter. Then it asks "Log in now?". Type `y` again. A browser window opens. Log in there with your Claude account. If no browser opens, press `c` and paste the link into your browser. At the end it asks Claude a short test question. You can also do it by hand: open PowerShell, enter `irm https://claude.ai/install.ps1 | iex`, then in a new window `claude auth login`. You can add Claude later too: just run `1 Install TWAI.bat` again.

## Part 3: Play

1. Double click `2 Start TWAI.bat` in the `TWAI_Rome2` folder (or the `TWAI Rome 2` icon on your desktop).
2. The window checks whether Claude Code is there and logged in. This costs nothing.
   - **Without Claude** (or not logged in): TWAI starts on level 1 at once and tells you how to get levels 2 and 3 later.
   - **With Claude:** choose a level: `1` standard, `2` advisor, `3` strategist (Enter = 3).
3. It shows a check list. Press Enter.
   - When GitHub has a newer TWAI version, the window asks first: `y` installs it, Enter leaves everything as it is. Your `config.json` stays, old files go to `_update_backup`. Then start `2 Start TWAI.bat` again.
   - Without internet the check is simply skipped.
   - The TWAI pack is built on your PC from your own game files (installer and start button). At every start the window checks that it still fits your game: after a game update (the "Pantheon" beta too), with other campaign packs or after a TWAI update it rebuilds the pack and shows one line `PACK2: pack rebuilt ...`. TWAI then rebuilds the unit data too (about 1 minute). If Rome II is already running then, close it and start TWAI again.
4. Question about the display: Enter means no (you cannot see it in fullscreen anyway).
5. Rome 2 starts through Steam. If you start Rome II from another launcher, start it there as usual: TWAI waits up to 10 minutes. Load your campaign and fight. TWAI commands campaign battles only; custom battles from the main menu are not supported yet (the window stays on "Waiting for battle"). Keep the TWAI window open, do not close it by hand.
6. Once Rome 2 runs, Windows may ask for the admin right for the reader of fatigue and morale (it reads them from the game memory, it changes nothing). The question can hide behind the game: look with Alt+Tab. "Yes" is better, "No" works too (then TWAI estimates fatigue and morale itself).
7. When you close Rome 2, TWAI ends everything by itself and closes its window after a few seconds.

**The levels:**
- **1 standard:** Python only, without Claude, costs nothing.
- **2 advisor:** Claude plans the battle at the start and checks it in between.
- **3 strategist:** Claude plans and checks more often, with a stronger model. This uses more of your plan.
- If Claude does not answer in the battle (no internet, plan limit, login expired), TWAI carries on alone like on level 1 after two failed tries. In the next battle it tries again.

**Turning mods on and off:** Do this as usual in the mod manager. At start, TWAI finds out by itself which battle mods are active (units, weapons, projectiles).
- If unit data for this mix of mods already exists, it uses that data.
- If a battle mod is new or has an update, TWAI reads it in the background and builds new data (name `auto_...`). Until then it plays with the closest matching data.
- Graphics, sound and map mods do not matter.
- By hand, it works with `twai_dev\tools\twai_packdump.bat` and then `twai_dev\tools\twai_units_build.bat <NAME>`.

**What TWAI writes on your PC:**
- In the game folder: files whose names start with `twai_` (`twai_state.txt`, `twai_orders.txt`, `twai_log.txt`, `twai_general_log.txt`, `twai_errors.txt`, `twai_error_report.txt` and others). The game and TWAI talk through them. If the game cannot write there, it uses `C:\Users\Public`.
- In the `TWAI_Rome2` folder: map data and unit data in `twai_mod\data`, a copy of every session in `twai_dev\sessions`, old logs in `twai_dev\archive\twai_alt`.
- The pack in `<game>\data`, the `TWAI Rome 2` icon on the desktop (if you said yes).
- TWAI does not touch your saved games.

## Part 4: Keep building with Claude Code

1. Open PowerShell and go to the folder (with quotes, because of the spaces):
   `cd "C:\Program Files (x86)\Steam\steamapps\common\Total War Rome II\TWAI_Rome2"` (if your folder is somewhere else, use its path)
2. Enter `claude`. Claude then reads `CLAUDE.md` with the project rules. You do not need to explain anything.
3. Before commands and file changes, Claude asks for your permission. Read briefly what it wants to do. If something is unclear, write: "Explain this to me in simple words before I allow it."
4. New package: for example `Do package H1. The description is in twai_dev/docs/STAND.md.`
5. Start a new conversation with `/clear` for each package. This saves tokens.
6. Continue an old conversation: `claude --continue` (the last one) or `claude --resume` (a list to choose from).
7. At the end, Claude writes the Nachtrag (package note) and makes a commit.

## Part 5: When something goes wrong

**When setting up and starting:**
- **"Python 3.10 or newer is missing"**, or typing `python` opens the Microsoft Store: install Python as in part 2, step 2 (tick "Add python.exe to PATH"). Then open a new window.
- **"Windows protected your PC":** click "More info", then "Run anyway". Or unblock the ZIP before unpacking (part 2, step 3).
- **"Game folder not found":** Enter the game folder in `TWAI_Rome2\twai_mod\config.json`, with double backslashes, for example `{"game_dir": "D:\\SteamLibrary\\steamapps\\common\\Total War Rome II"}`. Then run `1 Install TWAI.bat` again.
- **TWAI stays on "Waiting for battle" in a custom battle:** that is expected, TWAI only plays campaign battles so far. Load a campaign with the TWAI pack active and fight a battle there.
- **"no game pack carries lua_scripts\all_scripted.lua" while installing:** the line now names the game data folder and the packs it searched. Check that this is your Rome II folder. A game on another drive (for example D:) is found since 0.1.7; if the line still names a wrong folder, enter the right one in `config.json` (see "Game folder not found") and run `1 Install TWAI.bat` again.
- **The pack is missing in the mod manager:** Check that `TWAI_Claude_Rome2.pack` is in the game's `data` folder. Restart the launcher.
- **Nothing happens in the battle:** Is TWAI (and DeI, if you play DeI) ticked in the mod manager? Is the window of `2 Start TWAI.bat` still open? After the first battle, the check list must show OK for "Campaign script loaded" and "Bridge 4 loaded".
- **Levels 2 and 3 are not offered:** Claude Code is missing or not logged in. Double click `1 Install TWAI.bat`: it installs Claude Code and helps you log in.
- **On level 2 or 3, Claude stops answering:** The login lasts a few weeks. Double click `1 Install TWAI.bat`. It checks the login and helps you log in again. Until then TWAI carries on alone.
- **"Access denied" when writing** (the folder is in `Program Files (x86)`): Start PowerShell once with a right click on "Run as administrator".

**Messages in the game or log (E101, E602, E603 ...):** The reason is in `twai_general_log.txt` in the game folder. The list of all codes is in `twai_mod\code\twai_diag.py`.
- E101: Claude Code not found. TWAI plays level 1.
- E107: Claude did not answer twice. TWAI carries on alone in this battle.
- E602: There was no matching unit data for the active battle mods. TWAI usually builds it by itself (see Part 3).
- E603: The automatic build failed. The reason is in `twai_mod\data\twai_autobuild_log.txt`. TWAI keeps playing with the closest matching data.
- E604: The unit data file for the active mods was missing or broken. TWAI plays with the last good data and builds it again in the background.

**When building on with Claude Code:**
- **Something was changed the wrong way:** Write to Claude "Undo the last change". Git makes this possible. In an emergency, you have the copy from Part 1.
- **The game suddenly plays differently:** Do not try to fix it yourself. Write to Claude "Compare with the last good commit and find the cause."
- **A module causes trouble:** Every module has a switch (`..._ON = True`). Claude can set it to `False`. Then the behaviour is off.
- **The pack needs a change:** Only the owner does this, with RPFM or `twai_dev\tests\testtools\pack_replace.py`. Claude asks first.
- **Claude Code hangs:** `Esc` stops it. Then type `/clear` and give the task again.

**Removing TWAI:**

With the button (the easy way):
1. Close Rome 2. While the game runs, the button does nothing.
2. Double click `3 Uninstall TWAI.bat` in the `TWAI_Rome2` folder.
3. Read the list. It shows everything TWAI put on your PC: the pack and the picture in the game's `data` folder, the `twai_` files in the game folder, the `TWAI Rome 2` desktop icon and the `TWAI_Rome2` folder. If that folder also holds other files, it stays: then delete the TWAI files in it by hand.
4. Answer `y`. Everything goes to the recycle bin. You can get it back from there until you empty it.
5. If you subscribed to TWAI in the Steam Workshop, unsubscribe there. Else Steam keeps its copy.
6. Python, Claude Code, your saves and the game stay.

Without the button (by hand):
1. Untick `TWAI_Claude_Rome2` in the mod manager.
2. Delete the files `TWAI_Claude_Rome2.pack` and `TWAI_Claude_Rome2.png` in the game's `data` folder.
3. Delete the files in the game folder whose names start with `twai_` (only these).
4. Delete the `TWAI_Rome2` folder and the `TWAI Rome 2` desktop icon.
5. You may keep Python and Claude Code. You remove Python in the Windows settings under "Apps". The way for Claude Code is on https://code.claude.com/docs/en/setup.

## Part 6: Small dictionary

- **Terminal / PowerShell:** A window where you type commands as text.
- **`cd`:** You tell the terminal which folder it should work in.
- **Git:** A program that saves every state of your files.
- **Repo:** A folder that Git watches.
- **Commit:** A save point with a description. You can go back to any of them.
- **Push:** Upload commits to GitHub.
- **`.gitignore`:** A list of files that Git should not save (for example huge logs).
- **Switch:** A line in the code like `AUTOBUILD_ON = True`. It turns a module on or off.
- **Slash command:** A command in the Claude chat that starts with `/`, for example `/model` or `/clear`.

## What is in this folder

- `CLAUDE.md`: project rules for Claude Code.
- `GUIDE.md`: this file, the English guide.
- `1 Install TWAI.bat`, `2 Start TWAI.bat` and `3 Uninstall TWAI.bat`: the three buttons. You only need the first two for playing. The third removes TWAI again.
- `twai_mod\`: everything the buttons need for playing (`code\`, `data\`, `start\` with the scripts behind the buttons and the logo, `config.json`, `pack\`).
- `twai_dev\`: everything for development (`tests\`, `tools\`, `docs\`, `sessions\` with the logs of the game tests, `archive\` with old code).
- `twai_dev\docs\STAND.md`: state of the work, switches, open packages.
- `twai_dev\docs\Einstieg_kurz.md`: short technical introduction (state dict, order format, hooks, tests).
