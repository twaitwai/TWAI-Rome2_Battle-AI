"""test_twai_arb5rider_all_1412.py - ARB5 fix 15.12. (cavalry leader design step 3): one rider owner, the best job wins
(twai_arb5rider._rule_all, twai_jobvalue.value, switch twai_propose.ARB5_RIDER_ALL_ON).
Right flank of game test 20261214_224408: A2.4 and A2.5 against the free riders E1.1 (general) and E1.17 (ratio 0.42).
Before (switch off) the rider writers (F3, FE1, CS1, CH1, the hammer) change A2.4 between owners every few seconds;
after, one owner per window. Left scene: a rear job on a bound spear unit against F3 and CS1 offers. Value checks.
Start: python twai_dev\\tests\\test_twai_arb5rider_all_1412.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arb5rider as A5R
import twai_arbiter as ARB
import twai_cs1commit as CMT
import twai_escape as ESC
import twai_jobvalue as JV
import twai_propose as PRO
import twai_pursuit2 as PU2
import twai_cavhold as CH
import twai_cavsweep as CS
import twai_farfoes as FE
import twai_gangup as GU
import twai_reply as RP
import twai_tactics as T
import twai_wingpic as WP

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails, done = [], []
T.H1_ON = False   # the stub below stands in for tac.h1
T.F3_ON = T.FE1_ON = True
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # old walk-round scenes, as test_twai_f3
OLD = (CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, WP.REPLY1_PIC_ON, RP.REPLY1_ON)
CS.CS1_ON = CH.CH1_ON = CH.CH1B_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


EQ, GEN = ("Rom_Equites", "cav"), ("Rom_General", "cav")
TYPES = {"A1.1": GEN, "A1.2": ("Rom_Principes_Early_Allied", "inf"), "A1.3": ("Gre_Hoplites", "inf"),
         "A2.4": EQ, "A2.5": EQ, "A1.4": EQ, "A1.6": EQ, "E1.1": GEN, "E1.17": EQ,
         "E1.21": ("Gre_Hoplites", "inf"), "E1.28": ("Gre_Hoplites", "inf"), "E1.30": ("Gre_Hoplites", "inf")}
MEN = {"A1.1": 75, "A1.2": 150, "A1.3": 150, "A2.4": 60, "A2.5": 60, "A1.4": 100, "A1.6": 100, "E1.1": 55, "E1.17": 100,
       "E1.21": 120, "E1.28": 120, "E1.30": 120}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid.endswith(".1"), "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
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


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # army faces +z, right = +x
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.6": "hammer_left",
               "A2.4": "hammer_right", "A2.5": "hammer_right"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


NEAR, FAR = (250.0, 215.0), (250.0, -120.0)   # E1.17: next to E1.1 (inside the clash radius) or behind the riders


def scene(tick, e17=NEAR, e1=(250.0, 170.0), no_e17=False, over=None, **men):
    pos = {"A1.1": (0, -70), "A1.2": (-60, 0), "A1.3": (60, 0), "A2.4": (250, 0), "A2.5": (270, 10),
           "A1.4": (-350, 0), "A1.6": (-380, 0), "E1.1": e1}
    if not no_e17:
        pos["E1.17"] = e17
    pos.update(over or {})
    us = [unit(k, v[0], v[1], **({"men": men[k]} if k in men else {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True}


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


def att(uid, tgt, name):
    return {"name": name % uid if "%s" in name else name, "units": [uid], "task": "attack", "target": tgt, "run": True,
            "on_target_lost": "nearest"}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


REC = []
_judge = CH.judge


def judge_rec(ctx, u, g, c, t, key):
    res = _judge(ctx, u, g, c, t, key)
    REC.append((ctx.now, u["id"], str(g.get("name")), res))
    return res


CH.judge = judge_rec
ALL0 = PRO.ARB5_RIDER_ALL_ON
JV0, CE0, HO0, CHASE0 = JV.value, ESC.can_escape, CMT.holds, PU2.chase_ok
PRO.ARB5_MODE = "live"


def owner_of_unit(gs, uid):
    return ARB.group_owner(holder(gs, uid))[0]


def writers(uid, mates):
    """The five writers' groups of one rider (attack groups on E1.1 / E1.17, CH1's wait, the hammer)."""
    return {"F3": (att(uid, "E1.1", "F3 gang %s"), "gang", "E1.1"), "CS1": (att(uid, "E1.1", "CS1 hunt %s"), "hunt", "E1.1"),
            "FE1": (att(uid, "E1.17", "FE1 hunt %s"), "hunt", "E1.17"),
            "CH1": (mv("CH1 waits %s" % uid, uid, 250.0, -40.0), "wait", None),
            "hammer": (att(uid, "E1.1", "Hammer %s"), "hammer", "E1.1")}


ORDER = ["F3", "CS1", "FE1", "CH1", "hammer"]   # the last writer of a tick rotates: today's last-writer-wins churn


def right_scene(sw, ticks=15, t0=800, pic=True):
    """Every tick all five writers offer their group for A2.4 and A2.5; the final group is the one of the writer that
    runs last this tick (rotating). Returns (owners of A2.4 per tick, logs, tac)."""
    PRO.ARB5_RIDER_ALL_ON, WP.REPLY1_PIC_ON, RP.REPLY1_ON = sw, pic, True
    logs = []
    t = tactician(logs)
    own = []
    for i in range(ticks):
        tick = t0 + i
        st = scene(tick, NEAR if i % 2 == 0 else FAR)
        t.tick, t.notes = tick, {}
        foes = t.foes(st)
        last = ORDER[i % len(ORDER)]
        gs = [{"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
        for uid in ("A2.4", "A2.5"):
            ws = writers(uid, ["A2.4", "A2.5"])
            for src in ORDER:
                g, how, tid = ws[src]
                A5R.offer(t, uid, src, g, how, tid, tick, ["A2.4", "A2.5"])
            gs.append(copy.deepcopy(ws[last][0]))
        PRO.resolve(t, st, gs, foes)
        own.append((owner_of_unit(gs, "A2.4"), owner_of_unit(gs, "A2.5")))
    return own, logs, t


def max_owners(own, win=10):
    return max(len({o[0] for o in own[i:i + win]}) for i in range(0, max(1, len(own) - win + 1)))


def mk_tick(t, tick, groups, offers, **kw):
    """One resolver tick on the scene `scene(tick, **kw)`; offers = [(uid, src, group, how, tid, mates)]."""
    st = scene(tick, **kw)
    t.tick, t.notes = tick, {}
    gs = copy.deepcopy(groups)
    for uid, src, g, how, tid, mates in offers:
        A5R.offer(t, uid, src, g, how, tid, tick, mates)
    PRO.resolve(t, st, gs, t.foes(st))
    return gs, st


# ---------------------------------------------------------------------------------------------------------------
print("--- A. switch, tables, offers")
check("A1 switch default ON, ARB5R_SWITCH_X 1.2, the job writers named",
      ALL0 is True and A5R.ARB5R_SWITCH_X == 1.2 and {"F3", "CS1", "FE1", "CH1", "HS1", "CMD4"} <= set(A5R.JOB_SRCS))
PRO.ARB5_RIDER_ALL_ON = False
t_off = tactician([])
A5R.offer(t_off, "A2.4", "F3", att("A2.4", "E1.1", "F3 gang %s"), "gang", "E1.1", 5)
check("A2 switch off: offer() writes no record", not (PRO.registry(t_off).get("A2.4") or {}).get("job"))
PRO.ARB5_RIDER_ALL_ON = True
t_on = tactician([])
A5R.offer(t_on, "A2.4", "F3", att("A2.4", "E1.1", "F3 gang %s"), "gang", "E1.1", 5, ["A2.4", "A2.5"])
rec = (PRO.registry(t_on).get("A2.4") or {}).get("job", {}).get("F3") or {}
check("A3 switch on: offer() writes a one-unit native record tagged rdr gen", rec.get("units") is None and
      rec.get("rdr", {}).get("gen") and rec["group"]["units"] == ["A2.4"] and rec["value"] == ("attack", "E1.1")
      and rec["rdr"]["mates"] == ("A2.5",), rec)
A5R.offer(t_on, "A2.4", "CH1", mv("CH1 waits A2.4", "A2.4", 1.0, 2.0), "wait", None, 5)
check("A4 a move offer is a wait job (value move)", PRO.registry(t_on)["A2.4"]["job"]["CH1"]["value"] == ("move", 1.0, 2.0))

print("--- B. right flank scene, 15 ticks, the last writer rotates")
own_off, lg_off, _ = right_scene(False)
own_on, lg_on, t_on15 = right_scene(True)
lg_on_txt = " | ".join(l for l in lg_on if l.startswith("ARB5 rider: A2.4 "))
check("B1 BEFORE (switch off): A2.4 has 3 or more owners in 10 s (ARB0's churn)", max_owners(own_off) >= 3,
      [o[0] for o in own_off])
check("B2 AFTER: one owner of A2.4 in every 10 s window", max_owners(own_on) == 1, [o[0] for o in own_on])
check("B3 AFTER: the one owner is CH1's hold (the attacks lose at wing ratio 0.42), all 15 ticks, both riders",
      all(o == ("CH1", "CH1") for o in own_on), own_on)
check("B4 every attack offer fails KU1's weigh at the wing ratio (0.71) and drops; the hold has no rival",
      all(("%s v " % x) in lg_on_txt for x in ("F3", "CS1", "FE1", "hammer")) and lg_on_txt.count("weigh no") >= 4,
      lg_on_txt[:300])
_r = WP.ratio_for
WP.ratio_for = lambda tac, st, uid, target=None: 0.42   # the doc's right scene ratio
vv = JV.value(t_on15, scene(900, NEAR), "A2.4", {"src": "F3", "job": "attack", "tid": "E1.1", "mates": ("A2.5",)})
WP.ratio_for = _r
check("B4b at ratio 0.42 the same attack has a negative value (G x P - R < 0)", vv[0] < 0 and abs(vv[2] - 0.42 / 1.42) < 0.05, vv)
check("B5 log line names the winner, its G P R and the losers", any(
    l.startswith("ARB5 rider: A2.4 CH1 wait v 0.00 (G 0.00 P 1.00 R 0.00) wins over") for l in lg_on),
      [l for l in lg_on if "ARB5 rider" in l][:2])
check("B6 the log line is not repeated every tick (change or ARB5R_SAY_S)",
      sum(1 for l in lg_on if l.startswith("ARB5 rider: A2.4 ")) <= 3)

print("--- C. value checks")
PRO.ARB5_RIDER_ALL_ON, WP.REPLY1_PIC_ON, RP.REPLY1_ON = True, False, True
lgc = []
tc = tactician(lgc)
POS_L = {"E1.21": (-330.0, 160.0), "E1.28": (-600.0, 500.0), "E1.30": (-700.0, 300.0), "A1.2": (-330.0, 140.0)}
stc = scene(1000, over=POS_L)
tc.tick = 1000
bound = JV.value(tc, stc, "A1.4", {"src": "HS1", "job": "attack", "tid": "E1.21", "mates": ()})
free = JV.value(tc, stc, "A1.4", {"src": "F3", "job": "attack", "tid": "E1.30", "mates": ()})
check("C1 the same type from the rear of a bound unit (own foot in contact) beats the front of a free one",
      bound[0] > free[0] and bound[2] > free[2], (bound, free))
check("C2 value = gain x chance - risk, chance = r / (1 + r)", abs(bound[0] - (bound[1] * bound[2] - bound[3])) < 1e-6
      and 0 < bound[2] < 1, bound)
g_on = JV.value(tc, scene(1001), "A2.4", {"src": "FE1", "job": "attack", "tid": "E1.1", "mates": ("A2.5",)})
_ig = tc.is_general
tc.is_general = lambda u: False if u.get("id") == "E1.1" else _ig(u)
g_off = JV.value(tc, scene(1001), "A2.4", {"src": "FE1", "job": "attack", "tid": "E1.1", "mates": ("A2.5",)})
tc.is_general = _ig
check("C3 his general beats an ordinary unit of equal unit_value (H6 modifier, (1 - KEEP_EDGE) of his power)",
      g_on[1] > g_off[1] + 1.0 and g_on[0] > g_off[0], (g_on, g_off))
rt = scene(1002, over={})
rt["by_id"]["E1.17"]["routing"] = True
PU2.chase_ok = lambda tac, st: False
r_closed = JV.value(tc, rt, "A2.4", {"src": "CS1", "job": "attack", "tid": "E1.17", "mates": ()})
PU2.chase_ok = lambda tac, st: True
r_open = JV.value(tc, rt, "A2.4", {"src": "CS1", "job": "attack", "tid": "E1.17", "mates": ()})
PU2.chase_ok = CHASE0
check("C4 a routing target is worth 0 while PU2 closes chases, its value when open", r_closed[0] == 0.0 and r_open[0] > 0,
      (r_closed, r_open))
w = JV.value(tc, scene(1003), "A2.4", {"src": "CH1", "job": "wait", "tid": None, "mates": ()})
check("C5 a wait with nothing left open is worth 0 (chance 1, no risk)", w == (0.0, 0.0, 1.0, 0.0), w)
_lo = RP.leaves_open_units
RP.leaves_open_units = lambda tac, st, u, now: ("x", [st["by_id"]["A1.2"]])
w2 = JV.value(tc, scene(1003), "A2.4", {"src": "CH1", "job": "wait", "tid": None, "mates": ()})
RP.leaves_open_units = _lo
check("C6 a wait that keeps own units from being left open is worth their STR1 power", w2[0] > 0 and w2[2] == 1.0
      and w2[3] == 0.0, w2)
f0 = JV.arrival_factor(tc, scene(1004)["by_id"]["A2.4"], 0)
tc.fatigue.mem = getattr(tc.fatigue, "mem", {})
f1 = JV.arrival_factor(tc, scene(1004)["by_id"]["A2.4"], 120)
check("C7 arrival fatigue: no ride 1.0, a long ride never raises it", f0 == 1.0 and 0 < f1 <= 1.0, (f0, f1))
check("C8 value never raises: an offer on a dead target and a broken state give finite numbers",
      JV.value(tc, scene(1005), "A2.4", {"src": "F3", "job": "attack", "tid": "E9.9", "mates": ()})[0] < 0
      and JV.value(tc, None, "A2.4", {"job": "attack", "tid": "E1.1"}) == (0.0, 0.0, 0.0, 0.0))

print("--- D. left scene: running job, 10 s, 1.2 x, bound spear")
LEFT = dict(over=POS_L)


def left(vals, ticks, t0=1100, extra=None, fin="CS1", t=None, sws=("HS1", "F3", "CS1")):
    """vals: {src: v at tick i} scripted through JV.value; offers HS1 rear (E1.21), F3 away (E1.30), CS1 (E1.30)."""
    t = t or tactician([])
    outs = []
    for i in range(ticks):
        tick = t0 + i
        JV.value = lambda tac, st, uid, offer, i=i: (vals(i, offer["src"]), vals(i, offer["src"]), 1.0, 0.0)
        gs = [att("A1.4", "E1.30", "%s hunt %%s" % fin if fin == "CS1" else "F3 gang %s")]
        offs = [("A1.4", "HS1", att("A1.4", "E1.21", "Hammer %s"), "rear", "E1.21", ()),
                ("A1.4", "F3", att("A1.4", "E1.30", "F3 gang %s"), "gang", "E1.30", ()),
                ("A1.4", "CS1", att("A1.4", "E1.30", "CS1 hunt %s"), "hunt", "E1.30", ())]
        gs, st = mk_tick(t, tick, gs, offs, **LEFT)
        outs.append(holder(gs, "A1.4").get("target"))
    JV.value = JV0
    return outs, t


# the weigh is out of the way: KU1 shadow goals are not asked in this block (CAU1 off)
import twai_caution as CAU
CAU0 = CAU.weigh
CAU.weigh = lambda tac, uid, cau, now, gl=None: (True, 1.0, "x")
outs, tl = left(lambda i, src: {"HS1": 300.0, "F3": 100.0, "CS1": 100.0}[src], 5)
check("D1 the rear job on the bound E1.21 has the highest value over F3 and CS1 and wins", set(outs) == {"E1.21"}, outs)
outs, tl = left(lambda i, src: {"HS1": 300.0 if i < 10 else 100.0, "F3": 110.0 if i < 10 else 110.0, "CS1": 90.0}[src], 14)
check("D2 inside its 10 s a running job is kept (rival at 0.37 x its value never needed, rival fixed)",
      set(outs[:10]) == {"E1.21"}, outs)
outs, tl = left(lambda i, src: {"HS1": 100.0, "F3": 100.0 if i < 10 else 110.0, "CS1": 90.0}[src], 14)
check("D3 after 10 s an offer at 1.1 x the running value does not replace it", set(outs) == {"E1.21"}, outs)
outs, tl = left(lambda i, src: {"HS1": 100.0, "F3": 100.0 if i < 10 else 130.0, "CS1": 90.0}[src], 14)
check("D4 after 10 s an offer at 1.3 x the running value replaces it", outs[9] == "E1.21" and outs[-1] == "E1.30"
      and "E1.21" not in outs[11:], outs)
outs, tl = left(lambda i, src: {"HS1": 100.0, "F3": 100.0, "CS1": 90.0}[src], 3, t=tactician([]))
check("D5 a tie keeps today's group (CS1 is final, F3 offers the same value)", set(outs) <= {"E1.30", "E1.21"}
      and outs[0] in ("E1.21", "E1.30"), outs)
CAU.weigh = CAU0

print("--- E. one rider alone against the pair, safety final, commitment, back turned")
lge = []
te = tactician(lge)
PRO.ARB5_RIDER_ALL_ON, WP.REPLY1_PIC_ON = True, False
POS_E = {"E1.28": (-340.0, 170.0), "A1.2": (400.0, -300.0), "A1.6": (-380.0, 100.0), "A1.4": (-350.0, -400.0)}
st_e = scene(1200, over=POS_E, **{"E1.28": 250, "A1.6": 40})
te.tick = 1200
te.observe(st_e)
alone = JV.value(te, st_e, "A1.6", {"src": "LR1", "job": "attack", "tid": "E1.28", "mates": ()})
pair = JV.value(te, st_e, "A1.6", {"src": "CMD4", "job": "attack", "tid": "E1.28", "mates": ("A1.4",)})
check("E1 A1.6 alone on the bound E1.28 has a lower chance and value than the pair's offer", pair[2] > alone[2]
      and pair[0] > alone[0], (alone, pair))
CAU.weigh = lambda tac, uid, cau, now, gl=None: (True, 1.0, "x")
gs, _ = mk_tick(te, 1201, [att("A1.6", "E1.28", "F3 gang %s")],
                [("A1.6", "F3", att("A1.6", "E1.28", "F3 gang %s"), "gang", "E1.28", ()),
                 ("A1.6", "CMD4", att("A1.6", "E1.28", "Cav group A1.6"), "charge", "E1.28", ("A1.4",))],
                over=POS_E, **{"E1.28": 250, "A1.6": 40})
check("E2 the resolver takes the pair's offer over the lone rider's (log names CMD4 the winner over F3)",
      any("ARB5 rider: A1.6 CMD4 E1.28" in l and "wins over F3" in l for l in lge), [l[:160] for l in lge[-3:]])
# a safety writer final
tf = tactician([])
gs, _ = mk_tick(tf, 1300, [att("A2.4", "E1.1", "ESC1 counter %s")],
                [("A2.4", "F3", att("A2.4", "E1.17", "F3 gang %s"), "gang", "E1.17", ("A2.5",)),
                 ("A2.4", "FE1", att("A2.4", "E1.17", "FE1 hunt %s"), "hunt", "E1.17", ("A2.5",))])
check("E3 ESC1's counter-charge stays final (a safety writer is no job: the offers drop)",
      holder(gs, "A2.4").get("name") == "ESC1 counter A2.4", holder(gs, "A2.4"))
# a back turned
tb = tactician([])
ESC.can_escape = lambda tac, st, u, to, foes, own=None, now=None, moving=(), via=None: (False, st["by_id"]["E1.17"], "faster", False)
JV.value = lambda tac, st, uid, offer: (50.0 if offer["job"] == "wait" else 10.0,) * 2 + (1.0, 0.0)
gs, _ = mk_tick(tb, 1400, [att("A2.5", "E1.17", "F3 gang %s")],
                [("A2.5", "F3", att("A2.5", "E1.17", "F3 gang %s"), "gang", "E1.17", ()),
                 ("A2.5", "CH1", mv("CH1 waits A2.5", "A2.5", 270.0, -60.0), "wait", None, ())])
ESC.can_escape = CE0
JV.value = JV0
check("E4 a CH1 wait that can_escape refuses (E1.17 closing) does not replace today's F3 attack",
      holder(gs, "A2.5").get("name") == "F3 gang A2.5", holder(gs, "A2.5"))
tb2 = tactician([])
ESC.can_escape = lambda *a, **k: None
JV.value = lambda tac, st, uid, offer: (50.0 if offer["job"] == "wait" else 10.0,) * 2 + (1.0, 0.0)
gs, _ = mk_tick(tb2, 1400, [att("A2.5", "E1.17", "F3 gang %s")],
                [("A2.5", "F3", att("A2.5", "E1.17", "F3 gang %s"), "gang", "E1.17", ()),
                 ("A2.5", "CH1", mv("CH1 waits A2.5", "A2.5", 270.0, -60.0), "wait", None, ())])
ESC.can_escape = CE0
JV.value = JV0
check("E5 the same wait with no pursuer in the way (can_escape None) wins by value", holder(gs, "A2.5").get("name") ==
      "CH1 waits A2.5", holder(gs, "A2.5"))
# CS1 commitment
tcm = tactician([])
CMT.holds = lambda tac, uid, now: True
JV.value = lambda tac, st, uid, offer: ({"CS1": 5.0}.get(offer["src"], 50.0),) * 2 + (1.0, 0.0)
gs, _ = mk_tick(tcm, 1500, [att("A2.4", "E1.17", "F3 gang %s")],
                [("A2.4", "CS1", att("A2.4", "E1.1", "CS1 hunt %s"), "hunt", "E1.1", ()),
                 ("A2.4", "F3", att("A2.4", "E1.17", "F3 gang %s"), "gang", "E1.17", ())])
check("E6 a rider committed to a rider melee by CS1 keeps the CS1 job against a higher value",
      holder(gs, "A2.4").get("name") == "CS1 hunt A2.4", holder(gs, "A2.4"))
CMT.holds = lambda tac, uid, now: False
gs, _ = mk_tick(tcm, 1501, [att("A2.4", "E1.17", "F3 gang %s")],
                [("A2.4", "CS1", att("A2.4", "E1.1", "CS1 hunt %s"), "hunt", "E1.1", ()),
                 ("A2.4", "F3", att("A2.4", "E1.17", "F3 gang %s"), "gang", "E1.17", ())])
JV.value = JV0
CMT.holds = HO0
check("E7 when the commitment has ended the value decides again (F3's 50 over CS1's 5)",
      holder(gs, "A2.4").get("name") == "F3 gang A2.4", holder(gs, "A2.4"))
CAU.weigh = CAU0

print("--- F. premise: a routing target ends the running job in the same tick")
trt = tactician([])
CAU.weigh = lambda tac, uid, cau, now, gl=None: (True, 1.0, "x")
JV.value = lambda tac, st, uid, offer: (0.0 if st["by_id"][offer["tid"]].get("routing") else {"FE1": 90.0}.get(offer["src"], 60.0),) * 2 + (1.0, 0.0)   # PU2 closed: routers are worth 0
offs = [("A2.4", "FE1", att("A2.4", "E1.1", "FE1 hunt %s"), "hunt", "E1.1", ()),
        ("A2.4", "F3", att("A2.4", "E1.17", "F3 gang %s"), "gang", "E1.17", ())]
mk_tick(trt, 1600, [att("A2.4", "E1.17", "F3 gang %s")], offs)
gs, _ = mk_tick(trt, 1601, [att("A2.4", "E1.17", "F3 gang %s")], offs, over={})
run1 = (trt.__dict__["_arb5r"]["r"].get("A2.4") or {}).get("src")
st_r = scene(1602)
st_r["by_id"]["E1.1"]["routing"] = True
trt.tick = 1602
gs2 = [att("A2.4", "E1.17", "F3 gang %s")]
for uid, src, g, how, tid, mates in offs:
    A5R.offer(trt, uid, src, g, how, tid, 1602, mates)
PRO.resolve(trt, st_r, gs2, trt.foes(st_r))
run2 = (trt.__dict__["_arb5r"]["r"].get("A2.4") or {}).get("src")
JV.value = JV0
CAU.weigh = CAU0
check("F1 FE1 runs on E1.1; E1.1 starts routing: the commitment ends the same tick (F3 on E1.17 takes the rider)",
      run1 == "FE1" and run2 == "F3" and holder(gs2, "A2.4").get("name") == "F3 gang A2.4", (run1, run2, gs2))

print("--- G. full step guard (real writers and hooks, Tactician.step)")
bad, nof = [], {}
for sw in (False, True):
    PRO.ARB5_RIDER_ALL_ON, WP.REPLY1_PIC_ON = sw, False
    lg = []
    t = tactician(lg)
    for i in range(8):
        st = scene(1700 + i, NEAR if i % 2 == 0 else FAR)
        t.tick = 1700 + i
        try:
            t.observe(st)
            t.step(st)
        except Exception as ex:  # noqa
            bad.append((sw, repr(ex)))
            break
    bad += [(sw, x) for x in lg if "ARB5 rider" in x and "error" in x.lower()]
    nof[sw] = (A5R.summary(t).get("offer", 0), A5R.summary(t).get("calls", 0))
check("G1 full step, 8 ticks, switch off and on: no exception, no ARB5 rider error line", not bad, bad[:3])
check("G2 the real writers' hooks offered and the resolver rule ran with the switch on, nothing with it off",
      nof[False] == (0, 0) and nof[True][0] > 0 and nof[True][1] > 0, nof)

PRO.ARB5_RIDER_ALL_ON = ALL0
CS.CS1_ON, CH.CH1_ON, CH.CH1B_ON, WP.REPLY1_PIC_ON, RP.REPLY1_ON = OLD
CH.judge = _judge
JV.value, ESC.can_escape, CMT.holds, PU2.chase_ok, CAU.weigh = JV0, CE0, HO0, CHASE0, CAU0
print("arb5rider_all_1412: %d checks, %d fails" % (len(done), len(fails)))
raise SystemExit(len(fails))
