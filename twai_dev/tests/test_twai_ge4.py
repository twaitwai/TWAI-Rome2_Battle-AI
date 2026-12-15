"""test_twai_ge4.py - GE4 (owner 21.11., game test 20261121_101943): the general behind the centre of line 1, not
behind the escort; the start plan escort belongs to the general only while a threat goes for him (twai_genpos.py,
hooks in Tactician.step at the escort and after general_groups, MS1 hook in twai_mcover). Through Tactician.step
where possible; the siege, held-group and MS1 cases on built groups. Synthetic scenes, types from twai_units.json,
H1 is a stub. Start: python test_twai_ge4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os

import twai_arbiter as ARB
import twai_genescape as GE
import twai_genguard as GG
import twai_genpos as GP
import twai_mcover as MC
import twai_startplan as SP
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SWITCH = (GP.GE4_ON, GG.GE3_ON, GE.GE1_ON)   # the regression may run this file with switches off
GP.GE4_ON = GG.GE3_ON = GE.GE1_ON = True
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.6": ("Rom_Principes_Early_Allied", "inf"),
         "A1.2": ("Gal_Axewarriors", "inf"), "A1.10": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.7": ("3c_Aux_Archers", "ranged"),
         "E1.4": ("Syr_Greek_Levies", "inf"), "E1.5": ("Gre_Light_Cav", "cav")}   # E1.5 faster than the general


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, *v) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -150.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.10": "line1", "A1.2": "line1", "A1.6": "line2", "A1.7": "missile"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    SP.state(t)["escort"] = "A1.6"          # Claude's start plan escort
    return t


BASE = {"A1.1": (0, -170), "A1.10": (-30, -100), "A1.2": (30, -100), "A1.6": (150, -200), "A1.7": (0, -130)}
FAR = {"E1.5": (300, 300), "E1.4": (0, 300)}          # in front, far, standing: no threat
BEHIND = {"E1.5": (200, -260), "E1.4": (0, 300)}      # E1.5 behind the line, 219 m from the general


def run(seq, ge4=True, logs=None, t=None, k0=0):
    """Tactician.step over the scenes in seq ({uid: (x, z)} per tick); returns (t, last groups per tick)."""
    GP.GE4_ON = ge4
    t = t or tactician(logs)
    out = []
    try:
        for k, pos in enumerate(seq):
            t.step(scene(k0 + k, pos))
            out.append(copy.deepcopy(t.last_groups))
    finally:
        GP.GE4_ON = True
    return t, out


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or [])), None)


def name(g):
    return (g or {}).get("name")


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---- switch off and on, no threat
lo = []
t, r = run([dict(BASE, **FAR)] * 3, ge4=False, logs=lo)
ge, es = holder(r[-1], "A1.1"), holder(r[-1], "A1.6")
check("1: switch off: escort on its wing ('Escort A1.6'), general 30 m behind it, no GE4 line, no tac.ge4",
      name(es) == "Escort A1.6" and abs(d(ge["to"], BASE["A1.6"]) - 30) < 5 and not any("GE4" in x for x in lo)
      and "ge4" not in t.__dict__, (es, ge, [x for x in lo if "GE4" in x]))
lo = []
t, r = run([dict(BASE, **FAR)] * 3, logs=lo)
ge, es = holder(r[-1], "A1.1"), holder(r[-1], "A1.6")
check("2: on: slot behind the centre of line 1 (0, -170), group name kept 'General'",
      name(ge) == "General" and d(ge["to"], (0.0, -170.0)) < 3, ge)
check("3: log 'GE4: general A1.1 behind the centre (0, -170)' once (B-T04-1 fix 12.12.: the tactician's slot is that place already)",
      lo.count("GE4: general A1.1 behind the centre (0, -170)") == 1,
      [x for x in lo if "GE4" in x])
check("4: no threat: the escort is free (no escort group, in Line 2), escort_bound False",
      name(es) == "Line 2" and not GP.escort_bound(t, "A1.6") and not GP.needed(t), es)

# ---- MS1 on built groups: missiles A1.7 far from the line, E1.5 free within 400 m of it
MS_POS = dict(BASE, **{"A1.7": (250, -200), "E1.5": (300, 150), "E1.4": (0, 300)})


def ms1(t, k, pos, record=None):
    st = scene(k, pos)
    t.step(st)                                 # GE4 state of this tick
    t.mc_escort = dict(record or {})
    t.mc_told = {}
    gs = [{"name": "Line 2", "units": ["A1.6"], "task": "move", "to": [150.0, -200.0], "shape": "line"},
          {"name": "Missiles A1.7", "units": ["A1.7"], "task": "halt"}]
    MC.cover_groups(t, st, gs, t.foes(st), T.CONTACT)
    return gs


t = tactician()
gs = ms1(t, 0, MS_POS)
check("5: no threat to the general: MS1 takes the escort A1.6 as 'Escort of A1.7'",
      name(holder(gs, "A1.6")) == "Escort of A1.7" and not GP.needed(t), gs)

# ---- siege, held groups, no line 1: GP.apply changes nothing
SLOT = {"name": "General", "units": ["A1.1"], "task": "move", "to": [140.0, -230.0], "shape": "free",
        "positions": [{"unit": "A1.1", "x": 140.0, "z": -230.0}]}


def ap(t, pos, groups, note="General behind the line", k=0):
    st = scene(k, pos)
    t.observe(st)
    t.notes["A1.1"] = note
    gs = copy.deepcopy(groups)
    GP.apply(t, st, gs, t.foes(st), {u for g in gs for u in g.get("units") or []})
    return gs


t = tactician()
t.siege_def = lambda: True
st = scene(0, dict(BASE, **BEHIND))
check("6: siege: slot unchanged, owns_escort and escort_bound False",
      ap(t, dict(BASE, **BEHIND), [SLOT]) == [SLOT] and not GP.owns_escort(t, st)
      and not GP.escort_bound(t, "A1.6"))
t = tactician()
held = [dict(SLOT, name=n) for n in ("General escapes GE1", "General GE2 last resort", "General GN1 2v1",
                                     "General strike", "Claude: hold", "Plan: A1.1")]
ok = all(ap(t, dict(BASE, **FAR), [g]) == [g] for g in held) and ap(t, dict(BASE, **FAR), [SLOT],
                                                                       "General steps up to rally a unit") == [SLOT]
check("7: GE1, GE2, GN1, H5 strike, Claude:, Plan: groups and the rally step untouched", ok)
t = tactician()
t.roles = {k: v for k, v in t.roles.items() if v != "line1"}
check("8: no line 1 unit: slot unchanged", ap(t, dict(BASE, **FAR), [SLOT]) == [SLOT])

# ---- a threat behind the line
lo = []
t, r = run([dict(BASE, **BEHIND)] * 3, logs=lo)
es, ge = holder(r[-1], "A1.6"), holder(r[-1], "A1.1")
k = 25.0 / d((200, -260), (0, -170))
exp = (200 * k, -170 - 90 * k)
check("9: threat behind the line: 'Guard general GE4 escort A1.6' moves 25 m from the general towards E1.5",
      name(es) == "Guard general GE4 escort A1.6" and es["task"] == "move" and d(es["to"], exp) < 4.5, (es, exp))
check("10: log 'GE4: escort A1.6 needed: E1.5 behind the line, 219 m from the general' once",
      lo.count("GE4: escort A1.6 needed: E1.5 behind the line, 219 m from the general") == 1,
      [x for x in lo if "GE4" in x])
check("11: the shadow slot too goes behind the centre (0, -170), not behind the escort",
      name(ge) == "General" and d(ge["to"], (0.0, -170.0)) < 3
      and any(x.startswith("GE4: general A1.1 behind the centre (0, -170)") for x in lo), (ge, lo))
check("12: escort_bound(A1.6) True, any other unit False",
      GP.escort_bound(t, "A1.6") and not GP.escort_bound(t, "A1.10") and not GP.escort_bound(t, None))
BEHIND_MS = dict(MS_POS, **{"E1.5": (200, -260)})
t = tactician()
gs = ms1(t, 0, BEHIND_MS)
check("13: threat: MS1 does not take the bound escort A1.6 as a new escort",
      GP.needed(t) and name(holder(gs, "A1.6")) == "Line 2", gs)
gs = ms1(t, 1, BEHIND_MS, {"A1.7": "A1.6"})
check("14: threat: an MS1 escort record on A1.6 does not pull it away either",
      name(holder(gs, "A1.6")) == "Line 2", gs)

# ---- round a wing and closing, frontal advance, standing in front, hysteresis
def ticks(seq):
    """GP.needed after each tick of seq on one tactician; returns (needed list, log lines)."""
    lo = []
    t = tactician(lo)
    need = []
    for i, pos in enumerate(seq):
        run([pos], t=t, k0=i)
        need.append(GP.needed(t))
    return need, lo


U = ((0 - 90) / d((90, -60), (0, -170)), (-170 + 60) / d((90, -60), (0, -170)))   # from (90, -60) to the general
need, lo = ticks([dict(BASE, **{"E1.5": (90 + U[0] * 2 * k, -60 + U[1] * 2 * k), "E1.4": (0, 300)}) for k in range(4)])
check("15: a rider 60 m beyond the right end of line 1, closing 2 m/s, binds once 3 s of history exist (tick 3)",
      need == [False, False, False, True], need)
check("16: log 'GE4: escort A1.6 needed: E1.5 beyond the right end, closing 2.0 m/s, 136 m from the general'",
      "GE4: escort A1.6 needed: E1.5 beyond the right end, closing 2.0 m/s, 136 m from the general" in lo,
      [x for x in lo if "GE4" in x])
need, lo = ticks([dict(BASE, **{"E1.5": (90, -60), "E1.4": (0, 300)})] * 5)
check("17: the same rider standing beyond the right end does not bind", not any(need), need)
need, lo = ticks([dict(BASE, **{"E1.5": (300, 400), "E1.4": (0, 120 - 3 * k)}) for k in range(6)])
check("18: a frontal advance at 3 m/s inside the line width does not bind (owner: only round or behind the line)",
      not any(need) and not any("GE4: escort" in x for x in lo), (need, [x for x in lo if "GE4" in x]))
t, r = run([dict(BASE, **{"E1.5": (300, 400), "E1.4": (0, 120)})] * 6)
check("19: an enemy in front of the line, standing, is no threat (escort free)",
      not GP.needed(t) and name(holder(r[-1], "A1.6")) == "Line 2", holder(r[-1], "A1.6"))
lo = []
seq = [dict(BASE, **BEHIND)] * 3 + [dict(BASE, **{"E1.5": (300, 400), "E1.4": (0, 300)})] * 10
t, r = run(seq, logs=lo)
check("20: hysteresis: 9 s after the last threat (tick 11) the escort is still bound",
      name(holder(r[11], "A1.6")) == "Guard general GE4 escort A1.6", holder(r[11], "A1.6"))
check("21: 10 s without a threat (tick 12): free, log 'GE4: escort A1.6 free (no threat for 10 s)'",
      name(holder(r[12], "A1.6")) == "Line 2" and lo.count("GE4: escort A1.6 free (no threat for 10 s)") == 1,
      (holder(r[12], "A1.6"), [x for x in lo if "GE4" in x]))

# ---- engage, GE3 after GE4, error
lo = []
t, r = run([dict(BASE, **{"E1.5": (40, -230), "E1.4": (0, 300)})] * 2, logs=lo)
es = holder(r[-1], "A1.6")
check("22: a threat 72 m from the general: the escort attacks it; GE3 Part A takes the group without an error",
      name(es) == "Guard general GE4 escort A1.6" and es["task"] == "attack" and es.get("target") == "E1.5"
      and not any("GE3 error" in x or "GE4 error" in x for x in lo), (es, [x for x in lo if "error" in x]))
lo = []
t, r = run([dict(BASE, **{"A1.1": (-150, -200), "E1.5": (40, -200), "E1.4": (0, 300)})] * 2, logs=lo)
ge = holder(r[-1], "A1.1")
check("23: GE3 still replaces the GE4 slot (0, -170), 50 m from the faster rider E1.5",
      str(name(ge)).startswith("General GE3") and any(x.startswith("GE4: general A1.1 behind the centre") for x in lo),
      (ge, [x for x in lo if "GE" in x]))
lo = []
t = tactician(lo)
orig = GP._general


def boom(tac, st):
    raise ValueError("boom")


GP._general = boom
try:
    t, r = run([dict(BASE, **BEHIND)] * 2, t=t)
    ok = True
except Exception as ex:  # noqa
    ok, r = False, [[]]
finally:
    GP._general = orig
check("24: an internal error does not raise; 'GE4 error: ValueError: boom' logged once, the general keeps a group",
      ok and lo.count("GE4 error: ValueError: boom") == 1 and holder(r[-1], "A1.1") is not None,
      [x for x in lo if "GE4" in x])
check("25: arbiter OWNERS: 'Guard general GE4 escort A1.6' -> (GE4, safety), the box 'Guard general A1.3' still guard",
      ARB.owner_of("Guard general GE4 escort A1.6") == ("GE4", "safety")
      and ARB.owner_of("Guard general A1.3") == ("guard", "emergency"))

GP.GE4_ON, GG.GE3_ON, GE.GE1_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
