"""test_twai_dpl4.py - DPL4 (Rome II side): the deployables reader takes its item layout from twai_memlayout
(LAYOUTS[game]["dpl"]); Rome II behaviour is unchanged. Offline, no game process.
Start: python twai_dev\\tests\\test_twai_dpl4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile
import time

import twai_dplmem as D
import twai_fatmem as FM
import twai_memlayout as ML

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Src:
    def __init__(self):
        self.calls = 0

    def regions(self):
        self.calls += 1
        return []

    def read(self, addr, size):
        self.calls += 1
        return None

    def modules(self):
        self.calls += 1
        return []


R2 = ML.LAYOUTS["rome2"]["dpl"]
check("rome2 layout has the exact DPL3b values", R2["item_vt"] == 0x17C6A04 and R2["vt2"] == 0x17C6A08
      and R2["comp"] == 0x178408C and R2["def_key"] == 0x44 and R2["dll_ts"] == 0x69CE2041 and R2["base"] == 0x10000000
      and (R2["it_def"], R2["it_id"], R2["it_flags"], R2["it_pos"], R2["it_rot"], R2["it_hp"]) ==
      (0x10, 0x1C, 0x34, 0x38, 0x5C, 0x84) and R2["placed"] == 0x10000 and R2["prefix"] == "deployable_", R2)
check("ML.dpl: default game is rome2, unknown game and attila give None", ML.dpl() is R2 and ML.dpl("rome2") is R2
      and ML.dpl("attila") is None and ML.dpl("nope") is None)
check("module constants equal the layout", (D.DLL, D.DLL_TS, D.ITEM_VT, D.ITEM_VT2, D.ITEM_COMP, D.DEF_KEY, D.IT_DEF,
      D.IT_ID, D.IT_FLAGS, D.IT_POS, D.IT_ROT, D.IT_HP, D.PLACED, D.PREFIX, D.CLASSIC_BASE) == (
      R2["dll"], R2["dll_ts"], R2["item_vt"], R2["vt2"], R2["comp"], R2["def_key"], R2["it_def"], R2["it_id"],
      R2["it_flags"], R2["it_pos"], R2["it_rot"], R2["it_hp"], R2["placed"], R2["prefix"], R2["base"]))
check("DLL name and date still equal twai_fatmem's", D.DLL == FM.DLL and D.DLL_TS == FM.DLL_TS)
D.set_layout(dict(R2, item_vt=0x1234))
check("set_layout writes the constants", D.ITEM_VT == 0x1234 and D.ITEM_VT2 == R2["vt2"])
D.set_layout(R2)
check("set_layout(rome2) restores them", D.ITEM_VT == 0x17C6A04)
tmp = tempfile.mkdtemp()
src, lines, t, out = Src(), [], [500.0], os.path.join(tmp, "o.json")
r = D.DplMem(src, lambda: t[0], lambda: (True, "battle"), out, lines.append, has_layout=False)
for _ in range(3):
    r.step()
    t[0] += 3.0
doc = D.json.load(open(out, encoding="utf-8"))
check("without a layout: status no_layout, empty list", doc["status"] == "no_layout" and doc["items"] == [], doc)
check("without a layout: no process access, one log line, no scan", src.calls == 0 and len(lines) == 1
      and r.scans == 0, (src.calls, lines))


class Core:
    src = Src()

    @staticmethod
    def clock():
        return time.time()

    @staticmethod
    def battle(_):
        return False


d = D.attach(Core, tmp, None, True)
check("attach (default game rome2): has_layout True, layout applied", d is not None and d.has_layout is True
      and D.ITEM_VT == 0x17C6A04)
d.stop.set()
d3 = D.attach(Core, tmp, None, True, layout_game="attila")
check("attach with a game without layout: has_layout False", d3 is not None and d3.has_layout is False)
d3.stop.set()
D.set_layout(R2)
fsrc = open(os.path.join(ROOT, "twai_mod", "code", "twai_fatmem.py"), encoding="utf-8").read()
check("fatmem still calls DPL.attach once and stays at most 400 lines", fsrc.count("DPL.attach(") == 1
      and fsrc.count("\n") <= 400, fsrc.count("\n"))
check("the reader never writes into the process: no WriteProcessMemory in twai_dplmem or twai_memlayout",
      all("WriteProcessMemory" not in open(os.path.join(ROOT, "twai_mod", "code", f), encoding="utf-8").read()
          for f in ("twai_dplmem.py", "twai_memlayout.py")))
print("RESULT dpl4: %s (%d failed)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
