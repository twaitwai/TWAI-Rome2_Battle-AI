"""test_twai_mor2.py - MOR2: the real morale from game memory configured (twai_moralemem.py: u+0x8f0 i32, per unit
scale from the calm baseline down to the DeI broken threshold, rout flag u+0x8ec). Synthetic values: fresh 85,
fresh 38, falling to -4, routing -40, the flag. Start: python twai_dev\\tests\\test_twai_mor2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import struct
import tempfile
import time

import twai_combatstate as CS
import twai_fatsync as FS
import twai_moralemem as MM
import twai_paths
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TMP = tempfile.mkdtemp(prefix="twai_mor2_")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- configuration and DeI data
print("-- configuration and DeI data")
check("shipped layout: u+0x8f0 i32, no global FULL/ZERO (per unit scale), rout flag u+0x8ec, configured",
      (MM.MOR1_SPACE, MM.MOR1_OFFSET, MM.MOR1_KIND, MM.MOR1_FULL, MM.MOR1_ZERO, MM.MOR2_ROUT_OFFSET)
      == ("u", 0x8f0, "i32", None, None, 0x8ec) and MM.configured() and not MM.global_scale() and MM.MOR1_ON
      and MM.MOR2_ON)
real = MM.ums_rows() if twai_paths.game_dir() else {}
check("load order (when the game is here): the broken threshold comes from the _kv_morale rows, not from the code",
      not twai_paths.game_dir() or isinstance(real.get(MM.MOR2_BREAK_KEY), float), real)

OLD_CFG = os.environ.get("TWAI_CONFIG")
CFG = os.path.join(TMP, "cfg.json")
with open(CFG, "w", encoding="utf-8") as f:
    f.write(json.dumps({"game_dir": "x"}) + "\n")
os.environ["TWAI_CONFIG"] = CFG      # the real config.json is never read below (probe stays off)
UMS = {"ums_broken_threshold_lower": -50.0, "ums_broken_threshold_upper": -4.0, "ums_wavering_threshold_lower": -3.0,
       "ums_wavering_threshold_upper": 7.0, "ums_shaken_threshold_lower": 8.0, "ums_shaken_threshold_upper": 16.0,
       "ums_steady_threshold_lower": 17.0}
MM.UMS_OVERRIDE = UMS
B = -4.0
check("scale: fresh 85 and fresh 38 both read 100 % at their own baseline (no clip, no false 'shaken')",
      MM.percent(85.0, 85.0, B) == 100.0 and MM.percent(38.0, 38.0, B) == 100.0 and MM.percent(90, 85, B) == 100.0)
check("scale: half way to broken is 50 % for both (85 -> 40.5, 38 -> 17), the broken threshold -4 is 0 %",
      abs(MM.percent(40.5, 85.0, B) - 50.0) < 1e-9 and abs(MM.percent(17.0, 38.0, B) - 50.0) < 1e-9
      and MM.percent(-4.0, 85.0, B) == 0.0 and MM.percent(-4.0, 38.0, B) == 0.0)
check("scale: routing -40 clamps to 0 %; no baseline, no threshold or a baseline at the threshold gives None",
      MM.percent(-40.0, 38.0, B) == 0.0 and MM.percent(20.0, None, B) is None and MM.percent(20.0, 38.0, None) is None
      and MM.percent(0.0, -2.0, B) is None)
check("DeI state from the ums_ thresholds: -4 broken, 7 wavering, 8 and 16 shaken, 17 steady",
      [MM.dei_state(v, UMS) for v in (-4, 7, 8, 16, 17)] == ["broken", "wavering", "shaken", "shaken", "steady"])


# ---------------------------------------------------------------- helper side
class Src:
    def __init__(self):
        self.b, self.reads = bytearray(0x1000), []

    def read(self, a, n):
        self.reads.append((a, n))
        o = a - 0x10000
        return bytes(self.b[o:o + n])


src = Src()
struct.pack_into("<i", src.b, 0x8f0, 60)
src.b[0x8ec] = 2
us = [{"ptr": "0x10000", "alive": 100, "x": 1.0, "z": 2.0, "pts": 3, "level": 0}]
MM.add_morale(src, us, {}, [], 0, lambda d: True)
check("helper: one read gives morale 60 (i32 at 0x8f0) and rout flag 2 (byte at 0x8ec)",
      us[0].get("morale") == 60 and us[0].get("rflag") == 2 and src.reads == [(0x10000 + 0x8ec, 8)], (us, src.reads))
doc = json.dumps({"ver": 1, "time": 100.0, "status": "ok", "units": us})
fus, why, _t = FS.parse(doc, 100.0)
mus, _t2 = MM.parse(doc, 100.0)
check("fatigue file with morale and rflag: FM1c parse still accepts it; the reader carries both keys",
      why is None and len(fus) == 1 and mus[0]["morale"] == 60.0 and mus[0]["rflag"] == 2, (why, mus))
bad, _t3 = MM.parse(json.dumps({"ver": 1, "time": 100.0, "status": "ok", "units": [dict(us[0], rflag=True)]}), 100.0)
check("a bool or out of range rout flag is dropped", bad[0]["rflag"] is None, bad)

# ---------------------------------------------------------------- reader in H1
print("-- reader in H1")
TYPES = {"A1.2": ("Rom_Hastati_Early_Allied", "inf"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf")}
POS = {"A1.2": (0, 0), "A1.3": (30, 0), "E1.1": (0, 200)}


def unit(uid, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(POS[uid][0]), "z": float(POS[uid][1]),
         "bearing": 0.0, "men": 100, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": False, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


class Fat:
    def level(self, uid, default=None):
        return 0.0


NOW, FAT_FILE, MTIME = [time.mktime((2026, 12, 1, 20, 0, 0, 0, 0, -1))], os.path.join(TMP, "fat.json"), [10 ** 15]
MM.clock, MM.FILE_OVERRIDE, MM.TRUTH_OVERRIDE = lambda: NOW[0], FAT_FILE, os.path.join(TMP, "truth.jsonl")


def fat_file(morale, flags):
    out = []
    for k, uid in enumerate(("A1.2", "A1.3", "E1.1")):
        e = {"ptr": "0x%x" % (0x100 * (k + 1)), "alive": 100, "x": POS[uid][0], "z": POS[uid][1], "pts": 0,
             "level": 0, "morale": morale[k]}
        if flags[k] is not None:
            e["rflag"] = flags[k]
        out.append(e)
    with open(FAT_FILE, "w", encoding="utf-8") as f:
        json.dump({"ver": 1, "time": NOW[0], "status": "ok", "units": out}, f)
    MTIME[0] += 10 ** 9
    os.utime(FAT_FILE, ns=(MTIME[0], MTIME[0]))


def run(plan, log=None, t=None):
    """plan: [(ticks, (m A1.2, m A1.3, m E1.1), (flags), {uid: unit kw})]; returns the tactician and its H1 scores."""
    t = t or T.Tactician(DB, log=(log.append if log is not None else None))
    t.fatigue = Fat()
    k, scores = 0, []
    for n, mor, flags, kw in plan:
        for _ in range(n):
            k += 1
            NOW[0] += 1.0
            fat_file(mor, flags)
            us = [unit(uid, **kw.get(uid, {})) for uid in ("A1.2", "A1.3", "E1.1")]
            CS.update(t, {"tick": k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us},
                          "buildings": {}})
            scores.append({uid: t.h1.score(uid) for uid in ("A1.2", "A1.3", "E1.1")})
    return t, scores


def est_of(plan):
    MM.MOR1_ON = False
    try:
        return run(plan)[1]
    finally:
        MM.MOR1_ON = True


def blend(pct, est):
    return int(round(MM.MOR1_WEIGHT * (100.0 - pct) + (1 - MM.MOR1_WEIGHT) * est))


FIRE = {"A1.2": {"under_fire": True}, "A1.3": {"under_fire": True}}
CALM, NOF = (85, 38, 60), (0, 0, 0)
P1 = [(3, CALM, NOF, {})]
lg = []
t1, s1 = run(P1, lg)
e1 = est_of(P1)
l85 = [x for x in lg if x.startswith("MOR1: A1.2 morale 100 (memory) vs break estimate %d" % e1[-1]["A1.2"])]
check("fresh 85 and fresh 38 calm: both 100 %, break = 0.25 * estimate (no change of the H1 meaning)",
      s1[-1]["A1.2"] == blend(100, e1[-1]["A1.2"]) and s1[-1]["A1.3"] == blend(100, e1[-1]["A1.3"]), (s1[-1], e1[-1]))
check("log line 'MOR1: A1.2 morale 100 (memory) vs break estimate MM (raw 85, fresh 85, DeI steady)'",
      l85 and l85[0].endswith("(raw 85, fresh 85, DeI steady)"), lg)

P2 = P1 + [(3, (18, -4, 60), NOF, FIRE)]
lg2 = []
t2, s2 = run(P2, lg2)
e2 = est_of(P2)
check("flank drop under fire: fresh 85 -> 18 reads 24.7 %, the baseline stays 85 (not calm)",
      t2.mor1.base.get("A1.2") == 85 and s2[-1]["A1.2"] == blend(100 * 22 / 89.0, e2[-1]["A1.2"]),
      (t2.mor1.base, s2[-1], e2[-1]))
check("fresh 38 falling to -4 (the DeI broken threshold): 0 %, break = 75 + 0.25 * estimate",
      s2[-1]["A1.3"] == blend(0.0, e2[-1]["A1.3"]), (s2[-1], e2[-1]))

P3 = P1 + [(3, (95, 38, 60), NOF, FIRE)]
t3, s3 = run(P3)
check("a higher value read under fire does not raise the baseline (stays 85)", t3.mor1.base.get("A1.2") == 85,
      t3.mor1.base)

P4 = [(3, CALM, NOF, FIRE)]
lg4 = []
t4, s4 = run(P4, lg4)
e4 = est_of(P4)
check("first seen under fire: no baseline, so no memory value (estimate unchanged, no MOR1 line)",
      [s4[-1][x] for x in ("A1.2", "A1.3")] == [e4[-1][x] for x in ("A1.2", "A1.3")] and "A1.2" not in t4.mor1.base and not [x for x in lg4 if x.startswith("MOR1: A1")],
      (s4[-1], e4[-1], lg4))

P5 = P1 + [(3, (85, -40, 60), (0, 2, 0), {"A1.3": {"routing": True}})]
lg5 = []
t5, s5 = run(P5, lg5)
rl = [x for x in lg5 if x.startswith("MOR2: A1.3")]
check("routing -40 with flag 2: H1 stays 100, line 'MOR2: A1.3 rout flag 2 (memory), state routing yes'",
      s5[-1]["A1.3"] == 100 and rl == ["MOR2: A1.3 rout flag 2 (memory), state routing yes"], (s5[-1], lg5))
check("rout_flag(): 2 for the router, 0 for a calm unit; calm units write no MOR2 line",
      MM.rout_flag(t5, "A1.3") == 2 and MM.rout_flag(t5, "A1.2") == 0
      and not [x for x in lg5 if x.startswith("MOR2: A1.2") or x.startswith("MOR2: E1.1")], lg5)

P6 = P1 + [(2, (85, 5, 60), (0, 3, 0), {})]
lg6 = []
t6, s6 = run(P6, lg6)
check("flag 3 while the state does not rout yet: logged once as 'state routing no' (H1 keeps the state routing)",
      [x for x in lg6 if x.startswith("MOR2:")] == ["MOR2: A1.3 rout flag 3 (memory), state routing no"]
      and s6[-1]["A1.3"] < 100, (lg6, s6[-1]))

for k in range(15):
    NOW[0] += 1.0
check("stale file (15 s without a new one): no reading and no rout flag",
      t6.mor1.reading("A1.2") is None and MM.rout_flag(t6, "A1.3") is None)

MM.UMS_OVERRIDE = {}
lg7 = []
t7, s7 = run(P2, lg7)
MM.UMS_OVERRIDE = UMS
check("no broken threshold in the load order: estimate unchanged, one MOR2 line",
      s7[-1] == e2[-1] and [x for x in lg7 if x.startswith("MOR2: no ")]
      == ["MOR2: no ums_broken_threshold_upper in the load order (memory morale off, H1 keeps the estimate)"],
      (s7[-1], e2[-1], lg7))

MM.MOR1_OFFSET = None
lg8 = []
t8, s8 = run(P2, lg8)
MM.MOR1_OFFSET = 0x8f0
check("MOR1_OFFSET None or MOR1_ON False: H1 exactly the estimate, no MOR1 or MOR2 line",
      s8 == e2 and not [x for x in lg8 if x.startswith("MOR")], (s8[-1], e2[-1]))

MM.MOR2_ON = False
lg10 = []
t10, s10 = run(P5, lg10)
us10 = [{"ptr": "0x10000", "alive": 100, "x": 1.0, "z": 2.0, "pts": 3, "level": 0}]
MM.add_morale(Src(), us10, {}, [], 0, lambda d: True)
cfg_off = MM.configured()
MM.MOR2_ON = True
e5 = est_of(P5)
check("switch MOR2_ON False: H1 exactly the estimate, no MOR1 or MOR2 line, no threshold load",
      s10 == e5 and not [x for x in lg10 if x.startswith("MOR")] and t10.mor1.ums is None and cfg_off is False,
      (s10[-1], e5[-1], lg10))
check("switch MOR2_ON False: the helper adds no morale and no rout flag (as with MOR1_OFFSET None)",
      "morale" not in us10[0] and "rflag" not in us10[0], us10)

MM.MOR1_FULL, MM.MOR1_ZERO = 60.0, 0.0
t9, s9 = run(P1)
MM.MOR1_FULL, MM.MOR1_ZERO = None, None
check("a global FULL/ZERO pair still works (MOR1 style): fresh 85 clips to 100 %, fresh 38 reads 63 %",
      s9[-1]["A1.2"] == blend(100.0, e1[-1]["A1.2"]) and s9[-1]["A1.3"] == blend(100 * 38 / 60.0, e1[-1]["A1.3"]),
      (s9[-1], e1[-1]))

MM.clock, MM.FILE_OVERRIDE, MM.TRUTH_OVERRIDE, MM.UMS_OVERRIDE = time.time, None, None, None
shutil.rmtree(TMP, ignore_errors=True)
if OLD_CFG is None:
    os.environ.pop("TWAI_CONFIG", None)
else:
    os.environ["TWAI_CONFIG"] = OLD_CFG
print("RESULT mor2: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
