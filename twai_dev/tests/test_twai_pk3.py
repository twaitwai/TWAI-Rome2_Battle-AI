"""test_twai_pk3.py - PK1 SIDE exit (fix 19.11., twai_pikepin.side_exit, hook in twai_pikes._one): the pikes turn back
to the SIDE attacker for PK1_SIDE_BACK_S, it runs back (BACK) and holds again; the only exception is near break (a
flanker in their side or rear does not keep it in); switches off. Synthetic states (positions in metres, bearing 0 = facing +z, the pike E1.2 at (0, 100)),
unit types from the real twai_units.json. Start: python twai_dev/tests/test_twai_pk3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_pikepin as PP
import twai_pikes as PK
import twai_tactics as T

PK.PK1_ON = PP.PK2_ON = PP.PK1_SIDE_EXIT_ON = True   # the test pins the switches on (restored per case)
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.4": ("Rom_Hastati", "inf"), "A1.5": ("Rom_Equites", "cav"),
         "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf")}
POS = {"A1.1": (0, -150, 0), "A1.2": (0, 53, 0), "A1.4": (-300, -20, 0), "A1.5": (-250, -60, 0),
       "E1.1": (0, 450, 180), "E1.2": (0, 100, 180)}
IDS = ["A1.1", "A1.2", "E1.1", "E1.2"]
HOLD_C = T.CONTACT + PP.PK2_OFF_M   # holder centre distance with PK2 on (47 m)
IN = (0, 75, 0)                     # A1.2 in melee with the pikes (25 m centre distance)
TURNED, FACING = (0, 100, 90), (0, 100, 180)   # the pikes face +x (A1.2 90 deg off) or A1.2 (0 deg off)


def unit(uid, x, z, b, routing=False):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": b,
            "men": 150, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, ids, **mv):
    us = [unit(u, *mv.get(u.replace(".", "_"), POS[u]), routing=u in mv.get("routing", ())) for u in ids]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -60.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.4": "line2", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    return t


ATT = [{"name": "Line 1 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.2", "run": True}]
CAV = {"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True}


def tick(t, k, ids=IDS, groups=ATT, **mv):
    st = scene(k, ids, **mv)
    t.tick = st["tick"]
    t.observe(st)
    gs = copy.deepcopy(groups)
    PK.apply(t, st, gs, t.foes(st))
    return {u: g for g in gs for u in g["units"]}, st


def state(t):
    return (t.__dict__.get("_pk1") or {}).get("P", {}).get("E1.2") or {}


def to_side(t):
    """HOLD at tick 1, SIDE at tick 2 (the pikes turn), melee in their side at ticks 3 to 5."""
    tick(t, 1, A1_2=(0, 100 - HOLD_C, 0))
    tick(t, 2, A1_2=(0, 100 - HOLD_C, 0), E1_2=TURNED)
    for k in (3, 4, 5):
        tick(t, k, A1_2=IN, E1_2=TURNED)


class H1:
    def __init__(self, sc):
        self.sc = sc

    def score(self, uid):
        return self.sc.get(uid)


check("constants: exit switch on, 2 s back in front, near break 70 (twai_breakuse band)",
      PP.PK1_SIDE_EXIT_ON and PP.PK1_SIDE_BACK_S == 2 and PP.PK1_SIDE_STAY_AT == 70, PP.PK1_SIDE_BACK_S)

# --- 1. the walk with PK2 on: HOLD -> SIDE -> faced 2 s -> BACK -> HOLD, the flanker search runs again
L = []
t = tactician(L)
tick(t, 1, A1_2=(0, 100 - HOLD_C, 0))
s1 = state(t).get("st")
gof, st = tick(t, 2, A1_2=(0, 100 - HOLD_C, 0), E1_2=TURNED)
check("HOLD, then the pikes turn away: SIDE with an attack", s1 == "HOLD" and state(t)["st"] == "SIDE"
      and gof["A1.2"]["task"] == "attack", (s1, state(t), gof["A1.2"]))
seen, fl = [], []
for k in (3, 4, 5):
    gof, st = tick(t, k, ids=IDS + ["A1.5"], groups=ATT + [CAV], A1_2=IN, E1_2=TURNED)
    seen.append((state(t)["st"], gof["A1.2"]["task"]))
    fl.append(state(t).get("f"))
check("melee in their side (turned away): SIDE attack every tick, not in pk1_free",
      all(x == ("SIDE", "attack") for x in seen) and "A1.2" not in t.pk1_free, seen)
check("in SIDE no flanker is searched (a free rider attacks E1.2, s[f] stays None)", fl == [None] * 3, fl)
seen = []
for k in (6, 7):
    gof, st = tick(t, k, ids=IDS + ["A1.5"], groups=ATT + [CAV], A1_2=IN, E1_2=FACING)
    seen.append((state(t)["st"], gof["A1.2"]["task"]))
check("the pikes face A1.2 again: 2 ticks still SIDE (no flicker)", seen == [("SIDE", "attack")] * 2, seen)
gof, st = tick(t, 8, ids=IDS + ["A1.5"], groups=ATT + [CAV], A1_2=IN, E1_2=FACING)
g = gof["A1.2"]
to = g.get("to") or [0, 0]
check("third tick in their front: BACK, runs to the 47 m hold spot, pk1_free (NR1 lets go, PH1 drops the phalanx)",
      state(t)["st"] == "BACK" and g["task"] == "move" and g.get("run") and "A1.2" in t.pk1_free
      and abs(to[1] - (100 - HOLD_C)) < 1 and abs(to[0]) < 1, (state(t), g))
check("BACK logged once with the reason", sum(1 for x in L if "A1.2 on the pikes E1.2: BACK (they face it again" in x)
      == 1, [x for x in L if "BACK" in x])
gof, st = tick(t, 9, ids=IDS + ["A1.5"], groups=ATT + [CAV], A1_2=IN, E1_2=FACING)
check("next tick still close: stays BACK (runs), the flanker search runs again (s[f] = A1.5)",
      state(t)["st"] == "BACK" and gof["A1.2"]["task"] == "move" and state(t).get("f") == "A1.5", state(t))
gof, st = tick(t, 10, ids=IDS + ["A1.5"], groups=ATT + [CAV], A1_2=(0, 100 - HOLD_C, 0), E1_2=FACING)
check("gap restored: HOLD again (PK2 pins), a move, never an attack on the front",
      state(t)["st"] == "HOLD" and gof["A1.2"]["task"] == "move"
      and any(x.startswith("PK2: A1.2 holds in front of the pikes E1.2 again") for x in L)
      and not any(": PIN" in x for x in L), state(t))

# --- 2. flicker and a stale timer
L = []
t = tactician(L)
to_side(t)
seen = []
for k, b in zip(range(6, 12), (FACING, TURNED, FACING, FACING, TURNED, FACING)):
    tick(t, k, A1_2=IN, E1_2=b)
    seen.append(state(t)["st"])
check("pikes swing back and forth (never 3 ticks in their front): SIDE all the time", seen == ["SIDE"] * 6, seen)
for k in (12, 13):
    tick(t, k, A1_2=IN, E1_2=FACING)
s_back = state(t)["st"]
tick(t, 14, A1_2=IN, E1_2=TURNED)   # turned again in BACK: SIDE at once (PK2 step)
s_side = state(t)["st"]
tick(t, 15, A1_2=IN, E1_2=FACING)
s_new = state(t)["st"]
check("second SIDE episode: the old front clock is gone, the next exit needs the full 2 s again",
      (s_back, s_side, s_new) == ("BACK", "SIDE", "SIDE"), (s_back, s_side, s_new))

# --- 3. exceptions: near break, a flanker in their side or rear
L = []
t = tactician(L)
to_side(t)
t.h1 = H1({"E1.2": 80})
seen = []
for k in (6, 7, 8, 9):
    gof, st = tick(t, k, A1_2=IN, E1_2=FACING)
    seen.append((state(t)["st"], gof["A1.2"]["task"]))
check("pikes near break (H1 80): A1.2 stays in (SIDE attack) although they face it", seen == [("SIDE", "attack")] * 4,
      seen)
check("stay-in logged once per SIDE entry with the reason", sum(1 for x in L if "stays in on the pikes E1.2" in x
                                                                    and "near break (H1 80)" in x) == 1, L[-4:])
t.h1 = H1({"E1.2": 50})
tick(t, 10, A1_2=IN, E1_2=FACING)
check("break score falls to 50: BACK at once (the 2 s in front already passed)", state(t)["st"] == "BACK", state(t))
L = []
t = tactician(L)
to_side(t)
seen = []
for k in (6, 7, 8):
    gof, st = tick(t, k, ids=IDS + ["A1.4"], A1_2=IN, E1_2=FACING, A1_4=(30, 100, 270))
    seen.append((state(t)["st"], gof["A1.2"]["task"]))
check("A1.4 in melee in their side (90 deg) does NOT keep A1.2 in (PK2: the flanker works): BACK on the third tick",
      seen == [("SIDE", "attack"), ("SIDE", "attack"), ("BACK", "move")] and not any("stays in" in x for x in L), seen)
L = []
t = tactician(L)
to_side(t)
for k in (6, 7, 8):
    tick(t, k, ids=IDS + ["A1.4"], A1_2=IN, E1_2=FACING, A1_4=(0, 130, 180))
check("A1.4 in their rear (180 deg) does not keep A1.2 in either: BACK", state(t)["st"] == "BACK"
      and not any("stays in" in x for x in L), state(t))
L = []
t = tactician(L)
to_side(t)
tick(t, 6, A1_2=IN, E1_2=FACING, routing=("E1.2",))
check("the pikes rout: released as before (no state, log)", not state(t)
      and any("the pikes E1.2 rout or are gone: A1.2 released" in x for x in L), L[-3:])

# --- 4. PK2 off: SIDE -> BACK -> HOLD (the flanker is gone), no PIN from the melee clocks
PP.PK2_ON = False
L = []
t = tactician(L)
tick(t, 1, A1_2=(0, 100 - T.CONTACT - PK.PK1_OFF_M, 0))
tick(t, 2, A1_2=(0, 100 - T.CONTACT - PK.PK1_OFF_M, 0), E1_2=TURNED)
for k in (3, 4, 5):
    tick(t, k, A1_2=IN, E1_2=TURNED)
seen = []
for k in (6, 7, 8, 9, 10):
    gof, st = tick(t, k, A1_2=IN, E1_2=FACING)
    seen.append((state(t)["st"], gof["A1.2"]["task"]))
check("PK2 off: SIDE, faced 2 s, BACK, then HOLD (no flanker) with a move, no PIN at once",
      seen == [("SIDE", "attack"), ("SIDE", "attack"), ("BACK", "move"), ("HOLD", "move"), ("HOLD", "move")]
      and not any(": PIN" in x for x in L), seen)
check("PK2 off: HOLD after BACK runs (gives ground, pk1_free)", "A1.2" in t.pk1_free, t.pk1_free)
PP.PK2_ON = True

# --- 5. switches off
PP.PK1_SIDE_EXIT_ON = False
L = []
t = tactician(L)
to_side(t)
seen = []
for k in range(6, 12):
    gof, st = tick(t, k, A1_2=IN, E1_2=FACING)
    seen.append((state(t)["st"], gof["A1.2"]["task"]))
check("exit switch off: SIDE stays an attack as before (6 ticks in their front)", seen == [("SIDE", "attack")] * 6,
      seen)
PP.PK1_SIDE_EXIT_ON = True
PK.PK1_ON = False
L = []
t = tactician(L)
to_side(t)
gof, st = tick(t, 6, A1_2=IN, E1_2=FACING)
check("PK1 off: no PK1 state, the order is untouched", not state(t) and gof["A1.2"] == ATT[0] and not t.pk1_free,
      gof["A1.2"])
PK.PK1_ON = True

# --- 6. never raises
L = []
t = tactician(L)
to_side(t)
t.h1 = H1(None)   # score() raises (None.get)
gof, st = tick(t, 6, A1_2=IN, E1_2=FACING)
for k in (7, 8):
    gof, st = tick(t, k, A1_2=IN, E1_2=FACING)
check("a broken H1 never raises: counts as no score, BACK", state(t)["st"] == "BACK"
      and not any("apply failed" in x for x in L), L[-3:])

if fails:
    print("RESULT pk3: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT pk3: OK (0 errors)")
