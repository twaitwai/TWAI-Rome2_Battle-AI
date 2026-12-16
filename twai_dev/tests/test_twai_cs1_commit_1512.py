"""test_twai_cs1_commit_1512.py - CS1 fix 15.12.: riders stay in a rider melee together (twai_cs1commit.py, switch
twai_cavsweep.CS1_COMMIT_ON, static ratio twai_gangpower.ratio(static=True), hooks in twai_cavhold and twai_wingpic).
Scene of game test 20261215_012707 battle 4 (the numbers are chosen): 8 own riders (A1.4 ... A2.5, 100 men) against his
7 (50 men each), army ratio 2.35 before the contact. At t=465 four own riders (A1.6, A1.34, A1.35, A2.4) meet four of his
riders, the rest of his 7 stand behind them. From the contact on the own riders ride downhill (TR1 pair factor 0.75, a
stub here) and carry a break score of 40 (H1 stub): the army FULL ratio falls from 2.35 to 1.41 with no loss, the STATIC
ratio stays 2.35. Before the fix the sweep ended at once (superiority lost), the free mates fell back to "Hammer waits"
and the four in melee fought alone. All checks run the full Tactician.step (CS1 -> CH1 -> ESC1 -> arbiter).
Every guard of sections 1 to 4 fails with CS1_COMMIT_ON False (run the file with the argument "off": the guards flip).
Start: python twai_dev\\tests\\test_twai_cs1_commit_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CS1 bar 2.0 / 2.5; the live KU1 bars are tested in test_twai_ku1_live_1512
import copy
import math
import os
import sys

import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cs1commit as CMT
import twai_escape as ESC
import twai_gangpower as GP
import twai_groundfx as GX
import twai_reply as RP
import twai_tactics as T
import twai_wingpic as WP

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False   # the stub below stands in for tac.h1
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_COMMIT_ON, GX.pair_factor, ESC.can_escape)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


EQ, GEN, MIS = ("Rom_Equites", "cav"), ("Rom_General", "cav"), ("AOR_9_Campanian_Cav", "cav")
OWN = ["A1.4", "A1.6", "A1.7", "A1.30", "A1.34", "A1.35", "A2.4", "A2.5"]
HIS = ["E1.%d" % i for i in range(3, 10)]
ENG = ["A1.6", "A1.34", "A1.35", "A2.4"]            # in melee from t=465
MATES = ["A1.7", "A1.30"]                            # free, within reach of the melee
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
         "E1.20": ("Gal_Axewarriors", "inf")}
TYPES.update({k: EQ for k in OWN + HIS})
MEN = {k: 100 for k in OWN}
MEN.update({k: 50 for k in HIS})
MEN.update({"A1.1": 75, "A1.2": 150, "A1.3": 150, "E1.20": 150})
XS = {"A1.4": 150, "A1.6": 190, "A1.7": 230, "A1.30": 270, "A1.34": 310, "A1.35": 350, "A2.4": 390, "A2.5": 430}


def unit(uid, x, z, types, men, **kw):
    typ, kind = types[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men.get(uid, 100), "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


class H1:
    """tac.h1 stub: a break score per unit (None: unknown, brk discount 1.0)."""

    def __init__(self):
        self.sc = {}

    def score(self, uid):
        return self.sc.get(uid)

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""

    def update(self, tac, st):
        pass


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A1.7": "hammer_left", "A1.30": "hammer_left", "A1.34": "hammer_right", "A1.35": "hammer_right",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def scene(tick, contact, types, men, foot=None, ammo=None, strong=None, extra=(), his_extra=()):
    """foot = (x, z, bearing): an enemy axe foot unit E1.20; strong = men of his riders after the contact; extra: far own
    riders (id, x, z)."""
    pos = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0)}
    for k in OWN:
        pos[k] = (XS[k], 40)
    for i, k in enumerate(HIS):
        pos[k] = (200 + 40 * i, 330)
    if contact:
        for i, k in enumerate(ENG):
            pos[k] = (230 + 40 * i, 200)
            pos[HIS[i]] = (230 + 40 * i, 215)
        for i, k in enumerate(HIS[4:]):
            pos[k] = (260 + 40 * i, 235)
    us = [unit(k, v[0], v[1], types, men, **({"ammo": ammo[k]} if ammo and k in ammo else {})) for k, v in pos.items()]
    for k, x, z in extra:
        us.append(unit(k, x, z, types, men))
    if contact and strong:
        for u in us:
            if u["id"] in HIS:
                u["men"] = strong
    if foot is not None:
        us.append(unit("E1.20", foot[0], foot[1], types, men, bearing=foot[2]))
    for k, x, z in his_extra if contact else ():   # more of his riders appear on the right side, too far for the melee
        us.append(unit(k, x, z, types, men))
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def play(switch=True, n0=455, n1=490, contact_at=465, foot_from=None, esc=None, types=None, men=None, extra=(),
         his_extra=(), **kw):
    """The full Tactician.step over ticks n0..n1; returns {"names": [{uid: group}], "logs", "t", "st", "rec"}."""
    CS.CS1_COMMIT_ON = switch and SWITCH
    ty, mn, own = dict(TYPES, **(types or {})), dict(MEN, **(men or {})), list(OWN)
    for k, x, z in extra:
        ty.setdefault(k, EQ)
        mn.setdefault(k, 100)
        own.append(k)
    for k, x, z in his_extra:
        ty[k], mn[k] = EQ, 400
    pf = GX.pair_factor
    cnow = {"on": False}
    GX.pair_factor = lambda tac, a, e: 0.75 if cnow["on"] and a.get("side") == "A" else pf(tac, a, e)
    if esc is not None:
        ESC.can_escape = esc
    logs, t, out, st = [], None, [], None
    t = tactician(logs)
    t.roles.update({k: "hammer_left" for k, _x, _z in extra})
    for tick in range(n0, n1):
        contact = tick >= contact_at
        cnow["on"] = contact
        ft = kw.get("foot") if foot_from is not None and tick >= foot_from else None
        st = scene(tick, contact, ty, mn, foot=ft, ammo=kw.get("ammo"), strong=kw.get("strong"), extra=extra,
                   his_extra=his_extra)
        if contact:
            for k in own:
                t.h1.sc[k] = 40
        t.tick, t.notes = tick, {}
        t.observe(st)
        t.step(st)
        out.append({k: holder(t.last_groups, k) for k in own})
    GX.pair_factor = pf
    ESC.can_escape = OLD[5]
    return {"names": out, "logs": logs, "t": t, "st": st}


def names(r, uid, i0, i1):
    return [str(r["names"][i].get(uid, {}).get("name")) for i in range(i0, i1)]


def cs_logs(r, *words):
    return [x for x in r["logs"] if x.startswith("CS1") and all(w in x for w in words)]


FAR = [("A1.%d" % (60 + i), -500.0 - 30 * i, 20.0) for i in range(8, 16)]   # 8 more own riders on the left, far off
# ---------------------------------------------------------------------------------------------------------------------
print("--- 0. the static ratio (pure)")
logs0 = []
t0 = tactician(logs0)
a = unit("A1.4", 0, 0, TYPES, MEN)
e = unit("E1.3", 0, 40, TYPES, MEN)
pf0 = GX.pair_factor
exact = math.exp(GP.edge(t0, a, e) / GP.GP_MEN_SCALE)   # H1 stub: no scores, brk 1.0 both sides
check("default ratio unchanged (static=False is the old formula), static equals it on neutral ground and no scores",
      abs(GP.ratio(t0, a, e) - exact) < 1e-9 and abs(GP.ratio(t0, a, e, static=True) - exact) < 1e-9
      and abs(GP.ratio(t0, a, e, False) - GP.ratio(t0, a, e)) < 1e-12, (GP.ratio(t0, a, e), exact))
GX.pair_factor = lambda tac, a_, e_: 0.75   # the own riders ride downhill
t0.h1.sc["A1.4"] = 40                        # charge fatigue and contact points: break discount 0.8
full, stat = GP.ratio(t0, a, e), GP.ratio(t0, a, e, static=True)
t0.h1.sc["E1.3"] = 40                        # his break score stays in the static ratio (he is worn when he is worn)
check("height factor 0.75 and an own break score of 40: the full ratio falls to 0.6 of itself, the static ratio does not; "
      "his own break discount stays in it (0.8: ratio x 1.25)",
      abs(full - exact * 0.75 * 0.8) < 1e-9 and abs(stat - exact) < 1e-9
      and abs(GP.ratio(t0, a, e, static=True) - exact / 0.8) < 1e-9, (full, stat, exact))
GX.pair_factor = pf0
st0 = scene(466, True, TYPES, MEN)
GX.pair_factor = lambda tac, a_, e_: 0.75 if a_.get("side") == "A" else pf0(tac, a_, e_)
t0.h1.sc.clear()
t0.h1.sc.update({k: 40 for k in OWN})
rf = CH.army_ratio(t0, st0)
before = copy.deepcopy(t0.__dict__.get("_ch1b"))
n_logs = len(logs0)
rs, rs0 = CH.army_ratio_static(t0, st0), CH.army_ratio_static(t0, st0, True)
after = t0.__dict__.get("_ch1b")
check("army: the static ratio stays 2.35 while the full ratio falls under 1.7 (the sweep's end line, 0.85 x 2.0); the static "
      "call touches no CH1b state and logs nothing",
      rs > 2.2 and rf < 1.7 and rs > rf and rs0 > 2.2 and before == after and len(logs0) == n_logs, (rs, rf, rs0))
ctxs = CH.Ctx(t0, st0, None, static=True)
ctxf = CH.Ctx(t0, st0, None)
check("Ctx(static=True) has its own ratio cache key: the same pair, two values, no leak into the default Ctx",
      abs(ctxs.ratio(st0["by_id"]["A1.4"], st0["by_id"]["E1.3"]) - ctxf.ratio(st0["by_id"]["A1.4"], st0["by_id"]["E1.3"])
          * 1 / (0.75 * 0.8)) < 1e-6 and (("A1.4", "E1.3", True) in ctxs.rc) and (("A1.4", "E1.3", False) in ctxf.rc)
      and not any(k[2] for k in ctxf.rc))
GX.pair_factor = pf0

# ---------------------------------------------------------------------------------------------------------------------
print("--- 1. battle 4: the contact at t=465, full step (index 0 = t455, 10 = t465, 11..34 = contact ticks)")
R = play(True)
lg = R["logs"]
check("before the contact the sweep is on from the first tick (CS1 start line and the ratios line with full, static, local)",
      any(x.startswith("CS1: sweep on") for x in lg) and any(
          x.startswith("CS1: ratios at the start") and "full" in x and "static" in x and "local" in x for x in lg),
      cs_logs(R)[:3])
check("the contact does not end the sweep: no 'sweep off' in 25 contact ticks although the full ratio is under 1.7",
      not any("sweep off" in x for x in lg), cs_logs(R, "sweep off"))
check("GUARD one commitment line (at most 2 in 35 ticks): engaged A1.6 A1.34 A1.35 A2.4, joining A1.7 and A1.30, with full, "
      "static and local ratio",
      any(x.startswith("CS1: commit hold") and "full 1.4" in x and "static 2.3" in x and "local" in x
          and "engaged A1.34, A1.35, A1.6, A2.4" in x and "joining A1.30, A1.7" in x for x in lg)
      and len(cs_logs(R, "CS1: commit")) <= 2, cs_logs(R, "commit"))
mate_ok = all(str(n).startswith("CS1 hunt") for u in MATES for n in names(R, u, 12, 35))
check("GUARD the free mates A1.7 and A1.30 keep an attack for 24 ticks (CS1 hunt, never a Hammer wait, WR1, CH1, ESC1 group)",
      mate_ok, {u: names(R, u, 11, 20) for u in MATES})
tg = {u: {R["names"][i][u].get("target") for i in range(12, 35)} for u in MATES}
check("GUARD the mates join the melee: their targets are his riders in contact with A1.6, A1.34, A1.35, A2.4, two "
      "different ones (spread)",
      all(len(v) == 1 and next(iter(v)) in HIS[:4] for v in tg.values()) and len({next(iter(v)) for v in tg.values()}) == 2, tg)
check("the four in melee are never pulled out (no CH1 wait or break off, no CS1 out, no move group) in 24 ticks",
      all(not str(R["names"][i][u].get("name")).startswith(("CH1", "CS1 out")) and R["names"][i][u].get("task") != "move"
          for i in range(12, 35) for u in ENG), {u: names(R, u, 11, 14) for u in ENG})
RW = play(True, extra=FAR, his_extra=[("E1.30", 420.0, 800.0), ("E1.31", 460.0, 800.0)])
RW_off = play(False, extra=FAR, his_extra=[("E1.30", 420.0, 800.0), ("E1.31", 460.0, 800.0)])
wst = lambda r: (WP.picture(r["t"], r["st"]) or {"side": {}})["side"].get("right", {}).get("state")   # noqa: E731
check("GUARD the wing picture: two strong riders of his appear on the right side far off (ratio 0.68): the wing is 'cover' "
      "without the commitment and 'free' with it (one tick behind at most); the mates keep their hunt from t466 on",
      wst(RW_off) == "cover" and wst(RW) == "free" and sum("wing right cover" in x for x in RW["logs"]) <= 1
      and all(str(n).startswith("CS1 hunt") for u in MATES for n in names(RW, u, 12, 35)),
      (wst(RW), wst(RW_off), [x for x in RW["logs"] if "wing right" in x][:3]))
check("the two far riders A1.4 and A2.5 (30 s from the melee) hunt on as before",
      all(str(n).startswith("CS1 hunt") for u in ("A1.4", "A2.5") for n in names(R, u, 12, 35)),
      {u: names(R, u, 11, 14) for u in ("A1.4", "A2.5")})

print("--- 2. before the contact and with the switch off")
R_off = play(False)
check("no contact, no commitment: the 10 ticks before the contact are identical with the switch on and off",
      all(R["names"][i][u].get("name") == R_off["names"][i][u].get("name") and R["names"][i][u].get("target")
          == R_off["names"][i][u].get("target") for i in range(0, 10) for u in OWN), "differs")
check("switch off: the bug as it was (sweep off after the 15 s minimum, 'superiority lost', mates back to Hammer waits); no "
      "commitment line, no ratios line, no 'CS1 out' group",
      any(x.startswith("CS1: sweep off (superiority lost") for x in R_off["logs"])
      and all(str(R_off["names"][34][u].get("name")).startswith("Hammer") for u in MATES)
      and not cs_logs(R_off, "commit") and not cs_logs(R_off, "ratios")
      and not any(str(R_off["names"][i][u].get("name")).startswith("CS1 out") for i in range(35) for u in OWN),
      cs_logs(R_off, "sweep off"))

# ---------------------------------------------------------------------------------------------------------------------
print("--- 3. the cycle: at most 2 javelin riders keep a keep range hunt")
MISS = {"A1.7": MIS, "A1.30": MIS, "A1.60": MIS}
SK = ("A1.7", "A1.30", "A1.60")
RM = play(True, types=MISS, men={k: 100 for k in MISS}, ammo={k: 20 for k in SK},
          extra=[("A1.60", 215, 150)])   # three javelin mates near the melee
keep = [k for k in SK if "keep_range_m" in RM["names"][30][k]]
plain = [k for k in SK if str(RM["names"][30][k].get("name")).startswith("CS1 hunt")
         and "keep_range_m" not in RM["names"][30][k]]
check("GUARD three javelin mates with ammunition: exactly 2 keep a keep range hunt (the cycle), the third charges in",
      len(keep) == 2 and len(plain) == 1 and len(set(keep) | set(plain)) == 3, (keep, plain, cs_logs(RM, "commit")))
RM2 = RM
check("GUARD no javelin rider among the mates (the main scene): cycling none and no keep range group; javelin mates are "
      "named in the log line",
      any("cycling none" in x for x in cs_logs(R, "commit hold")) and not any(
          "keep_range_m" in R["names"][i][u] for i in range(12, 35) for u in OWN)
      and any("cycling" in x and "cycling none" not in x for x in cs_logs(RM2, "commit")), cs_logs(RM2, "commit"))

# ---------------------------------------------------------------------------------------------------------------------
print("--- 4. the end: for all together")
foot = (330.0, 270.0, 180.0)   # E1.20 axe foot 55 m from the melee, facing it
RF = play(True, foot_from=468, foot=foot)
ends = cs_logs(RF, "commit end")
check("GUARD enemy foot within 60 m of the melee: the commitment ends (one 'commit end' line, the foot named) and the sweep goes off",
      len(ends) == 1 and "enemy foot E1.20" in ends[0] and any(x.startswith("CS1: sweep off (commitment ended") for x in RF["logs"]),
      cs_logs(RF, "commit", "sweep"))
outs = {u: [str(RF["names"][i][u].get("name")) for i in range(13, 24)] for u in MATES}
check("GUARD all out together: the mates and the engaged are named in the end line, the mates get 'CS1 out' rides for "
      "10 ticks and then the role's group again",
      all(sum(n == "CS1 out " + u for n in v) == 10 for u, v in outs.items())
      and any("A1.6" in x and "A1.7" in x and "A2.4" in x for x in ends)
      and all(not str(RF["names"][i][u].get("name")).startswith("CS1 out") for i in range(24, 35) for u in MATES), outs)
RFA = play(True, foot_from=468, foot=(330.0, 320.0, 180.0))   # 105 m, 3.2 m/s: 45 m / 3.2 = 14 s: arriving
RFW = play(True, foot_from=468, foot=(330.0, 320.0, 0.0))     # the same foot facing away
RFN = play(True, foot_from=468, foot=(330.0, 420.0, 180.0))   # 205 m: (205-60)/3.2 = 45 s
check("GUARD enemy foot 105 m away facing the melee arrives within 15 s: the commitment ends; facing away, or 205 m away "
      "(45 s): no end",
      any("arriving within 15 s" in x for x in cs_logs(RFA, "commit end"))
      and not cs_logs(RFW, "commit end") and not cs_logs(RFN, "commit end"), (cs_logs(RFA, "commit"), cs_logs(RFW, "commit end")))
LOC = dict(strong=125, extra=FAR)
RL = play(True, esc=lambda *a, **k: (True, None, "stub", True), **LOC)
check("GUARD local static ratio under 1.0 (0.66) and the engaged can escape: ends for all together, sweep off, out rides; "
      "the end lines carry full, static and local ratio and the reason",
      any("local static ratio 0.66 under 1.0" in x for x in cs_logs(RL, "commit end"))
      and all(("full" in x and "static" in x and "local" in x) for x in cs_logs(RL, "commit end") + cs_logs(RF, "commit end"))
      and any(x.startswith("CS1: sweep off (commitment ended") for x in RL["logs"])
      and all(str(RL["names"][13][u].get("name")) == "CS1 out " + u for u in MATES), cs_logs(RL, "commit"))
RL2 = play(True, esc=lambda *a, **k: (False, None, "stub", True), **LOC)
check("GUARD local under 1.0 and the engaged cannot escape: idle, no end, no new joins, no out ride, the sweep goes on",
      any(x.startswith("CS1: commit idle") for x in RL2["logs"]) and not cs_logs(RL2, "commit end")
      and not any("sweep off" in x for x in RL2["logs"])
      and not any(str(RL2["names"][i][u].get("name")).startswith("CS1 out") for i in range(35) for u in OWN),
      cs_logs(RL2, "commit", "sweep"))

# ---------------------------------------------------------------------------------------------------------------------
print("--- 5. readers: CH1 and the wing picture")
T_ = tactician([])
T_.tick = 480
st5 = scene(480, True, TYPES, MEN, extra=[], strong=250)   # his riders far stronger: a free mate's attack is CH1's to hold
T_.h1.sc.update({k: 40 for k in OWN})
foes5 = T_.foes(st5)
T_.__dict__["_cs1"] = {"commit": {"tick": 480, "ids": {"A1.7"}}}   # as if CS1 committed the mate A1.7
gs = [{"name": "Hammer left", "units": ["A1.7"], "task": "attack", "target": "E1.3", "run": True}]
CH.apply(T_, st5, gs, foes5)
held = holder(gs, "A1.7").get("name")
T_.__dict__["_cs1"] = {}
gs2 = [{"name": "Hammer left", "units": ["A1.7"], "task": "attack", "target": "E1.3", "run": True}]
CH.apply(T_, st5, gs2, foes5)
check("GUARD CH1 leaves a committed rider alone (its group stays) and holds the same rider back when it is not committed",
      held == "Hammer left" and str(holder(gs2, "A1.7").get("name")).startswith("CH1"), (held, holder(gs2, "A1.7").get("name")))
T_.__dict__["_cs1"] = {"commit": {"tick": 500, "ids": {"A1.6"}}}
check("committed ids: fresh within CM_STALE_S, stale after it, never from the future; no commitment: no id; bad input: False",
      CMT.holds(T_, "A1.6", 503) and not CMT.holds(T_, "A1.6", 504) and not CMT.holds(T_, "A1.6", 499)
      and CMT.holds(tactician([]), "A1.6", 480) is False and CMT.holds(None, "A1.6", 480) is False
      and CMT.wing_held(None, 1, ["x"]) is False)
# the wing picture: a wing that loses its ratio is "cover", with a committed rider in it it is "free"
RP.REPLY1_ON = WP.REPLY1_PIC_ON = True
w1 = scene(481, True, TYPES, MEN, strong=130)
for u in w1["units"]:
    if u["id"] in ("A1.6", "A1.34", "A1.35", "A2.4", "A1.7", "A1.30", "A2.5", "A1.4"):
        u["men"] = 20
T_.__dict__["_cs1"] = {}
s_no = (WP.picture(T_, w1) or {"side": {}})["side"].get("right", {}).get("state")
T_.__dict__.pop("_wpic", None)
T_.__dict__["_cs1"] = {"commit": {"tick": 481, "ids": {"A1.34"}}}
s_yes = (WP.picture(T_, w1) or {"side": {}})["side"].get("right", {}).get("state")
check("GUARD wing picture: the outnumbered wing is 'cover' without a commitment and 'free' with a committed rider in it",
      s_no == "cover" and s_yes == "free", (s_no, s_yes))

# ---------------------------------------------------------------------------------------------------------------------
print("--- 6. robustness")
bad = []
for sw in (False, True):
    lg6 = []
    CS.CS1_COMMIT_ON = sw
    t6 = tactician(lg6)
    try:
        for i in range(8):
            st6 = scene(500 + i, i >= 3, TYPES, MEN)
            t6.tick = 500 + i
            t6.observe(st6)
            t6.step(st6)
    except Exception as ex:  # noqa
        bad.append((sw, repr(ex)))
    bad += [(sw, x) for x in lg6 if "CS1 error" in x or "CS1: error" in x]
check("full step 8 ticks, commitment off and on: no exception, no CS1 error line", not bad, bad[:3])
_plan = CMT.plan
CMT.plan = lambda *a, **k: 1 / 0   # an error in the commitment code
CS.CS1_COMMIT_ON = True
lg7 = []
t7 = tactician(lg7)
for i in range(8):
    st7 = scene(520 + i, i >= 3, TYPES, MEN)
    t7.tick = 520 + i
    t7.observe(st7)
    t7.step(st7)
CMT.plan = _plan
check("an error in the commitment code logs 'CS1 error' and the sweep goes on as before (hunt groups every tick)",
      any(x.startswith("CS1 error") for x in lg7) and any(x.startswith("CS1: sweep on") for x in lg7)
      and all(str(holder(t7.last_groups, "A1.7").get("name")).startswith(("CS1", "Hammer")) for _ in (0,)), lg7[-3:])
ctxe = CH.Ctx(T_, scene(530, False, TYPES, MEN))
check("plan on a state without a melee: state none", CMT.plan(ctxe, {})["state"] == "none")
# the general alone in a melee, and a melee against enemy riders bound by own foot: no rider commitment (CS1 fix, tactics sim)
sg = scene(530, False, TYPES, MEN)
for u in sg["units"]:
    if u["id"] == "A1.1":
        u["x"], u["z"] = 230.0, 200.0
    if u["id"] == "E1.3":
        u["x"], u["z"] = 230.0, 215.0
sb = scene(530, False, TYPES, MEN)
for u in sb["units"]:
    if u["id"] == "A1.6":
        u["x"], u["z"] = 230.0, 200.0
    if u["id"] == "A1.2":
        u["x"], u["z"] = 230.0, 225.0
    if u["id"] == "E1.3":
        u["x"], u["z"] = 230.0, 215.0
for sc_ in (sg, sb):   # only E1.3 is left of his riders
    sc_["units"] = [u for u in sc_["units"] if not (u["id"] in HIS and u["id"] != "E1.3")]
    sc_["by_id"] = {u["id"]: u for u in sc_["units"]}
rg, rb = CMT.plan(CH.Ctx(T_, sg), {}), CMT.plan(CH.Ctx(T_, sb), {})
check("GUARD no commitment for the general alone in a melee (state none, he is no committed rider) and none against enemy "
      "riders bound by own foot (state none: tactics sim, general in melee)",
      rg["state"] == "none" and rb["state"] == "none" and not rg["engaged"], (rg["state"], rb["state"], rb["engaged"]))

(CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, CS.CS1_COMMIT_ON, GX.pair_factor, ESC.can_escape) = OLD
print("cs1_commit_1512: %d checks, %d fails%s" % (len(done), len(fails), "" if SWITCH else " (switch OFF run: guards flip)"))
raise SystemExit(len(fails) if SWITCH else 0)
