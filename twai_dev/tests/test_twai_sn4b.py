"""test_twai_sn4b.py - SN4b: cavalry final approach (no spear front), rear point, lurk instead of zig-zag, target
suitability (twai_cavapproach.py). Real city model of Brundisium (as test_twai_sn4.py): the open area n20 around
(-71, 84). Session 20261116_005006 (01:01:57): A1.13 at the end of its way attacked the spear general E1.1 (54 m away)
as planned and hit its front. Start: python twai_dev\\tests\\test_twai_sn4b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_cavapproach as CA
import twai_cavroute as CR
import twai_paths as P
import twai_route as RT
import twai_stadt as S
import twai_streets as STR
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
fails, N = [], [0]
CAV, HOP, PRI, SWO = "AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "Rom_Principes_Early_Allied", \
    "MERC_Ita_Mercenary_Swordsmen"
T20, A_SHORT, A_LONG, K1 = (-71.0, 84.0), (-21.0, 59.0), (-38.0, 150.0), (121.0, 91.0)


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def bear(p, q):
    return math.degrees(math.atan2(q[0] - p[0], q[1] - p[1]))


def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": b, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


GEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")
log = []
td = T.Tactician(DB, log=log.append)
td.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE"}
td.city, td.city_ok, td.place_fn = city, True, city.place_of
td.step(mkst([GEN, un("A1.13", CAV, *A_SHORT, kind="cav"), un("E1.1", HOP, *T20)], 50), {})


def order(w, units, tick, final=CA.final):
    """One Walker.order for A1.13 as Spread.go gives it (twai_streets): (result, orders)."""
    st, out = mkst(units, tick), []
    res = w.order(td, st, st["by_id"]["A1.13"], [u for u in st["units"] if u["side"] == "E"],
                  lambda o, why: out.append(o), "Cavalry A1.13", 7.0, final=final)
    return res, out


def scene(tgt, rider_at, knots, typ=HOP):
    rider = un("A1.13", CAV, *rider_at, kind="cav")
    e = un("E1.1", typ, *tgt, b=bear(tgt, rider_at))
    w = RT.Walker()
    w.start("A1.13", "E1.1", knots, 100)
    return [GEN, rider, e], rider, e, w


def step_to(u, tg, speed=7.0):
    d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
    if d > 0.5:
        s = min(speed, d)
        u["x"] += (tg[0] - u["x"]) / d * s
        u["z"] += (tg[1] - u["z"]) / d * s


# ---------------------------------------------------------------- A/B: final approach
print("--- A/B: final approach, rear point")
units, rider, e, w = scene(T20, A_SHORT, [A_SHORT])
n0 = len(log)
res, out = order(w, units, 100)
L = log[n0:]
check("01:01:57 scene: spear E1.1 faces the rider at the end of its way (56 m): no attack, a move; log: A1.13 final "
      "approach to E1.1: front (0 deg), goes to its rear point (x, z) first", res == "walk" and out and out[0]["task"] ==
      "move" and not any(o["task"] == "attack" for o in out) and any(
    "Siege attack: street net: A1.13 final approach to E1.1: front (0 deg), goes to its rear point (" in s and
    s.endswith(") first") for s in L) and not any("as planned" in s for s in L), L)
check("in front it rides by the side point (35 m beside E1.1, not through its front)",
      abs(math.dist(out[0]["to"], T20) - CA.CA_SIDE_M) < 1.0 and w.rec["A1.13"]["strike"], out[0]["to"])
first_to, hit_tick, rides = out[0]["to"], None, []
for tick in range(101, 130):
    res, out = order(w, units, tick)
    if out and out[0]["task"] == "attack":
        hit_tick = tick
        break
    rides.append(min(math.dist((rider["x"], rider["z"]), T20), 999))
    step_to(rider, out[0]["to"])
L = log[n0:]
g = CR.off_front(e, (rider["x"], rider["z"]))
check("the rider gets round and attacks E1.1 from behind (%s deg, tick %s)" % (g and round(g), hit_tick),
      hit_tick is not None and out[0]["target"] == "E1.1" and g > CA.CA_GO_DEG, (hit_tick, g))
res, out = order(w, units, 131)
check("log: A1.13 at the rear of E1.1 (... deg): attacks (once); the attack goes on", len([
    s for s in L if "A1.13 at the rear of E1.1 (" in s and s.endswith("deg): attacks")]) == 1 and out and out[0]["task"]
      == "attack" and len([s for s in log[n0:] if "final approach" in s]) == 1, L[-3:])
check("on the way round it never came nearer than 20 m to E1.1 (min %.0f m)" % min(rides), min(rides) >= 20.0)

w = RT.Walker()
w.start("A1.13", "E1.1", [(-71.0, 140.0)], 100)
rider = un("A1.13", CAV, -80, 134, kind="cav")
e = un("E1.1", HOP, *T20, b=90.0)
units = [GEN, rider, e]
w.rec["A1.13"].update({"strike": True, "ca": {"m": "rear", "pt": None}})
order(w, units, 100)
p0 = tuple(w.rec["A1.13"]["ca"]["pt"])
e["x"] += 6.0
order(w, units, 101)
p1 = tuple(w.rec["A1.13"]["ca"]["pt"])
e["x"] += 9.0
res, out = order(w, units, 102)
p2 = tuple(w.rec["A1.13"]["ca"]["pt"])
check("rear point follows the target: 6 m: same order point, 15 m: new point", p0 == p1 and math.dist(p0, p2) > 10.0
      and math.dist(p0, CA.rear_pt({"x": T20[0], "z": T20[1], "bearing": 90.0})) < 1.0 and out[0]["to"] == list(p2),
      (p0, p1, p2))

units, rider, e, w = scene((-100.0, 80.0), (-50.0, 80.0), [(-50.0, 80.0)])
e["bearing"] = 90.0
n0 = len(log)
res, out = order(w, units, 100)
order(w, units, 101)
check("rear point off the streets ((-130, 80)): the rider holds (halt), log once", res == "walk" and out[0]["task"] ==
      "halt" and len([s for s in log[n0:] if "A1.13 final approach to E1.1: front (0 deg), its rear point (-130, 80) is "
                      "off the streets, holds" in s]) == 1, log[n0:])

units, rider, e, w = scene(T20, A_SHORT, [A_SHORT], typ=SWO)
n0 = len(log)
res, out = order(w, units, 100)
check("swordsmen (no spear) facing the rider: attacked as planned, as before (A/B do not apply)", res == "strike" and
      out[0]["task"] == "attack" and any("attacks E1.1 (56 m away) as planned" in s for s in log[n0:]), log[n0:])
units, rider, e, w = scene(T20, A_SHORT, [A_SHORT])
e["bearing"] = bear(A_SHORT, T20)
n0 = len(log)
res, out = order(w, units, 100)
back = res == "strike" and not any("final approach" in s for s in log[n0:])
units, rider, e, w = scene(T20, (-71.0, 180.0), [(-71.0, 180.0)])
res, out = order(w, units, 100)
check("spear that shows the rider its back, or one farther than %d m: the walker strikes as before" % CA.CA_FINAL_M,
      back and res == "strike")

# ---------------------------------------------------------------- C: lurk
print("--- C: lurk instead of zig-zag")
sp = STR.Spread(RT.Walker())
rider = un("A1.13", CAV, 110, 95, kind="cav")
E14 = un("E1.4", PRI, *T20, b=bear(T20, A_LONG))
E19 = un("E1.9", HOP, 110, 135, b=bear((110, 135), (110, 95)))
E15 = un("E1.5", SWO, -80, 60)
units = [GEN, rider, E14, E19, E15]
sp.walker.start("A1.13", "E1.4", [K1, A_LONG], 100)
sp.walker.rec["A1.13"]["k"] = 1
pl = {"knots": [K1, A_LONG], "cav": True}
n0 = len(log)
st = mkst(units, 100)
first = CA.drop(sp, td, st, st["by_id"]["A1.13"], pl, st["by_id"])
st = mkst(units, 105)
dropped = CA.drop(sp, td, st, st["by_id"]["A1.13"], pl, st["by_id"])
check("dropped way (E1.4 turned to the arrival): lurk starts (Spread.CA hook is twai_cavapproach)", sp.CA is CA and
      not first and dropped and "A1.13" in sp.ca["lurk"])
check("log: A1.13 lurks at knot 1: free spear E1.9 faces it (40 m), next route in 20 s", any(
    "Siege attack: street net: A1.13 lurks at knot 1: free spear E1.9 faces it (40 m), next route in 20 s" in s
    for s in log[n0:]), log[n0:])


def lurk(tick, best=Ellipsis, us=None):
    st, out = mkst(us or units, tick), []
    by = {u["id"]: u for u in st["units"] if u["side"] == "E"}
    return CA.lurk(sp, td, st, st["by_id"]["A1.13"], by, lambda o, why: out.append(o), best), out


ok, out = lurk(106)
check("lurking: it rides back to knot 1 and stays there (no new route this tick)", ok and out[0]["task"] == "move"
      and out[0]["to"] == list(K1))
check("no second route within 20 s (tick 110 and 124)", lurk(110)[0] and lurk(124)[0])
check("gap over, but free spear E1.9 still faces it within 60 m: it lurks on", lurk(126)[0])
E19["bearing"] = bear((110, 135), (110, 200))
check("E1.9 turned away, gap over: it may plan again (tick 126)", not lurk(126)[0])
by = {u["id"]: u for u in units if u["side"] == "E"}
check("same target kept: before 30 s only E1.4 of [E1.4, E1.5]", [f["id"] for f in CA.pick(
    sp, "A1.13", [E14, E15], by, 126)] == ["E1.4"])
check("no route found at 126 (21 s): lurks on, next try at 146", lurk(126, None)[0] and lurk(140)[0] and
      sp.ca["lurk"]["A1.13"]["next"] == 146)
check("after 30 s a new target is allowed (E1.5), and at once when E1.4 is gone", [f["id"] for f in CA.pick(
    sp, "A1.13", [E14, E15], by, 136)] == ["E1.4", "E1.5"] and [f["id"] for f in CA.pick(
        sp, "A1.13", [E15], {"E1.5": E15}, 120)] == ["E1.5"])
check("a route at 146 ends the lurk", not lurk(146)[0] and not lurk(146, (0, {}, [E15]))[0]
      and "A1.13" not in sp.ca["lurk"])

sp3, sa = STR.Spread(RT.Walker()), type("SA", (), {"tac": td})()
sp3.walker.start("A1.13", "E1.4", [K1, A_LONG], 100)
sp3.walker.rec["A1.13"]["k"] = 1
for tick in (100, 105):
    sp3.plan["A1.13"] = sp3.plan.get("A1.13") or {"key": ("cav", "A1.13"), "end": None, "eids": ["E1.4"], "t": 100,
                                                  "cav": True, "limit": 999, "knots": [K1, A_LONG]}
    st = mkst(units, tick)
    cand = {"A1.13": st["by_id"]["A1.13"]}
    sp3.keep(sa, st, cand, {u["id"]: u for u in st["units"] if u["side"] == "E"}, lambda o, why: None, cav=True)
check("Spread.keep: a way dropped at 105 ends the plan and starts the lurk; the rider stays a candidate (held by "
      "_cav_step the same tick)", "A1.13" not in sp3.plan and "A1.13" in sp3.ca["lurk"] and "A1.13" in cand)

# ---------------------------------------------------------------- D: target suitability
print("--- D: spear targets only when pinned 5 s and still")
sp2 = STR.Spread(RT.Walker())
A13 = un("A1.3", HOP, -85, 90)
E1 = un("E1.1", HOP, *T20, b=bear(T20, (-85, 90)))
fr = {"foes": [E1]}
td.poshist["E1.1"] = [(t, T20[0], T20[1]) for t in range(95, 101)]
n0 = len(log)
got = [bool(CA.fit(sp2, td, mkst([GEN, A13, E1], t), [fr])) for t in range(100, 106)]
check("pinned spear: no target in its first 5 s, a target from the 5th second on", got == [False] * 5 + [True], got)
check("log: E1.1 not a cavalry target yet: pinned only 0 s (rate-limited: once in 5 s)",
      [s for s in log[n0:] if "E1.1 not a cavalry target yet" in s] ==
      ["Siege attack: street net: E1.1 not a cavalry target yet: pinned only 0 s"], log[n0:])
td.poshist["E1.1"] = [(t, T20[0] + 1.8 * (t - 103), T20[1]) for t in range(113, 117)]
n0 = len(log)
check("reforming spear (1.8 m/s) is not a target", not CA.fit(sp2, td, mkst([GEN, A13, E1], 116), [fr]) and any(
    "E1.1 not a cavalry target yet: reforming (1.8 m/s)" in s for s in log[n0:]), log[n0:])
check("swordsmen front is a target at once (D only for spears)", CA.fit(
    sp2, td, mkst([GEN, A13, un("E1.5", SWO, *T20)], 200), [{"foes": [un("E1.5", SWO, *T20)]}]))

# ---------------------------------------------------------------- switch off
print("--- switch off: SN4 as before")
CA.CA_ON = False
units, rider, e, w = scene(T20, A_SHORT, [A_SHORT])
n0 = len(log)
res, out = order(w, units, 100)
check("CA_ON False: spear front attacked as planned (SN4), fit/pick unchanged, no lurk", res == "strike" and any(
    "attacks E1.1 (56 m away) as planned" in s for s in log[n0:]) and CA.fit(sp2, td, mkst([GEN, E1], 300), [fr]) == [fr]
      and CA.pick(sp, "A1.13", [E14, E15], by, 1) == [E14, E15] and not lurk(300)[0])
CA.CA_ON = True

print("%d checks, %d FAIL" % (N[0], len(fails)))
print("RESULT sn4b: " + ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
