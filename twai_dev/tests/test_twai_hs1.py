"""test_twai_hs1.py - HS1: Claude says who hits whom, TWAI's own rear job picks the way; far or rallied foot is no
end of his line for the hammer arc (twai_hammerside.py, hooks in Tactician.directive_groups and flank_order). Scene of the owner game 01.12., battle 3,
00:34:30 (session 20261201_000321): A1.1 and A1.5 sent into the rear of his general E1.1, cut off in melee with A1.4,
rode round the far end of his line past the rallied E1.6 / E1.7. Positions in metres, types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_hs1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import os

import twai_exec as X
import twai_hammerside as HS
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
CHECKS = [0]
T.H1_ON = False            # the stub below stands in for tac.h1
SWITCH = HS.HS1_ON         # the regression may run this file with the switch off: the package checks pin it on
HS.HS1_ON = True
__import__("twai_advhint").ADV45_ON = False   # ADV45 (01.12.): the old javelin and rider branches; hints: test_twai_adv45


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "A1.5": ("Rom_Equites", "cav"), "A1.6": ("Aux_Ita_Socii_Extraordinarii", "inf"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Syr_Greek_Levies", "inf"), "E1.3": ("Syr_Greek_Levies", "inf"),
         "E1.5": ("Syr_Greek_Levies", "inf"), "E1.6": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.7": ("3c_Ala_Alani_Axemen", "inf"), "E1.8": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.9": ("3c_Ala_Alani_Axemen", "inf"), "E1.11": ("Aux_Ita_Socii_Extraordinarii", "inf")}
# battle 3, 00:34:30: our line at x 270 facing west (fwd (-1, 0), lat (0, 1): +z is right), his foot in melee at
# x 240 to 250, his general E1.1 cut off at (122,-224) in melee with A1.4, the rallied E1.6 / E1.7 far to the north
BASE = {"A1.1": (260, -136, 75), "A1.2": (270, -40, 150), "A1.3": (270, -80, 150), "A1.4": (126, -210, 67),
        "A1.5": (288, -126, 75), "A1.6": (255, 0, 150),
        "E1.1": (122, -224, 67), "E1.2": (250, -39, 113), "E1.3": (250, -62, 132), "E1.5": (250, -81, 125),
        "E1.8": (240, -6, 150), "E1.11": (215, -43, 131), "E1.6": (106, 142, 80), "E1.7": (109, 77, 90)}
BEARING = {"E1.1": 0.0}    # his general faces A1.4 (north): his rear is south


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": BEARING.get(uid, 270.0 if uid[0] == "A" else 90.0), "men": men, "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": None,
         "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None, drop=()):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items() if k not in drop]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class Rec:
    def __init__(self, rally_at=None):
        self.rally_at = rally_at


class H1:
    def __init__(self, rallied=()):
        self.mem = {k: Rec(1) for k in rallied}

    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs=None, rallied=()):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (300.0, -60.0), (0.0, -60.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
               "A1.6": "line1"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(rallied)
    return t


def directives(t, tick):
    d = {"action": "attack", "target": "E1.1", "attack_from": "rear"}
    t.directives = {"A1.1": (dict(d), tick + 60, tick), "A1.5": (dict(d, attack_from="flank"), tick + 60, tick)}


def dg_once(t, st):
    """One directive_groups call as in Tactician.step (observe first)."""
    t.tick = st["tick"]
    t.observe(st)
    return {g["units"][0]: g for g in t.directive_groups(st, t.foes(st), set())}


def full(t, ticks, pos=None, kw=None):
    out = []
    for k in ticks:
        t.step(scene(k, pos, kw))
        out.append({g["units"][0]: g for g in t.last_groups if g.get("name", "").startswith("Claude: ")})
    return out


def to(g):
    return tuple((g or {}).get("to") or (None, None))


def ex_order(t, st, uid):
    """The executor's first order for uid from the tactician's groups of this tick (the existing way finding)."""
    ex = X.Executor()
    ex.set_plan({"intent": "t", "groups": t.last_groups}, st)
    return ex.step(st).get(uid)


def ticks(t, n, pos=None, kw=None):
    st = None
    for k in range(n):
        st = scene(k, pos, kw)
        t.step(st)
    return st


# ---- control: switch off reproduces the owner bug (the tactician arc round the far end of his line, north)
HS.HS1_ON = False
logs = []
t = tactician(logs)
directives(t, 0)
off = full(t, range(0, 3))
g = off[-1].get("A1.1")
check("control, switch off: A1.1 rides the tactician arc round the far end of his line (north, z > 150)",
      g and g["task"] == "move" and to(g)[1] > 150 and "outwards" in t.notes.get("A1.1", ""), (g, t.notes.get("A1.1")))
g = off[-1].get("A1.5")
check("control, switch off: A1.5 rides the same arc north (tactician move, no attack order)",
      g and g["task"] == "move" and to(g)[1] > 100, g)
check("control, switch off: no HS1 line, no tac._hs1",
      not any("HS1" in x for x in logs) and "_hs1" not in t.__dict__, [x for x in logs if "HS1" in x])

# ---- full step with the switch on: Claude's target, TWAI's own rear job (Tactician.free_group kind "hammer")
HS.HS1_ON = True
logs = []
t = tactician(logs)
directives(t, 0)
on = full(t, range(0, 3))
g1, g5 = on[-1].get("A1.1"), on[-1].get("A1.5")
want = dict(T.Tactician.free_group("A1.5", "E1.1", "hammer"), name="Claude: A1.5")
check("full step on: A1.5 gets TWAI's idle hammer rear job on E1.1 (free_group 'hammer', name differs; SP1 adds melee)",
      g5 is not None and all(g5.get(k) == v for k, v in want.items()), (g5, want))
check("full step on: the general's attack now meets TWAI's general rule GW3 / GN2 (281 m from his place: refused)",
      g1 is None and "A1.1" not in t.directives
      and any(x.startswith("GW3: Claude's attack E1.1 for the general refused") for x in logs), (g1, logs[:3]))
check("full step on: note 'Directive: rides into the rear of E1.1 (TWAI's rear job picks the way, HS1)'",
      t.notes.get("A1.5") == "Directive: rides into the rear of E1.1 (TWAI's rear job picks the way, HS1)",
      t.notes.get("A1.5"))
hl = [x for x in logs if x.startswith("HS1: ")]
check("one log line per rider and target over 3 ticks ('HS1: A1.1 on E1.1: Claude's target, TWAI's rear job ...')",
      len(hl) == 2 and any(x.startswith("HS1: A1.1 on E1.1: Claude's target, TWAI's rear job") for x in hl), hl)
check("full step on: no HS1 error, the rider's directive kept",
      not any("HS1 error" in x for x in logs) and set(t.directives) == {"A1.5"},
      ([x for x in logs if "error" in x], list(t.directives)))
st = scene(3)
t.step(st)
o5 = ex_order(t, st, "A1.5")
check("executor (existing flank_point): A1.5 in front of E1.1 runs to its flank point first, beside E1.1, not north",
      o5 and o5[0] == "move" and -260 < o5[2] < -180 and o5[1] > 122, o5)
st = scene(4, {"A1.5": (122, -300)})
t.step(st)
o5 = ex_order(t, st, "A1.5")
check("executor: a rider behind E1.1 runs in at its rear (rear point or attack, no arc)",
      o5 and (o5[0] == "attack" and o5[1] == "E1.1" or o5[0] == "move" and o5[2] < -224), o5)

# ---- only the cavalry flank_order branch changes
logs = []
t = tactician(logs)
t.directives = {"A1.1": ({"action": "attack", "target": "E1.11"}, 60, 0)}
gs = dg_once(t, scene(0))
check("cavalry on a non-spear target without attack_from: the old direct attack (no HS1)",
      gs["A1.1"].get("task") == "attack" and "attack_from" not in gs["A1.1"] and not any("HS1" in x for x in logs),
      gs.get("A1.1"))
TYPES["A1.5"] = ("AOR_9_Campanian_Cav", "cav")
t = tactician()
t.directives = {"A1.5": ({"action": "attack", "target": "E1.1", "attack_from": "flank"}, 60, 0)}
gs = dg_once(t, scene(0, kw={"A1.5": {"ammo": 30}}))
TYPES["A1.5"] = ("Rom_Equites", "cav")
check("javelin riders with ammunition: still 'shoots from a distance' (keep_range_m 70)",
      gs["A1.5"].get("keep_range_m") == 70, gs.get("A1.5"))

# ---- his line for the hammer arc: core in melee, far foot (150 m) and rallied routers (100 m) are no line end
t = tactician()
st = scene(0)
t.observe(st)
body = [e for e in t.foes(st) if not T.is_cav(DB.role_of(e))]
ids = {e["id"] for e in HS.line_body(t, st, body)}
check("line body: the foot in melee and E1.11 (35 m from it), not E1.6 / E1.7 (155 m and more)",
      ids == {"E1.2", "E1.3", "E1.5", "E1.8", "E1.11"}, sorted(ids))
st = scene(0, {"E1.7": (130, 40)})   # 120 m from E1.11 / E1.8
body = [e for e in t.foes(st) if not T.is_cav(DB.role_of(e))]
mem = {e["id"] for e in HS.line_body(t, st, body)}
t2 = tactician(rallied=("E1.7",))
mem2 = {e["id"] for e in HS.line_body(t2, st, body)}
t3 = tactician()
HS._mem(t3)["routed"].add("E1.7")
mem3 = {e["id"] for e in HS.line_body(t3, st, body)}
check("150 m rule: E1.7 120 m from the core counts; rallied (H1 rally_at, or seen routing by HS1) only within 100 m",
      "E1.7" in mem and "E1.7" not in mem2 and "E1.7" not in mem3, (sorted(mem), sorted(mem2), sorted(mem3)))
st = scene(0, {"A1.4": (109, 97)})   # our rider rides down the rallied E1.7 (20 m)
t4 = tactician(rallied=("E1.7", "E1.6"))
body = [e for e in t4.foes(st) if not T.is_cav(DB.role_of(e))]
mem4 = {e["id"] for e in HS.line_body(t4, st, body)}
check("a rallied unit in a fight with our pursuer is no core: E1.6 / E1.7 stay out of his line",
      "E1.7" not in mem4 and "E1.6" not in mem4 and "E1.2" in mem4, sorted(mem4))
st = scene(0, {"E1.2": (150, -39), "E1.3": (150, -62), "E1.5": (150, -81), "E1.8": (140, -6), "E1.11": (140, -43)})
body = [e for e in t.foes(st) if not T.is_cav(DB.role_of(e))]
check("no core (nobody in melee): the body as before", HS.line_body(t, st, body) == body)
# FX2 (DUP1): JG1's arc round his line (twai_javgeneral._line) uses the same line body when HS1 is on
import twai_javgeneral as JG  # noqa: E402
st = scene(0)
foes = [e for e in t.foes(st) if e["id"] != "E1.1" and not e.get("routing")]
fwd, _lat = t.axes()
jg = {}
for on in (True, False):
    HS.HS1_ON = on
    oth = [JG._foe_view(t, e) for e in foes]
    JG._far(t, st, foes, oth)
    jg[on] = (sorted(o["id"] for o in oth if o.get("far")), round(JG._line(oth, fwd)[2][1]))
HS.HS1_ON = True
check("FX2 JG1 _line: HS1 on marks E1.6 / E1.7 far, his line's right end shrinks from E1.6 (z 142) to his real line; "
      "HS1 off: no mark, the old end", jg[True][0] == ["E1.6", "E1.7"] and jg[False][0] == []
      and jg[True][1] < jg[False][1] - 100, jg)
# HS1b (test_twai_la1 scene 2): only one end of a long line in contact; the far end 240 m away is still his line end
st = scene(0, {"E1.2": (250, -100), "E1.3": (250, -40), "E1.5": (250, 20), "E1.8": (250, 80), "E1.11": (250, 140),
               "E1.6": (250, 230), "E1.7": (250, 330), "A1.3": (270, -100), "A1.2": (330, 40), "A1.6": (330, 100)})
t5 = tactician(rallied=("E1.6",))
body = [e for e in t5.foes(st) if not T.is_cav(DB.role_of(e))]
mem5 = {e["id"] for e in HS.line_body(t5, st, body)}
check("HS1b long line, contact at one end: the line grows unit by unit to its far end (E1.11 240 m from the core);"
      " a rallied unit 90 m off joins but links nothing (E1.7 100 m beyond it is out)",
      mem5 == {"E1.2", "E1.3", "E1.5", "E1.8", "E1.11", "E1.6"}, sorted(mem5))

# ---- normal hammer (role, no directive): the arc goes round the end of his real line, not round the rallied far units
res = []
for on_ in (False, True):
    HS.HS1_ON = on_
    t = tactician()
    t.roles["A1.5"] = "hammer_right"
    t.directives = {}
    st = scene(0, {"A1.5": (300, 60)})
    t.tick = 0
    t.observe(st)
    t.assign["A1.5"] = ("E1.8", 0)
    fwd, lat2 = t.axes()
    res.append(t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, fwd, lat2))
HS.HS1_ON = True
check("normal hammer_right on E1.8: off arcs FLANK_OUT past E1.6 (z 262), on past his real line end (clear_path only)",
      res[0]["task"] == "move" and res[1]["task"] == "move" and to(res[0])[1] > 250 and to(res[1])[1] < to(res[0])[1] - 50,
      res)
logs = []
t = tactician(logs)
t.roles["A1.5"] = "hammer_right"
t.directives = {}
ticks(t, 4, {"A1.5": (300, 60)})
check("full step on, normal hammer: no HS1 error, the hammer still gets its order",
      not any("HS1 error" in x for x in logs) and any("A1.5" in g["units"] for g in t.last_groups), logs[-5:])

# ---- never raises
logs = []
t = tactician(logs)
r = HS.line_body(t, {"units": None}, ["x"])
check("a broken input returns the old body, one 'HS1 error' line",
      r == ["x"] and sum("HS1 error" in x for x in logs) == 1, logs)

HS.HS1_ON = SWITCH
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
raise SystemExit(len(fails))
