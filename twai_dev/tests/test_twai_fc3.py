"""test_twai_fc3.py - FC3: less mass, convex line, wings turned back, ring when encirclement is coming
(twai_convexline.py, owner rule field.7, Plan_FC package 4).
Full Tactician.step scenes (PR1, PKW1, PHX1, LF1, CO1, FC1 and FC2 run before and after FC3): the convex arc and its
apex, a stable arc over several ticks, the block bent as a whole, a wing turned back against riders, the hold time,
a terrain anchored flank, the foreseen ring with the general and the missiles inside, no ring with a strong reserve,
more mass (FLD7 hook point), the switch off, FC2 first, attack posture, errors. Synthetic scenes in metres (x east,
z north), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_fc3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): exact arc scenes of FC3 (apex, dead band, wing timing) measured on cost
import math
import os

import twai_arbiter as ARBT
import twai_arbclaim as AC
import twai_convexline as CV
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
PIKE, HOP, SWORD, GEN, CAV, ARCH = ("Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen",
                                    "Rom_General", "Car_Cav", "3c_Aux_Archers")
KINDS = {"S": SWORD, "P": PIKE, "H": HOP}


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


def tactician(logs, st, phase="hold", roles=None, posture="defend"):
    t = T.Tactician(DB, log=logs.append)
    own = [u["id"] for u in st["units"] if u["side"] == "A"]
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": posture}
    t.roles = dict(roles or {uid: "line1" for uid in own})
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def run(st, t):
    t.tick = st["tick"]
    t.step(st)
    return t.last_groups


def bear(v):
    return math.degrees(math.atan2(v[0], v[1])) % 360.0


def sdiff(a, b):
    return (b - a + 180.0) % 360.0 - 180.0


def fc3(groups, prefix="Line 1 FC3 "):
    return {g["units"][0]: g for g in groups if g["name"].startswith(prefix) and len(g["units"]) == 1}


def spot(g):
    q = (g.get("positions") or [{}])[0]
    return (q.get("x", g["to"][0]), q.get("z", g["to"][1]))


def fdir(g):
    p = spot(g)
    return bear((g["face"][0] - p[0], g["face"][1] - p[1]))


def foes(n=9, z=450.0, extra=()):
    """His line in front: n foot units, three heavy hoplites in the centre (FC1 threat point straight ahead)."""
    out = []
    for k in range(n):
        x = -50.0 * (n - 1) / 2.0 + 50.0 * k
        out.append(unit("E1.%d" % (k + 2), HOP if abs(x) <= 50 else SWORD, x, z))
    return out + list(extra)


def line(kinds="SSSSSS", pos=None):
    us = []
    for k, c in enumerate(kinds):
        uid = "A1.%d" % (k + 2)
        x, z = (pos or {}).get(uid, (-115.0 + 46.0 * k, 0.0))
        us.append(unit(uid, KINDS[c], x, z))
    return us


def places(groups, st):
    import twai_linekeep as LK
    out = {}
    for g in groups:
        if g.get("task") != "move":
            continue
        for u, p in LK.slots(g, st).items():
            out[u] = p
    return out


print("--- 1. convex line, apex towards the threat point")
lg = []
st = scene(100, line() + foes(12))
t = tactician(lg, st)
gr = run(st, t)
arc = fc3(gr)
check("1a: hold, less mass: all 6 line units on the arc (Line 1 FC3 groups), one 'FC3: convex line' log line",
      t._fc3.get("mode") == "convex" and len(arc) == 6 and t.phase == "hold"
      and sum(1 for x in lg if x.startswith("FC3: convex line")) == 1,
      (t._fc3.get("mode"), t._fc3.get("ratio"), sorted(arc), t.phase, [x for x in lg if "FC3" in x]))
ids = ["A1.%d" % k for k in range(2, 8)]
z = [spot(arc[u])[1] if u in arc else None for u in ids]
check("1b: convex: the centre units stand foremost, depth falls towards both wing ends",
      None not in z and z[0] < z[1] <= z[2] and z[5] < z[4] <= z[3] and min(z[2], z[3]) - max(z[0], z[5]) >= 4, z)
fd = [sdiff(0.0, fdir(arc[u])) if u in arc else None for u in ids]
check("1c: each unit faces out along its radius (left wing left, right wing right, centre ahead)",
      None not in fd and fd[0] < fd[1] < 0 < fd[4] < fd[5] and abs(fd[2]) < 8 and abs(fd[3]) < 8, fd)
tp = __import__("twai_frontface").threat_point(t, st)
cx = sum(spot(arc[u])[0] for u in ids) / 6.0
check("1d: the apex points at the FC1 threat point (bearing within 10 deg)",
      tp is not None and abs(sdiff(bear((tp[0] - cx, tp[1])), bear(t.axes()[0]))) < 10, (tp, cx))
dmax = CV.depth_max(t, [st["by_id"][u] for u in ids])
check("1e: the wing depth stays inside the CO1 lead (no CO1 wait for a bent line)",
      max(z) - min(z) <= dmax + 5.5 and dmax <= CV.FC3_DEPTH_MAX_M, (z, dmax))

print("--- 2. the arc holds over several ticks (CO1, LF1, PR1 run before FC3 each tick)")
pos = {u: spot(g) for u, g in arc.items()}
first = dict(pos)
bad, moved = [], 0.0
for tick in range(101, 105):
    st2 = scene(tick, line(pos=pos) + foes(12))
    gr2 = run(st2, t)
    bad += [g["name"] for g in gr2 if " CO1 " in g["name"] or " LF1 " in g["name"]]
    a2 = fc3(gr2)
    moved = max([moved] + [math.hypot(spot(a2[u])[0] - first[u][0], spot(a2[u])[1] - first[u][1]) for u in a2])
    pos = {u: spot(g) for u, g in a2.items()}
check("2a: units on their arc spots: no CO1 wait, no LF1 pull back, all 6 stay on the arc within the dead band",
      not bad and len(pos) == 6 and moved <= CV.FC3_SPOT_M + 0.1, (bad, sorted(pos), moved))

print("--- 3. a pike block bends as a whole")
lb = []
st3 = scene(100, line("SSPPSS") + foes(14))
t3 = tactician(lb, st3)
gr3 = run(st3, t3)
wall = [g for g in gr3 if g["name"].startswith("Line 1 pike wall") and g.get("task") == "move"]
a3 = fc3(gr3)
pl = places(gr3, st3)
check("3a: the block stays one line group with both pikes, the other 4 units on the arc",
      len(wall) == 1 and sorted(wall[0]["units"]) == ["A1.4", "A1.5"] and wall[0]["shape"] == "line" and len(a3) == 4,
      ([g["name"] for g in gr3], t3._fc3.get("mode"), t3._fc3.get("ratio")))
bz = max(pl[u][1] for u in ("A1.4", "A1.5")) if all(u in pl for u in ("A1.4", "A1.5")) else None
check("3b: nobody stands ahead of the block, the wings fall back",
      bz is not None and all(spot(g)[1] <= bz + 0.5 for g in a3.values())
      and spot(a3["A1.2"])[1] < bz - 3 and spot(a3["A1.7"])[1] < bz - 3, (bz, {u: spot(g) for u, g in a3.items()}))
pos3 = dict(pl)
waits = []
for tick in range(101, 104):
    st3b = scene(tick, line("SSPPSS", pos3) + foes(14))
    gr3b = run(st3b, t3)
    waits += [g["name"] for g in gr3b if "waits" in g["name"] or " LF1 " in g["name"] or " CO1 " in g["name"]]
    pos3 = places(gr3b, st3b)
check("3c: three more ticks on the spots: no pike wall wait, no LF1 pull back, no CO1 wait", not waits, waits)

print("--- 4. a wing turns back when his riders threaten it")
lw = []
riders = [unit("E2.1", CAV, 260, 120), unit("E2.2", CAV, 300, 140)]
st4 = scene(100, line() + foes(12, extra=riders))
t4 = tactician(lw, st4)
gr4 = run(st4, t4)
wing = fc3(gr4, "Line 1 FC3 wing ")
check("4a: his riders beyond the right wing end: the 2 outer right units turn back, the left wing does not",
      sorted(wing) == ["A1.6", "A1.7"], ([g["name"] for g in gr4], [x for x in lw if "FC3" in x]))
check("4b: the turned units stand behind the arc and face out to the right flank",
      len(wing) == 2 and spot(wing["A1.7"])[1] < spot(wing["A1.6"])[1] < 0
      and all(30 <= sdiff(0.0, fdir(g)) <= 120 for g in wing.values()), {u: (spot(g), fdir(g)) for u, g in wing.items()})
gr4b = run(scene(105, line() + foes(12)), t4)
gr4c = run(scene(112, line() + foes(12)), t4)
check("4c: the riders gone: the wing stays turned for 10 s, then it is back on the arc",
      sorted(fc3(gr4b, "Line 1 FC3 wing ")) == ["A1.6", "A1.7"] and not fc3(gr4c, "Line 1 FC3 wing ")
      and len(fc3(gr4c)) == 6, ([g["name"] for g in gr4b], [g["name"] for g in gr4c]))

print("--- 5. a flank anchored on terrain stays")
la = []
st5 = scene(100, line() + foes(12, extra=riders))
t5 = tactician(la, st5)
t5.__dict__["_tr1_anchor"] = {"flank": ("right", "forest"), "anchor": (0.0, 0.0), "why": ["right flank on forest"]}
gr5 = run(st5, t5)
a5 = fc3(gr5)
check("5a: right flank on forest (TR1): not turned back despite the riders, the right half stays straight, logged",
      not fc3(gr5, "Line 1 FC3 wing ") and all(abs(spot(a5[u])[1]) <= 3 for u in ("A1.5", "A1.6", "A1.7") if u in a5)
      and len(a5) == 6 and spot(a5["A1.2"])[1] < -3 and any("right flank anchored on forest" in x for x in la),
      ({u: spot(g) for u, g in a5.items()}, [x for x in la if "FC3" in x]))


print("--- 6. a clear encirclement makes a ring, general and missiles inside")


def ring_scene(tick, side_x, cav=0):
    us = line() + [unit("A1.1", GEN, 0, -40), unit("A1.8", ARCH, -30, -30), unit("A1.9", ARCH, 30, -30)]
    us += [unit("A2.%d" % k, CAV, -60 + 40 * k, -80) for k in range(cav)]
    es = foes(12, z=600.0)
    es += [unit("E2.%d" % k, SWORD, side_x, -90 + 60 * k) for k in range(4)]
    es += [unit("E3.%d" % k, SWORD, -side_x, -90 + 60 * k) for k in range(4)]
    return scene(tick, us + es)


def ring_roles(st):
    r = {u["id"]: "line1" for u in st["units"] if u["side"] == "A"}
    r.update({"A1.1": "general", "A1.8": "missile", "A1.9": "missile"})
    r.update({u["id"]: "hammer" for u in st["units"] if u["id"].startswith("A2.")})
    return r


lr = []
st6 = ring_scene(100, 440)
t6 = tactician(lr, st6, roles=ring_roles(st6))
gr6 = run(st6, t6)
no_ring = not [g for g in gr6 if g["name"].startswith("FC3 ")]
gr6x = run(ring_scene(101, 430), t6)   # FC3 fix 08.12.: coming only (foreseen), not clear: no ring
gr6y = run(ring_scene(102, 165), t6)   # closed in on the left, right and front: clear, held 0 s
early = [t for t in range(103, 111) if [g for g in run(ring_scene(t, 165), t6) if g["name"].startswith("FC3 ring")]]
gr6b = t6.last_groups
ring = fc3(gr6b, "FC3 ring ")
inside = fc3(gr6b, "FC3 inside ")
check("6a: his flank groups 440 m off and not seen moving: no ring yet", no_ring, [g["name"] for g in gr6])
check("6a2 (FC3 fix): they close in at 10 m/s, foreseen within 350 m but not clear: no ring",
      not [g for g in gr6x + gr6y if g["name"].startswith("FC3 ring")], [g["name"] for g in gr6x + gr6y])
check("6b (FC3 fix): closed in within 40 m on 3 sides: ring only after 8 s, of all 6 foot units",
      early == [110] and sorted(ring) == ids, (early, [g["name"] for g in gr6b], [x for x in lr if "FC3" in x]))
cen = t6._fc3.get("ring_c") or (0.0, 0.0)
rad = [math.hypot(spot(g)[0] - cen[0], spot(g)[1] - cen[1]) for g in ring.values()]
out = all(math.cos(math.radians(fdir(g) - bear((spot(g)[0] - cen[0], spot(g)[1] - cen[1])))) > 0.95
          for g in ring.values())
check("6c: the ring faces outward on one circle; FC3 emergency groups with an FC3 claim (FC2 does not take them)",
      ring and out and max(rad) - min(rad) < 6 and ARBT.owner_of("FC3 ring A1.2") == ("FC3", "emergency")
      and (AC.claim_of(t6, "A1.2") or {}).get("src") == "FC3", (rad, out, AC.claim_of(t6, "A1.2")))
gi = inside.get("A1.1")
check("6d: the general in the centre, both archers inside the ring",
      gi is not None and math.hypot(spot(gi)[0] - cen[0], spot(gi)[1] - cen[1]) <= 5.5
      and all(u in inside and math.hypot(spot(inside[u])[0] - cen[0], spot(inside[u])[1] - cen[1]) < min(rad) - 10
              for u in ("A1.8", "A1.9")), {u: spot(g) for u, g in inside.items()})
ln = []
st6n = scene(100, line() + foes(12, z=150.0))
t6n = tactician(ln, st6n)
gr6n = run(st6n, t6n)
check("6e: his wider line (12 units) standing 150 m in front: no ring, the convex line", t6n._fc3.get("mode") == "convex"
      and not [g for g in gr6n if g["name"].startswith("FC3 ")], (t6n._fc3.get("mode"), [x for x in ln if "FC3" in x]))
lc = []
st6c = scene(100, line() + foes(8, z=160.0))
t6c = tactician(lc, st6c, phase="engage")
run(st6c, t6c)
gr6c = run(scene(101, line() + foes(8, z=150.0)), t6c)
check("6f: his line charges from 160 m at 10 m/s (engage): it stops at our front in the forecast, no ring",
      not [g for g in gr6c if g["name"].startswith("FC3 ")] and t6c._fc3.get("mode") != "ring",
      (t6c._fc3.get("mode"), [x for x in lc if "FC3" in x]))

print("--- 7. no ring with a strong reserve, no FC3 with more mass, switch off")
lq = []
st7 = ring_scene(100, 300, cav=4)
st7["units"] += [unit("E4.%d" % k, SWORD, -600 + 40 * k, 700) for k in range(30)]
st7["by_id"] = {u["id"]: u for u in st7["units"]}
t7 = tactician(lq, st7, roles=ring_roles(st7))
gr7 = run(st7, t7)
enc = CV.encirclement(t7, st7, t7.foes(st7), CV.track(t7, st7, {}), CV._foot_centre(t7, st7)[0])
check("7a: his units on both flanks, but 4 own riders free as reserve: no ring (less mass still)",
      not [g for g in gr7 if g["name"].startswith("FC3 ")] and (t7._fc3.get("ratio") or 9) < 1.0
      and enc["reserve"] >= enc["side"] > 0, (t7._fc3.get("ratio"), enc))
lm = []
st8 = scene(100, line("SSSSSSSSSSSS") + foes(5))
t8 = tactician(lm, st8)
seen = []
old_mm = CV.more_mass
CV.more_mass = lambda tac, st, groups, foes, ratio: seen.append(ratio)
try:
    gr8 = run(st8, t8)
finally:
    CV.more_mass = old_mm
check("7b: more mass (ratio over 1): no FC3 group, the FLD7 hook point is called with the ratio",
      not [g for g in gr8 if "FC3" in g["name"]] and seen and seen[0] > 1.0, (seen, [g["name"] for g in gr8]))
lo = []
CV.FC3_ON = False
try:
    st9 = scene(100, line() + foes(12))
    gr9 = run(st9, tactician(lo, st9))
finally:
    CV.FC3_ON = True
pl9 = places(gr9, st9)
check("7c: switch off: today's straight line (one Line 1 group, all slots at one depth)",
      not [g for g in gr9 if "FC3" in g["name"]] and [g["name"] for g in gr9 if g["name"].startswith("Line 1")] == ["Line 1"]
      and len(pl9) >= 6 and max(p[1] for p in pl9.values()) - min(p[1] for p in pl9.values()) < 1.0, pl9)

print("--- 8. FC2 first, attack posture, errors")
lf = []
st10 = scene(100, [unit("A1.2", PIKE, 0, 0, 190), unit("A1.3", HOP, 30, 0), unit("A1.4", SWORD, 60, 0),
                   unit("E1.3", SWORD, 90, 90), unit("E1.6", SWORD, 120, 60), unit("E1.5", SWORD, -80, -90),
                   unit("E1.7", SWORD, -100, -60), unit("E1.8", SWORD, 150, -60)])
t10 = tactician(lf, st10, phase="engage")
gr10 = run(st10, t10)
check("8a: a small encircled remnant (3 foot): FC2 stands them back to back, no FC3 group",
      [g for g in gr10 if g["name"].startswith("FC2 ")] and not [g for g in gr10 if "FC3" in g["name"]],
      [g["name"] for g in gr10])
lt = []
st11 = scene(100, line() + foes(12))
gr11 = run(st11, tactician(lt, st11, posture="attack"))
check("8b: attack posture: no convex line", not [g for g in gr11 if "FC3" in g["name"]], [g["name"] for g in gr11])
le = []
te = tactician(le, st)
te.own = None   # broken tactician
CV.apply(te, st, [], [])
CV.apply(te, st, [], [])
check("8c: an error never raises, one 'FC3 error' line ever", sum(1 for x in le if x.startswith("FC3 error")) == 1, le)

if fails:
    print("RESULT fc3: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT fc3: OK (0 errors)")
