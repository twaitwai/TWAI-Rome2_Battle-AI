"""test_twai_seek1b.py - SEEK1b: a hidden enemy that shoots counts as seen (twai_seek.py with VIS1 hidden shooters at
their real position while they shoot): with no visible enemy left it is a find at once (single and 1.5x weaker:
the strikers move onto its spot, attack only once it is visible; several or too strong: contact and gather); while
the engine fights visible enemies a free rider (else melee foot) goes onto the shooter's spot. Synthetic states.
Start: python test_twai_seek1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_enemyview as VI
import twai_seek as SK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (VI.VIS1_ON, SK.SEEK1_ON)
VI.VIS1_ON, SK.SEEK1_ON = True, True   # the regression may run this file with switches off: pinned
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Hastati", "A1.3": "Rom_Principes", "A1.4": "Rom_Velites",
         "A1.5": "Rom_Equites", "A1.6": "Rom_Equites", "A1.7": "Rom_Hastati",
         "E1.2": "Syr_Greek_Levies", "E1.3": "GAR_Gre_Local_Archers", "E1.4": "Syr_Greek_Levies",
         "E1.5": "GAR_Gre_Local_Archers"}
MEN = {"A1.1": 100, "A1.2": 200, "A1.3": 200, "A1.4": 175, "A1.5": 100, "A1.6": 100, "A1.7": 200,
       "E1.2": 300, "E1.3": 175, "E1.4": 300, "E1.5": 175}
POS = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (0, 0), "A1.4": (0, -40), "A1.5": (-200, 0), "A1.6": (200, 0),
       "A1.7": (60, 0), "E1.2": (100, 700), "E1.3": (300, 650), "E1.4": (0, 1000), "E1.5": (-300, 650)}
SEEN = {"E1.4": {"visible": True}}   # E1.4 is seen at tick 5 and dead from then on


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    role = DB.role_of({"type": typ})
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
         else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid],
         "routing": False, "moving": False, "visible": uid[0] == "A", "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
         "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    kw = kw or {}
    us = [unit(k, v[0], v[1], **dict({"men": 0} if k == "E1.4" and k not in kw else {}, **kw.get(k, {})))
          for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def shoot(tick, *ids, visible=False):
    """Hidden (or visible) units whose ammo drops 20 a tick: VIS1 sees them shoot."""
    return {e: {"visible": visible, "ammo": 3000 - 20 * tick} for e in ids}


def tactician(ai="attacker", logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else (lambda s: None)))
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.7": "line1", "A1.4": "missile",
               "A1.5": "hammer", "A1.6": "hammer"}
    t.phase, t.phase_since = "advance", 0
    t.init_men = dict(MEN)
    t.battle = {"kind": "field", "ai": ai}
    t.gabil.avail, t.gabil.known = {}, True
    return t


def run(t, st, groups=None):
    groups = [{"name": "others", "units": [u["id"] for u in st["units"] if u["side"] == "A"], "task": "halt"}] \
        if groups is None else groups
    SK.apply(t, st, groups, t.foes(st))
    return groups


def seek(groups):
    return [g for g in groups if str(g.get("name", "")).startswith("SEEK1 ")]


def gof(groups, uid):
    return next((g for g in groups if uid in (g.get("units") or [])), None)


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def shots(t, pos, ticks, ids, kw=None, seen=True, t0=10):
    """Runs SEEK1 tick by tick while ids shoot hidden; returns the groups of the last tick."""
    if seen:
        run(t, scene(t0 - 5, pos, SEEN))
    g = None
    for tick in range(t0, t0 + ticks):
        g = run(t, scene(tick, pos, dict(shoot(tick, *ids), **(kw or {}))))
    return g


print("--- 1. no visible enemy left: a hidden shooter is a find")
logs = []
t = tactician(logs=logs)
pos = dict(POS, **{"E1.3": (-200, 160)})
g = shots(t, pos, 3, ["E1.3"])
k = {e["id"]: e for e in VI.known(t, scene(12, pos, shoot(12, "E1.3")))}
check("1 VIS1 knows the hidden shooter E1.3 at its real position", k.get("E1.3", {}).get("shooting") is True
      and (k["E1.3"]["x"], k["E1.3"]["z"]) == (-200.0, 160.0), k.get("E1.3"))
check("2 handled like a find at once (no 10 s start delay): strike on the single weak shooter",
      SK.state(t) == "strike" and any("SEEK1: strike" in x for x in logs), (SK.state(t), [x for x in logs if "SEEK1" in x]))
mv = gof(g, "A1.5")
check("3 the strikers MOVE onto its real spot (run), no SEEK1 attack order on the hidden id",
      mv["task"] == "move" and d2(mv["to"], pos["E1.3"]) < 1 and mv["run"] is True
      and not any(x.get("task") == "attack" for x in seek(g)), [(x["name"], x["task"], x.get("to")) for x in seek(g)])
g = run(t, scene(14, pos, shoot(14, "E1.3", visible=True)))
check("4 once it is visible the strikers attack it", gof(g, "A1.5")["task"] == "attack"
      and gof(g, "A1.5")["target"] == "E1.3", gof(g, "A1.5"))

t = tactician()
pos = dict(POS, **{"E1.3": (-220, 300), "E1.5": (-150, 320)})
g = shots(t, pos, 3, ["E1.3", "E1.5"])
cg = next((x for x in seek(g) if x["name"].startswith("SEEK1 contact")), None)
D = max(80.0, (DB.get("GAR_Gre_Local_Archers").get("missile") or {}).get("range", 0) + 30)
dc = min(d2(cg["to"], pos[e]) for e in ("E1.3", "E1.5")) if cg else None
check("5 two hidden shooters: contact at his range + 30 m from the nearest real spot, the army gathers",
      SK.state(t) == "contact" and cg and abs(dc - D) < 6 and any(x["name"] == "SEEK1 gather" for x in seek(g)),
      (SK.state(t), cg, dc))

t = tactician()
pos = dict(POS, **{"A1.4": (-600, 300), "E1.3": (-600, 450)})
g = shots(t, pos, 3, ["E1.3"], kw={"A1.4": {"men": 30}})
check("6 one shooter too strong for the near units (a weak lone skirmisher): contact, no strike",
      SK.state(t) == "contact" and gof(g, "A1.4")["name"] == "SEEK1 contact A1.4", (SK.state(t), gof(g, "A1.4")))

t = tactician()
pos = dict(POS, **{"E1.3": (-200, 160)})
g = shots(t, pos, 3, ["E1.3"], seen=False)
check("7 an army never seen whose hidden unit shoots: the shooter counts as seen, handled at once",
      SK.state(t) == "strike" and gof(g, "A1.5")["name"].startswith("SEEK1 strike"), (SK.state(t), gof(g, "A1.5")))

print("--- 2. the engine fights visible enemies: a free rider goes for the hidden shooter")
SPOT = (-330, 60)
VISF = {"E1.2": {"visible": True}}


def full(on, ticks=12):
    SK.SEEK1_ON = on
    tt = tactician()
    p = dict(POS, **{"E1.3": SPOT})
    groups = []
    for tick in range(10, 10 + ticks):
        tt.step(scene(tick, p, dict(shoot(tick, "E1.3"), **VISF)), {})
        groups = tt.last_groups
    SK.SEEK1_ON = True
    return groups


g_off = full(False)
near = [x["name"] for x in g_off if x.get("to") and d2(x["to"], SPOT) < 80]
near += [x["name"] for x in g_off for p in x.get("positions") or [] if d2((p["x"], p["z"]), SPOT) < 80]
check("8 switch off (the old engine): no own order goes onto the hidden shooter's spot (units stand under fire)",
      not near, near)
g_on = full(True)
hg = next((x for x in g_on if x["name"].startswith("SEEK1 hunt")), None)
check("9 switch on: one free rider in the final plan moves onto the spot (run), line 1 stays with the engine",
      hg is not None and hg["task"] == "move" and d2(hg["to"], SPOT) < 6 and hg["run"] is True
      and hg["units"][0] in ("A1.5", "A1.6") and not any(x["name"].startswith("SEEK1") for x in g_on
                                                        if set(x["units"]) & {"A1.2", "A1.3", "A1.7"}),
      [(x["name"], x["units"]) for x in g_on])

logs = []
t = tactician(logs=logs)
pos = dict(POS, **{"E1.3": (-120, 70)})   # A1.2 (foot) 92 m away, A1.5 (rider) 109 m
g = run(t, scene(10, pos, dict(shoot(10, "E1.3"), **VISF)))
g = run(t, scene(11, pos, dict(shoot(11, "E1.3"), **VISF)))
check("10 riders first: A1.5 goes although the foot unit A1.2 stands nearer; no attack on the hidden id",
      gof(g, "A1.5")["name"] == "SEEK1 hunt A1.5" and gof(g, "A1.5")["task"] == "move"
      and not str(gof(g, "A1.2")["name"]).startswith("SEEK1") and any("goes onto its spot" in x for x in logs),
      [(x["name"], x["units"], x["task"]) for x in g])
t = tactician()
pos = dict(POS, **{"A1.5": (-900, 0), "A1.6": (900, 0), "E1.3": (-120, 70)})
run(t, scene(10, pos, dict(shoot(10, "E1.3"), **VISF)))
g = run(t, scene(11, pos, dict(shoot(11, "E1.3"), **VISF)))
check("11 no rider within 500 m: the nearest melee foot unit within 150 m goes (never the velites or the general)",
      gof(g, "A1.2")["name"] == "SEEK1 hunt A1.2" and not str(gof(g, "A1.4")["name"]).startswith("SEEK1")
      and not str(gof(g, "A1.1")["name"]).startswith("SEEK1"), [(x["name"], x["units"]) for x in g])
t = tactician()
pos = dict(POS, **{"E1.3": (-120, 70)})
run(t, scene(10, pos, dict(shoot(10, "E1.3"), **VISF)))
run(t, scene(11, pos, dict(shoot(11, "E1.3"), **VISF)))
g = run(t, scene(12, pos, dict(shoot(12, "E1.3", visible=True), **VISF)))
check("12 the shooter becomes visible: the hunter attacks it", gof(g, "A1.5")["task"] == "attack"
      and gof(g, "A1.5")["target"] == "E1.3", gof(g, "A1.5"))
g = run(t, scene(13, pos, dict({"E1.3": {"visible": False, "men": 0}}, **VISF)))
check("13 the shooter is gone (dead): the hunt ends, the rider goes back to the engine",
      not seek(g) and gof(g, "A1.5")["name"] == "others" and not SK.teams(t), [(x["name"], x["units"]) for x in g])
t = tactician("defender")
pos = dict(POS, **{"E1.3": (-120, 70)})
run(t, scene(10, pos, dict(shoot(10, "E1.3"), **VISF)))
g = run(t, scene(11, pos, dict(shoot(11, "E1.3"), **VISF)))
check("14 battle defender: no hunt (SEEK1 is for the attacker only)", not seek(g), [x["name"] for x in seek(g)])

VI.VIS1_ON, SK.SEEK1_ON = SAVE
if fails:
    print("RESULT seek1b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT seek1b: OK (14 checks)")
