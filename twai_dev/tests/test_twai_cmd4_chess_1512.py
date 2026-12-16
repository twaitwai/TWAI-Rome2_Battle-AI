"""test_twai_cmd4_chess_1512.py - CMD4 fix 15.12., step 5 of the cavalry leader design (twai_cavjob, switch CMD4_CHESS_ON):
the job book also offers "ride <other side>" (the idle left pack to the outnumbered right pair, valued as if it were there:
the other wing's chance with the riders added at their arrival fatigue, the uncovered wing as risk) and "hunt <g>" (his general
when exposed, lane clear, no free enemy rider reaches him first). Every check reads the FINAL groups of Tactician.step.
Start: python twai_dev\\tests\\test_twai_cmd4_chess_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_arb5rider as A5R
import twai_cavhold as CH
import twai_cavjob as CJ
import twai_propose as PRO
import twai_tactics as T
import twai_wingpic as WP

CJ.CMD4_CHESS_ON = True   # owner 15.12. evening: the default is off for the next game test; this test keeps the step 5 code tested
if not (CJ.CMD4_JOB_ON and CJ.CMD4_CHESS_ON):   # a run with a switch forced off (regression with the switches off): the on sections cannot run
    print("RESULT cmd4_chess_1512: SKIPPED (CMD4_JOB_ON or CMD4_CHESS_ON forced off; the off sections run inside this test, H1 and H2)")
    sys.exit(0)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
T.H1_ON = False
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False
CH.CH1_ON = CH.CH1B_ON = True
SW0 = (PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, CJ.CMD4_JOB_ON, CJ.CMD4_CHESS_ON)
PRO.ARB5_MODE, PRO.ARB5_RIDER_ALL_ON = "live", True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


EQ, GEN, PR, HO = ("Rom_Equites", "cav"), ("Rom_General", "cav"), ("Rom_Principes_Early_Allied", "inf"), ("Gre_Hoplites", "inf")
JAV = ("CiG_Rome_Numidian_Auxiliary_Cav", "cav")
TY = {"A1.1": GEN, "A1.2": PR, "A1.3": PR, "A1.4": EQ, "A1.6": EQ, "A1.7": EQ, "A1.8": JAV, "A1.9": JAV, "A2.4": EQ, "A2.5": EQ,
      "E1.1": GEN, "E1.2": EQ, "E1.3": EQ, "E1.4": EQ, "E1.17": EQ, "E1.21": HO, "E1.31": HO, "E1.32": HO, "E1.33": HO,
      "E1.34": HO, "E1.35": HO, "E1.36": HO, "E1.28": PR, "A1.5": PR}
LEFT, PAIR = ("A1.4", "A1.6", "A1.7"), ("A2.4", "A2.5")


def unit(uid, x, z, **kw):
    typ, kind = TY[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 75 if uid.endswith(".1") else 150 if kind == "inf" else 60,
         "routing": False, "moving": False, "visible": True, "ammo": 20 if uid in ("A1.8", "A1.9") else None,
         "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


LAST = {}
RES0 = PRO.resolve


def _res(tac, st, groups, foes):
    out = RES0(tac, st, groups, foes)
    LAST["g"] = copy.deepcopy(groups)
    return out


PRO.resolve = _res


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A1.7": "hammer_left", "A1.8": "hammer_left", "A1.9": "hammer_left", "A2.4": "hammer_right",
               "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


BASE = {"A1.1": (0, -70), "A1.2": (-100, 100), "A1.3": (100, 100), "A1.4": (-100, -20), "A1.6": (-130, -20), "A1.7": (-100, -50),
        "A2.4": (220, 0), "A2.5": (250, 0),
        "E1.2": (250, 160), "E1.3": (280, 170), "E1.4": (310, 170),   # > 300 m from the general (Z13z7: the cavalry stays with him)
        "E1.31": (-150, 420), "E1.32": (-50, 420), "E1.33": (50, 420), "E1.34": (150, 420), "E1.35": (250, 420), "E1.36": (350, 420)}


def scene(tick, over=None, drop=()):
    pos = dict(BASE)
    pos.update(over or {})
    us = [unit(k, v[0], v[1]) for k, v in pos.items() if v is not None and k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True}


def run(t, ticks, over=None, drop=(), t0=1700):
    rows = []
    for i in ticks:
        st = scene(t0 + i, over(i) if callable(over) else over, drop)
        t.tick = t0 + i
        t.observe(st)
        t.step(st)
        names = {}
        for g in LAST.get("g", []):
            for u in g.get("units") or ():
                names.setdefault(u, (g.get("name"), g.get("target"), g.get("to")))
        rows.append(names)
    return rows, st


def has(r, uid, word):
    return word in ((r.get(uid) or ("",))[0] or "")


CS = __import__("twai_cavsweep")
CS.CS1_ON = False   # scene reason: CS1's superiority sweep is another rider job (it would send the left pack to hunt E1.2 on the
# right itself); the chess offers of the book are isolated here, CS1 stays off in this file only


def ride_logs(lg):
    return [x for x in lg if x.startswith("CMD4: A1.") and " ride " in x]


print("--- A. switches, helpers")
check("A1 CMD4_CHESS_ON on (set by this test), no book run yet: chess_owns False, bound_for empty, riding empty", CJ.CMD4_CHESS_ON is True
      and not CJ.chess_owns(tactician([])) and WP.bound_for(tactician([]), scene(1700), "right") == []
      and CJ.riding(tactician([]), 1700) == {})

print("--- B. the idle left pack rides to the outnumbered right pair")
lg = []
t = tactician(lg)
rows, st = run(t, range(0, 21, 2))
last = rows[-1]
tb = tactician([])
_r, stb = run(tb, [0])
check("B1 the right wing is cover (own 2 vs 3 free riders), the left has no enemy", WP.state_of(tb, stb, "right") == "cover"
      and WP.state_of(tb, stb, "left") == "free")
check("B2 all three idle left riders get the ride-over group (final groups)", all(has(last, u, "ride right") for u in LEFT), last)
d_ = lambda a_, b_: ((a_[0] - b_[0]) ** 2 + (a_[1] - b_[1]) ** 2) ** 0.5   # noqa: E731
check("B3 the ride goes to a wait point nearer to the right pair than where the rider stood", all(
    last[u][2] and d_(last[u][2], (235, 0)) < d_(BASE[u], (235, 0)) - 100 for u in LEFT), {u: last[u][2] for u in LEFT})
check("B4 log CMD4: <rider> ride right v ... once per rider with G, R, left open, eta, fatigue", len(ride_logs(lg)) == 3
      and "left open none" in ride_logs(lg)[0] and "eta" in ride_logs(lg)[0] and "fatigue" in ride_logs(lg)[0], ride_logs(lg))
pic = WP.picture(t, st)
check("B5 bound_for: the picture counts the riding riders at the right wing and not at the left", WP.bound_for(t, st, "right") == sorted(LEFT)
      and set(LEFT) <= set(pic["side"]["right"]["own"]) and not set(LEFT) & set(pic["side"]["left"]["own"]), WP.bound_for(t, st, "right"))
check("B6 the right pair itself is not offered a ride (it keeps CH1's wait)", has(last, "A2.4", "waits") and has(last, "A2.5", "waits"), last)

print("--- C. a longer ride is worth less (arrival fatigue)")
v = {}
for name, x in (("near", -60), ("far", -100)):
    lg2 = []
    t2 = tactician(lg2)
    t2.fatigue.level = lambda uid, default=None: 0.0   # tac.fatigue: every unit fresh (level 0) (arrival_factor reads it)
    run(t2, range(0, 5, 2), {"A1.4": (x, -20), "A1.6": (x - 30, -20), "A1.7": (x, -50)})
    ll = ride_logs(lg2)
    v[name] = (float(ll[0].split(" v ")[1].split(" ")[0]), float(ll[0].split("fatigue ")[1].rstrip(")")), float(ll[0].split("eta ")[1].split(" ")[0])) if ll else None
check("C1 the far ride has the later arrival (lateness: only the share of the fight within CH1_WINDOW_S counts) and the lower value", v["near"]
      and v["far"] and v["far"][2] > v["near"][2] and v["far"][0] < v["near"][0], v)
lg2 = []
t2 = tactician(lg2)
run(t2, range(0, 61, 2), {"A1.4": (-400, -20), "A1.6": (-430, -20), "A1.7": (-400, -50)})
caps = [x for x in lg2 if x.startswith("CMD4: ride left to ") and "dropped" in x]
check("C2 a ride over twice CH1_WINDOW_S (eta 50 s) is not made, logged once per side and 30 s", len(caps) in (2, 3) and not ride_logs(lg2)
      and "eta" in caps[0] and "over 50 s" in caps[0], (len(caps), caps[:2]))

print("--- D. the uncovered wing: own javelin riders left that a free enemy rider reaches make 'stay' win")
lg3 = []
t3 = tactician(lg3)
T0 = TY.copy()
over = {"A1.8": (-110, -40), "A1.9": (-90, -60), "E1.17": (-120, 150)}
TY["E1.17"] = EQ
rows3, st3 = run(t3, [0], over)   # the first tick: the CMD4 charge on E1.17 of the later ticks is another job
last3 = rows3[-1]
check("D1 the left pack stays (no ride-over group, no ride log) while a free enemy rider reaches the javelin riders", not any(
    has(last3, u, "ride ") for u in LEFT) and not ride_logs(lg3), ({u: (last3.get(u) or ('-',))[0] for u in LEFT}, ride_logs(lg3)))
pic3 = WP.picture(t3, st3)
us3 = [st3["by_id"][u] for u in LEFT]
ctx3 = CH.Ctx(t3, st3, {"u": {}})
rv = CJ.ride_value(ctx3, pic3, "left", "right", us3, CJ._enemy_riders(ctx3, pic3))
t3b = tactician([])
_rows, st3b = run(t3b, [0], {"A1.8": (-110, -40), "A1.9": (-90, -60)})
ctx3b = CH.Ctx(t3b, st3b, {"u": {}})
pic3b = WP.picture(t3b, st3b)
rv0 = CJ.ride_value(ctx3b, pic3b, "left", "right", [st3b["by_id"][u] for u in LEFT], CJ._enemy_riders(ctx3b, pic3b))
check("D2 ride_value: the uncovered wing is a risk (R > 0), absent in the scene without the enemy rider on the left", rv is not None
      and rv[2] > 0 and rv0 is not None and rv0[2] == 0.0 and rv[0] < rv0[0], (rv, rv0))

print("--- E. hunt the general")
FE = __import__("twai_farfoes")
TY["E1.1"] = GEN
OV4, DR4 = {"E1.1": (-100, 320)}, ("E1.2", "E1.3", "E1.4")
idle = lambda: [{"name": "Hammer %s" % u, "units": [u], "task": "move", "to": [-100, 100], "run": True} for u in LEFT + PAIR]   # noqa: E731


def hunt_setup(chess):
    """One full step (the book is live), then the book's step and FE1's hook on idle hammer groups (the riders of a full step
    wait for the hammer start: 'Hammer left waits' is no free group for a hunt)."""
    CJ.CMD4_CHESS_ON = chess
    lg_ = []
    t_ = tactician(lg_)
    rows_, st_ = run(t_, [0, 2], OV4, drop=DR4)
    ctx_ = CH.Ctx(t_, st_, {"u": {}})
    t_.__dict__["_cmd4job"]["cx"] = None   # the full step's chess build saw waiting hammer riders: build again
    gs_ = idle()
    CJ.step(ctx_, {}, gs_, st_["tick"])
    fg_ = idle()
    FE.hunt(t_, st_, fg_, t_.foes(st_))
    return t_, st_, ctx_, lg_, fg_


t4, st4, ctx4, lg4, fg4 = hunt_setup(True)
h4 = CJ._hunt_eval(ctx4, {u: st4["by_id"][u] for u in LEFT + PAIR}, {}, idle(), st4["tick"])
check("E1 a lone uncovered general, no free enemy rider: a gang of the free riders is offered a hunt with a value above 0", h4
      and all(h["gid"] == "E1.1" and h["v"] > 0 for h in h4.values()) and len(h4) >= 1, h4)
rec4 = {u: ((PRO.registry(t4).get(u) or {}).get("job") or {}).get("CMD4") for u in h4}
check("E2 the book offers the hunt (record src CMD4, kind hunt, target E1.1), logs 'CMD4: <rider> hunt E1.1 v', and FE1 starts no hunt of its own",
      all(r is not None and r["rdr"]["how"] == "hunt" and r["rdr"]["tid"] == "E1.1" for r in rec4.values())
      and any(x.startswith("CMD4: A1.") and " hunt E1.1 v " in x for x in lg4)
      and not any(g["name"].startswith("FE1 hunt") for g in fg4) and CJ.chess_owns(t4, "E1.1") and not CJ.chess_owns(t4, "E1.9"), (rec4, [g["name"] for g in fg4]))
t5, st5, ctx5, lg5, fg5 = hunt_setup(False)
check("E3 CMD4_CHESS_ON off: no CMD4 hunt or ride record, FE1 hunts the general as before ('FE1 hunt' group)", not any(
    ((PRO.registry(t5).get(u) or {}).get("job") or {}).get("CMD4", {}).get("rdr", {}).get("how") in ("hunt", "ride") for u in LEFT + PAIR)
      and any(g["name"].startswith("FE1 hunt") for g in fg5) and not CJ.chess_owns(t5), [g["name"] for g in fg5])
CJ.CMD4_CHESS_ON = True
lg6 = []
t6 = tactician(lg6)
TY["E1.17"] = EQ
over6 = {"E1.1": (350, 300), "E1.17": (340, 310)}
rows6, st6 = run(t6, range(0, 15, 2), over6, drop=("E1.2", "E1.3", "E1.4"))
check("E4 the general with an escort (E1.17 within 80 m) is not unprotected: no hunt offer, no FE1 hunt", not any(
    has(rows6[-1], u, "CMD4 hunt") or has(rows6[-1], u, "FE1 hunt") for u in LEFT + PAIR) and not any(" hunt E1.1 v" in x for x in lg6), rows6[-1])

print("--- E2. the full step hunts too (no hunt off for everyone)")
OVF = {"A1.2": (100, 100), "A1.3": (150, 100), "A1.5": None, "E1.21": (100, 112), "E1.28": (150, 112), "E1.1": (-100, 330),
       "E1.2": None, "E1.3": None, "E1.4": None, "A2.4": None, "A2.5": None}   # own foot bound with his foot: the hammer riders are free groups
lgf = []
tf = tactician(lgf)
rowsf, stf = run(tf, range(0, 12, 2), OVF)
hf = [u for u in LEFT if (rowsf[-1].get(u) or (None, None))[1] == "E1.1" and (has(rowsf[-1], u, "FE1 hunt") or has(rowsf[-1], u, "CMD4 hunt"))]
check("E6 full Tactician.step, uncovered general, free hammer riders: the general is hunted (FE1 forms it first in the tick, the book offers "
      "when FE1 cannot: the narrow gate leaves the hunt to FE1 until the book offers one)", len(hf) >= 1
      and not any("error" in x.lower() for x in lgf if x.startswith(("CMD4", "FE1"))), (rowsf[-1], [x for x in lgf if "hunt" in x][:2]))

print("--- F. the choice among a rider's jobs")
m = {"pick": {}}
now = 1000
c1 = CJ._choose(m, "A1.4", {"rear": 100.0, "hunt": 60.0}, now)
check("F1 hunting wins only when its value is higher than hammering on: rear 100 against hunt 60 -> rear", c1 == "rear", c1)
check("F2 a running job is not replaced inside its 10 s hold, even by 3 x its value", CJ._choose(m, "A1.4", {"rear": 100.0, "hunt": 300.0}, now + 5) == "rear")
check("F3 after the hold only 1.2 x counts: hunt 110 keeps rear, hunt 130 takes over", CJ._choose(m, "A1.4", {"rear": 100.0, "hunt": 110.0}, now + 12) == "rear"
      and CJ._choose(m, "A1.4", {"rear": 100.0, "hunt": 130.0}, now + 13) == "hunt")
check("F4 the pack takes over at once at 1.2 x (no hold), and a vanished option is left", CJ._choose({"pick": {"A1.4": {"how": "hunt", "t0": now}}}, "A1.4",
      {"hunt": 50.0, "pack": 70.0}, now + 1) == "pack" and CJ._choose({"pick": {"A1.4": {"how": "hunt", "t0": now}}}, "A1.4", {"rear": 5.0}, now + 1) == "rear")

print("--- G. the hooks of FE1, F3 and GH2")
own0 = CJ.chess_owns
CJ.chess_owns = lambda tac, gid=None: True
lg7 = []
t7 = tactician(lg7)
rows7, st7 = run(t7, range(0, 9, 2), OV4, drop=DR4)
check("G1 chess_owns True: FE1 forms no hunt, F3 forms no 'general' gang, GH2 starts no mass", not (t7.__dict__.get("_fe1h") or {}).get("hunt")
      and not any(x.startswith("F3: gang on E1.1") or x.startswith("FE1: hunt on the enemy general") or x.startswith("GH2:") for x in lg7), lg7[-3:])
CJ.chess_owns = own0
GNG = __import__("twai_gangup")
cg = __import__("twai_front2")._Ctx(t7, st7, idle(), t7.foes(st7))
cg.foes_list = list(t7.foes(st7))
cg.f3_help = []
gen7 = next(e for e in cg.foes_list if t7.is_general(e))
CJ.chess_owns = lambda tac, gid=None: False
f3_off = GNG._target_ok(cg, gen7, "general")
CJ.chess_owns = lambda tac, gid=None: True
f3_on = GNG._target_ok(cg, gen7, "general")
CJ.chess_owns = own0
check("G2 F3's 'general' gang target: allowed as before, refused while the book hunts (chess_owns)", f3_off is True and f3_on is False, (f3_off, f3_on))

print("--- H. full step guard, switches on and off")
bad, offers = [], {}
for sw in (True, False):
    CJ.CMD4_CHESS_ON = sw
    lg8 = []
    t8 = tactician(lg8)
    try:
        run(t8, range(0, 41, 2), lambda i: {"E1.1": (-100, 320)} if 10 <= i < 30 else {})
    except Exception as ex:  # noqa: BLE001
        bad.append((sw, repr(ex)))
    bad += [(sw, x) for x in lg8 if ("CMD4" in x or "ARB5 rider" in x) and "error" in x.lower()]
    offers[sw] = len(ride_logs(lg8)) + sum(1 for x in lg8 if x.startswith("CMD4: A") and " hunt " in x)
check("H1 full Tactician.step 40 s, chess on and off: no exception, no error line; offers only with the switch on", not bad
      and offers[True] > 0 and offers[False] == 0, (bad[:3], offers))
CJ.CMD4_CHESS_ON = True
CJ.CMD4_JOB_ON = False
lg9 = []
rows9, _s = run(tactician(lg9), range(0, 15, 2))
check("H2 CMD4_JOB_ON off (the whole book): no ride, no chess_owns", not ride_logs(lg9) and not CJ.chess_owns(tactician([])))

(PRO.ARB5_RIDER_ALL_ON, PRO.ARB5_MODE, CJ.CMD4_JOB_ON, CJ.CMD4_CHESS_ON) = SW0
PRO.resolve = RES0
print("RESULT cmd4_chess_1512: %s (%d checks)" % ("OK" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails)), len(done)))
sys.exit(len(fails))
