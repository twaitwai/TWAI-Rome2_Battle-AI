"""test_twai_bf1front.py - BF1 fix 01.12.2026 (twai_bindfirst.BF1_OWN_FOE_ON, game test 20261201_220837): the own pike
A1.2 stood in the line block A1.6, A1.2, A1.3; BA2 set A1.2 on E1.3 and A1.3 on E1.2 (each the enemy in front of its
slot). BF1 took A1.2 as the binder of E1.2 (A1.3's foe) because A1.2 was the first own unit within contact range of
E1.2's front, and E1.3 in front of A1.2 was left free. Owner: "the pike takes its own enemy".
Part A drives Tactician.step on a static copy of the block (switch on), part B the same with the switch off (the old
pick), part C checks single rules on built groups. Types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_bf1front.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): A5 scene measured on cost (extra line 1 unit walks round E1.2)
import copy
import os
import sys

import twai_bindfirst as BF
import twai_pikes as PK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
TY = {"A1.1": "Rom_General", "A1.2": "Gre_Bronze_Shield_Pike", "A1.3": "Gre_Hoplites", "A1.6": "Gre_Hoplites",
      "A1.7": "Rom_Legionaries", "A1.8": "Rom_Legionaries", "E1.2": "AOR_10_Greek_Colonist_Levies",
      "E1.3": "Rom_Legionaries", "E1.5": "Rom_Legionaries"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "reserve", "A1.8": "line1"}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, men=120):
    typ = TY[uid]
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
            "ability": None}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, us, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "attack", "min_reserve": 1}
    t.roles = dict(roles or ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in us}
    t.notes, t.tick = {}, 1
    return t


def block():
    """The game block (22:15:33, WS1 slots 28 m apart): A1.6, A1.2 (pikes), A1.3 side by side, E1.3 27 m in front of
    A1.2, the spears E1.2 24 m in front of A1.3 and 33 m from A1.2 (inside contact range, in E1.2's front sector).
    A1.8 a line 1 unit further right with E1.2 its nearest enemy (the extra BF1 candidate), A1.7 the reserve."""
    return [unit("A1.1", 0, -90, 70), unit("A1.6", -28, 0), unit("A1.2", 0, 0, 192), unit("A1.3", 28, 0, 150),
            unit("A1.7", 30, -45, 160), unit("A1.8", 60, -30, 150),
            unit("E1.5", -30, 30), unit("E1.3", 0, 27), unit("E1.2", 22, 24)]


def run(on, ticks=30):
    BF.BF1_OWN_FOE_ON = on
    us, logs, rows = block(), [], []
    t = tactician(logs, us)
    try:
        for k in range(1, ticks + 1):
            t.step(scene(k, us))
            rows.append({"g": {u: dict(g) for g in t.last_groups for u in g["units"]},
                         "tasks": copy.deepcopy((getattr(t, "board", None) or {}).get("tasks") or [])})
    finally:
        BF.BF1_OWN_FOE_ON = True
    return t, rows, logs


def binders(rows, eid="E1.2"):
    return {k.get("binder") for r in rows for k in r["tasks"] if k.get("by") == "BF1" and k.get("enemy") == eid}


def frontal(g, eid="E1.2"):
    return g.get("task") == "attack" and g.get("target") == eid and not g.get("attack_from")


# ---------------------------------------------------------------- A: block scene, switch on
print("--- A. block A1.6, A1.2, A1.3 against E1.5, E1.3, E1.2 (Tactician.step), BF1_OWN_FOE_ON on")
check("A0: the constant is on by default", BF.BF1_OWN_FOE_ON is True and BF.BF1_ON is True)
t, rows, logs = run(True)
bf = [s for s in logs if s.startswith("BF1:")]
check("A1: BF1 binds E1.2 with A1.3, the unit that fights it", any("BF1: line1 A1.3 binds E1.2" in s for s in bf), bf)
check("A2: BF1 never names A1.2 as binder of E1.2 (log and CMD6 board)",
      not any(" A1.2 binds E1.2" in s or " A1.2 pins " in s for s in bf) and "A1.2" not in binders(rows),
      (bf, binders(rows)))
a12 = {(r["g"].get("A1.2") or {}).get("target") for r in rows[5:]}
check("A3: A1.2 keeps E1.3, the enemy in front of its slot, in every tick", a12 == {"E1.3"}, a12)
two = [k for k, r in enumerate(rows) if [u for u in ("A1.2", "A1.6", "A1.7", "A1.8")
                                         if frontal(r["g"].get(u) or {})]]
check("A4: nobody else is sent frontally at E1.2 while A1.3 fights it", not two, two[:5])
check("A5: the extra line 1 unit A1.8 walks round E1.2 (BF1 flank, attack_from)",
      any((r["g"].get("A1.8") or {}).get("name") == "BF1 flank A1.8"
          and (r["g"].get("A1.8") or {}).get("attack_from") for r in rows), rows[-1]["g"].get("A1.8"))
ba2 = (t.__dict__.get("_ba2") or {}).get("map") or {}
check("A6: scene check: BA2 sets A1.2 on E1.3", ba2.get("A1.2") == "E1.3", ba2)

# ---------------------------------------------------------------- B: same scene, switch off
print("--- B. same scene, BF1_OWN_FOE_ON off (old behaviour)")
t0, rows0, logs0 = run(False)
bf0 = [s for s in logs0 if s.startswith("BF1:")]
check("B1: switch off: BF1 takes A1.2 (first unit within contact range of E1.2's front) as binder of E1.2",
      any("BF1: line1 A1.2 binds E1.2" in s for s in bf0) and "A1.2" in binders(rows0), (bf0, binders(rows0)))
check("B2: switch off: A1.3 is never BF1's binder of E1.2", not any("A1.3 binds E1.2" in s for s in bf0), bf0)


# ---------------------------------------------------------------- C: single rules on built groups
def tick(t, st, groups, idle=()):
    t.tick = st["tick"]
    t.observe(st)
    for uid in idle:   # observe() has no motion history here: the unit has stood 25 s
        t.idle_since[uid] = st["tick"] - 25
    gs = copy.deepcopy(groups)
    foes = t.foes(st)
    PK.apply(t, st, gs, foes)
    BF.apply(t, st, gs, foes)
    return {u: g for g in gs for u in g["units"]}


def att(uid, tgt, name=None):
    return {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True}


def ctx_of(t, st, groups):
    us = st["units"]
    return {"PK": PK, "by": st["by_id"], "gof": {u: g for g in groups for u in g["units"]},
            "foes": [u for u in us if u["side"] == "E"], "own": [u for u in us if u["side"] == "A"]}


print("--- C. single rules")
us = [u for u in block() if u["id"] in ("A1.1", "A1.2", "A1.3", "E1.2", "E1.3")]
st = scene(5, us)
tt = tactician([], us)
by = st["by_id"]
cx = ctx_of(tt, st, [])
check("C1: own foe by contact: A1.2 touches E1.3 nearer than E1.2 and stands in its front -> E1.3; A1.3 -> none",
      BF._other_foe(tt, by["A1.2"], by["E1.2"], cx, 5) == "E1.3" and BF._other_foe(tt, by["A1.3"], by["E1.2"], cx, 5)
      is None, (BF._other_foe(tt, by["A1.2"], by["E1.2"], cx, 5), BF._other_foe(tt, by["A1.3"], by["E1.2"], cx, 5)))
far = [unit("A1.2", 0, -40, 192), unit("A1.3", 28, 0, 150), unit("E1.2", 22, 24), unit("E1.3", 0, 27)]
sf = scene(5, far)
cg = ctx_of(tt, sf, [att("A1.2", "E1.3")])
cb = ctx_of(tt, sf, [att("A1.2", "E1.2")])
check("C2: own foe by group: A1.2 (no contact) attacks E1.3 in front of it -> E1.3; attacking E1.2 itself -> none",
      BF._other_foe(tt, sf["by_id"]["A1.2"], sf["by_id"]["E1.2"], cg, 5) == "E1.3"
      and BF._other_foe(tt, sf["by_id"]["A1.2"], sf["by_id"]["E1.2"], cb, 5) is None)
tt.__dict__["_ba2"] = {"tick": 5, "map": {"A1.2": "E1.3"}, "said": {}, "key": None}
check("C3: own foe by BA2: the slot target of this tick counts, an old one (BA2_HELD_S) does not",
      BF._other_foe(tt, sf["by_id"]["A1.2"], sf["by_id"]["E1.2"], cb, 5) == "E1.3"
      and BF._other_foe(tt, sf["by_id"]["A1.2"], sf["by_id"]["E1.2"], cb, 5 + 10) is None)
tt.__dict__.pop("_ba2", None)
BF.BF1_OWN_FOE_ON = False
off = BF._other_foe(tt, by["A1.2"], by["E1.2"], cx, 5)
BF.BF1_OWN_FOE_ON = True
check("C4: switch off: no own foe check (None)", off is None, off)

# C5/C6: the bare BF1 pass on the block (A1.2 listed before A1.3, A1.8 the extra frontal attacker)
grp = [{"name": "Line 1 pike wall A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.3", "run": True},
       att("A1.3", "E1.2"), {"name": "Line 1", "units": ["A1.6"], "task": "halt"}, att("A1.8", "E1.2")]
res = {}
for on in (True, False):
    BF.BF1_OWN_FOE_ON = on
    us = block()
    tt = tactician([], us)
    gf = tick(tt, scene(5, copy.deepcopy(us)), grp)
    res[on] = ((tt.__dict__.get("_bf1") or {}).get("cases", {}).get("E1.2") or {}).get("b"), gf
BF.BF1_OWN_FOE_ON = True
check("C5: BF1 pass: binder of E1.2 is A1.3, A1.2 keeps its group on E1.3, A1.8 walks round",
      res[True][0] == "A1.3" and res[True][1]["A1.2"].get("target") == "E1.3"
      and res[True][1]["A1.8"].get("attack_from") == "flank", (res[True][0], res[True][1].get("A1.8")))
check("C6: switch off: the old pick A1.2 by list order", res[False][0] == "A1.2", res[False][0])

# C7: a running case whose binder fights its own foe lets it go: the unit that fights E takes over
us = block()
tt = tactician([], us)
tick(tt, scene(5, copy.deepcopy(us)), grp)
tt.__dict__["_bf1"]["cases"]["E1.2"]["b"] = "A1.2"   # the state of 22:15:35 (A1.2 binds E1.2)
for k in (6, 7):
    tick(tt, scene(k, copy.deepcopy(us)), grp)
b7 = ((tt.__dict__.get("_bf1") or {}).get("cases", {}).get("E1.2") or {}).get("b")
check("C7: a binder with its own front foe is dropped (no repeat of 22:16:29 to 22:16:42), A1.3 binds next tick", b7 == "A1.3", b7)

# C8/C9: a bound front: Claude's directive sends A1.3 at E1.2 (40 m, not in contact), the idle line 1 unit A1.8 stands in
# E1.2's front: no second frontal binder (switch on); switch off: A1.8 binds E1.2 as a second frontal attacker
us = [unit("A1.1", 0, -90, 70), unit("A1.3", 28, -16, 150), unit("A1.8", 60, -30, 150), unit("E1.2", 22, 24)]
grp8 = [att("A1.3", "E1.2", "Claude: attack E1.2"), {"name": "Line 1", "units": ["A1.8"], "task": "halt"}]
res = {}
for on in (True, False):
    BF.BF1_OWN_FOE_ON = on
    tt = tactician([], us)
    gf = tick(tt, scene(5, copy.deepcopy(us)), grp8, ("A1.8",))   # A1.8 idle in front of E1.2
    res[on] = gf.get("A1.8") or {}, gf.get("A1.3") or {}
BF.BF1_OWN_FOE_ON = True
check("C8: bound front (A1.3 attacks it): BF1 sends no second binder, A1.8 keeps its group, A1.3 keeps Claude's order",
      not str(res[True][0].get("name") or "").startswith("BF1") and res[True][1].get("name") == "Claude: attack E1.2",
      res[True])
check("C9: switch off: the old second frontal binder A1.8", res[False][0].get("name") == "BF1 bind A1.8", res[False][0])

# C10/C11: a truly free spear front still gets its binder
us = [unit("A1.1", 0, -90, 70), unit("A1.3", 28, -16, 150), unit("A1.8", 60, -30, 150), unit("E1.2", 22, 24)]
tt = tactician([], us)
gf = tick(tt, scene(5, copy.deepcopy(us)), [{"name": "Line 1", "units": ["A1.3", "A1.8"], "task": "halt"}], ("A1.8",))
check("C10: free spears E1.2, an idle line 1 unit in front: BF1 still binds them (one binder, one walks round)",
      sum(1 for u in ("A1.3", "A1.8") if str((gf.get(u) or {}).get("name") or "").startswith("BF1 bind")) == 1, gf)
us = [unit("A1.1", 0, -90, 70), unit("A1.3", 10, 20), unit("A1.8", -30, 25), unit("E1.3", 0, 110)]
TY["E1.3"], keep = "AOR_10_Greek_Colonist_Levies", TY["E1.3"]
us[-1] = unit("E1.3", 0, 110)
tt = tactician([], us, {"A1.1": "general", "A1.3": "line1", "A1.8": "line1"})
gf = tick(tt, scene(5, copy.deepcopy(us)), [att("A1.3", "E1.3"), att("A1.8", "E1.3")])
TY["E1.3"] = keep
fr = [u for u in ("A1.3", "A1.8") if frontal(gf.get(u) or {}, "E1.3")]
check("C11: two units sent at free spears: exactly one keeps the front (BF1 one front rule unchanged)", len(fr) == 1, gf)

print("\n%d checks, %d failed" % (N[0], len(fails)))
if fails:
    print("RESULT bf1front: %d FAILED: %s" % (len(fails), "; ".join(fails)))
sys.exit(len(fails))
