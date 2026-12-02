"""test_twai_aln1.py - ALN1: no foot unit overextends alone (twai_alone.py).
Scenes from game test 20261130_151845 battle 2 (TWAI defends), synthetic positions in metres (the line faces +z):
- A1.7 (Taurini) FLD7 overlap task t=306-401: marched 180 m ahead of line 1 (at the AP1 anchor slot targets 45-80 m
  ahead, not the real line) into three foot units and routed.
- A1.2 (Chalkaspides) DD1 drift t=672-795: DD1 took the block as a holding line, A1.3/A1.6 drifted 120 m after riders,
  A1.2 130 m into his foot; "the phalanx block (A1.2) leaves the holding line" (a block of one); NR1d held it.
Start: python twai_dev\\tests\\test_twai_aln1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_alone as AL
import twai_exec as X
import twai_noretreat as NR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, SWORD, ARCH = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen", "3c_Aux_Archers"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=30.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}


def tactician(logs, st, roles):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan, t.roles = "hold", 0, {"intent": "x", "posture": "defend"}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def executor(groups):
    """{uid: group name} -> an Executor whose mem holds those groups (home = the group's 'home')."""
    ex = X.Executor()
    for uid, (name, home) in groups.items():
        ex.mem[uid] = {"group": {"name": name, "task": "move"}, "home": home}
    return ex


ROLES = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.4": "line1", "A1.7": "line2"}


def b2(extra=(), his=None):
    us = [unit("A1.4", SWORD, -90, 0), unit("A1.3", PIKE, -30, 0), unit("A1.2", PIKE, 0, 0), unit("A1.6", PIKE, 30, 0),
          unit("A1.7", SWORD, 100, 10)]
    us += his if his is not None else [unit("E1.3", SWORD, 120, 200), unit("E1.4", SWORD, 150, 210),
                                       unit("E1.5", SWORD, 90, 210)]
    return scene(400, us + list(extra))


print("--- 1. A1.7 (Taurini): a lone march 180 m ahead of the real line into his foot is clamped")
GO = ("move", 120.0, 180.0, "walk", 0.0)
logs = []
st = b2()
t = tactician(logs, st, ROLES)
ex = executor({"A1.7": ("FLD7 overlap A1.7", (120.0, 180.0))})
o = AL.apply(t, ex, st, {"A1.7": GO})
check("1a: the move stops %d m ahead of the line front (z 40, walk), not 180 m" % AL.ALN1_AHEAD_M,
      o["A1.7"][0] == "move" and abs(o["A1.7"][2] - 40.0) <= 2.5 and o["A1.7"][3] == "walk", o["A1.7"])
check("1b: logged 'ALN1: A1.7 target 180 m ahead of the line front, local value ...'",
      any(l.startswith("ALN1: A1.7 target 180 m ahead of the line front") for l in logs), logs)
o = AL.apply(t, ex, st, {"A1.7": ("attack", "E1.3", "melee")})
check("1c: a melee attack on E1.3 200 m ahead at a bad local value: the same stop (a move)",
      o["A1.7"][0] == "move" and abs(o["A1.7"][2] - 40.0) <= 2.5, o["A1.7"])
st2 = b2(his=[unit("E1.3", SWORD, 120, 200, men=20)])
o = AL.apply(tactician([], st2, ROLES), ex, st2, {"A1.7": GO})
check("1d: his unit there is weak (20 men, local value over %.1f): no clamp" % AL.ALN1_VALUE, o["A1.7"] == GO, o)
st2 = b2(his=[unit("E1.3", SWORD, 400, 500)])
o = AL.apply(tactician([], st2, ROLES), ex, st2, {"A1.7": GO})
check("1e: no enemy within %d m of the target: no clamp" % AL.ALN1_R_M, o["A1.7"] == GO, o)
near = ("move", 100.0, 35.0, "walk", 0.0)
o = AL.apply(t, ex, st, {"A1.7": near})
check("1f: a target 35 m ahead of the front: untouched", o["A1.7"] == near, o)
ex2 = executor({"A1.7": ("Line 1 right", (120.0, 180.0))})
o = AL.apply(t, ex2, st, {"A1.7": GO})
check("1g: a 'Line 1...' group keeps its own cohesion rules (PKW1/PKW2, LH1, CO1): untouched", o["A1.7"] == GO, o)
st3 = b2(extra=[unit("A1.8", ARCH, 60, 10)])
o = AL.apply(tactician([], st3, dict(ROLES, **{"A1.8": "missile"})), ex, st3,
             {"A1.8": ("attack", "E1.3", "fire"), "A1.7": GO})
check("1h: a missile unit's fire attack is not touched", o["A1.8"] == ("attack", "E1.3", "fire"), o)
AL.ALN1_ON = False
try:
    o = AL.apply(tactician([], st, ROLES), ex, st, {"A1.7": GO})
finally:
    AL.ALN1_ON = True
check("1i: ALN1_ON off: unchanged", o["A1.7"] == GO, o)

print("--- 2. FLD7 overlap depth from the line units' positions, not the AP1 anchor")


def fld7_spot(on, logs):
    keep = AL.ALN1_ON
    AL.ALN1_ON = on
    try:
        us = [unit("A1.%d" % (k + 2), SWORD, -100.0 + 50.0 * k, 0.0, width=40.0) for k in range(5)]
        us += [unit("A1.21", SWORD, 160, -60, width=40.0)]
        us += [unit("E1.%d" % (k + 2), SWORD, -100.0 + 50.0 * k, 400.0, width=40.0) for k in range(6)]
        s = scene(300, us)
        roles = {u["id"]: "line1" for u in us if u["side"] == "A"}
        roles["A1.21"] = "line2"
        tt = tactician(logs, s, roles)
        tt.plan["posture"] = "attack"
        tt.anchor, tt.face = (0.0, 70.0), (0.0, 370.0)   # the AP1 anchor 70 m ahead of the real line
        tt.step(s)
        g = next((g for g in tt.last_groups if g["name"] == "FLD7 overlap A1.21"), None)
        return g, tt
    finally:
        AL.ALN1_ON = keep


g_off, _t = fld7_spot(False, [])
lg = []
g_on, _t = fld7_spot(True, lg)
z_off = g_off["positions"][0]["z"] if g_off else None
z_on = g_on["positions"][0]["z"] if g_on else None
check("2a: switch off: the overlap spot lies at the slot targets (about 70 m ahead, z %s)" % z_off,
      z_off is not None and z_off >= 50.0, z_off)
check("2b: ALN1 on: the overlap spot lies at the real line depth (z %s, within 10 m of 0)" % z_on,
      z_on is not None and abs(z_on) <= 10.0, (z_on, [l for l in lg if l.startswith(("FLD7", "ALN1"))]))
check("2c: logged 'ALN1: FLD7 overlap at the real line depth'",
      any(l.startswith("ALN1: FLD7 overlap at the real line depth") for l in lg), lg)

print("--- 3. DD1: the block only as a whole, with a %d m leash" % AL.ALN1_LEASH_M)
logs = []
st = b2(his=[unit("E1.8", SWORD, 0, 600)])
t = tactician(logs, st, ROLES)
_dd1b = __import__("twai_detail").DD1B_ON   # DD1b (02.12.) keeps every block member out of the hold: 3a checks
__import__("twai_detail").DD1B_ON = False   # ALN1's own whole-block join with DD1b off
s = {"split": ["A1.7", "A1.2"]}
AL.dd1_whole(t, st, s, [], set())
__import__("twai_detail").DD1B_ON = _dd1b
check("3a: A1.2 alone in the holding line, A1.3 and A1.6 free: the whole block joins, logged",
      set(s["split"]) == {"A1.7", "A1.2", "A1.3", "A1.6"}
      and any(l.startswith("ALN1: DD1 holding line takes the whole phalanx block") for l in logs), (s, logs))
s = {"split": ["A1.7", "A1.2", "A1.3"]}
AL.dd1_whole(t, st, s, [], {"A1.6"})
check("3b: A1.6 busy elsewhere: the block leaves the holding line as a whole (no block of one), logged",
      s["split"] == ["A1.7"] and any(l.startswith("ALN1: the phalanx block leaves the DD1 holding line") for l in logs),
      (s, logs))
s = {"split": ["A1.7"]}
AL.dd1_whole(t, st, s, [], set())
check("3c: no block member in the holding line: unchanged", s["split"] == ["A1.7"], s)
check("3d: holding line with block members engages within %d m, without them DD_HOLD_ENGAGE (50 m)" % AL.ALN1_LEASH_M,
      AL.dd1_engage(t, st, ["A1.2", "A1.7"], 50.0) == AL.ALN1_LEASH_M and AL.dd1_engage(t, st, ["A1.7"], 50.0) == 50.0)
st = b2(his=[unit("E1.9", "Gal_Medium_Cav", 0, 200)])
st["by_id"]["A1.3"].update(x=-30.0, z=150.0)
t = tactician(logs, st, ROLES)
ex = executor({"A1.3": ("DD1 hold", (-30.0, 100.0))})
o = AL.apply(t, ex, st, {"A1.3": ("attack", "E1.9", "melee")})
check("3e: A1.3 (block member) 50 m from its DD1 slot chasing a rider: walks back to the slot (no drift)",
      o["A1.3"][0] == "move" and (o["A1.3"][1], o["A1.3"][2]) == (-30.0, 100.0)
      and any(l.startswith("ALN1: A1.3 (block member in the DD1 hold) 50 m from its slot") for l in logs), (o, logs))

print("--- 4. a lone block member in contact is freed from the NR1d hold and walks back to the block")
AL.ALN1_STAY_ON = False   # section 4 pins the old rule 4 release; the ALN1 fix 02.12. (stay unless NR1 lets it go)
                          # is tested in test_twai_aln1stay.py
logs = []
his = [unit("E1.3", SWORD, 0, 145), unit("E1.4", SWORD, 20, 140)]
st = b2(his=his)
st["by_id"]["A1.2"].update(z=130.0)
t = tactician(logs, st, ROLES)
ex = executor({"A1.2": ("DD1 hold", (0.0, 130.0))})
o = AL.apply(t, ex, st, {"A1.2": ("attack", "E1.3", "melee")})
check("4a: A1.2 130 m ahead of A1.3/A1.6 in contact with two foot units: a run back beside the nearest member",
      o["A1.2"][0] == "move" and o["A1.2"][3] == "run" and o["A1.2"][2] < 40.0, o)
check("4b: logged 'ALN1: A1.2 alone in contact ... NR1d hold released'",
      any(l.startswith("ALN1: A1.2 alone in contact with E1.3, E1.4") and "NR1d hold released" in l for l in logs), logs)
t._nr = {"pair": {}, "said": set(), "ph": {"A1.2": st["tick"] - 1}}
g = NR.gate(t, ex, st, o)
check("4c: NR1 gate lets it go (nr_free), no NR1d keep", g["A1.2"] == o["A1.2"] and "A1.2" in AL.nr_free(t, st, st["tick"]),
      g)
st2 = b2(his=[unit("E1.3", SWORD, 0, 145, men=15)])
st2["by_id"]["A1.2"].update(z=130.0)
o2 = AL.apply(tactician([], st2, ROLES), ex, st2, {"A1.2": ("attack", "E1.3", "melee")})
check("4d: his unit there is weak (value over %.1f): it fights on (no release)" % AL.ALN1_VALUE,
      o2["A1.2"] == ("attack", "E1.3", "melee"), o2)
st3 = b2(his=[unit("E1.3", SWORD, 0, 18)])
o3 = AL.apply(tactician([], st3, ROLES), executor({}), st3, {"A1.2": ("attack", "E1.3", "melee")})
check("4e: in contact beside its block mates: no release (NR1d as before)", o3["A1.2"] == ("attack", "E1.3", "melee")
      and not AL.nr_free(t, st3, st3["tick"] + 1), o3)

AL.ALN1_STAY_ON = True
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
