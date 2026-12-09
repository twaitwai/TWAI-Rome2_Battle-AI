"""test_twai_cmd4f.py - CMD4f (twai_cmdbait.py): the cavalry bait plan (switch pinned on, default off). At rider
superiority the board gives the cavalry "bait <sector>", the missile riders throw at a line end unit and ride back
(CMD4e), the shock rider waits at a strike point out of his missile range, a chaser lured from his line is struck by
LURE1 with that rider, his support or a stronger rider group ends it; fix 06.12.: the hammer hunt asks CMD8a. Full Tactician.step scenes (positions in metres, types from twai_units.json), the army
goal pinned (twai_cmdgoal.army_goal) as in test_twai_cmd4e.
Start: python twai_dev\\tests\\test_twai_cmd4f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_cavhold as CH
import twai_cavsweep as CS
import twai_cmdbait as BT
import twai_cmdcav as C4
import twai_cmdgoal as CG
import twai_cmdharass as HX
import twai_cmdroute as R8
import twai_easykill as EK
import twai_lure as LU
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.1 general; A1.2, A1.3 line 1, A1.7 line 2; A1.4 Equites (shock_cav), A1.5, A1.6 Campanian riders (missile_cav,
# ammo 100) wait on the left (hammer_left). His foot line 320 m ahead: E1.2 Armed Citizens (melee_inf, left end),
# E1.3, E1.4 hoplites (pike_inf), E1.5 Armed Citizens (right end). No enemy rider: rider superiority INF.
TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.4": "Rom_Equites", "A1.5": "AOR_9_Campanian_Cav", "A1.6": "AOR_9_Campanian_Cav",
         "A1.7": "Rom_Principes_Early_Allied", "E1.2": "GAR_Gre_Armed_Citizens", "E1.3": "Gre_Hoplites",
         "E1.4": "Gre_Hoplites", "E1.5": "GAR_Gre_Armed_Citizens", "E1.6": "Car_Merc_Balearic_Slingers",
         "E1.7": "GAR_Gre_Armed_Citizens", "E1.8": "Gal_Medium_Cav", "E1.9": "Gal_Medium_Cav", "E1.10": "Gre_Hoplites",
         "E1.11": "Gal_Axemen"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
         "A1.6": "hammer_left", "A1.7": "line2"}
POS = {"A1.1": (0, -70), "A1.2": (-40, 0), "A1.3": (40, 0), "A1.7": (0, -30), "A1.4": (-140, 0), "A1.5": (-110, 0),
       "A1.6": (-80, 0), "E1.2": (-300, 320), "E1.3": (-220, 320), "E1.4": (-140, 320), "E1.5": (-60, 320)}
CAV = ("A1.4", "A1.5", "A1.6")
RIDERS = ("A1.5", "A1.6")
OWN = ("A1.1", "A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7")
T.H1_ON = False   # the H1 level store needs a live game (stub below), as test_twai_cmd4e
EK.EK1_ON = False   # GT2 EK1 would charge a lone enemy rider; these scenes test the bait (as test_twai_cmd4e)
DEFAULT_ON = BT.CMD4F_ON
BT.CMD4F_ON = True   # pinned: default off since the fix seeds (own alive off/on A 67/55, C 89/56, D 63/57); rule checks


class H1:
    def score(self, uid):
        return None
    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def unit(uid, x, z, men=None):
    typ = TYPES[uid]
    cav = uid in CAV or uid == "A1.1" or typ.endswith("_Cav")
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if cav else "inf", "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": (men or {}).get(uid, 100), "routing": False,
            "moving": False, "visible": True, "ammo": 100.0 if uid in RIDERS else None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def ride(P, tt):
    """Own riders ride 20 m a tick to their move point, 60 m short of a fire target, into a melee target."""
    for uid in CAV:
        g = next((x for x in (getattr(tt, "last_groups", None) or []) if uid in x["units"]), None)
        tgt, stop = None, 0.0
        if g and g.get("task") == "move" and g.get("to"):
            tgt = next(((p["x"], p["z"]) for p in g.get("positions") or [] if p.get("unit") == uid), g["to"])
        elif g and g.get("task") == "attack" and g.get("target") in P:
            tgt, stop = P[g["target"]], (60.0 if g.get("keep_range_m") else 5.0)
        if tgt:
            x, z = P[uid]
            d = math.hypot(tgt[0] - x, tgt[1] - z)
            if d > stop:
                s = min(1.0, min(20.0, d - stop) / d)
                P[uid] = (x + (tgt[0] - x) * s, z + (tgt[1] - z) * s)


def chaser(start):
    """From tick index start E1.2 walks at 4 m/s after A1.5."""
    def mv(k, P, out):
        if k >= start:
            t, (x, z) = P["A1.5"], P["E1.2"]
            d = math.hypot(t[0] - x, t[1] - z)
            if d > 15:
                P["E1.2"] = (x + (t[0] - x) * 4.0 / d, z + (t[1] - z) * 4.0 / d)
    return mv


def run(on=True, ticks=20, goal="attack", pos=None, men=None, move=None, at=None, phase="hold"):
    """One battle -> (tactician, rows, log). at(k, P, rows) may move enemy units."""
    old, keep = BT.CMD4F_ON, CG.army_goal
    BT.CMD4F_ON = on
    CG.army_goal = lambda tac, now, board=None: (goal, "test goal")
    lg, out = [], []
    try:
        tt = T.Tactician(DB, log=lg.append)
        tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
        tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, dict(ROLES)
        tt.phase, tt.phase_since, tt.battle = phase, 0, {"kind": "field", "ai": "attacker"}
        P = dict(POS, **(pos or {}))
        tt.init_men = {k: 100 for k in P}
        tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
        for k in range(ticks):
            ride(P, tt)
            if move:
                move(k, P, out)
            if at:
                at(k, P, out)
            us = [unit(uid, x, z, men) for uid, (x, z) in P.items()]
            st = {"tick": 300 + k, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
            n0 = len(lg)
            tt.step(st)
            row = {"tick": 300 + k, "cav": ((tt.board or {}).get("goal") or {}).get("formations", {}).get("cavalry"),
                   "st": st, "log": lg[n0:], "P": dict(P), "groups": list(tt.last_groups)}
            for uid in OWN:
                g = next((x for x in tt.last_groups if uid in x["units"]), None) or {}
                row[uid] = {"name": g.get("name"), "task": g.get("task"), "target": g.get("target"), "to": g.get("to")}
            out.append(row)
    finally:
        BT.CMD4F_ON, CG.army_goal = old, keep
    return tt, out, lg


def names(out, uid):
    return [o[uid]["name"] for o in out]


def errors(lg):
    return [x for x in lg if " error" in x]


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------- 1. defaults and the board rule
check("1 defaults: switch off (fix seeds), fix on, superiority 2.0 (= CS1_SOLO_R), riders 300 m, abort at CMD4a's "
      "solo ratio, 2 end units, strike point 250 m / 12 s reach, pad 30 m, back 150 m (= LURE1_ALONE_M), bait goals",
      (DEFAULT_ON, BT.CMD4F_FIX_ON, BT.CMD4F_SUP_R, BT.CMD4F_RIDER_M, BT.CMD4F_ABORT_R, BT.CMD4F_END_N, BT.CMD4F_STRIKE_M,
       BT.CMD4F_REACH_S, BT.CMD4F_PAD_M, BT.CMD4F_BACK_M, BT.BAIT_GOALS)
      == (False, True, CS.CS1_SOLO_R, 300.0, None, 2, 250.0, 12.0, 30.0, LU.LURE1_ALONE_M,
          ("attack", "break the stand-off", "hold")))

t_on, o_on, l_on = run(True, ticks=60)
check("2 board: at superiority (no free enemy rider) the cavalry gets 'bait left' on the left end unit E1.2",
      o_on[0]["cav"] == "bait left" and any(x.startswith("CMD4f: bait left on E1.2 (rider superiority inf") for x in l_on)
      and (t_on.__dict__.get("_cmd4f") or {}).get("tgt") == "E1.2", (o_on[0]["cav"], [x for x in l_on if "CMD4f" in x]))

ns = {"E1.8": (300, 700), "E1.9": (340, 700)}
t_ns, o_ns, l_ns = run(True, ticks=8, pos=ns)
r0 = CH.army_ratio_without_general(t_ns, o_ns[-1]["st"])
check("3 board: without superiority (two free enemy riders far off, ratio under 2.0) no bait and no sortie",
      r0 < BT.CMD4F_SUP_R and all(not str(o["cav"]).startswith("bait") for o in o_ns)
      and not any(x.startswith(("CMD4f", "CMD4e")) for x in l_ns), (r0, [o["cav"] for o in o_ns]))

by = {k: unit(k, *v) for k, v in POS.items()}
st0 = {"tick": 300, "units": list(by.values()), "by_id": by}
board0 = {"tick": 300, "sectors": {"left": {"enemy": list(k for k in POS if k[0] == "E")}}, "formations": {}}
F = {"members": ["A1.4", "A1.5", "A1.6"], "sectors": ["left"]}


def task_with(goal="attack", t="hammer left", F=F, **attrs):
    tb = T.Tactician(DB, log=lambda s: None)
    tb.anchor, tb.face = (0.0, 0.0), (0.0, 300.0)
    for k, v in attrs.items():
        tb.__dict__[k] = v
    return BT.task(tb, st0, board0, F, goal, t)


busy = {"save": task_with("save the army"), "pursue": task_with("pursue"), "time": task_with("win time"),
        "cover": task_with(t="cover"), "cs1": task_with(_cs1={"mode": "A"}),
        "cmd4": task_with(_cmd4={"state": "screen", "tick": 300}), "hammer": task_with(hammer_go={"hammer_left": True})}
check("4 board: no bait while a more urgent task runs (save the army, pursue, win time, cover, CS1 sweep, CMD4a "
      "screen, hammer started)", all(v == ("cover" if k == "cover" else "hammer left") for k, v in busy.items())
      and task_with() == "bait left", busy)
check("5 board: shock riders alone (no missile rider) get no bait (owner question, Nachtrag_CMD4f)",
      task_with(F={"members": ["A1.4"], "sectors": ["left"]}) == "hammer left")

pos6 = {"E1.10": (-380, 320), "E1.5": (400, 320)}   # a hoplite is his outer left unit, E1.5 out of reach
t6 = T.Tactician(DB, log=lambda s: None)
t6.anchor, t6.face = (0.0, 0.0), (0.0, 300.0)
P6 = dict(POS, **pos6)
by6 = {k: unit(k, *v) for k, v in P6.items()}
st6 = {"tick": 300, "units": list(by6.values()), "by_id": by6}
c6 = [c[3] for c in BT.candidates(t6, st6, CH.Ctx(t6, st6, {"u": {}}), [by6["A1.5"], by6["A1.6"]])]
check("6 target: never a spear, pike or hoplite unit; the next melee unit from the line end (E1.2) wins",
      c6 == ["E1.2"] and not any(TYPES[x] == "Gre_Hoplites" for x in c6), c6)

# ---------------------------------------------------------------- 2. the leaders
check("7 baiters: A1.5 and A1.6 ride out on the bait target E1.2 (CMD4e under 'bait')",
      "Cav group A1.5 skirmishes E1.2" in names(o_on, "A1.5")
      and any(x == "CMD4e: A1.5 rides out on E1.2 (no free enemy rider within 250 m)" for x in l_on))
check("8 baiters: after the volleys they ride back to their slot and rest (CMD4e cycle)",
      any(x.startswith("CMD4e: A1.5 rides back (volleys done") for x in l_on)
      and any(x == "CMD4e: A1.5 rests at its slot" for x in l_on), [x for x in l_on if x.startswith("CMD4e: A1.5")])
w = [o for o in o_on if o["A1.4"]["name"] == "Cav group A1.4 waits to strike"]
wpt = tuple(w[0]["A1.4"]["to"]) if w else (0.0, 0.0)
check("9 strikers: the shock rider A1.4 waits at the strike point 234 m (150 + 12 s x 7 m/s) from E1.2, between the "
      "target and its wait point, not on its own",
      len(w) >= 10 and abs(d(wpt, POS["E1.2"]) - 234.0) < 1.0 and wpt[1] < POS["E1.2"][1]
      and all(o["A1.5"]["name"] != "Cav group A1.5 waits to strike" for o in o_on)
      and any(x.startswith("CMD4f: A1.4 waits to strike E1.2 at") for x in l_on), (len(w), wpt))
t10, o10, l10 = run(True, ticks=6, pos={"E1.6": (-300, 380)})
w10 = [tuple(o["A1.4"]["to"]) for o in o10 if o["A1.4"]["name"] == "Cav group A1.4 waits to strike"]
check("10 strike point out of his missile range: slingers (215 m) behind E1.2 push it back beyond 215 + 30 m",
      w10 and all(d(p, (-300, 380)) > 245.0 and d(p, POS["E1.2"]) > 234.5 for p in w10), w10)
check("11 CMD8a: H2 yields the strike waiter A1.4 to the cavalry leader",
      R8.holder(t_on, "A1.4", "H2", o_on[-1]["tick"]) == ("cavalry", "CMD4f waits to strike on E1.2")
      if o_on[-1]["A1.4"]["name"] == "Cav group A1.4 waits to strike" else False,
      (o_on[-1]["A1.4"], R8.holder(t_on, "A1.4", "H2", o_on[-1]["tick"])))

# ---------------------------------------------------------------- 3. LURE1: signal, pool, strike, support
last = o_on[-1]
ctx = CH.Ctx(t_on, last["st"], {"u": {}})
near_e = dict(last["st"]["by_id"]["E1.2"], x=wpt[0] - 60.0, z=wpt[1] + 60.0)
pool_on = [u["id"] for u in LU.pool(ctx, last["groups"], [], near_e, last["tick"])[0]]
BT.CMD4F_ON = False
pool_off = [u["id"] for u in LU.pool(ctx, last["groups"], [], near_e, last["tick"])[0]]
sig_off = LU.chase_signals(t_on, last["st"]["by_id"]["A1.5"])
BT.CMD4F_ON = True
sig_on = LU.chase_signals(t_on, last["st"]["by_id"]["A1.5"])
check("12 LURE1 pool: the strike waiter A1.4 is a striker (its 'Cav group' order hides it from DD2's idle test)",
      "A1.4" in pool_on and "A1.4" not in pool_off, (pool_on, pool_off))
check("13 LURE1 chase signal: a baiter's sortie names the bait target ('CMD4f bait'), switch off none",
      sig_on.get("E1.2") == "CMD4f bait" and "E1.2" not in sig_off, (sig_on, sig_off))

t14, o14, l14 = run(True, ticks=70, move=chaser(3))
s14 = next((i for i, o in enumerate(o14) if o["A1.4"]["name"] == "LURE1 strike E1.2"), None)
check("14 a chaser lured from his line is struck by the bundle: LURE1 strikes E1.2 with A1.4, the baiters are no "
      "strikers",
      s14 is not None and any(x.startswith("LURE1: E1.2 chases A1.5 (") and "A1.4 strike" in x for x in l14)
      and all(not str(o[u]["name"]).startswith("LURE1") for o in o14 for u in RIDERS),
      [x for x in l14 if x.startswith(("LURE1", "CMD4f"))])


def support(k, P, out):
    if out and out[-1]["A1.4"]["name"] == "LURE1 strike E1.2" and "E1.3" in P and P["E1.3"][1] > 300:
        P["E1.3"] = (P["E1.2"][0] + 70.0, P["E1.2"][1])


t15, o15, l15 = run(True, ticks=70, move=chaser(3), at=support)
e15 = next((i for i, o in enumerate(o15) if any(x.startswith("LURE1: strike on E1.2 ends (his support E1.3")
                                               for x in o["log"])), None)
check("15 his support comes within 100 m: the strike ends in that tick, A1.4 leaves the strike",
      e15 is not None and o15[e15]["A1.4"]["name"] != "LURE1 strike E1.2",
      (e15, [x for x in l15 if x.startswith("LURE1")][:4]))
t16, o16, l16 = run(True, ticks=8, pos={"E1.7": (-150, 150)})
check("16 his unit within 150 m of the strike point: the striker stays on its wait point (withdraws to the own line)",
      all(o["A1.4"]["name"] != "Cav group A1.4 waits to strike" for o in o16)
      and any(x.startswith("CMD4f: A1.4 stays on its wait point (his E1.7") for x in l16),
      [x for x in l16 if x.startswith("CMD4f")])

# ---------------------------------------------------------------- 4. safety
strong = {"E1.8": 200, "E1.9": 200}


def riders_come(k, P, out):
    if k == 8:
        P["E1.8"], P["E1.9"] = (-260, 160), (-230, 170)


t17, o17, l17 = run(True, ticks=16, at=riders_come, men=strong)
e17 = next((i for i, o in enumerate(o17) if any(x.startswith("CMD4f: bait ends") for x in o["log"])), None)
ctx17 = CH.Ctx(t17, o17[-1]["st"], {"u": {}})
team17 = [o17[-1]["st"]["by_id"][u] for u in CAV]
dg = BT.danger(ctx17, team17, [(-200, 100)])
check("17 a stronger enemy rider group (CMD4a value under 1.5) ends the bait at once: no strike waiter, no new sortie",
      e17 is not None and dg is not None and dg[0] < C4.CMD4_SOLO_R
      and all(o["A1.4"]["name"] != "Cav group A1.4 waits to strike" for o in o17[e17 + 2:])
      and not any(x.startswith("CMD4e: A1.5 rides out") for o in o17[e17 + 1:] for x in o["log"]),
      (e17, dg and dg[0], [x for x in l17 if x.startswith(("CMD4f", "CMD4e"))]))
t18, o18, l18 = run(True, ticks=8, pos={"E1.10": (-160, 60)})
check("18 no ride into free spears: a hoplite on the way keeps the striker on its wait point",
      all(o["A1.4"]["name"] != "Cav group A1.4 waits to strike" for o in o18)
      and any(x.startswith("CMD4f: A1.4 stays on its wait point (free spear E1.10") for x in l18),
      [x for x in l18 if x.startswith("CMD4f")])
check("19 the general is never ordered by CMD4f and never a baiter or striker",
      all(not str(o["A1.1"]["name"]).startswith("Cav group") for o in o_on + o14)
      and "A1.1" not in (t_on.__dict__.get("_cmd4f") or {}).get("w", {}))
t_off, o_off, l_off = run(False, ticks=60)
check("20 ML1 / LH1: the line does not follow the bait (line 1 and 2 orders the same on and off)",
      all(names(o_on, u) == names(o_off, u) for u in ("A1.2", "A1.3", "A1.7")),
      [(u, names(o_on, u)[:3], names(o_off, u)[:3]) for u in ("A1.2", "A1.3")])

# ---------------------------------------------------------------- 5. switch, guards
t_sf, o_sf, l_sf = run(False, ticks=12, goal="break the stand-off")
check("21 switch off = today's orders: no bait task, riders on their hammer wait under 'attack', CMD4e's "
      "'skirmish' under the stand-off, no CMD4f line, no tac._cmd4f",
      all(names(o_off, u) == ["Hammer left waits"] * 60 for u in CAV)
      and not any(str(o["cav"]).startswith("bait") for o in o_off + o_sf)
      and str(o_sf[-1]["cav"]).startswith("skirmish") and "_cmd4f" not in t_off.__dict__
      and not any("CMD4f" in x for x in l_off + l_sf), (o_off[0]["cav"], o_sf[-1]["cav"]))
check("22 full Tactician.step guard on and off: no error line in any scene",
      not errors(l_on + l_off + l14 + l15 + l17 + l_sf + l10 + l16 + l18),
      errors(l_on + l_off + l14 + l15 + l17 + l_sf + l10 + l16 + l18)[:3])
lg23 = []
t23 = T.Tactician(DB, log=lg23.append)
r23 = BT.task(t23, None, {"tick": 5}, F, "attack", "wait")
BT.apply(t23, None, [], [])
BT.task(t23, {}, {"tick": 6}, None, "attack", "wait")
m23 = BT._mem(t_on, 10)
check("23 never raises: broken input keeps the task, one 'CMD4f error' line per battle; a new battle (time goes "
      "back) starts a fresh memory", r23 == "wait" and sum(1 for x in lg23 if x.startswith("CMD4f error")) == 1
      and m23.get("on") is False and m23.get("tgt") is None and m23.get("w") == {}, lg23)
nj = o_on[-1]["tick"]
t_on.__dict__["_jg1"] = {"tick": nj, "hunts": {"A1.5": {"gid": "E1.1"}}, "cool": {}, "said": {}, "err": False}
jb = [u["id"] for u in BT.baiters(t_on, o_on[-1]["st"], ["A1.4", "A1.5", "A1.6"], nj)]
BT.CMD4F_ON = False
jso = BT.busy_rider(t_on, "A1.5", nj)   # the stand-off sorties of CMD4e (no bait task) leave the hunter alone too
BT.CMD4F_ON = True
check("24 a JG1 hunt on his general is the more urgent task: the hunter is no baiter, CMD4e's bait and stand-off "
      "sorties leave it alone (fix 06.12.)",
      jb == ["A1.6"] and BT.busy_rider(t_on, "A1.5", nj) and jso and not BT.busy_rider(t_on, "A1.6", nj), (jb, jso))


def missiles_come(k, P, out):
    if k == 6:
        P["E1.11"] = (-20.0, 150.0)   # his axemen within 220 m of the hammer wait point: the hammer's missile hunt


hunt = {}
for fix in (True, False):
    BT.CMD4F_FIX_ON = fix
    try:
        hunt[fix] = run(True, ticks=24, pos={"E1.11": (600, 700)}, at=missiles_come, phase="advance")
    finally:
        BT.CMD4F_FIX_ON = True
h_on, h_off = hunt[True], hunt[False]
check("25 fix: the hammer's missile hunt asks CMD8a, the sortie keeps its rider (no 'Hunt A1.5', no hand over); fix "
      "off: the hunt takes it mid-sortie as before",
      all(o["A1.5"]["name"] != "Hunt A1.5" for o in h_on[1])
      and any(x.startswith("CMD8: Hunt yields A1.5 to cavalry (CMD4e sortie on E1.2)") for x in h_on[2])
      and not any("leaves the skirmish (Hunt" in x for x in h_on[2])
      and any(x == "CMD4e: A1.5 leaves the skirmish (Hunt A1.5)" for x in h_off[2]),
      ([o["A1.5"]["name"] for o in h_on[1]][4:12], [x for x in h_off[2] if x.startswith("CMD4e")]))

print("RESULT cmd4f: %d/%d OK" % (25 - len(fails), 25))
raise SystemExit(len(fails))
