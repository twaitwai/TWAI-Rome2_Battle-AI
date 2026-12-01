"""RT (owner 11.11. 19:59, session 20261111_193814): routes through the street net knot by knot (twai_route).
1. Cause: the old "go round" order (move to the enemy with engage_within_m) is an attack order in the executor.
2. Knots of a way; the Walker orders one short stretch at a time, the next one shortly before the unit arrives.
3. Whole chain tactician - executor with units that walk: the way round is walked, the planned enemy is hit from behind.
4. Enemies in the way are fought, others not. An order that does not work: again, next knot, given up.
5. Left over units take another front. 6. Claude: attack_from rear, via, text, schema. 7. Switch off.
Needs the maps (TWAI_GAME with twai_karten) and twai_units.json. Run: PYTHONPATH=. python3 test_twai_rt.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
sys.path.insert(0, HERE)
FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


import twai_exec as X     # noqa: E402
import twai_paths as P    # noqa: E402
import twai_route as RT   # noqa: E402
import twai_siege as SG   # noqa: E402
import twai_stadt as S    # noqa: E402
import twai_streets as STR  # noqa: E402
import twai_tactics as T  # noqa: E402

GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json")) if os.path.exists(p)), None)
if not UNITS or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
GROUND = 2.4
HEAVY, FAST, PIKE = "Rom_Triarii", "Rom_Plebs", "Gre_Hoplites"
T.STARTPLAN_ON_SAVE = T.STARTPLAN_ON


def un(uid, typ, x, z, men=150, width=20.0, alt=GROUND, kind="inf", routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": False, "alt": alt, "bearing": 0.0, "general": uid == "A1.1"}


def mkst(units, tick, buildings=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def grp(groups, uid):
    return next((g for g in (groups or []) if uid in (g.get("units") or [])), None)


city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
BROKEN = {WG["k"]: {"health": 0.0, "owner": 1.0}}
BLOCK = [(-35, 75), (-30, 68), (-27, 80)]            # the pike block on the street West gate -> area 19
N19, N20 = city.nodes[19]["c"], city.nodes[20]["c"]


def attacker(units, phase="city", spread=True):
    SG.ATT_SPREAD = spread
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    ta.step(mkst(units, 1, BROKEN), {})
    sa = ta.siege_attack
    sa.phase, sa.phase_t = phase, 0
    return ta, sa, log


def run(ta, sa, units, tick):
    st = mkst(units, tick, BROKEN)
    return sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())


def walk(ta, sa, units, t0, t1, speed=4.0, frozen=(), full=False, hook=None):
    """The chain as in the game: SiegeAttack (or the whole tactician with full=True) -> executor -> the units walk
    `speed` m per tick towards their order. Returns {uid: [(tick, order, x, z)]}."""
    ex, hist = X.Executor(), {}
    for tick in range(t0, t1):
        st = mkst(units, tick, BROKEN)
        if full:
            plan, _ab = ta.step(st, {})
            groups = (plan or {}).get("groups") if plan else None
            if groups is None:
                groups = ex.groups
            else:
                ex.set_plan(plan, st)
        else:
            groups = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
            ex.set_plan({"intent": "t", "groups": groups}, st)
        orders = ex.step(st)
        for u in units:
            o = orders.get(u["id"])
            if u["side"] != "A" or not o:
                continue
            hist.setdefault(u["id"], []).append((tick, o, u["x"], u["z"]))
            if u["id"] in frozen or o[0] not in ("move", "attack"):
                continue
            tg = (o[1], o[2]) if o[0] == "move" else (st["by_id"][o[1]]["x"], st["by_id"][o[1]]["z"])
            d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
            if d > 0.5 and not (o[0] == "attack" and d < 18):
                s = min(speed, d)
                u["x"] += (tg[0] - u["x"]) / d * s
                u["z"] += (tg[1] - u["z"]) / d * s
        if hook:
            hook(tick, units)
    return hist


GEN = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav")]
pikes = [un("E1.%d" % (i + 1), PIKE, x, z) for i, (x, z) in enumerate(BLOCK)]
FOOT = [un("A1.2", HEAVY, -50, 78), un("A1.3", HEAVY, -58, 84), un("A1.4", HEAVY, -70, 88), un("A1.5", HEAVY, -76, 82),
        un("A1.6", HEAVY, -80, 92), un("A1.7", FAST, -84, 96), un("A1.8", FAST, -90, 90), un("A1.9", FAST, -82, 86)]

# ---------------------------------------------------------------- 1. the cause
print("--- 1. cause in session 20261111_193814 (A1.7 at 19:44:23: task 'goes round', doing 'defends slot against E1.9')")
st = mkst(GEN + FOOT + pikes, 5, BROKEN)
old = {"name": "Round A1.7", "units": ["A1.7"], "task": "move", "to": [-35, 75], "shape": "free",
       "positions": [{"unit": "A1.7", "x": -35, "z": 75}], "waypoints": [[-40, 127], [111, 174]], "run": True,
       "engage_within_m": 30}
ex = X.Executor()
ex.set_plan({"intent": "t", "groups": [old]}, st)
o = ex.step(st)["A1.7"]
check("the old order (move to the enemy's place, waypoints, engage 30 m) is a plain attack order in the executor (%s)" % (o[:2],),
      o[0] == "attack" and o[1] == "E1.1", o)
ta, sa, L = attacker(GEN + FOOT + pikes)
g1 = run(ta, sa, GEN + FOOT + pikes, 100)
rnd = sorted(g["units"][0] for g in g1 if g["name"].startswith("Round "))
gr = grp(g1, rnd[0]) if rnd else {}
ex = X.Executor()
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
ex.set_plan({"intent": "t", "groups": g1}, st)
o = ex.step(st).get(rnd[0] if rnd else "")
check("the new order of a unit going round is a march to ONE street knot, point only, no engage reflex (%s)" % (o and o[:3],),
      len(rnd) == 2 and gr["task"] == "move" and not gr.get("waypoints") and not gr.get("engage_within_m")
      and gr.get("free_form") and o and o[0] == "move" and o[4] is None, (gr, o))

# ---------------------------------------------------------------- 2. knots
print("--- 2. knots: short stretches along the streets")
K = sa.spread.walker.left(rnd[0]) if rnd else []
gaps = [math.hypot(K[i + 1][0] - K[i][0], K[i + 1][1] - K[i][1]) for i in range(len(K) - 1)]
check("the way round has %d knots, %d to %d m apart (short stretches)" % (len(K), min(gaps or [0]), max(gaps or [0])),
      len(K) >= 8 and min(gaps) >= RT.RT_KNOT_MIN_M - 0.1 and max(gaps) <= 100, gaps)
check("it starts north along the street to the North gate and ends in the area behind the block (%s ... %s)" % (
    K and tuple(round(v) for v in K[0]), K and tuple(round(v) for v in K[-1])),
      K and K[0][1] > 110 and math.hypot(K[-1][0] - N19[0], K[-1][1] - N19[1]) < 1, K)
check("no knot lies on the street the block stands on, every knot is a walkable place",
      K and all(STR.locate(city, q) != STR.locate(city, BLOCK[0]) for q in K)
      and all(bool(city.free[city._cell(*S.to_map(*q))[1], city._cell(*S.to_map(*q))[0]]) for q in K), K)
check("the unit remembers its target and its knots (plan and walker record)",
      rnd and sa.spread.walker.rec[rnd[0]]["eid"] in ("E1.1", "E1.2", "E1.3") and sa.spread.plan[rnd[0]]["knots"] == K)
u0 = next(u for u in FOOT if u["id"] == rnd[0])
a = RT.Walker.arrive_m(sa.spread.speed(ta, u0))
far_ = [dict(u, x=K[0][0] - a - 6, z=K[0][1]) if u["id"] == rnd[0] else u for u in FOOT]
near_ = [dict(u, x=K[0][0] - a + 2, z=K[0][1]) if u["id"] == rnd[0] else u for u in FOOT]
ga, gb = grp(run(ta, sa, GEN + far_ + pikes, 101), rnd[0]), grp(run(ta, sa, GEN + near_ + pikes, 102), rnd[0])
check("%d m before the knot the order still names it, %d m before it the next knot is ordered (shortly before arriving)" % (
    a + 6, a - 2), ga["to"] == list(K[0]) and gb["to"] == list(K[1]) and a > X.SLOT_REACHED, (ga["to"], gb["to"]))

# ---------------------------------------------------------------- 3. the whole chain
print("--- 3. chain SiegeAttack - executor - walking units")
ta, sa, L = attacker(GEN + FOOT + pikes)
units = [dict(u) for u in GEN + FOOT + pikes]
H = walk(ta, sa, units, 100, 330)
r0 = sorted(uid for uid in H if any(o[0] == "move" and STR.dist((o[1], o[2]), K[0]) < 1 for _t, o, _x, _z in H[uid]))
h = H[r0[0]] if r0 else []
first_att = next((i for i, (_t, o, _x, _z) in enumerate(h) if o[0] == "attack"), None)
seen = []
for _t, o, _x, _z in h[:first_att]:
    p = (round(o[1]), round(o[2]))
    if o[0] == "move" and (not seen or seen[-1] != p):
        seen.append(p)
check("%s got %d march orders in a row, one per knot, in the order of the way" % (r0 and r0[0], len(seen)),
      len(r0) == 2 and seen == [(round(q[0]), round(q[1])) for q in K], (seen, K))
check("no attack order before the last knot (%s orders), then the attack on the planned enemy" % first_att,
      first_att is not None and h[first_att][1][1] in ("E1.1", "E1.2", "E1.3")
      and all(o[0] == "move" for _t, o, _x, _z in h[:first_att]), h[first_att] if first_att else None)
xa, za = h[first_att][2], h[first_att][3]
check("it attacks from the far side: at the attack order it stands at (%.0f, %.0f), in the area behind the block" % (xa, za),
      math.hypot(xa - N19[0], za - N19[1]) < 40 and math.hypot(xa - N20[0], za - N20[1]) > 100, (xa, za))
way = sum(math.hypot(h[i + 1][2] - h[i][2], h[i + 1][3] - h[i][3]) for i in range(first_att))
check("it walked the long way (%.0f m; straight it was %.0f m)" % (way, math.hypot(-35 + 84, 75 - 96)), 350 <= way <= 520, way)
check("the two heavy units in front attacked at once with the old orders",
      all(H[i][0][1][0] == "attack" for i in ("A1.2", "A1.3")), (H["A1.2"][0], H["A1.3"][0]))
check("log: at the end of its way, attacks as planned", any("at the end of its way, attacks" in s for s in L), L[-5:])

# ---------------------------------------------------------------- 4. enemies in the way, orders that do not work
print("--- 4. enemies in the way; an order that does not work")
ta, sa, L = attacker(GEN + FOOT + pikes)
g1 = run(ta, sa, GEN + FOOT + pikes, 100)
rnd = sorted(g["units"][0] for g in g1 if g["name"].startswith("Round "))
K = sa.spread.walker.left(rnd[0])
inway = un("E1.8", FAST, K[2][0], K[2][1], 60)                      # stands on the third knot
aside = un("E1.9", FAST, 250, -150, 60)                             # somewhere else in town
at1 = [dict(u, x=K[1][0] + 8, z=K[1][1] + 8) if u["id"] == rnd[0] else u for u in FOOT]
g2 = grp(run(ta, sa, GEN + at1 + pikes + [inway, aside], 110), rnd[0])
check("an enemy on the next knot stands in the way: it is attacked (%s)" % (g2 and (g2["task"], g2.get("target")),),
      g2 and g2["task"] == "attack" and g2["target"] == "E1.8" and "stands in its way" in ta.notes.get(rnd[0], ""), g2)
g3 = grp(run(ta, sa, GEN + at1 + pikes + [dict(inway, routing=True), aside], 111), rnd[0])
check("it routs: the unit walks on to the next knot, the enemy elsewhere in town is left alone (%s)" % (g3 and g3["task"],),
      g3 and g3["task"] == "move" and g3["to"] == list(K[2]), g3)
off = un("E1.8", FAST, K[1][0] + 70, K[1][1] + 60, 60)
g4 = grp(run(ta, sa, GEN + at1 + pikes + [off], 112), rnd[0])
check("an enemy 90 m beside the way is not attacked", g4 and g4["task"] == "move", g4)
ta, sa, L = attacker(GEN + FOOT + pikes)
units = [dict(u) for u in GEN + FOOT + pikes]
run(ta, sa, units, 100)
stuck_uid = sorted(sa.spread.walker.rec)[0]
walk(ta, sa, units, 101, 101 + RT.RT_STUCK_S * RT.RT_STUCK_MAX + 6, frozen={stuck_uid})
check("a unit that does not move: the order again, then the next knot, then the route is given up",
      any("the order is sent again" in s for s in L) and any("the next knot is ordered" in s for s in L)
      and any("route given up" in s for s in L) and stuck_uid not in sa.spread.walker.rec
      and stuck_uid not in sa.spread.plan and sa.spread.block.get(stuck_uid, 0) > 101, [s for s in L if "street net" in s][-4:])
g5 = grp(run(ta, sa, units, 160), stuck_uid)
check("... it then has the old direct orders again (%s)" % (g5 and g5["name"]),
      g5 and not g5["name"].startswith("Round") and g5["task"] == "attack", g5)

# ---------------------------------------------------------------- 5. another front
print("--- 5. left over units take another front")
second = [un("E1.5", PIKE, 150, -56), un("E1.6", PIKE, 146, -40)]          # on the street 42 - 22, far from the gate
many = FOOT + [un("A1.10", FAST, -92, 84), un("A1.11", FAST, -96, 98), un("A1.12", FAST, -98, 104)]
ta, sa, L = attacker(GEN + many + pikes + second)
g6 = run(ta, sa, GEN + many + pikes + second, 100)
plans = sa.spread.plan
to2 = [uid for uid, r in plans.items() if set(r["eids"]) <= {"E1.5", "E1.6"}]
to1 = [uid for uid, r in plans.items() if "E1.1" in r["eids"]]
check("2 go round the block at the gate, others walk to the second front by the streets (%s / %s)" % (to1, to2),
      len(to1) == 2 and 1 <= len(to2) <= 3 and len(plans) <= int(len(many) * STR.SN_ROUTE_SHARE)
      and any("another street, another angle" in s for s in L), (to1, to2))
check("not all: at most half of the foot is on a route, the heavy ones stay in front (%d of %d on a route)" % (len(plans), len(many)),
      len(plans) <= len(many) // 2 and all(grp(g6, u["id"]) for u in many)
      and all((grp(g6, i) or {}).get("task") == "attack" for i in ("A1.2", "A1.3")), len(plans))
check("no knot of the way to the second front lies on the street of the first block",
      to2 and all(STR.locate(city, q) != STR.locate(city, BLOCK[0]) for uid in to2 for q in plans[uid]["knots"]))

# ---------------------------------------------------------------- 6. Claude
print("--- 6. Claude (level 2 and 3): routes by directive")
T.STARTPLAN_ON = False
ta, sa, L = attacker(GEN + FOOT + pikes)
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
w = ta.set_directives([{"unit": "A1.6", "action": "attack", "target": "E1.1", "attack_from": "rear", "seconds": 90}], st)
plan, _ab = ta.step(st, {})
gq = grp(plan["groups"], "A1.6")
check("directive attack E1.1 from the rear: A1.6 marches to a street knot, no attack order (%s)" % (gq and (gq["name"], gq["task"]),),
      gq and gq["name"] == "Claude: A1.6" and gq["task"] == "move" and gq["to"][1] > 110
      and "A1.6" in sa.spread.walker.rec and any("route (Claude)" in s for s in L), (gq, w))
check("its note for the briefing names the knot and the target", "street knot" in ta.notes.get("A1.6", "") and "E1.1" in ta.notes["A1.6"],
      ta.notes.get("A1.6"))
units = [dict(u) for u in GEN + FOOT + pikes]
H = walk(ta, sa, units, 101, 330, full=True)
h = H["A1.6"]
fa = next((i for i, (_t, o, _x, _z) in enumerate(h) if o[0] == "attack"), None)
check("chain with the whole tactician: A1.6 walks round and attacks E1.1 from the area behind it (also after the "
      "directive's time is over)", fa is not None and h[fa][1][1] == "E1.1" and math.hypot(h[fa][2] - N19[0], h[fa][3] - N19[1]) < 40
      and h[fa][0] - 101 > 90, h[fa] if fa is not None else h[-1])
ta, sa, L = attacker(GEN + FOOT + pikes)
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
n22, n42, n23 = city.nodes[22]["c"], city.nodes[42]["c"], city.nodes[23]["c"]
ta.set_directives([{"unit": "A1.6", "action": "attack", "target": "E1.1", "seconds": 90,
                    "via": [{"x": n23[0] + 8, "z": n23[1] - 5}, {"x": n42[0], "z": n42[1]}, {"x": n22[0], "z": n22[1]}]}], st)
plan, _ab = ta.step(st, {})
Kv = sa.spread.walker.left("A1.6")
near = lambda q: any(math.hypot(q[0] - k[0], q[1] - k[1]) < 1 for k in Kv)
idx = lambda q: next(i for i, k in enumerate(Kv) if math.hypot(q[0] - k[0], q[1] - k[1]) < 1)
check("directive with via points: the way passes Claude's knots n23, n42, n22 in that order and ends behind the target (%d knots)" % len(Kv),
      Kv and near(n23) and near(n42) and near(n22) and idx(n23) < idx(n42) < idx(n22)
      and math.hypot(Kv[-1][0] - N19[0], Kv[-1][1] - N19[1]) < 1, Kv)
ta, sa, L = attacker(GEN + FOOT + pikes)
st = mkst(GEN + FOOT + pikes, 100, BROKEN)
ta.set_directives([{"unit": "A1.6", "action": "attack", "target": "E1.1", "seconds": 90}], st)
plan, _ab = ta.step(st, {})
gq = grp(plan["groups"], "A1.6")
check("a plain attack directive stays a plain attack order (Claude decides)", gq and gq["task"] == "attack" and gq["target"] == "E1.1"
      and "A1.6" not in sa.spread.walker.rec, gq)
txt = sa.text(st)
check("briefing: the street net with knots, streets, the enemy's place and how to order a route (%d characters)" % len(txt),
      "STREET NET" in txt and "n19 (" in txt and "n20-n19" in txt and "E1.1" in txt.split("Enemy on the net")[1]
      and "attack_from" in txt and "via" in txt and len(txt) < 6000, txt[-900:])
via = T.BATTLEPLAN_SCHEMA["properties"]["directives"]["items"]["properties"].get("via")
check("answer schema: directives may carry via points", via is not None and via["items"]["required"] == ["x", "z"], via)
T.STARTPLAN_ON = T.STARTPLAN_ON_SAVE

# ---------------------------------------------------------------- 7. switch
print("--- 7. switch")
check("the switch is ON by default (owner 19:59)", "ATT_SPREAD = True" in open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read())
tb, sb, LB = attacker(GEN + FOOT + pikes, spread=False)
g0 = run(tb, sb, GEN + FOOT + pikes, 100)
check("switch ATT_SPREAD off: no route, no street net text, the old groups",
      not any(g["name"].startswith("Round") and not g.get("waypoints") for g in g0) and getattr(sb, "spread", None) is None
      and "STREET NET" not in sb.text(mkst(GEN + FOOT + pikes, 100, BROKEN)), [g["name"] for g in g0])
bad = RT.Walker.order
RT.Walker.order = lambda *a, **k: 1 / 0
tc, sc, LC = attacker(GEN + FOOT + pikes)
gx = run(tc, sc, GEN + FOOT + pikes, 100)
RT.Walker.order = bad
check("an error inside the walker does not stop the siege attack (logged, every unit has an order)",
      any("street net: error" in s for s in LC) and all(grp(gx, u["id"]) for u in FOOT), LC[-2:])

SG.ATT_SPREAD = True
print("\nRESULT rt: %s (%d errors)" % ("OK" if not FAILS else "ERRORS", len(FAILS)))
sys.exit(len(FAILS))
