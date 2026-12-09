"""test_twai_spv1.py - SPV1 (twai_idlerider.py, hook in Tactician.step after GH2, before WR1 and ESC1): a free shock or
melee rider evades enemy spear, pike or hoplite foot that closes on it within 60 m: sideways round its flank, else
behind own foot; from the side point it strikes the flank when SP1 allows it. Player report PLR3 item 2, owner 07.12.
Frame of test_twai_ir1.py. Synthetic scenes (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_spv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_escape as ESC
import twai_idlerider as IR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.4 Equites (shock_cav), A1.1 the general, A1.2 principes and A1.3 hoplites (own line), A1.5 javelin riders;
# E1.9 / E1.8 hoplites (spears), E1.7 axe warriors (no spears), E1.5 enemy Equites.
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Rom_Equites", "cav"),
         "E1.7": ("Gal_Axewarriors", "inf"), "E1.8": ("Gre_Hoplites", "inf"), "E1.9": ("Gre_Hoplites", "inf"),
         "E1.5": ("Rom_Equites", "cav")}
MEN = {"A1.1": 40, "A1.2": 150, "A1.3": 150, "E1.7": 150, "E1.8": 150, "E1.9": 150}


def unit(uid, x, z, men=None, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men if men is not None else MEN.get(uid, 100),
         "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid.endswith(".1"),
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, **kw):
    us = [unit(k, v[0], v[1], **dict(kw.get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "reserve"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = {"A1.4": 100}
    return t


BASE = [{"name": "Line", "units": ["A1.2", "A1.3"], "task": "halt"},
        {"name": "others", "units": ["A1.4"], "task": "halt", "engage_within_m": 40},
        {"name": "General behind the line", "units": ["A1.1"], "task": "halt"}]
# own line at z 0, the rider A1.4 stands 60 m ahead on the left; E1.9 hoplites come straight at it from z 140
P0 = {"A1.1": (0, -60), "A1.2": (0, 0), "A1.3": (60, 0), "A1.4": (-100, 60), "E1.9": (-100, 120),
      "E1.7": (300, 300)}


def walk(pos, uid, k, t0, v=(0.0, -2.0)):
    """pos with uid moved v metres per second since t0."""
    p = dict(pos)
    x, z = pos[uid]
    p[uid] = (x + v[0] * (k - t0), z + v[1] * (k - t0))
    return p


def run(t, pos, t0, secs, groups=BASE, mover="E1.9", v=(0.0, -2.0), kw=None):
    """Direct hook calls from t0 to t0 + secs with the poshist the Tactician would keep; returns the last groups."""
    gs = None
    for k in range(t0, t0 + secs + 1):
        p = walk(pos, mover, k, t0, v) if mover else dict(pos)
        st = scene(k, p, **(kw or {}))
        for u in st["units"]:
            t.poshist.setdefault(u["id"], []).append((k, u["x"], u["z"]))
        gs = copy.deepcopy(groups)
        IR.spv1_apply(t, st, gs, t.foes(st))
    return gs


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def spv(logs):
    return [x for x in logs if x.startswith("SPV1")]


OLD_ON = IR.SPV1_ON
IR.SPV1_ON = True
# 1-5 the side step round the flank
logs = []
t = tactician(logs)
gs = run(t, P0, 100, 4)
g = holder(gs, "A1.4")
check("closing hoplites at 52 m: the rider gets an SPV1 side group", g.get("name") == "SPV1 A1.4 side", g)
check("side group is a run move with one position", g.get("task") == "move" and g.get("run") is True
      and len(g.get("positions") or []) == 1, g)
check("side point lies on the rider's own (west) side, beyond the block's half width",
      g.get("to") and g["to"][0] < -100 - 15 - 40, g.get("to"))
check("side step stays at the rider's depth (never across the spear front)", g.get("to") and g["to"][1] >= 55, g)
check("log line SPV1: evades the closing spears", any("evades the closing spears of E1.9" in x for x in spv(logs)),
      spv(logs))
check("group name is no ESC1 skip prefix (ESC1 still judges the run)",
      not str(g.get("name")).startswith(ESC.SKIP_PREFIX) and g.get("task") in ESC.TASKS, g.get("name"))
# 7 hysteresis: the side point holds for 5 s even when the threat stops
rec0 = dict(t._spv1["u"]["A1.4"])
gs = run(t, P0, 105, 0, mover=None)
check("decision holds within 5 s (same record, same point)", t._spv1["u"]["A1.4"]["to"] == rec0["to"]
      and holder(gs, "A1.4").get("name") == "SPV1 A1.4 side", (rec0, t._spv1["u"].get("A1.4")))
# 8 strike: the rider stands on the side of the hoplites (more than 70 deg off their front)
t._spv1["u"]["A1.4"] = dict(rec0, t=100, t0=100)
side = {"A1.4": (-160, 80), "E1.9": (-100, 80)}
gs = run(t, dict(P0, **side), 110, 0, mover=None)
check("from the side point: SPV1 strike on the hoplites' flank", holder(gs, "A1.4").get("task") == "attack"
      and holder(gs, "A1.4").get("target") == "E1.9" and holder(gs, "A1.4").get("name") == "SPV1 A1.4 strike",
      holder(gs, "A1.4"))
check("log line SPV1: strikes the flank", any("strikes the flank of E1.9" in x for x in spv(logs)), spv(logs))
# 10 flank blocked by other spears: fall back behind own foot
logs = []
t = tactician(logs)
P1 = dict(P0, **{"E1.8": (-170, 110)})
gs = run(t, P1, 100, 4)
g = holder(gs, "A1.4")
check("other spears on the side point: SPV1 back (behind own foot)", g.get("name") == "SPV1 A1.4 back", g)
check("back point lies behind the own line (z below 0)", g.get("to") and g["to"][1] < 0, g.get("to"))
check("log line SPV1: falls back behind own foot", any("falls back behind own foot" in x for x in spv(logs)),
      spv(logs))
# 13 no trigger: hoplites walking away, axe warriors closing, hoplites standing, far hoplites
for name, pos, mover, v in (("hoplites walking away", P0, "E1.9", (0.0, 2.0)),
                            ("axe warriors (no spears) closing", dict(P0, **{"E1.9": (500, 500), "E1.7": (-100, 120)}),
                             "E1.7", (0.0, -2.0)),
                            ("hoplites standing", P0, None, (0.0, 0.0)),
                            ("hoplites closing at 100 m", dict(P0, **{"E1.9": (-100, 180)}), "E1.9", (0.0, -2.0))):
    logs = []
    t = tactician(logs)
    gs = run(t, pos, 100, 4, mover=mover, v=v)
    check("no evade: " + name, gs == BASE and not spv(logs), (holder(gs, "A1.4"), spv(logs)))
# 17 committed charge and Claude directive stay untouched
logs = []
t = tactician(logs)
ch = [{"name": "Charge", "units": ["A1.4"], "task": "attack", "target": "E1.7"}]
gs = run(t, dict(P0, **{"E1.7": (-55, 60)}), 100, 4, groups=ch)
check("committed charge on other foot 45 m off: untouched", gs == ch and not spv(logs), gs)
cl = [{"name": "Claude: hold", "units": ["A1.4"], "task": "halt"}]
gs = run(t, P0, 100, 4, groups=cl)
check("Claude directive: untouched", gs == cl, gs)
# 19 a rider already in melee is untouched
logs = []
t = tactician(logs)
gs = run(t, dict(P0, **{"E1.7": (-100, 70)}), 100, 4)
check("rider in melee: no evade", holder(gs, "A1.4").get("name") == "others" and not spv(logs), spv(logs))
# 20 switch off: groups identical
IR.SPV1_ON = False
logs = []
t = tactician(logs)
gs = run(t, P0, 100, 4)
check("switch off: groups identical, no SPV1 line", gs == BASE and not spv(logs), spv(logs))
# 21 full Tactician.step with the switch on and off
res = {}
for on in (True, False):
    IR.SPV1_ON = on
    logs = []
    t = tactician(logs)
    t.gabil.avail, t.gabil.known = {}, True
    last = []
    for k in range(200, 208):
        t.step(scene(k, walk(P0, "E1.9", k, 200)))
        last.append([g for g in t.last_groups or [] if "A1.4" in g.get("units", [])])
    res[on] = (last, spv(logs), [x for x in logs if "SPV1 error" in x])
IR.SPV1_ON = OLD_ON
check("full Tactician.step: SPV1 group and log (on), none (off), no SPV1 error",
      any(g["name"].startswith("SPV1 ") for gl in res[True][0] for g in gl) and not any(
          g["name"].startswith("SPV1 ") for gl in res[False][0] for g in gl) and not res[True][2]
      and not res[False][1], (res[True][0][-1], res[True][1][:3], res[False][0][-1]))

print("SPV1: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
