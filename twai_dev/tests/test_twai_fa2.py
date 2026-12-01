"""test_twai_fa2.py - FA2: FA1 also turns holders in groups with a facing (slot holders), but no block member, no
phalanx with phalanx on, no unit in melee, no marching unit (twai_faceline.py, hook in twai_faceflank.apply).
Synthetic states (positions in metres, bearing 0 = facing +z). Start: python twai_dev/tests/test_twai_fa2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_faceflank as FFL
import twai_faceline as FLN
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
FFL.FA1_ON = True
FLN.FA2_ON = True
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"sword": ("3c_Ala_Alani_Swordsmen", "inf"), "horse": ("3c_Ala_Alani_Horsemen", "cav"),
         "lancer": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "pike": ("Gre_Bronze_Shield_Pike", "inf"),
         "axe": ("3c_Ala_Alani_Axemen", "inf")}


def unit(uid, what, x, z, bearing=0.0, moving=False, men=120):
    typ, kind = TYPES[what]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": bearing,
            "men": men, "routing": False, "moving": moving, "visible": True, "ammo": None, "general": False,
            "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


class PH1:
    def __init__(self, belief):
        self.belief = belief


class Tac:
    def __init__(self, block=(), belief=None):
        self.db, self.h1, self.logs, self.block = DB, None, [], set(block)
        if belief is not None:
            self._ph1 = PH1(belief)

    def log(self, text):
        self.logs.append(text)


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}
    st.update(extra or {})
    return st


def run(mk, ticks, groups, tac=None, extra=None, block_at=None):
    """FFL.apply over the ticks; mk(tick) -> units. block_at(tick) -> PKW1 block ids that tick (else tac.block)."""
    tac = tac or Tac()
    out = {}
    for t in ticks:
        ids = block_at(t) if block_at else tac.block
        tac._pkw1 = {"mt": t, "phal": set(ids)}
        st = scene(t, mk(t), extra)
        foes = [u for u in st["units"] if u["side"] == "E"]
        out[t] = dict(FFL.apply(tac, st, groups, foes))
    return out, tac


def faced(res, t, uid="A1.2"):
    f = res[t].get(uid)
    return f[1] if f else None


def line(face=(0, 300), slot=(0, 0), **kw):   # PR1 style slot group with a facing
    g = {"name": "Line 1", "units": ["A1.2"], "task": "move", "shape": "free", "run": False,
         "positions": [{"unit": "A1.2", "x": slot[0], "z": slot[1]}], "to": list(slot), "face": list(face)}
    g.update(kw)
    return [g]


def rear_rider(t, what="sword", moving=False, x=0.0, z=0.0, more=()):   # a rider charges in from behind at 10 m/s
    return [unit("A1.2", what, x, z, moving=moving(t) if callable(moving) else moving),
            unit("E1.3", "horse", 0, -(110 - 10 * t))] + list(more)


# --- A. the face group holder turns
r, tac = run(rear_rider, (1, 2, 3), line())
check("A1 a slot holder of a face group turns to a rider charging its rear", faced(r, 2) == "E1.3", r)
check("A2 the angle points at the rider (about 180 deg)", r[2].get("A1.2") and abs(r[2]["A1.2"][0] - 180.0) < 1, r)
check("A3 log: FA1's line with (FA2) appended", any(s.startswith("FA1: A1.2 turns to face E1.3") and
      s.endswith("(FA2)") and "rear" in s for s in tac.logs), tac.logs)
check("A4 one log line only (hold, no repeat)", len(tac.logs) == 1, tac.logs)
r, tac = run(rear_rider, (1, 2), [{"name": "Hold", "units": ["A1.2"], "task": "halt"}])
check("A5 a plain FA1 holder still turns, without (FA2)", faced(r, 2) == "E1.3" and tac.logs and
      not tac.logs[0].endswith("(FA2)"), tac.logs)
lh = [{"name": "Line 1 LH1 A1.2", "units": ["A1.2"], "task": "move", "shape": "free", "to": [0, 0],
       "face": [0, 300], "run": False}]
r, _ = run(rear_rider, (1, 2), lh)
check("A6 an LH1 return group (to, no positions) on its slot turns too", faced(r, 2) == "E1.3", r)

# --- B. block members and phalanx units keep still
r, tac = run(rear_rider, (1, 2, 3), line(), tac=Tac(block=["A1.2"]))
check("B1 a PKW1/PHX1 block member does not turn", r[2] == {} and r[3] == {} and not tac.logs, (r, tac.logs))
r, _ = run(rear_rider, (1, 2, 3, 4), line(), block_at=lambda t: ["A1.2"] if t >= 3 else [])
check("B2 a turned unit that joins the block drops its turn", faced(r, 2) == "E1.3" and r[3] == {}, r)
mk = lambda t: rear_rider(t, what="pike")   # noqa: E731
r, tac = run(mk, (1, 2, 3), line(), tac=Tac(belief={"A1.2": "on"}))
check("B3 a pike with phalanx on does not turn", r[2] == {} and r[3] == {} and not tac.logs, (r, tac.logs))
r, _ = run(mk, (1, 2), line(), tac=Tac(belief={"A1.2": "off"}))
check("B4 the same pike with phalanx off turns", faced(r, 2) == "E1.3", r)
mk2 = lambda t: rear_rider(t, what="sword")   # noqa: E731
r, _ = run(mk2, (1, 2), line(), tac=Tac(belief={"A1.2": "on"}))
check("B5 a unit without phalanx keys is not held by a stray belief", faced(r, 2) == "E1.3", r)

# --- C. melee, march, slot
mk = lambda t: rear_rider(t, more=[unit("E1.5", "axe", 20, 5)])   # noqa: E731
r, _ = run(mk, (1, 2, 3), line())
check("C1 a unit in melee (enemy foot at 21 m) does not turn", r[2] == {} and r[3] == {}, r)
mk = lambda t: rear_rider(t, moving=True)   # noqa: E731
r, _ = run(mk, (1, 2, 3), line())
check("C2 a marching unit does not start a turn", r[2] == {} and r[3] == {}, r)
r, _ = run(rear_rider, (1, 2, 3), line(slot=(0, 40)))
check("C3 a unit 40 m off its slot does not turn", r[2] == {} and r[3] == {}, r)
mk = lambda t: rear_rider(t, moving=lambda k: k >= 3)   # noqa: E731
r, _ = run(mk, (1, 2, 3, 4), line())
check("C4 a turned unit keeps the turn while it rotates (moving True)", faced(r, 3) == "E1.3" and
      faced(r, 4) == "E1.3", r)

# --- D. groups FA2 leaves out, FA1 rules kept
r, _ = run(rear_rider, (1, 2, 3), line(keep_range_m=80))
check("D1 a face group with keep_range_m stays out", r[2] == {} and r[3] == {}, r)
sw = [{"name": "SW1 hold A1.2", "units": ["A1.2"], "task": "halt", "face": [0, 300]}]
r, _ = run(rear_rider, (1, 2, 3), sw)
check("D2 a halt with a fixed 2-point facing (SW1, H2b hold, wall) stays out", r[2] == {} and r[3] == {}, r)
mk = lambda t: rear_rider(t, more=[unit("A1.6", "sword", 0, -60)])   # noqa: E731
cov = line() + [{"name": "Att", "units": ["A1.6"], "task": "attack", "target": "E1.3"}]
r, _ = run(mk, (1, 2, 3), cov)
check("D3 a rider an own attack already takes is left to that unit", r[2] == {} and r[3] == {}, r)
mk = lambda t: rear_rider(t, more=[unit("E1.7", "lancer", 0, 110 - 10 * t), unit("E1.8", "lancer", 15, 115 - 10 * t)])  # noqa
r, _ = run(mk, (1, 2), line())
check("D4 a stronger front threat keeps the front (FA1 front ratio)", r[2] == {}, r)
r, _ = run(rear_rider, (1, 2), line(), extra={"phase": "deploy"})
check("D5 deployment: no turn", r[2] == {}, r)

# --- E. switch off and executor
FLN.FA2_ON = False
r_off, tac_off = run(rear_rider, (1, 2, 3), line())
FLN.FA2_ON = True
check("E1 FA2 off: the face group holder does not turn (FA1 as before)", all(v == {} for v in r_off.values()) and
      not tac_off.logs, (r_off, tac_off.logs))
plain = [{"name": "Hold", "units": ["A1.2"], "task": "halt"}]
mk = lambda t: rear_rider(t) + [unit("A1.4", "sword", 300, 0)]   # noqa: E731
both = plain + [dict(line()[0], units=["A1.4"], positions=[{"unit": "A1.4", "x": 300, "z": 0}], to=[300, 0])]
r_on, t_on = run(mk, (1, 2, 3), plain)
FLN.FA2_ON = False
r_of, t_of = run(mk, (1, 2, 3), both)
FLN.FA2_ON = True
check("E2 FA2 off: plain FA1 output and log identical to FA2 on without face groups", r_on == r_of and
      t_on.logs == t_of.logs, (r_on, r_of, t_on.logs, t_of.logs))
us = [unit("A1.2", "sword", 0, 0), unit("E1.3", "horse", 0, -90), unit("E1.4", "axe", 0, 150)]
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": line()}, scene(1, us))
o = ex.step(scene(1, us, {"fa1_face": {"A1.2": (180.0, "E1.3")}}))
check("E3 executor: the face group unit on its slot takes the FA1 angle", o["A1.2"][0] == "move" and
      abs(o["A1.2"][4] - 180.0) < 0.1 and "FA1: faces E1.3" in ex.status["A1.2"], (o, ex.status))

print("%d checks, %d failed" % (23, len(fails)))
raise SystemExit(len(fails))
