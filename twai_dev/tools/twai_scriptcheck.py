"""twai_scriptcheck.py - shows which active pack wins each Lua entry file of the campaign and battle hook (PACK1, 29.11.).

Read-only: it reads the pack directories and a few small Lua files, it writes nothing.
Why: the TWAI pack ships a copy of DeI's campaigns\\main_rome\\scripting.lua with one added require line. This tool shows
  1. for each entry file (scripting.lua, all_scripted.lua, the campaign header, the TWAI files) every active pack that
     carries it, highest priority first, and the winner,
  2. the lines the TWAI copy of scripting.lua adds to (or drops from) the file it hides, so a DeI update that the old
     copy masks is seen at once,
  3. other active mods that also ship lua_scripts\\all_scripted.lua (conflict for the hook proposed in
     twai_dev\\docs\\PACK_NODEI_research.md) or lua_scripts\\campaign_script_header.lua (second hook).
Load order: twai_mapfiles.active_db_packs (movie packs of the data folder, then the mods of used_mods.txt in their
order, then the game packs; first = highest priority), the same order TWAI uses for the db tables (Z30).
Start: python twai_dev\\tools\\twai_scriptcheck.py ["<game folder>"] [--pack <file.pack>]   Exit code 0.
  --pack (PACK2): checks a built pack (e.g. twai_mod\\pack\\TWAI_Claude_Rome2_new.pack) in place of the active TWAI
  pack, at the same load position (first when TWAI is not active). Nothing is copied or changed.
"""
import difflib
import os
import sys

CODE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "twai_mod", "code")
if CODE not in sys.path:
    sys.path.insert(0, CODE)

import twai_mapfiles as MF   # noqa: E402
import twai_paths as P       # noqa: E402

TWAI_PACK = "twai_claude_rome2.pack"
ENTRY_FILES = (
    "campaigns\\main_rome\\scripting.lua",
    "lua_scripts\\all_scripted.lua",
    "lua_scripts\\campaign_script_header.lua",
    "lua_scripts\\episodicscripting.lua",
    "lua_scripts\\battle_scripted.lua",
    "lua_scripts\\twai_boot.lua",
    "lua_scripts\\twai_campaign3.lua",
    "lua_scripts\\twai_keys.lua",
    "twai\\twai_battle4f.lua",
)
MAX_LINES = 20


def carriers(packs, inner):
    """[(pack name, path, size)] of the active packs that carry inner, highest priority first."""
    out = []
    for name, path in packs:
        info = MF.pack_info(path)
        hit = info and info["files"].get(MF.norm(inner))
        if hit:
            out.append((name, path, hit[1]))
    return out


def lines(data):
    return data.decode("latin1").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def diff_twai_copy(packs, inner="campaigns\\main_rome\\scripting.lua"):
    """Text rows: what the TWAI copy adds to / drops from the next pack below it that carries the same file."""
    rows = []
    have = carriers(packs, inner)
    names = [n.lower() for n, _p, _s in have]
    if TWAI_PACK not in names:
        return ["TWAI pack carries no %s (nothing hidden)." % inner]
    i = names.index(TWAI_PACK)
    if i > 0:
        rows.append("WARNING: %s wins over the TWAI copy of %s; the TWAI require line is not loaded." % (have[0][0], inner))
    if i + 1 >= len(have):
        return rows + ["No active pack below TWAI carries %s." % inner]
    mine = lines(MF.read_pack_file(have[i][1], inner) or b"")
    base_name, base_path = have[i + 1][0], have[i + 1][1]
    base = lines(MF.read_pack_file(base_path, inner) or b"")
    added, dropped = [], []
    for row in difflib.ndiff(base, mine):
        if row.startswith("+ "):
            added.append(row[2:])
        elif row.startswith("- "):
            dropped.append(row[2:])
    real_added = [x for x in added if x.strip()]
    real_dropped = [x for x in dropped if x.strip()]
    rows.append("TWAI copy of %s hides the one of %s: %d lines added, %d dropped." % (
        inner, base_name, len(real_added), len(real_dropped)))
    rows += ["  + " + x[:150] for x in real_added[:MAX_LINES]]
    rows += ["  - " + x[:150] for x in real_dropped[:MAX_LINES]]
    if real_dropped:
        rows.append("WARNING: the hidden file has lines the TWAI copy lacks (mod updated after the copy was made?).")
    return rows


def use_pack(packs, path):
    """The active pack list with the TWAI entry replaced by path (or path put first when TWAI is not active)."""
    out = list(packs)
    names = [n.lower() for n, _p in out]
    entry = ("TWAI_Claude_Rome2.pack", os.path.abspath(path))
    if TWAI_PACK in names:
        out[names.index(TWAI_PACK)] = entry
    else:
        out.insert(0, entry)
    return out


def main(argv):
    args = list(argv[1:])
    pack = None
    if "--pack" in args:
        i = args.index("--pack")
        pack = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    game = args[0] if args else P.game_dir()
    packs = MF.active_db_packs(game)
    if not packs:
        print("No packs found (game folder or used_mods.txt missing).")
        return 0
    if pack:
        packs = use_pack(packs, pack)
        print("Checking %s in place of the active TWAI pack." % os.path.abspath(pack))
    print("Active packs, highest priority first: " + ", ".join(n for n, _p in packs))
    print("")
    for inner in ENTRY_FILES:
        have = carriers(packs, inner)
        if not have:
            print("%-42s not in any active pack" % inner)
            continue
        print("%-42s winner %s; carried by %s" % (inner, have[0][0], ", ".join(
            "%s (%d B)" % (n, s) for n, _p, s in have)))
    print("")
    for row in diff_twai_copy(packs):
        print(row)
    print("")
    others = [n for n, _p, _s in carriers(packs, "lua_scripts\\all_scripted.lua")
              if n.lower() != TWAI_PACK and not n.lower().startswith("data")]
    print("Other active mods with lua_scripts\\all_scripted.lua: " + (", ".join(others) if others else "none"))
    others_h = [n for n, _p, _s in carriers(packs, "lua_scripts\\campaign_script_header.lua")
                if n.lower() != TWAI_PACK and not n.lower().startswith("data")]
    print("Other active mods with lua_scripts\\campaign_script_header.lua: "
          + (", ".join(others_h) if others_h else "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
