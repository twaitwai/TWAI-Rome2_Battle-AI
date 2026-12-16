"""test_twai_install.py - the setup tool twai_mod\\start\\twai_install.py (requirements parser, pack copy, map check,
checks with a fake game folder; no pip call, no map dump). Start: python twai_dev\\tests\\test_twai_install.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(_twaipath.TESTS)), "twai_mod", "start"))
import twai_install as TI   # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def rows_of(*a, **k):
    return {item: (ok, req) for item, ok, req, _h in TI.checks(*a, **k)}


reqs = TI.read_requirements(TI.REQ)
names = dict(reqs)
check("requirements.txt lists the packages", {"pillow", "numpy", "opencv-python", "dxcam", "mss"} <= set(names), names)
check("import names from the comments", names.get("pillow") == "PIL" and names.get("opencv-python") == "cv2", names)
check("the map dump tool is where the installer looks", os.path.isfile(TI.MAPDUMP), TI.MAPDUMP)
with tempfile.TemporaryDirectory() as tmp:
    rf = os.path.join(tmp, "req.txt")
    with open(rf, "w", encoding="utf-8") as f:
        f.write("# comment only\n\nfoo   # import: bar  what for\nbaz\n")
    r = TI.read_requirements(rf)
    check("parser: comment lines skipped, default import name", r == [("foo", "bar"), ("baz", "baz")], r)

    game = os.path.join(tmp, "Rome2")
    os.makedirs(os.path.join(game, "data"))
    kart = os.path.join(tmp, "karten")
    rows = rows_of(game, have=lambda m: True, which=lambda x: None, reqs=reqs, version=(3, 12), karten=kart)
    check("python 3.12 ok", rows["Python 3.12 (need 3.10 or newer)"] == (True, True), rows)
    check("game folder found", rows["Game folder"][0] is True)
    check("pack missing is a required miss", rows["Pack data\\%s" % TI.PACK] == (False, True))
    check("no maps: city required, field optional", rows["City maps twai_karten"] == (False, True)
          and rows["Field battle tiles (development)"] == (False, False))
    check("claude missing is optional", rows["Claude Code (levels 2 and 3 only)"] == (False, False))

    # pack copy: newest source first, copied once, never overwritten
    src_dir = os.path.join(tmp, "twai")
    os.makedirs(os.path.join(src_dir, "twai_mod", "pack"))
    old, new = os.path.join(src_dir, "twai_mod", "pack", TI.PACK), os.path.join(src_dir, TI.PACK)
    with open(old, "wb") as f:
        f.write(b"old")
    with open(new, "wb") as f:
        f.write(b"new")
    os.utime(old, (time.time() - 3600, time.time() - 3600))
    srcs = TI.pack_sources(root=src_dir, mod=os.path.join(src_dir, "twai_mod"))
    check("pack sources: the newest first", srcs == [new, old], srcs)
    check("pack copied into the game", TI.copy_pack(game, srcs) == "copied" and
          open(os.path.join(game, "data", TI.PACK), "rb").read() == b"new")
    with open(os.path.join(game, "data", TI.PACK), "wb") as f:
        f.write(b"mine")
    # INST1 fix 09.12.: a differing pack is replaced (backup first, one backup only), an equal one stays
    dpack = os.path.join(game, "data", TI.PACK)
    inf = {}
    check("INST1 fix: a different pack is replaced under the same name",
          TI.copy_pack(game, srcs, inf, stamp="20261201") == "replaced" and open(dpack, "rb").read() == b"new")
    check("INST1 fix: the old pack is kept as .bak_<stamp>",
          inf.get("backup") == dpack + ".bak_20261201" and open(inf["backup"], "rb").read() == b"mine")
    check("INST1 fix: an equal pack is 'current', no new backup",
          TI.copy_pack(game, srcs, stamp="20261202") == "current" and not os.path.exists(dpack + ".bak_20261202"))
    with open(dpack, "wb") as f:
        f.write(b"mine2")
    check("INST1 fix: second replace keeps one backup only",
          TI.copy_pack(game, srcs, stamp="20261203") == "replaced" and
          sorted(os.path.basename(p) for p in os.listdir(os.path.join(game, "data")) if ".bak_" in p) ==
          [TI.PACK + ".bak_20261203"])
    check("INST1 fix: same size but other content counts as different",
          (open(dpack, "wb").write(b"neX") and TI.copy_pack(game, srcs, stamp="20261204") == "replaced"
           and open(dpack, "rb").read() == b"new"))
    with open(dpack, "wb") as f:
        f.write(b"busy")
    real_replace = TI.os.replace

    def locked(a, b):
        raise PermissionError("in use")
    TI.os.replace = locked
    try:
        res = TI.copy_pack(game, srcs, stamp="20261205")
    except Exception as e:   # noqa: BLE001
        res = "raised %r" % e
    finally:
        TI.os.replace = real_replace
    check("INST1 fix: a locked pack gives 'locked', no exception", res == "locked", res)
    check("INST1 fix: locked leaves the old pack and no temp file",
          open(dpack, "rb").read() == b"busy" and not os.path.exists(dpack + ".new"))
    check("INST1 fix: no source copy, nothing replaced",
          TI.copy_pack(game, []) == "no source" and open(dpack, "rb").read() == b"busy")
    with open(dpack, "wb") as f:
        f.write(b"mine")
    check("no game folder, no copy", TI.copy_pack(None, srcs) == "no game" and TI.copy_pack(game + "x", srcs) == "no game")
    os.makedirs(os.path.join(tmp, "Rome2b", "data"))
    check("game without pack and no source copy", TI.copy_pack(os.path.join(tmp, "Rome2b"), []) == "no source")

    # PNG1: mod manager picture next to the pack, newest source first, never overwritten
    prow = "Mod manager picture data\\%s" % TI.PNG
    check("PNG1: picture row exists, missing and optional", rows.get(prow) == (False, False), rows.get(prow))
    pold, pnew = os.path.join(src_dir, "twai_mod", "pack", TI.PNG), os.path.join(src_dir, TI.PNG)
    with open(pold, "wb") as f:
        f.write(b"oldpng")
    with open(pnew, "wb") as f:
        f.write(b"newpng")
    os.utime(pnew, (time.time() - 3600, time.time() - 3600))
    psrc = TI.png_sources(root=src_dir, mod=os.path.join(src_dir, "twai_mod"))
    check("PNG1: picture sources, the newest first", psrc == [pold, pnew], psrc)
    pdst = os.path.join(game, "data", TI.PNG)
    check("PNG1: picture copied when missing", TI.copy_png(game, psrc) == "copied" and
          open(pdst, "rb").read() == b"oldpng")
    check("PNG1: an equal picture stays", TI.copy_png(game, psrc) == "present" and open(pdst, "rb").read() == b"oldpng")
    with open(pdst, "wb") as f:
        f.write(b"minepng")
    check("PNG2: an outdated picture is replaced by TWAI's newest", TI.copy_png(game, psrc) == "updated" and
          open(pdst, "rb").read() == b"oldpng")
    check("PNG1: no source copy", TI.copy_png(os.path.join(tmp, "Rome2b"), []) == "no source"
          and not os.path.exists(os.path.join(tmp, "Rome2b", "data", TI.PNG)))
    check("PNG1: no game folder, no copy", TI.copy_png(None, psrc) == "no game" and TI.copy_png(game + "x", psrc) == "no game")
    prows = rows_of(game, have=lambda m: True, which=lambda x: None, reqs=reqs, karten=kart)
    check("PNG1: picture row found and still optional", prows.get(prow) == (True, False), prows.get(prow))

    # map state
    os.makedirs(os.path.join(kart, "tiles4.pack", "terrain", "tiles", "battle", "settlement_greek_cities"))
    check("city maps found, field tiles not", TI.map_state(kart) == (True, False), TI.map_state(kart))
    os.makedirs(os.path.join(kart, "tiles_rome2.pack", "terrain", "tiles", "battle", TI.FIELD_SET))
    check("field tiles found too", TI.map_state(kart) == (True, True))
    check("missing folder: nothing", TI.map_state(os.path.join(tmp, "none")) == (False, False))
    rows2 = rows_of(game, have=lambda m: True, which=lambda x: "claude.exe", reqs=reqs, karten=kart)
    check("pack, maps and claude found", rows2["Pack data\\%s" % TI.PACK][0] and rows2["City maps twai_karten"][0]
          and rows2["Claude Code (levels 2 and 3 only)"][0])

    rows3 = rows_of(None, have=lambda m: m not in ("numpy", "mss"), which=lambda x: None, reqs=reqs, version=(3, 8))
    check("old python fails", rows3["Python 3.8 (need 3.10 or newer)"] == (False, True), rows3)
    check("missing numpy is required, missing mss optional", rows3["Python package numpy"] == (False, True)
          and rows3["Python package mss"] == (False, False))
    check("no game folder: game, pack and maps missing", rows3["Game folder"][0] is False and
          rows3["Pack data\\%s" % TI.PACK][0] is False and rows3["City maps twai_karten"][0] is False)
check("has_module sees os, not a fake name", TI.has_module("os") and not TI.has_module("no_such_module_twai"))
check("pip_install with nothing to do calls nothing", TI.pip_install([]) == 0)

print("RESULT install: OK (0 errors)" if not fails else "RESULT install: %d FAILED: %s" % (len(fails), ", ".join(fails)))
sys.exit(len(fails))
