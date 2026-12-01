"""test_twai_fc2.py - FC2: a small encircled remnant stands back to back (twai_backtoback.py, owner 24.11., game test
20261124_155201 battle 4: the pike A1.2 and the hoplite A1.3 were encircled and both looked one way).
Trigger and non trigger cases, full Tactician.step scenes (PKW1, PHX1, LH1, PR1 and CMD6b run before and after FC2),
executor facing, melee unit kept, ring of 3, hysteresis, dead band, gates. Synthetic scenes in metres (x east, z north),
types from twai_units.json (Gre_Bronze_Shield_Pike a pike, AOR_9_lucanian_hoplites a hoplite).
Start: python twai_dev\\tests\\test_twai_fc2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os

import twai_backtoback as BB
import twai_exec as X
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
PIKE, HOP, SWORD, SPEAR, GEN, CAV, ARCH = ("Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen",
                                           "Car_Libyan_Spears", "Rom_General", "Car_Cav", "3c_Aux_Archers")


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, st, phase="engage", roles=None):
    t = T.Tactician(DB, log=logs.append)
    own = [u["id"] for u in st["units"] if u["side"] == "A"]
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": "defend"}
    t.roles = dict(roles or {uid: "line1" for uid in own})
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def bear(v):
    return math.degrees(math.atan2(v[0], v[1])) % 360.0


def adiff(a, b):
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def fdir(g):
    return bear((g["face"][0] - g["to"][0], g["face"][1] - g["to"][1]))


def fc2(groups):
    return {g["units"][0]: g for g in groups if g["name"].startswith("FC2 ")}


def two(tick=100, sw=(-80, -90)):
    """The battle 4 end: pike A1.2 and hoplite A1.3 side by side, E1.3 and E1.6 north-east, E1.5 south-west."""
    return scene(tick, [unit("A1.2", PIKE, 0, 0, 190), unit("A1.3", HOP, 30, 0, 150),
                        unit("E1.3", SWORD, 90, 90), unit("E1.6", SPEAR, 120, 60), unit("E1.5", SWORD, sw[0], sw[1])])


def run(st, phase="engage", logs=None, t=None):
    logs = [] if logs is None else logs
    t = t or tactician(logs, st, phase)
    t.tick = st["tick"]
    plan, abil = t.step(st)
    return t, logs, t.last_groups, abil


print("--- 1. trigger")
lg = []
st = two()
check("1a: 2 foot units alone, enemies north-east and south-west within 200 m: trigger",
      BB.trigger(tactician(lg, st), st, tactician(lg, st).foes(st)) is not None)
st5 = scene(100, [unit("A1.%d" % (k + 2), PIKE, 20 * k, 0) for k in range(5)]
            + [unit("E1.3", SWORD, 90, 90), unit("E1.5", SWORD, -80, -90)])
check("1b: 5 foot units: no trigger", BB.trigger(tactician(lg, st5), st5, tactician(lg, st5).foes(st5)) is None)
stg = scene(100, two()["units"] + [unit("A1.1", GEN, 15, -120, 60)])
check("1c: another own unit (the general) within 150 m of the centre: no trigger",
      BB.trigger(tactician(lg, stg), stg, tactician(lg, stg).foes(stg)) is None)
st1 = scene(100, two()["units"][:4] + [unit("E1.5", SWORD, 150, 10)])
check("1d: enemies on one side only (bearings 40 to 85 deg): no trigger",
      BB.trigger(tactician(lg, st1), st1, tactician(lg, st1).foes(st1)) is None)
sta = scene(100, two()["units"] + [unit("A1.4", ARCH, 15, -40)])
stb = scene(100, [unit("A1.4", ARCH, 0, 0), unit("A1.5", ARCH, 30, 0)] + two()["units"][2:])
check("1e: missile foot is another unit while foot is left, two archers alone are the remnant",
      BB.trigger(tactician(lg, sta), sta, tactician(lg, sta).foes(sta)) is None
      and BB.trigger(tactician(lg, stb), stb, tactician(lg, stb).foes(stb)) is not None)

print("--- 2. two units back to back (full Tactician.step)")
BB.FC2_ON = False
_t0, logs0, G0, ab0 = run(two())
BB.FC2_ON = True
t, logs, G, ab = run(two())
f = fc2(G)
check("2a: with FC2 off both stand in the 'Line 1 pike wall' facing north (one way)",
      any(g["name"] == "Line 1 pike wall" and set(g["units"]) == {"A1.2", "A1.3"} for g in G0) and not fc2(G0)
      and "_fc2" not in _t0.__dict__ and not any("FC2" in x for x in logs0), [(g["name"], g["units"]) for g in G0])
check("2b: block members overridden: each in its own FC2 move group, the wall group is gone",
      set(f) == {"A1.2", "A1.3"} and all(g["task"] == "move" and g["shape"] == "free" and not g["run"] for g in f.values())
      and not any(g["name"] == "Line 1 pike wall" for g in G), [(g["name"], g["units"]) for g in G])
d2, d3 = fdir(f.get("A1.2", {"face": [0, 1], "to": [0, 0]})), fdir(f.get("A1.3", {"face": [0, 1], "to": [0, 0]}))
ne = bear((105 - 15.0, 75 - 0.0))
check("2c: back to back: the faces are opposite, one faces north-east (E1.3/E1.6), one south-west (E1.5)",
      adiff(d2, d3) > 170 and min(adiff(d2, ne), adiff(d3, ne)) < 20
      and min(adiff(d2, bear((-95, -90))), adiff(d3, bear((-95, -90)))) < 20, (d2, d3, ne))
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": [json.loads(json.dumps(g)) for g in G]}, two())
ang = {g["units"][0]: g.get("angle") for g in ex.groups if g["name"].startswith("FC2 ")}
check("2d: the executor's march angle is the outward facing (within 2 deg)",
      len(ang) == 2 and all(a is not None and adiff(a, fdir(f[u])) < 2.0 for u, a in ang.items()), (ang, d2, d3))
line = [x for x in logs if x.startswith("FC2:")]
want = "FC2: A1.2 and A1.3 back to back (%s, %s)" % (
    ("E1.5 south-west", "E1.3 north-east") if adiff(d2, ne) > 90 else ("E1.3 north-east", "E1.5 south-west"))
check("2e: one log line 'FC2: A1.2 and A1.3 back to back (E1.3 north-east, E1.5 south-west)'", line == [want],
      (line, want))
c = t.arb.get("A1.2") or {}
check("2f: ARB1 claim src FC2 class emergency, ability lines (phalanx) the same as with FC2 off",
      c.get("src") == "FC2" and c.get("cls") == "emergency" and ab == ab0, (c, ab, ab0))
sto = two()   # both on their spots, an enemy 55 m off A1.3's flank: the real executor orders (overlap push, FA1, PA1)
for x in sto["units"]:
    if x["id"] in f:
        x["x"], x["z"] = float(f[x["id"]]["to"][0]), float(f[x["id"]]["to"][1])
s3 = math.radians(fdir(f["A1.3"]) + 90.0)
sto["units"].append(unit("E1.7", SWORD, f["A1.3"]["to"][0] + 55 * math.sin(s3), f["A1.3"]["to"][1] + 55 * math.cos(s3)))
sto["by_id"] = {x["id"]: x for x in sto["units"]}
to_, _l, Go, _ = run(sto, t=tactician([], sto))
exo = X.Executor()
exo.set_plan({"intent": "t", "groups": json.loads(json.dumps(Go))}, sto)
od = exo.step(sto)
fo = fc2(Go)
check("2g: executor orders on the spots: a move to the spot itself (no overlap push) facing outward (no FA1 turn)",
      set(fo) == {"A1.2", "A1.3"} and all(od[u][0] == "move" and abs(od[u][1] - fo[u]["to"][0]) < 1.0
                                          and abs(od[u][2] - fo[u]["to"][1]) < 1.0 and adiff(od[u][4], fdir(fo[u])) < 2.0
                                          for u in fo), ({u: od.get(u) for u in ("A1.2", "A1.3")}, fo))

print("--- 3. dead band, hysteresis, end")
t2, logs2, G2, _ = run(two(101, sw=(-90, -84)), t=t, logs=logs)
check("3a: a few degrees of enemy movement keeps both orders (same to and face)",
      all(fc2(G2).get(u, {}).get("to") == f[u]["to"] and fc2(G2).get(u, {}).get("face") == f[u]["face"] for u in f),
      (fc2(G2), f))
_t, _l, G3, _ = run(two(105, sw=(150, 10)), t=t, logs=logs)
_t, _l, G4, _ = run(two(111, sw=(150, 10)), t=t, logs=logs)
check("3b: enemies on one side at tick 105: still back to back (held 10 s), at tick 111 it ends",
      set(fc2(G3)) == {"A1.2", "A1.3"} and not fc2(G4), ([g["name"] for g in G3], [g["name"] for g in G4]))
check("3c: logged 'FC2: A1.2 and A1.3 leave back to back (no encirclement for 10 s)', the claims released",
      "FC2: A1.2 and A1.3 leave back to back (no encirclement for 10 s)" in logs
      and (t.arb.get("A1.2") or {}).get("src") != "FC2", [x for x in logs if x.startswith("FC2")])

print("--- 4. melee unit kept, the free one behind it")
stm = scene(200, [unit("A1.2", PIKE, 0, 0, 190), unit("A1.3", HOP, 30, -10, 150),
                  unit("E1.3", SWORD, 0, 18), unit("E1.6", SPEAR, 30, 90), unit("E1.5", SWORD, 20, -120)])
tm, logm, Gm, _ = run(stm)
fm = fc2(Gm)
spot = fm.get("A1.3", {}).get("to", [0, 0])
check("4a: A1.2 in contact with E1.3 is never moved (no FC2 group), A1.3 gets one", "A1.2" not in fm and "A1.3" in fm,
      [(g["name"], g["units"]) for g in Gm])
check("4b: A1.3 stands behind A1.2 (south of it) and faces the second threat E1.5 (south)",
      spot[1] < -5 and abs(spot[0]) <= 10 and adiff(fdir(fm["A1.3"]), bear((20 - spot[0], -120 - spot[1]))) < 20
      if "A1.3" in fm else False, fm)

print("--- 5. three units in a ring")
str3 = scene(300, [unit("A1.2", PIKE, 0, 0), unit("A1.3", HOP, 30, 0), unit("A1.4", PIKE, 15, 25),
                   unit("E1.3", SWORD, 15, 140), unit("E1.5", SWORD, 120, -60), unit("E1.6", SWORD, -100, -60)])
t3, log3, G3r, _ = run(str3)
f3 = fc2(G3r)
dirs = sorted(fdir(g) for g in f3.values())
check("5a: 3 units: three FC2 groups facing north, south-east and south-west (each pair at least 100 deg apart)",
      len(f3) == 3 and all(adiff(a, b) >= 100 for i, a in enumerate(dirs) for b in dirs[i + 1:]), dirs)
check("5b: logged as a ring", any(x.startswith("FC2: A1.2, A1.3 and A1.4 in a ring (") for x in log3),
      [x for x in log3 if "FC2" in x])

print("--- 6. which groups FC2 may take, FA1 facing dropped")
st6 = two(400)
t6 = tactician([], st6)
g6 = [{"name": "Claude: A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.3"},
      {"name": "Claude: A1.3", "units": ["A1.3"], "task": "halt", "engage_within_m": 40}]
st6["fa1_face"] = {"A1.3": (90.0, "E1.6")}
BB.apply(t6, st6, g6, t6.foes(st6))
g7 = [{"name": "Withdraw A1.2", "units": ["A1.2"], "task": "withdraw"},
      {"name": "Line 1 pike wall", "units": ["A1.3"], "task": "move", "to": [30, 0], "shape": "line"}]
t7 = tactician([], st6)
BB.apply(t7, st6, g7, t7.foes(st6))
check("6a: a Claude hold directive and the wall are taken; a Claude attack directive and a withdraw stay",
      [g["name"] for g in g6] == ["Claude: A1.2", "FC2 back to back A1.3"]
      and [g["name"] for g in g7] == ["Withdraw A1.2", "FC2 back to back A1.3"], ([g["name"] for g in g6], g7))
check("6b: FA1's executor facing of a moved unit is dropped", "A1.3" not in st6["fa1_face"], st6["fa1_face"])

print("--- 7. gates")
base5, _l5, G5on, _ = run(st5)
BB.FC2_ON = False
_b, _l, G5off, _ = run(scene(100, [dict(u) for u in st5["units"]]))
BB.FC2_ON = True
check("7a: no trigger (5 units): groups byte identical with FC2 on and off, no tac._fc2",
      json.dumps(G5on, sort_keys=True) == json.dumps(G5off, sort_keys=True) and "_fc2" not in base5.__dict__)
stp = two(500)
tp = tactician([], stp, phase="advance")
gp = [{"name": "Line 1 pike wall", "units": ["A1.2", "A1.3"], "task": "move", "to": [15, 0], "shape": "line"}]
ref = json.dumps(gp)
BB.apply(tp, stp, gp, tp.foes(stp))
ts = tactician([], stp)
ts.siege_def = lambda: True
gs = json.loads(ref)
BB.apply(ts, stp, gs, ts.foes(stp))
check("7b: phase advance and a siege: groups untouched, no tac._fc2",
      json.dumps(gp) == ref and json.dumps(gs) == ref and "_fc2" not in tp.__dict__ and "_fc2" not in ts.__dict__)
le = []
te = tactician(le, stp)
BB.apply(te, stp, None, te.foes(stp))
BB.apply(te, stp, None, te.foes(stp))
check("7c: an error never raises, one 'FC2 error' line ever", sum(1 for x in le if x.startswith("FC2 error")) == 1, le)

if fails:
    print("RESULT fc2: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fc2: OK (0 errors)")
