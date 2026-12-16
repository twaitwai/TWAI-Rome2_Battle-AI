"""test_twai_lnk2.py - LNK2: the Rome II desktop shortcut is named "TWAI Rome 2.lnk"; an old TWAI.lnk that starts this
TWAI folder is renamed (at every start and in the installer), one of another folder stays; uninstall knows both names."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MOD = os.path.join(os.path.dirname(os.path.dirname(HERE)), "twai_mod")
sys.path.insert(0, os.path.join(MOD, "start"))
import twai_install_logo as LG   # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


check("new name TWAI Rome 2.lnk", LG.LINK_NAME == "TWAI Rome 2.lnk", LG.LINK_NAME)
check("old name TWAI.lnk is known", "TWAI.lnk" in LG.OLD_LINK_NAMES)
tmp = tempfile.mkdtemp(prefix="twai_lnk2_")
try:
    desk = os.path.join(tmp, "Desktop")
    root = os.path.join(tmp, "My TWAI")
    other = os.path.join(tmp, "TWAI_Attila")
    os.makedirs(desk)
    os.makedirs(root)
    old = os.path.join(desk, "TWAI.lnk")
    new = os.path.join(desk, LG.LINK_NAME)
    targets = {}

    def put(path, target):
        with open(path, "wb") as f:
            f.write(b"lnk")
        targets[os.path.normcase(path)] = target

    def read(p):
        return targets.get(os.path.normcase(p))

    check("no old shortcut: nothing to do", LG.migrate_link(desk, root, read) == "none")
    put(old, os.path.join(root, "2 Start TWAI.bat"))
    check("old shortcut of this folder is renamed", LG.migrate_link(desk, root, read) == "renamed"
          and os.path.isfile(new) and not os.path.isfile(old))
    check("second run: nothing left to do", LG.migrate_link(desk, root, read) == "none" and os.path.isfile(new))
    put(old, os.path.join(root, "2 Start TWAI.bat"))
    check("old one next to a new one is removed", LG.migrate_link(desk, root, read) == "removed"
          and os.path.isfile(new) and not os.path.isfile(old))
    put(old, os.path.join(other, "2 Start TWAI.bat"))
    check("old shortcut of another folder stays", LG.migrate_link(desk, root, read) == "kept" and os.path.isfile(old))
    put(old, None)
    check("unreadable old shortcut stays", LG.migrate_link(desk, root, read) == "kept" and os.path.isfile(old))
    targets[os.path.normcase(old)] = os.path.join(root + "_old", "x.bat")
    check("a folder with a longer name is not 'inside'", LG.migrate_link(desk, root, read) == "kept")
    check("missing desktop: no error", LG.migrate_link(os.path.join(tmp, "nodesk"), root, read) == "none")
    check("read error raises nothing", LG.migrate_link(desk, root, lambda p: (_ for _ in ()).throw(OSError("x"))) == "none")
    src_pl = open(os.path.join(MOD, "start", "twai_packlocal.py"), encoding="utf-8").read()
    check("start check runs the rename (updated players)", "LG.migrate_link()" in src_pl)
    src_lg = open(LG.__file__, encoding="utf-8").read()
    check("installer runs the rename before the icon step", "migrate_link(desktop, root)" in src_lg)
    src_un = open(os.path.join(MOD, "start", "twai_uninstall.py"), encoding="utf-8").read()
    check("uninstall checks the new and the old name", "OLD_LINK_NAMES" in src_un)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if fails:
    print("RESULT lnk2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT lnk2: OK (0 errors)")
