"""test_twai_pk90.py - owner decision D1 (19.11.): cavalry charges a pike block only from more than SPG.PIKE_MIN_DEG
(90) off its facing; other spears keep SP1_FRONT_DEG (70) and every other target its old angles (owner C3). Covers
twai_spearguard (no_charge, any_side, guard, no_front, apply), twai_hammercharge (keep, committed) and twai_gangup
(_ok, _pick). Game test 20261119_113034: "HC1: A1.5 keeps the charge on E1.2 (79 / 84 / 71 deg, cone hysteresis)".
Real unit json: Gre_Foot_Companions = pike (long_pike), Gre_Hoplites = spear phalanx (role pike_inf, no pike).
Start: python twai_dev/tests/test_twai_pk90.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_front2 as F2
import twai_gangup as GU
import twai_hammercharge as HC
import twai_pikes as PK
import twai_spearguard as SPG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
PIKE, HOPLITE = "Gre_Foot_Companions", "Gre_Hoplites"
ON = SPG.PIKE_MIN_DEG
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class H1:
    def __init__(self, lv=None):
        self.lv = lv or {}

    def level(self, uid):
        return self.lv.get(uid, 0)

    def score(self, uid):
        return 0

    def note(self, uid):
        return ""


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("AOR_44_Tarantine_Cav", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("GAR_Gre_Armed_Citizens", "inf")}


def real(uid, x, z, typ=None, kind=None, **kw):
    t, k = TYPES.get(uid, (typ, kind or "inf"))
    u = {"id": uid, "side": uid[0], "type": typ or t, "kind": kind or k, "x": float(x), "z": float(z), "bearing": 0.0,
         "men": 100, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def tactician():
    t = T.Tactician(DB, log=None)
    t.logs = []
    t.log = t.logs.append
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


TP = (5.0, 28.0)   # target E1.4, bearing 180 (faces the own army, -z)


def at(deg, r):
    """Rider position deg off E1.4's facing (0, -1), r metres from it."""
    a = math.radians(deg)
    return TP[0] + r * math.sin(a), TP[1] - r * math.cos(a)


def scene(tick, hx, hz, typ=PIKE, extra=()):
    us = [real("A1.1", 0, -120), real("A1.2", -5, 0), real("A1.3", 5, 0), real("A1.5", hx, hz),
          real("E1.2", -5, 28, bearing=180.0), real("E1.4", TP[0], TP[1], typ=typ, bearing=180.0)] + list(extra)
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def flank(t, tick, deg, r, typ=PIKE):
    st = scene(tick, *at(deg, r), typ=typ)
    fwd, lat = t.axes()
    return t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, fwd, lat)


def kept(deg, r, typ=PIKE, first=75.0):
    """A charge on E1.4 that came from the flank cone (first) last tick: what does flank_order say now?"""
    t = tactician()
    t.assign["A1.5"] = ("E1.4", 0)
    HC.attacked(t, "A1.5", "E1.4", first, r + 5.0, 10)
    return flank(t, 11, deg, r, typ=typ)["task"], t


# --- 0. data ----------------------------------------------------------------------------------------------------------
tac0 = tactician()
check("data: Foot Companions are a pike, Hoplites are not; both are spear for SP1 (spear_db)",
      PK.pike(DB, PIKE) and not PK.pike(DB, HOPLITE) and SPG.spear_db(tac0, real("E1.4", 0, 0, typ=PIKE))
      and SPG.spear_db(tac0, real("E1.5", 0, 0, typ=HOPLITE)))

# --- 1. HC1 keep (the game test angles) -------------------------------------------------------------------------------
for deg, r in ((79, 103), (84, 80), (71, 53)):
    task, t = kept(deg, r)
    check("pike at %d deg, %d m: no charge kept (rides round)" % (deg, r), task == "move", task)
check("no 'keeps the charge' log line for the pike", not any("keeps the charge" in x for x in t.logs), t.logs)
check("pike at 100 deg, 80 m: the charge is kept (cone hysteresis)", kept(100, 80)[0] == "attack")
check("non-pike spear (Hoplites) at 79 deg, 103 m: kept as before (cone hysteresis)", kept(79, 103, HOPLITE)[0] == "attack")
SPG.PIKE_MIN_DEG = 0.0
off = [kept(79, 103)[0], kept(71, 53)[0], kept(79, 103, HOPLITE)[0], kept(60, 50)[0]]
SPG.PIKE_MIN_DEG = ON
check("rule off (PIKE_MIN_DEG 0): pike at 79 and 71 deg kept as before, spear front (60) still refused",
      off == ["attack", "attack", "attack", "move"], off)
same = [kept(d, r, HOPLITE)[0] for d, r in ((79, 103), (60, 50), (100, 80))]
SPG.PIKE_MIN_DEG = 0.0
old = [kept(d, r, HOPLITE)[0] for d, r in ((79, 103), (60, 50), (100, 80))]
SPG.PIKE_MIN_DEG = ON
check("Hoplites: rule on and off give the same flank_order results", same == old, (same, old))

# --- 2. any_side, no_charge (exactly 90 is no charge) -----------------------------------------------------------------
pk, hp = real("E1.4", 0, 0, typ=PIKE), real("E1.5", 0, 0, typ=HOPLITE)
check("any_side: pike at 80 deg no, at 95 yes; Hoplites at 80 yes, at 60 no",
      [SPG.any_side(tac0, pk, 80), SPG.any_side(tac0, pk, 95), SPG.any_side(tac0, hp, 80), SPG.any_side(tac0, hp, 60)]
      == [False, True, True, False])
check("no_charge: pike at 90.0 and 90.04 yes, at 90.2 no", SPG.no_charge(tac0, pk, 90.0)
      and SPG.no_charge(tac0, pk, 90.04) and not SPG.no_charge(tac0, pk, 90.2))
SPG.SP1_ON = False
check("SP1 off: any_side lets the pike at 80 deg through (old)", SPG.any_side(tac0, pk, 80))
SPG.SP1_ON = True

# --- 3. executor guard, no_front, apply ------------------------------------------------------------------------------
def gst(pikes, spears=("E1.4",)):
    st = {"tick": 5, "sp1_spears": set(spears)}
    if pikes is not None:
        st["pk90_pikes"] = set(pikes)
    return st


def guard(deg, r, st, typ=PIKE):
    u = real("A1.5", *at(deg, r), kind="cav", type="AOR_44_Tarantine_Cav")
    e = real("E1.4", TP[0], TP[1], typ=typ, bearing=180.0, width=40.0)
    status = {}
    return SPG.guard(u, {}, e, [e], st, {}, status), status


o, s = guard(80, 100, gst(("E1.4",)))
check("guard: pike at 80 deg, 100 m: a ride to its side, not the charge", o is not None and o[0] == "move"
      and "rides to the side" in s.get("A1.5", ""), (o, s))
o2, _s = guard(80, 100, gst(None))
check("guard without the pike ids (siege tick, old state): 80 deg goes out as before", o2 is None, o2)
o3, _s = guard(100, 100, gst(("E1.4",)))
check("guard: pike at 100 deg: the charge goes out", o3 is None, o3)
o4, _s = guard(80, 100, gst((), ("E1.4",)), HOPLITE)
check("guard: Hoplites at 80 deg (spear, no pike id): charge as before", o4 is None, o4)
side = SPG._side_point(real("E1.4", TP[0], TP[1], bearing=180.0, width=40.0), real("A1.5", *at(80, 100)))
u = real("A1.5", side[0] + 3.0, side[1] - 3.0, kind="cav")
e = real("E1.4", TP[0], TP[1], typ=PIKE, bearing=180.0, width=40.0)
o6 = SPG.guard(u, {}, e, [e], gst(("E1.4",)), {}, {})
deep_ang = SPG._angle(SPG._face(e), (o6[1] - e["x"], o6[2] - e["z"])) if o6 else 0.0
check("guard at the side point of a pike: the deeper point behind its front (> 90 deg)", o6 is not None
      and deep_ang > 90.0, (o6, deep_ang))
other = real("E1.2", -60, 28, bearing=180.0)
rider = real("A1.5", *at(80, 60), kind="cav")
check("no_front: a pike at 80 deg is left out while another enemy remains, at 100 deg it stays",
      SPG.no_front(rider, [e, other], gst(("E1.4",))) == [other]
      and e in SPG.no_front(real("A1.5", *at(100, 60), kind="cav"), [e, other], gst(("E1.4",))))
st = scene(3, *at(100, 80))
st["by_id"]["E1.5"] = hp
SPG.apply(tactician(), st, [], [st["by_id"]["E1.4"], hp])
SPG.PIKE_MIN_DEG = 0.0
st2 = scene(3, *at(100, 80))
SPG.apply(tactician(), st2, [], [st2["by_id"]["E1.4"], hp])
SPG.PIKE_MIN_DEG = ON
check("apply: pike ids for the executor (pike yes, Hoplites no; rule off: none)",
      st.get("pk90_pikes") == {"E1.4"} and st2.get("pk90_pikes") == set(), (st.get("pk90_pikes"), st2.get("pk90_pikes")))

t = tactician()   # bound pike (A1.3 28 m off E1.4), flank fallback time over: the tactician's flank cone says attack
t.assign["A1.5"] = ("E1.4", 0)
st = scene(50, *at(80, 100))
fo = t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), 1, *t.axes())
SPG.apply(t, st, [fo], t.foes(st))
status = {}
og = SPG.guard(st["by_id"]["A1.5"], {}, st["by_id"]["E1.4"], t.foes(st), st, fo, status)
check("bound pike at 80 deg after the flank fallback: flank_order no longer attacks (tactics flank_ok hook 19.11.)",
      fo["task"] != "attack" or (og is not None and og[0] == "move"), (fo.get("task"), og, status))

# --- 4. HC1 committed -------------------------------------------------------------------------------------------------
def committed(deg, typ=PIKE):
    t = tactician()
    st = scene(11, *at(deg, 45), typ=typ)
    HC.attacked(t, "A1.5", "E1.4", 120.0, 50.0, 10)
    HC.attacked(t, "A1.5", "E1.4", deg, 45.0, 11)
    return HC.committed(t, st, st["by_id"]["A1.5"], 11)


check("committed: pike at 80 deg, 45 m is no committed charge; at 100 deg it is; Hoplites at 80 deg as before",
      [committed(80), committed(100), committed(80, HOPLITE)] == [False, True, True])

# --- 5. F3 two angles and gangs ---------------------------------------------------------------------------------------
t = tactician()
st = scene(1, *at(80, 100))
c = F2._Ctx(t, st, [], t.foes(st))
ep, rd = st["by_id"]["E1.4"], st["by_id"]["A1.5"]
f = c.front(ep)
vec = lambda deg: (f[0] * math.cos(math.radians(deg)) - f[1] * math.sin(math.radians(deg)),
                   f[0] * math.sin(math.radians(deg)) + f[1] * math.cos(math.radians(deg)))   # f turned deg
check("F3 _ok on a pike: 80 deg no, the side itself (90) no, 135 yes",
      [GU._ok(c, ep, rd, vec(80), []), GU._ok(c, ep, rd, GU._dir(c, ep, rd, "flank"), []), GU._ok(c, ep, rd, vec(135), [])]
      == [False, False, True], [T.angle_between(f, vec(a)) for a in (80, 135)])
pick = GU._pick(c, ep, rd, None, [])
check("F3 _pick on a pike from 80 deg: the rear, not the natural angle or the flank", pick is not None and pick[0] == "rear",
      pick)
st = scene(1, *at(80, 100), typ=HOPLITE)
c = F2._Ctx(t, st, [], t.foes(st))
eh = st["by_id"]["E1.4"]
check("F3 _ok on Hoplites: 80 deg yes (as before), 60 deg no",
      GU._ok(c, eh, rd, vec(80), []) and not GU._ok(c, eh, rd, vec(60), []))
SPG.PIKE_MIN_DEG = 0.0
st = scene(1, *at(80, 100))
c = F2._Ctx(t, st, [], t.foes(st))
check("F3 rule off: the pike at 80 deg is a free angle again (old)", GU._ok(c, st["by_id"]["E1.4"], rd, vec(80), []))
SPG.PIKE_MIN_DEG = ON

print("%d checks, %d failed" % (count[0], len(fails)))
raise SystemExit(len(fails))
