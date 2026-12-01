"""test_twai_in3.py - IN3: two buttons in the TWAI folder, logo on the folder and on a desktop icon
(twai_mod\\start\\twai_install_logo.py). Temp folders, fake PowerShell, fake answers: the real desktop is not touched.
Start: python twai_dev\\tests\\test_twai_in3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(_twaipath.TESTS))
sys.path.insert(0, os.path.join(ROOT, "twai_mod", "start"))
import twai_install as TI   # noqa: E402
import twai_install_logo as LG   # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def read(p):
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


class FakeAttrs:
    def __init__(self):
        self.a = {}

    def get(self, p):
        return self.a.get(p, 0x10)

    def put(self, p, v):
        self.a[p] = v
        return 1


class FakePS:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok

    def __call__(self, args, env=None):
        self.calls.append((args, env))
        if self.ok:
            open(env["TWAI_LNK"], "w").close()
        return 0 if self.ok else 1


# the two buttons in the TWAI folder
inst, start = os.path.join(ROOT, "1 Install TWAI.bat"), os.path.join(ROOT, "2 Start TWAI.bat")
check("both buttons are in the TWAI folder", os.path.isfile(inst) and os.path.isfile(start))
check("install button runs the installer in twai_mod\\start",
      r'cd /d "%~dp0twai_mod\start"' in read(inst) and "%TWAIPY% twai_install.py" in read(inst))   # INST1: python or py -3
check("start button runs twai_start3.ps1", r'"%~dp0twai_mod\start\twai_start3.ps1"' in read(start))
check("the old bat files are gone from twai_mod\\start",
      not any(f.endswith(".bat") for f in os.listdir(os.path.join(ROOT, "twai_mod", "start"))))
check("the logo files are there", os.path.isfile(LG.PNG) and os.path.isfile(LG.ICO))
check("the start button name matches the shortcut target", LG.START_BAT == os.path.basename(start))

with tempfile.TemporaryDirectory() as tmp:
    # icon file
    from PIL import Image
    png, ico = os.path.join(tmp, "logo.png"), os.path.join(tmp, "logo.ico")
    Image.new("RGBA", (300, 200), (10, 20, 200, 255)).save(png)
    check("icon made from the picture", LG.make_ico(png, ico) == "made" and os.path.isfile(ico))
    check("icon has the small and the big sizes", {(16, 16), (256, 256)} <= set(Image.open(ico).info.get("sizes", ())))
    check("a newer icon is kept", LG.make_ico(png, ico) == "present")
    t = time.time() + 5
    os.utime(png, (t, t))
    check("a newer picture makes the icon again", LG.make_ico(png, ico) == "made")
    check("no picture and no icon", LG.make_ico(os.path.join(tmp, "x.png"), os.path.join(tmp, "x.ico")) == "no image")

    # folder icon
    root = os.path.join(tmp, "twai")
    os.makedirs(os.path.join(root, "twai_mod", "start"))
    rico = os.path.join(root, "twai_mod", "start", "TWAI.ico")
    with open(rico, "wb") as f:
        f.write(b"ico")
    fa = FakeAttrs()
    res = LG.folder_icon(root, rico, (fa.get, fa.put))
    ini = os.path.join(root, "desktop.ini")
    check("folder icon set with a path inside the folder", res == "set"
          and r"IconResource=twai_mod\start\TWAI.ico,0" in read(ini), read(ini) if os.path.isfile(ini) else res)
    check("desktop.ini hidden and system, folder read-only flag",
          fa.a.get(ini) == LG.A_HIDDEN | LG.A_SYSTEM and fa.a.get(root, 0) & LG.A_READONLY, fa.a)
    check("second run changes nothing", LG.folder_icon(root, rico, (fa.get, fa.put)) == "present")
    check("no icon: no desktop.ini", LG.folder_icon(tmp, os.path.join(tmp, "none.ico"), (fa.get, fa.put)) == "no icon"
          and not os.path.isfile(os.path.join(tmp, "desktop.ini")))
    if sys.platform == "win32":   # the real Windows flags on a temp folder: rewriting a hidden system file works
        with open(ini, "w") as f:
            f.write("old")
        real = LG._attrs()
        real[1](ini, LG.A_HIDDEN | LG.A_SYSTEM)
        check("a hidden old desktop.ini is rewritten", LG.folder_icon(root, rico, real) == "set"
              and "IconResource" in read(ini))
        real[1](ini, LG.A_NORMAL)
        real[1](root, real[0](root) & ~LG.A_READONLY)

    # desktop shortcut
    desk = os.path.join(tmp, "Desktop")
    os.makedirs(desk)
    lnk = os.path.join(desk, LG.LINK_NAME)
    ps, asked = FakePS(), []
    out = LG.guide(ask=lambda q: asked.append(q) or "y", tty=True, root=root, png=png, ico=rico, desktop=desk,
                   attrs=(fa.get, fa.put), call=ps, say=lambda s: None)
    env = ps.calls[0][1] if ps.calls else {}
    check("yes: desktop icon made", out["desktop"] == "made" and os.path.isfile(lnk) and len(asked) == 1, (out, asked))
    check("shortcut starts the start button with the logo", env.get("TWAI_TARGET") == os.path.join(root, LG.START_BAT)
          and env.get("TWAI_ICON") == rico and env.get("TWAI_WD") == root, env)
    asked.clear()
    out = LG.guide(ask=lambda q: asked.append(q) or "y", tty=True, root=root, png=png, ico=rico, desktop=desk,
                   attrs=(fa.get, fa.put), call=ps, say=lambda s: None)
    check("existing icon is saved again without a question", out["desktop"] == "present" and not asked
          and len(ps.calls) == 2, (out, asked))
    os.remove(lnk)
    ps2 = FakePS()
    out = LG.guide(ask=lambda q: "n", tty=True, root=root, png=png, ico=rico, desktop=desk, attrs=(fa.get, fa.put),
                   call=ps2, say=lambda s: None)
    check("no: no desktop icon", out["desktop"] == "skipped" and not ps2.calls and not os.path.isfile(lnk))
    out = LG.guide(ask=lambda q: 1 / 0, tty=False, root=root, png=png, ico=rico, desktop=desk, attrs=(fa.get, fa.put),
                   call=ps2, say=lambda s: None)
    check("no window: never asks", out["desktop"] == "skipped" and not ps2.calls)
    out = LG.guide(ask=lambda q: "y", tty=True, root=root, png=png, ico=rico, desktop=desk, attrs=(fa.get, fa.put),
                   call=FakePS(ok=False), say=lambda s: None)
    check("PowerShell fails: error, no crash", out["desktop"] == "error")

# hook
src = inspect.getsource(TI._run)
check("installer runs the logo step behind IN3_ON and --no-logo",
      'if LG.IN3_ON and "--no-logo" not in argv:' in src and "LG.guide(" in src and src.find("CL.guide(") < src.find("LG.guide("))
check("switch on by default", LG.IN3_ON is True)

print("RESULT in3: OK (0 errors)" if not fails else "RESULT in3: %d FAILED: %s" % (len(fails), ", ".join(fails)))
sys.exit(len(fails))
