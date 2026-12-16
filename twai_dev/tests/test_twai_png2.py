"""test_twai_png2.py - PNG2: the mod manager picture is put next to the pack in <game>\\data at every start
(twai_packlocal.ensure_png) and after an update, when it is missing or outdated; an equal picture stays."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.join(os.path.dirname(os.path.dirname(HERE)), "twai_mod")
sys.path.insert(0, os.path.join(MOD, "start"))
import twai_install as TI     # noqa: E402
import twai_packlocal as PL   # noqa: E402
import twai_update as UP      # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


src = TI.png_sources()
check("TWAI ships the picture (twai_mod\\pack or the TWAI folder)", bool(src), src)
tmp = tempfile.mkdtemp(prefix="twai_png2_")
try:
    game = os.path.join(tmp, "game")
    os.makedirs(os.path.join(game, "data"))
    dst = os.path.join(game, "data", TI.PNG)
    msgs = []
    r = PL.ensure_png(game, say=msgs.append)
    check("start copies a missing picture next to the pack", r == "copied" and os.path.isfile(dst), r)
    check("the copy has the pack's name", os.path.splitext(TI.PNG)[0] == os.path.splitext(TI.PACK)[0], TI.PNG)
    check("one PNG2 line when it copied", len(msgs) == 1 and "PNG2:" in msgs[0], msgs)
    check("the copy equals TWAI's newest picture", open(dst, "rb").read() == open(src[0], "rb").read())
    with open(dst, "wb") as f:
        f.write(b"old picture")
    check("start replaces an outdated picture", PL.ensure_png(game, say=msgs.append) == "updated"
          and open(dst, "rb").read() == open(src[0], "rb").read())
    n = len(msgs)
    check("an equal picture stays, no message", PL.ensure_png(game, say=msgs.append) == "present" and len(msgs) == n)
    check("no game folder gives no error", PL.ensure_png(None, say=msgs.append) == "no game")
    check("a game folder without data gives no error", PL.ensure_png(tmp + "x", say=msgs.append) == "no game")
    check("no source and a picture present: it stays", TI.copy_png(game, []) == "present" and os.path.isfile(dst))
    os.remove(dst)
    check("no source and no picture: 'no source'", TI.copy_png(game, []) == "no source")
    # update: the picture follows the pack
    pack_src = os.path.join(tmp, TI.PACK)
    with open(pack_src, "wb") as f:
        f.write(b"pack")
    said = []
    UP.update_pack(game, pack_src, pack_src, lambda: False, said.append)
    check("update copies the pack", os.path.isfile(os.path.join(game, "data", TI.PACK)), said)
    check("update also puts the picture next to it", os.path.isfile(dst), said)
    with open(dst, "wb") as f:
        f.write(b"old picture")
    UP.update_pack(game, pack_src, pack_src, lambda: False, said.append)
    check("update replaces an outdated picture", open(dst, "rb").read() == open(src[0], "rb").read())
    check("main() runs ensure_png (start check)", "ensure_png(game)" in open(PL.__file__, encoding="utf-8").read())
    check("PNG2 switch-free: install docstring names the new rule", "PNG2" in open(TI.__file__, encoding="utf-8").read())
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print("RESULT png2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT png2: OK (0 errors)")
